"""Ventana de conversación; ejecutar con python chat_fisica.py o main.py --chat."""
import html
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk, simpledialog
import webbrowser

from agente import BASE, explicar_error, leer_adjunto, leer_resultados
from agente_local import AsistenteLocal


def documento_formulas(texto):
    # Se escapa todo el texto: ninguna respuesta del modelo se ejecuta como HTML.
    return '''<!doctype html><html lang="es"><meta charset="utf-8">
<title>Física I — respuesta</title><style>
body{background:#101828;color:#edf2f7;font:18px/1.7 system-ui;max-width:960px;margin:40px auto;padding:24px}
article{white-space:pre-wrap;overflow-wrap:anywhere} mjx-container{overflow-x:auto;overflow-y:hidden}
</style><script>window.MathJax={tex:{inlineMath:[['\\\\(','\\\\)'],['$','$']],
displayMath:[['\\\\[','\\\\]'],['$$','$$']]},options:{enableMenu:false}};</script>
<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>
<h1>Respuesta de Física I</h1><article>''' + html.escape(texto) + '</article></html>'


class AppChat(tk.Tk):
    def __init__(self, fabrica=AsistenteLocal):
        super().__init__()
        self.title('Física I — Chat y experimentos')
        self.geometry('1120x820')
        self.minsize(900, 650)
        self.fabrica = fabrica
        self.agente = None
        self.ocupado = False
        self.cerrado = threading.Event()
        self.cola = queue.Queue()
        self.adjuntos = []
        self.resultados = None
        self.mensajes = []
        self.ultima_respuesta = ''
        self.temporales = []
        self.botones = []
        self.experimentos = {}
        self.proceso_video = None
        self._crear_interfaz()
        self.protocol('WM_DELETE_WINDOW', self.cerrar)
        self.after(100, self._procesar_cola)
        self._escribir('Sistema', '¡Hola! Soy tu tutor de Física I. Contame con tus palabras qué no entendés o qué ejercicio querés resolver.\nUso Qwen 3.5 en tu computadora, sin clave de API. Podés adjuntar imágenes, PDFs con texto o resultados de tus videos. La primera respuesta puede tardar unos minutos.')

    def _boton(self, padre, texto, comando):
        boton = ttk.Button(padre, text=texto, command=comando)
        self.botones.append(boton)
        return boton

    def _crear_interfaz(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        cabecera = ttk.Frame(self, padding=(18, 14))
        cabecera.grid(row=0, column=0, sticky='ew')
        ttk.Label(cabecera, text='Tu tutor de Física I', font=('Segoe UI', 20, 'bold')).pack(side='left')
        self._boton(cabecera, 'Nuevo chat', self.nuevo_chat).pack(side='right')
        acciones = ttk.Frame(self, padding=(18, 0, 18, 10))
        acciones.grid(row=1, column=0, sticky='ew')
        self.videos = {str(p.relative_to(BASE)): p for p in sorted(BASE.glob('VIDEOS-GRUPO-*/*.mp4'))}
        for nombre in ('caida_libre.mp4', 'tiro_oblicuo.mp4'):
            if (BASE/nombre).is_file():
                self.videos[nombre] = BASE/nombre
        self.video_elegido = tk.StringVar(value=next(iter(self.videos), ''))
        ttk.Combobox(acciones, textvariable=self.video_elegido, values=list(self.videos),
                     state='readonly', width=38).pack(side='left')
        self._boton(acciones, 'Analizar elegido', self.analizar_elegido).pack(side='left', padx=4)
        self._boton(acciones, 'Subir video', self.subir_video).pack(side='left', padx=4)
        self._boton(acciones, 'Adjuntar resultados JSON', self.adjuntar_resultados).pack(side='left', padx=(0, 8))
        self._boton(acciones, 'Guardar conversación', self.guardar).pack(side='right')
        self.historial = scrolledtext.ScrolledText(self, wrap='word', font=('Segoe UI', 12),
            bg='#101828', fg='#edf2f7', insertbackground='white', padx=18, pady=16, state='disabled')
        self.historial.grid(row=2, column=0, sticky='nsew', padx=18)
        self.historial.tag_configure('Tu', foreground='#80d7ff', font=('Segoe UI', 12, 'bold'))
        self.historial.tag_configure('Tutor', foreground='#a8f0b0', font=('Segoe UI', 12, 'bold'))
        self.historial.tag_configure('Sistema', foreground='#f9d58b')
        adjuntos = ttk.Frame(self, padding=(18, 10))
        adjuntos.grid(row=3, column=0, sticky='ew')
        self.experimento_elegido = tk.StringVar()
        self.selector_resultados = ttk.Combobox(adjuntos, textvariable=self.experimento_elegido,
                                               state='readonly', width=28)
        self.selector_resultados.pack(side='left', padx=(0, 8))
        self.selector_resultados.bind('<<ComboboxSelected>>', self.seleccionar_resultados)
        self._boton(adjuntos, 'Adjuntar imágenes o PDFs', self.adjuntar).pack(side='left')
        self._boton(adjuntos, 'Quitar adjuntos', self.quitar_adjuntos).pack(side='left', padx=8)
        self._boton(adjuntos, 'Ver fórmulas en navegador', self.ver_formulas).pack(side='right')
        self.adjuntos_texto = tk.StringVar(value='Sin adjuntos pendientes.')
        ttk.Label(self, textvariable=self.adjuntos_texto, wraplength=1000).grid(row=4, column=0, sticky='w', padx=20)
        self.entrada = scrolledtext.ScrolledText(self, height=5, wrap='word', font=('Segoe UI', 12))
        self.entrada.grid(row=5, column=0, sticky='ew', padx=18, pady=(8, 0))
        self.entrada.bind('<Control-Return>', lambda evento: self.enviar())
        pie = ttk.Frame(self, padding=18)
        pie.grid(row=6, column=0, sticky='ew')
        self.estado = tk.StringVar(value='Listo. Ctrl+Enter envía; Enter agrega una línea.')
        ttk.Label(pie, textvariable=self.estado).pack(side='left')
        self._boton(pie, 'Enviar', self.enviar).pack(side='right')
        ttk.Label(self, text='IA local · Qwen 3.5 / Ollama · Sin claves ni cuotas de API. Tus consultas se procesan en esta computadora.',
                  foreground='#666666').grid(row=7, column=0, sticky='w', padx=20, pady=(0, 10))

    def _escribir(self, autor, texto):
        self.historial.configure(state='normal')
        self.historial.insert('end', autor + '\n', autor)
        self.historial.insert('end', texto + '\n\n')
        self.historial.configure(state='disabled')
        self.historial.see('end')

    def _habilitar(self, habilitado):
        self.ocupado = not habilitado
        for boton in self.botones:
            boton.configure(state='normal' if habilitado else 'disabled')
        self.entrada.configure(state='normal' if habilitado else 'disabled')

    def _actualizar_adjuntos(self):
        nombres = [p.name for p in self.adjuntos]
        if self.resultados:
            nombres.append('Resultados: ' + self.resultados[0])
        self.adjuntos_texto.set('Pendientes: ' + ', '.join(nombres) if nombres else 'Sin adjuntos pendientes.')

    def adjuntar(self):
        rutas = filedialog.askopenfilenames(parent=self, title='Elegí imágenes o apuntes',
            filetypes=[('Imágenes y PDFs', '*.png *.jpg *.jpeg *.webp *.pdf'), ('Todos', '*.*')])
        for ruta in rutas:
            try:
                leer_adjunto(ruta)
                p = Path(ruta)
                if p not in self.adjuntos:
                    self.adjuntos.append(p)
            except (ValueError, OSError) as exc:
                messagebox.showerror('Adjunto', explicar_error(exc), parent=self)
        self._actualizar_adjuntos()

    def adjuntar_resultados(self):
        ruta = filedialog.askopenfilename(parent=self, title='Elegí resultados.json del experimento',
            initialdir=str(Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'FisicaIA' / 'resultados'
                           if getattr(sys, 'frozen', False) else BASE/'resultados'),
            filetypes=[('Resultados JSON', '*.json')])
        if ruta:
            try:
                self.resultados = (Path(ruta).name, leer_resultados(ruta))
                self._actualizar_adjuntos()
            except (ValueError, OSError) as exc:
                messagebox.showerror('Resultados', explicar_error(exc), parent=self)

    def quitar_adjuntos(self):
        self.adjuntos.clear()
        self.resultados = None
        self._actualizar_adjuntos()

    def enviar(self):
        if self.ocupado:
            return
        pregunta = self.entrada.get('1.0', 'end').strip()
        if not pregunta:
            messagebox.showinfo('Consulta', 'Escribí qué querés preguntar sobre el ejercicio o los adjuntos.', parent=self)
            return
        adjuntos = tuple(self.adjuntos)
        resultados = self.resultados
        detalle = '\nAdjuntos: ' + ', '.join(p.name for p in adjuntos) if adjuntos else ''
        if resultados:
            detalle += '\nResultados: ' + resultados[0]
        self._escribir('Tu', pregunta + detalle)
        self._habilitar(False)
        self.estado.set('La IA local está pensando… Puede tardar unos minutos.')

        def tarea():
            try:
                if self.agente is None:
                    self.agente = self.fabrica()
                respuesta = self.agente.preguntar(pregunta, adjuntos, resultados[1] if resultados else None)
                self.cola.put(('respuesta', (pregunta + detalle, respuesta)))
            except Exception as exc:
                self.cola.put(('error', explicar_error(exc)))
            finally:
                if self.cerrado.is_set() and self.agente is not None:
                    self.agente.cerrar()
        # El trabajador no toca widgets ni llama after: solo envía eventos a la cola.
        threading.Thread(target=tarea, daemon=True).start()

    def _procesar_cola(self):
        if self.cerrado.is_set():
            return
        try:
            while True:
                evento, dato = self.cola.get_nowait()
                if evento == 'respuesta':
                    pregunta, respuesta = dato
                    self.mensajes.extend([{'autor': 'Tu', 'texto': pregunta}, {'autor': 'Tutor', 'texto': respuesta}])
                    self.ultima_respuesta = respuesta
                    self._escribir('Tutor', respuesta)
                    self._habilitar(True)
                    self.entrada.delete('1.0', 'end')
                    self.adjuntos.clear()
                    self._actualizar_adjuntos()
                    self.estado.set('Respuesta lista. Podés seguir preguntando sobre el mismo ejercicio.')
                elif evento == 'error':
                    self._escribir('Sistema', dato)
                    self._habilitar(True)
                    self.estado.set('No se completó el envío. Tu consulta y adjuntos siguen disponibles.')
                elif evento == 'video_listo':
                    nombre, contenido, resumen = dato
                    self.experimentos[nombre] = contenido
                    self.selector_resultados.configure(values=list(self.experimentos))
                    self.experimento_elegido.set(nombre)
                    self.seleccionar_resultados()
                    self._escribir('Sistema', resumen + '\n\nResultados conectados al chat. Podés preguntar: ¿cuál fue la velocidad final?, ¿qué fuerzas actúan?, ¿se conserva la energía?')
                elif evento == 'video_error':
                    self._escribir('Sistema', dato)
        except queue.Empty:
            pass
        self.after(100, self._procesar_cola)

    def nuevo_chat(self):
        if self.agente:
            self.agente.cerrar()
        self.agente = None
        self.mensajes.clear()
        self.ultima_respuesta = ''
        self.historial.configure(state='normal')
        self.historial.delete('1.0', 'end')
        self.historial.configure(state='disabled')
        self.quitar_adjuntos()
        self._escribir('Sistema', 'Nueva conversación. Los adjuntos anteriores ya no forman parte de este chat.')
        self.estado.set('Listo.')

    def seleccionar_resultados(self, evento=None):
        nombre = self.experimento_elegido.get()
        if nombre in self.experimentos:
            self.resultados = (nombre, self.experimentos[nombre])
            self._actualizar_adjuntos()

    def analizar_elegido(self):
        ruta = self.videos.get(self.video_elegido.get())
        if ruta:
            self.analizar('caida' if 'caida' in ruta.name.lower() else 'oblicuo', ruta)

    def subir_video(self):
        ruta = filedialog.askopenfilename(parent=self, title='Subir video de física',
            filetypes=[('Videos', '*.mp4 *.mov *.avi *.mkv')])
        if ruta:
            caida = messagebox.askyesnocancel('Tipo de movimiento',
                '¿Es caída libre?\nSí: caída libre. No: tiro oblicuo.', parent=self)
            if caida is not None:
                self.analizar('caida' if caida else 'oblicuo', Path(ruta))

    def analizar(self, tipo, ruta=None):
        try:
            if self.proceso_video is not None and self.proceso_video.poll() is None:
                messagebox.showinfo('Video abierto', 'Cerrá el reproductor actual antes de analizar otro video.', parent=self)
                return
            configuracion = None
            ruta = ruta or BASE/('caida_libre.mp4' if tipo == 'caida' else 'tiro_oblicuo.mp4')
            if ruta.name not in ('caida_libre.mp4', 'tiro_oblicuo.mp4'):
                from configurar_tiro import configurar_tiro
                configuracion = configurar_tiro(self, ruta)
                if configuracion is None:
                    return
            masa = simpledialog.askfloat('IA de Física — Masa para el diagrama',
                'Masa del objeto en kg (600 g = 0.600 kg).\n'
                'Cancelar: continuar sin masa, con fuerzas y energías por kg.', parent=self,
                minvalue=0.000001)
            from dinamica_video import validar_parametros
            validar_parametros(masa, 9.81)
            raiz = (Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'FisicaIA'
                    if getattr(sys, 'frozen', False) else BASE)
            salida = raiz / 'resultados' / (ruta.stem + '_' + uuid.uuid4().hex[:8])
            comando = [sys.executable]
            comando += ['--analizar'] if getattr(sys, 'frozen', False) else [str(BASE/'main.py')]
            if configuracion:
                o = configuracion['origen']
                r1, r2 = configuracion['referencia']
                metodo = configuracion['metodo']
                comando += [configuracion['video'], '--tipo', tipo, '--metodo', metodo,
                            '--inicio', str(configuracion['inicio']), '--fin', str(configuracion['fin']),
                            '--longitud', str(configuracion['longitud']), '--fps', str(configuracion['fps']),
                            '--origen', str(o[0]), str(o[1]), '--referencia', str(r1[0]), str(r1[1]), str(r2[0]), str(r2[1]),
                            '--salida', str(salida)]
                if configuracion.get('timestamps_csv'):
                    comando += ['--timestamps-csv', configuracion['timestamps_csv']]
            else:
                comando += [str(ruta), '--tipo', tipo, '--salida', str(salida)]
            if masa is not None:
                comando += ['--masa', str(masa)]
            salida.mkdir(parents=True, exist_ok=True)
            log = (salida/'analisis.log').open('w', encoding='utf-8')
            try:
                proceso = subprocess.Popen(comando, cwd=BASE, stdout=log, stderr=log,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            finally:
                log.close()
            self.proceso_video = proceso
            self._escribir('Sistema', f'Analizando {ruta.name}. Seleccioná el objeto cuando lo pida el seguimiento. El reproductor mostrará trayectoria, estadísticas y DCL. Los resultados se conectarán automáticamente al chat.')
            threading.Thread(target=self._esperar_video, args=(proceso, salida, ruta.name), daemon=True).start()
        except (OSError, ValueError) as exc:
            messagebox.showerror('Análisis de video', explicar_error(exc), parent=self)

    def _esperar_video(self, proceso, salida, nombre):
        while not self.cerrado.is_set():
            terminado = proceso.poll() is not None
            try:
                if (salida/'resumen.txt').is_file():
                    contenido = leer_resultados(salida/'resultados.json')
                    resumen = (salida/'resumen.txt').read_text(encoding='utf-8')
                    self.cola.put(('video_listo', (nombre + ' · ' + salida.name[-8:], contenido, resumen)))
                    return
            except (OSError, ValueError):
                if not terminado:
                    time.sleep(.3)
                    continue
            if terminado:
                self.cola.put(('video_error', f'No se completó el análisis de {nombre}. Revisá el tramo y la calibración. Detalle: {salida / "analisis.log"}'))
                return
            time.sleep(.3)

    def ver_formulas(self):
        if not self.ultima_respuesta:
            return
        with tempfile.NamedTemporaryFile('w', suffix='.html', encoding='utf-8', delete=False) as archivo:
            archivo.write(documento_formulas(self.ultima_respuesta))
            ruta = Path(archivo.name)
        self.temporales.append(ruta)
        webbrowser.open(ruta.as_uri())

    def guardar(self):
        if not self.mensajes:
            return
        ruta = filedialog.asksaveasfilename(parent=self, defaultextension='.json',
            initialfile='conversacion_fisica.json', filetypes=[('Conversación JSON', '*.json')])
        if ruta:
            try:
                Path(ruta).write_text(json.dumps(self.mensajes, ensure_ascii=False, indent=2), encoding='utf-8')
                self.estado.set('Conversación guardada (texto y nombres de adjuntos).')
            except OSError as exc:
                messagebox.showerror('Guardar', explicar_error(exc), parent=self)

    def cerrar(self):
        self.cerrado.set()
        if self.agente and not self.ocupado:
            self.agente.cerrar()
        for ruta in self.temporales:
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                pass
        self.destroy()


def main():
    AppChat().mainloop()


if __name__ == '__main__':
    main()
