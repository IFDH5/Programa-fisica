"""Ventana de preparación interactiva para analizar un tiro oblicuo."""
import base64
import math
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2

from video import obtener_metadatos


class ConfigurarTiro(tk.Toplevel):
    def __init__(self, parent, ruta=None):
        super().__init__(parent)
        self.title("Preparar análisis de video — caída libre o tiro oblicuo")
        self.transient(parent)
        self.grab_set()
        self.resizable(True, True)
        self.resultado = None
        self.ruta = tk.StringVar()
        self.inicio = tk.IntVar(value=0)
        self.fin = tk.IntVar(value=1)
        self.longitud = tk.StringVar(value="0.30")
        self.fps = tk.StringVar(value="30")
        self.metodo = tk.StringVar(value="OpenCV (plantilla)")
        self.timestamps_csv = tk.StringVar()
        self.puntos = []
        self.total_frames = 0
        self.frame_previsualizado = 0
        self._handle_activo = None
        self._cap = None
        self._construir()
        self.geometry("900x780")
        self.minsize(760, 700)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        if ruta:
            self.after(100, lambda: self._elegir_video(str(ruta)))

    def _construir(self):
        panel = ttk.Frame(self, padding=14)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="1. Elegí un video y marcá la calibración sobre el primer fotograma.",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        fila = ttk.Frame(panel); fila.pack(fill="x", pady=8)
        ttk.Entry(fila, textvariable=self.ruta).pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Elegir video…", command=self._elegir_video).pack(side="left", padx=8)
        self.estado = ttk.Label(panel, text="Primero elegí el video.")
        self.estado.pack(anchor="w")
        ttk.Label(panel, text="2. Arrastrá las marcas de inicio y fin; la vista previa muestra el cuadro seleccionado.").pack(anchor="w", pady=(4, 0))
        self.timeline = tk.Canvas(panel, height=52, background="#f3f4f6", highlightthickness=0)
        self.timeline.pack(fill="x", pady=(2, 0))
        self.timeline.bind("<Button-1>", self._iniciar_arrastre)
        self.timeline.bind("<B1-Motion>", self._arrastrar)
        self.timeline.bind("<ButtonRelease-1>", self._soltar_arrastre)
        self.timeline.bind("<Configure>", lambda _evento: self._dibujar_timeline())
        self.tramo_texto = tk.StringVar(value="Inicio: —     Fin: —")
        ttk.Label(panel, textvariable=self.tramo_texto).pack(anchor="w")
        self.canvas = tk.Canvas(panel, background="#20242b", height=250, highlightthickness=0)
        self.canvas.pack(fill="x", expand=False, pady=6)
        self.canvas.bind("<Button-1>", self._clic)
        ttk.Label(panel, text="Primero, sobre el cuadro 0, hacé clic en el origen y en los dos extremos de una distancia conocida. "
                              "Después elegí el tramo con la barra superior. Eje x a la derecha; eje y hacia arriba.", wraplength=850).pack(anchor="w")
        datos = ttk.Frame(panel); datos.pack(fill="x", pady=8)
        ttk.Label(datos, text="Método de detección:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(datos, textvariable=self.metodo,
                     values=("OpenCV (plantilla)", "YOLO (detector)", "Método manual"),
                     state="readonly", width=24).grid(row=0, column=1, padx=6, sticky="w")
        ttk.Label(datos, text="FPS físicos:").grid(row=0, column=2, padx=(12, 2))
        ttk.Combobox(datos, textvariable=self.fps, values=("24", "25", "30", "50", "60", "120", "240"), width=10).grid(row=0, column=3)
        ttk.Label(datos, text="Distancia entre extremos (m):").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(datos, textvariable=self.longitud, width=10).grid(row=1, column=1, padx=6, sticky="w", pady=(8, 0))
        ttk.Label(panel, text="YOLO busca la pelota automáticamente. Método manual permite marcar su centro cuadro por cuadro.").pack(anchor="w")
        ttk.Label(panel, text="La lista propone valores habituales; podés escribir los FPS reales del video. No se deducen de la gravedad.").pack(anchor="w")
        tabla = ttk.Frame(panel); tabla.pack(fill="x", pady=(3, 0))
        ttk.Label(tabla, text="Timestamps por cuadro (opcional, CSV en segundos):").pack(side="left")
        ttk.Entry(tabla, textvariable=self.timestamps_csv).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(tabla, text="Elegir CSV…", command=self._elegir_timestamps).pack(side="left")
        ttk.Label(panel, text="Un timestamp por fila, desde el cuadro 0; puede incluir encabezado. Si cargás este archivo, se usan esos tiempos en lugar de los FPS.").pack(anchor="w")
        tramo = ttk.Frame(panel); tramo.pack(fill="x", pady=8)
        ttk.Button(tramo, text="Analizar", command=self._confirmar).pack(side="right")
        ttk.Button(tramo, text="Cancelar", command=self._cerrar).pack(side="right", padx=8)

    def _elegir_video(self, nombre=None):
        nombre = nombre or filedialog.askopenfilename(parent=self, title="Elegir video", filetypes=[("Videos", "*.mp4 *.avi *.mov *.mkv"), ("Todos los archivos", "*.*")])
        if not nombre:
            return
        try:
            meta = obtener_metadatos(nombre)
            if self._cap is not None:
                self._cap.release()
            self._cap = cv2.VideoCapture(nombre)
            if not self._cap.isOpened():
                raise ValueError("No se pudo abrir el video para la vista previa.")
            self.ruta.set(nombre); self.puntos.clear()
            self.total_frames = meta["fotogramas"]
            self.inicio.set(0); self.fin.set(meta["fotogramas"]-1)
            self._dibujar_timeline()
            self._mostrar_fotograma(0)
            self.estado.config(text=f"{Path(nombre).name} — {self.ancho}×{self.alto}, {meta['fotogramas']} cuadros, {meta['fps']:.3g} FPS en el archivo. Marcá origen y referencia.")
            self.fps.set(f"{meta['fps']:g}")
        except Exception as exc:
            messagebox.showerror("Video", str(exc), parent=self)

    def _elegir_timestamps(self):
        nombre = filedialog.askopenfilename(parent=self, title="Elegir CSV de timestamps",
                                            filetypes=[("Archivo CSV", "*.csv"), ("Todos los archivos", "*.*")])
        if nombre:
            self.timestamps_csv.set(nombre)

    def _posicion_x(self, cuadro):
        margen = 20
        ancho = max(1, self.timeline.winfo_width()-2*margen)
        return margen + ancho*cuadro/max(1, self.total_frames-1)

    def _cuadro_x(self, x):
        margen = 20
        ancho = max(1, self.timeline.winfo_width()-2*margen)
        return round(max(0, min(1, (x-margen)/ancho))*max(0, self.total_frames-1))

    def _dibujar_timeline(self):
        if not hasattr(self, "timeline"):
            return
        self.timeline.delete("all")
        if self.total_frames < 2:
            return
        izquierda, derecha = self._posicion_x(0), self._posicion_x(self.total_frames-1)
        self.timeline.create_line(izquierda, 28, derecha, 28, fill="#77808c", width=5, capstyle="round")
        xi, xf = self._posicion_x(self.inicio.get()), self._posicion_x(self.fin.get())
        self.timeline.create_line(xi, 28, xf, 28, fill="#54a6ff", width=5)
        for x, color, texto in ((xi, "#16803c", "I"), (xf, "#d13b36", "F")):
            self.timeline.create_oval(x-9, 19, x+9, 37, fill=color, outline="white", width=2)
            self.timeline.create_text(x, 9, text=texto, fill=color, font=("Segoe UI", 9, "bold"))
        self.tramo_texto.set(f"Inicio: cuadro {self.inicio.get()}     |     Fin: cuadro {self.fin.get()}     |     Vista previa: cuadro {self.frame_previsualizado}")

    def _iniciar_arrastre(self, evento):
        if len(self.puntos) < 3 or self.total_frames < 2:
            return
        xi, xf = self._posicion_x(self.inicio.get()), self._posicion_x(self.fin.get())
        self._handle_activo = "inicio" if abs(evento.x-xi) <= abs(evento.x-xf) else "fin"
        self._arrastrar(evento)

    def _arrastrar(self, evento):
        if self._handle_activo is None:
            return
        cuadro = self._cuadro_x(evento.x)
        if self._handle_activo == "inicio":
            self.inicio.set(min(cuadro, self.fin.get()-1))
            elegido = self.inicio.get()
        else:
            self.fin.set(max(cuadro, self.inicio.get()+1))
            elegido = self.fin.get()
        self._dibujar_timeline()
        if elegido != self.frame_previsualizado:
            self._mostrar_fotograma(elegido)

    def _soltar_arrastre(self, _evento):
        self._handle_activo = None

    def _mostrar_fotograma(self, numero):
        if self._cap is None or not self._cap.isOpened():
            return
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, int(numero))
        ok, frame = self._cap.read()
        if not ok:
            return
        alto, ancho = frame.shape[:2]
        escala = min(1., 900/ancho, 280/alto)
        self.escala, self.ancho, self.alto = escala, ancho, alto
        vista = cv2.resize(frame, (round(ancho*escala), round(alto*escala)))
        if numero == 0:
            for i, (x, y) in enumerate(self.puntos):
                px, py = round(x*escala), round(y*escala)
                cv2.circle(vista, (px, py), 5, (0, 215, 255), -1)
                cv2.putText(vista, "O" if i == 0 else str(i), (px+8, py-8), cv2.FONT_HERSHEY_SIMPLEX, .6, (0, 215, 255), 2)
            if len(self.puntos) == 3:
                cv2.line(vista, tuple(round(v*escala) for v in self.puntos[1]),
                         tuple(round(v*escala) for v in self.puntos[2]), (0, 230, 118), 2)
        ok, png = cv2.imencode(".png", vista)
        if not ok:
            return
        self.imagen_tk = tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
        self.canvas.delete("all")
        self.canvas.config(width=vista.shape[1], height=vista.shape[0])
        self.canvas.create_image(0, 0, image=self.imagen_tk, anchor="nw")
        self.frame_previsualizado = numero
        if hasattr(self, "tramo_texto"):
            self._dibujar_timeline()

    def _cerrar(self):
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self.destroy()

    def _clic(self, evento):
        if not self.ruta.get() or len(self.puntos) >= 3 or self.frame_previsualizado != 0:
            return
        x, y = evento.x/self.escala, evento.y/self.escala
        self.puntos.append((x, y))
        if len(self.puntos) == 3:
            self.estado.config(text="Calibración marcada en el cuadro 0. Arrastrá las marcas I (inicio) y F (fin) de la barra.")
            self._dibujar_timeline()
        self._mostrar_fotograma(0)

    def _confirmar(self):
        try:
            if len(self.puntos) != 3:
                raise ValueError("Marcá el origen y los dos extremos de la referencia en el primer fotograma.")
            longitud, fps = float(self.longitud.get()), float(self.fps.get())
            inicio, fin = int(self.inicio.get()), int(self.fin.get())
            if not all(math.isfinite(v) and v > 0 for v in (longitud, fps)):
                raise ValueError("La longitud y los FPS deben ser positivos.")
            meta = obtener_metadatos(self.ruta.get())
            if not 0 <= inicio < fin < meta["fotogramas"]:
                raise ValueError("El tramo debe cumplir 0 ≤ inicio < fin < cantidad de cuadros.")
            self.resultado = {"video": self.ruta.get(), "inicio": inicio, "fin": fin,
                              "origen": self.puntos[0], "referencia": self.puntos[1:],
                              "longitud": longitud, "fps": fps,
                              "metodo": ("yolo" if self.metodo.get().startswith("YOLO") else
                                         "manual" if self.metodo.get() == "Método manual" else "opencv"),
                              "timestamps_csv": self.timestamps_csv.get().strip() or None}
            self._cerrar()
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Configuración incompleta", str(exc), parent=self)


def configurar_tiro(parent, ruta=None):
    dialogo = ConfigurarTiro(parent, ruta)
    parent.wait_window(dialogo)
    return dialogo.resultado
