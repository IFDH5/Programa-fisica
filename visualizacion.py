"""Gráficos de mediciones reales y ajustes de caída libre o tiro oblicuo."""
import numpy as np
from cuerpo_libre import dibujar_dcl, dibujar_resultante
from dinamica_video import lineas_dinamica


def graficos_en_vivo(datos):
    """Gráficos livianos del prefijo medido, sin bloquear el seguimiento con Matplotlib."""
    import cv2
    imagen = np.full((530, 900, 3), 248, np.uint8)
    tiempos = np.array([d["tiempo_s"] for d in datos])
    series = [("Posicion (m)", ("x_m", "y_m"), ("x", "y")),
              ("Velocidad (m/s)", ("vx_ajuste_m_s", "vy_ajuste_m_s"), ("vx", "vy")),
              ("Aceleracion (m/s^2)", ("ax_ajuste_m_s2", "ay_ajuste_m_s2"), ("ax", "ay")),
              ("Rapidez (m/s)", ("rapidez_m_s",), ("v",))]
    for i, (titulo, claves, etiquetas) in enumerate(series):
        ox, oy = (i % 2)*450, (i//2)*265
        cv2.putText(imagen, titulo, (ox+50, oy+25), 0, .55, (40, 40, 40), 1, cv2.LINE_AA)
        valores = [np.array([d[k] for d in datos]) for k in claves]
        minimo, maximo = min(v.min() for v in valores), max(v.max() for v in valores)
        margen = max(.05, (maximo-minimo)*.1)
        minimo, maximo = minimo-margen, maximo+margen
        cv2.rectangle(imagen, (ox+60, oy+45), (ox+425, oy+220), (170, 170, 170), 1)
        for limite, yy in [(maximo, oy+55), (minimo, oy+220)]:
            cv2.putText(imagen, f"{limite:.2f}", (ox+3, yy), 0, .35, (50, 50, 50), 1)
        cv2.putText(imagen, f"0                       t = {tiempos[-1]:.3f} s", (ox+60, oy+245),
                    0, .4, (50, 50, 50), 1)
        for j, (valor, etiqueta) in enumerate(zip(valores, etiquetas)):
            color = [(190, 110, 20), (20, 110, 225)][j]
            xx = ox+60+365*(tiempos-tiempos[0])/max(tiempos[-1]-tiempos[0], 1e-9)
            yy = oy+220-175*(valor-minimo)/(maximo-minimo)
            cv2.polylines(imagen, [np.column_stack([xx, yy]).astype(np.int32)], False, color, 2, cv2.LINE_AA)
            cv2.putText(imagen, etiqueta, (ox+340+j*40, oy+25), 0, .45, color, 1)
    return imagen


class VistaEnVivo:
    """Calcula únicamente con las detecciones disponibles mientras se proyecta el video."""
    def __init__(self, calcular, fps, tipo, masa=None, g=9.81):
        import cv2
        self.calcular, self.fps, self.tipo = calcular, fps, tipo
        self.masa, self.g = masa, g
        self.ventana = "Agente de fisica - calculos en vivo"
        cv2.namedWindow(self.ventana, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self.ventana, 1400, 800)

    def __call__(self, imagen, numero, datos):
        import cv2
        if len(datos) >= 6:
            filas, informe = self.calcular(datos)
            informe["en_vivo"] = True
            panel = componer_resultados(imagen, numero, filas, informe, graficos_en_vivo(filas))
        else:
            # Aún no hay suficientes puntos para un ajuste, no se muestra velocidad ficticia.
            imagen = imagen.copy()
            dato = next((d for d in datos if d["fotograma"] == numero), None)
            if dato is not None:
                dato = dict(dato, peso_N=None if self.masa is None else self.masa*self.g)
            dibujar_dcl(imagen, dato, "positivo hacia arriba" if self.tipo == "oblicuo" else "positivo hacia abajo")
            ancho = 850
            alto = min(850, round(imagen.shape[0]*ancho/imagen.shape[1]))
            panel = np.full((850, 1750, 3), 24, np.uint8)
            panel[:alto, :ancho] = cv2.resize(imagen, (ancho, alto))
            cv2.putText(panel, f"Detectando objeto: {len(datos)}/6 mediciones", (880, 65),
                        0, .7, (240, 240, 240), 2)
            cv2.putText(panel, "Preparando ajuste automatico...", (880, 105),
                        0, .65, (240, 240, 240), 1)
        cv2.imshow(self.ventana, panel)
        pausa = False
        while True:
            tecla = cv2.waitKey(30 if pausa else max(1, round(1000/self.fps))) & 0xFF
            if tecla == 27 or cv2.getWindowProperty(self.ventana, cv2.WND_PROP_VISIBLE) < 1:
                raise ValueError("Análisis cancelado.")
            if tecla == 32:
                pausa = not pausa
            if not pausa:
                break

    def cerrar(self):
        import cv2
        cv2.destroyAllWindows()


def generar_graficos_automaticos(datos, ruta, tipo="caida"):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    figura = Figure(figsize=(10, 6), constrained_layout=True)
    FigureCanvasAgg(figura)
    ejes = figura.subplots(2, 2)
    t = [d["tiempo_s"] for d in datos]
    for ax, clave, titulo, unidad in [
            (ejes[0, 0], "y_m", "Posición vertical (hacia abajo)", "m"),
            (ejes[0, 1], "vy_m_s", "Velocidad de caída (ajuste)", "m/s"),
            (ejes[1, 0], "distancia_m", "Distancia recorrida (ajuste)", "m"),
            (ejes[1, 1], "aceleracion_m_s2", "Aceleración (ajuste)", "m/s²")]:
        ax.plot(t, [d[clave] for d in datos], "." if clave == "y_m" else "-", color="#1685b8",
                label="y medida" if clave == "y_m" else None)
        if clave == "y_m":
            ax.plot(t, [d["x_m"] for d in datos], ".", color="#6e429b", label="x medida")
            ax.plot(t, [d["y_ajuste_m"] for d in datos], color="#e78a26", label="Ajuste")
            ax.legend()
        if clave == "vy_m_s":
            ax.plot(t, [d["vx_ajuste_m_s"] for d in datos], color="#e78a26", label="vx")
            ax.lines[0].set_label("vy")
            ax.legend()
        if clave == "aceleracion_m_s2":
            ax.plot(t, [d["ax_ajuste_m_s2"] for d in datos], color="#e78a26", label="ax = 0 (modelo)")
            ax.lines[0].set_label("ay")
            ax.legend()
        ax.set(title=titulo, xlabel="Tiempo de cálculo desde el inicio analizado (s)", ylabel=unidad)
        if clave == "y_m":
            ax.set_title("Posiciones x e y (y hacia " + ("arriba" if tipo == "oblicuo" else "abajo") + ")")
        if clave == "vy_m_s":
            ax.set_title("Velocidades (ajuste)")
        ax.grid(alpha=.3)
    figura.savefig(ruta, dpi=120)


def componer_resultados(imagen, numero, datos, informe, grafico):
    """Panel único: fotograma real, trayectoria, magnitudes y gráficos."""
    import cv2
    imagen = imagen.copy()
    trayectoria = [(round(d["x"]), round(d["y"])) for d in datos if d["fotograma"] <= numero]
    dato = next((d for d in datos if d["fotograma"] == numero), None)
    if trayectoria:
        cv2.polylines(imagen, [np.asarray(trayectoria, np.int32)], False, (0, 255, 255), 3)
    if dato:
        centro = (round(dato["x"]), round(dato["y"]))
        cv2.circle(imagen, centro, 28 if informe.get("tipo") == "oblicuo" else 45, (0, 255, 0), 3)
        cv2.putText(imagen, f"y={dato['y_m']:.2f}m  v={dato['vy_m_s']:.2f}m/s",
                    (min(centro[0]+55, imagen.shape[1]-440), max(35, centro[1]-40)),
                    cv2.FONT_HERSHEY_SIMPLEX, .8, (0, 255, 0), 2)
    dibujar_dcl(imagen, dato, informe["eje_y"])
    dibujar_resultante(imagen, dato, informe)
    alto = 850
    ancho_video = min(1000, round(imagen.shape[1]*alto/imagen.shape[0]))
    panel = np.full((alto, ancho_video+900, 3), (28, 24, 22), np.uint8)
    alto_video = round(imagen.shape[0]*ancho_video/imagen.shape[1])
    margen = (alto-alto_video)//2
    panel[margen:margen+alto_video, :ancho_video] = cv2.resize(imagen, (ancho_video, alto_video))
    x0, y0 = informe["posicion_inicial_m"]
    tiempo = (numero-informe["inicio"])/informe.get("fps_calculo", informe["fps_fisicos"])
    basket = informe.get("tipo") == "oblicuo"
    reloj = "fisico" if informe.get("tiempo_fisico_confirmado", True) else "del video"
    lineas = [
        "ANALISIS AUTOMATICO - " + ("TIRO OBLICUO / BASQUET" if basket else "CAIDA LIBRE"),
        f"Cuadro {numero} | tiempo {reloj}: {tiempo:.4f} s",
        (f"POSICION: x={dato['x_m']:.3f} m; y={dato['y_m']:.3f} m") if dato else "Sin deteccion en este cuadro",
        (f"VELOCIDAD: vx={dato['vx_ajuste_m_s']:.3f}; vy={dato['vy_m_s']:.3f} m/s") if dato else "Velocidad actual: sin deteccion",
        (f"RAPIDEZ: {dato['rapidez_m_s']:.3f} m/s | recorrido: {dato['distancia_m']:.3f} m") if dato else "",
        f"ACELERACION (modelo): ax=0; ay={informe['aceleracion_m_s2']:.3f} m/s^2",
        f"Posicion inicial del ajuste: x={x0:.3f} m; y={y0:.3f} m",
        "Escala aproximada: diametro supuesto de pelota 0.239 m." if basket else
        ("Metros: regla visible. Tiempo: FPS indicados por usuario." if informe.get("fuente_tiempo") == "FPS indicados por usuario" else
         "Metros: regla visible. Tiempo: rotulos del MP4 (estimado)."),
        ("Tiempo fisico indicado por usuario." if reloj == "fisico" else "Camara lenta desconocida: valores referidos al tiempo del video.") if basket else "Eje y hacia abajo; origen en el cero de la regla.",
        "Eje y hacia arriba; origen en primera deteccion." if basket else "Velocidad y aceleracion calculadas con las posiciones medidas.",
        ("AJUSTE PROVISIONAL EN VIVO | Espacio: pausa | Esc: salir" if informe.get("en_vivo") else
         "Barra: buscar | Flechas: cuadro | Espacio: pausa | R: repetir")]
    for i, linea in enumerate(lineas):
        cv2.putText(panel, linea, (ancho_video+18, 28+i*27), cv2.FONT_HERSHEY_SIMPLEX,
                    .56 if i else .7, (240, 240, 240) if i != 7 else (80, 240, 130),
                    1 if i else 2, cv2.LINE_AA)
    dinamica = lineas_dinamica(dato, informe)
    for i, linea in enumerate(dinamica):
        cv2.putText(panel, linea, (ancho_video+18, 335+i*25), 0, .52,
                    (100, 220, 255), 1, cv2.LINE_AA)
    inicio_grafico = 520 if dinamica else 320
    if grafico is not None:
        panel[inicio_grafico:850, ancho_video:] = cv2.resize(grafico, (900, 850-inicio_grafico))
    return panel


def reproducir_analisis(ruta_video, datos, informe, ruta_graficos, pausado=False):
    """Revisión del tramo medido; una búsqueda manual siempre pausa la reproducción."""
    import cv2
    cap = cv2.VideoCapture(str(ruta_video))
    if not cap.isOpened():
        cap.release()
        raise ValueError("No se pudo abrir el video para reproducir el análisis.")
    ventana = "Agente de fisica - video y resultados"
    grafico = cv2.imread(str(ruta_graficos))
    inicio, fin = informe["inicio"], informe["fin"]
    numero, pausa = (fin if pausado else inicio), pausado
    pendiente = None
    actualizando_barra = False
    barra = "Recorrer tramo"

    def buscar(posicion):
        nonlocal pendiente, pausa
        if not actualizando_barra:
            pendiente = min(fin, max(inicio, inicio+posicion))
            pausa = True

    def sincronizar_barra():
        nonlocal actualizando_barra
        actualizando_barra = True
        try:
            cv2.setTrackbarPos(barra, ventana, numero-inicio)
        finally:
            actualizando_barra = False

    cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(ventana, 1300, 800)
    actualizando_barra = True
    cv2.createTrackbar(barra, ventana, numero-inicio, max(1, fin-inicio), buscar)
    actualizando_barra = False
    try:
        while True:
            if pendiente is not None:
                numero, pendiente = pendiente, None
            cap.set(cv2.CAP_PROP_POS_FRAMES, numero)
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo mostrar el cuadro {numero}.")
            cv2.imshow(ventana, componer_resultados(imagen, numero, datos, informe, grafico))
            tecla = cv2.waitKeyEx(30 if pausa else max(1, round(1000/informe["fps_reproduccion"])))
            if tecla == 27 or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                break
            # Los eventos del mouse llegan durante waitKeyEx: no sobrescribirlos
            # con la posición anterior ni avanzar antes de mostrar la selección.
            if pendiente is not None:
                continue
            if tecla in (2424832, 65361, 81):  # Izquierda: Windows, Linux/Qt.
                numero, pausa = max(inicio, numero-1), True
            elif tecla in (2555904, 65363, 83):
                numero, pausa = min(fin, numero+1), True
            elif tecla in (ord("r"), ord("R")):
                numero, pausa = inicio, False
            elif tecla == 32:
                pausa = not pausa
                if not pausa and numero == fin:
                    numero = inicio
            elif not pausa:
                numero = min(fin, numero+1)
                pausa = numero == fin
            sincronizar_barra()
    finally:
        cap.release()
        cv2.destroyAllWindows()


def mostrar_resultados_video(ruta_video, datos, informe, ruta_graficos, texto):
    """Reproduce el tramo analizado con mediciones y resultados en una sola ventana."""
    import cv2
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText

    cap = cv2.VideoCapture(str(ruta_video))
    if not cap.isOpened():
        cap.release()
        raise ValueError("No se pudo abrir el video para mostrar los resultados.")
    root = tk.Tk()
    nombre = "Tiro oblicuo — básquet" if informe["tipo"] == "oblicuo" else "Caída libre"
    root.title(f"Física — {nombre} — video y resultados")
    root.geometry("1300x850")
    root.rowconfigure(0, weight=1)
    root.columnconfigure(0, weight=1)
    root.columnconfigure(1, weight=2)
    izquierda = ttk.Frame(root, padding=8)
    izquierda.grid(row=0, column=0, sticky="nsew")
    derecha = ttk.Frame(root, padding=8)
    derecha.grid(row=0, column=1, sticky="nsew")
    vista = ttk.Label(izquierda)
    vista.pack(fill="both", expand=True)
    estado = tk.StringVar()
    ttk.Label(izquierda, textvariable=estado, wraplength=400).pack()
    grafico = ttk.Label(derecha)
    grafico.pack(fill="both", expand=True)
    resumen = ScrolledText(derecha, height=15, wrap="word", font=("Consolas", 10))
    resumen.insert("1.0", texto)
    resumen.configure(state="disabled")
    resumen.pack(fill="both", expand=True)

    def foto(imagen, ancho, alto):
        h, w = imagen.shape[:2]
        escala = min(ancho/w, alto/h)
        rgb = cv2.cvtColor(cv2.resize(imagen, (max(1, round(w*escala)), max(1, round(h*escala)))),
                           cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        return tk.PhotoImage(data=f"P6\n{w} {h}\n255\n".encode() + rgb.tobytes(), format="PPM")

    mediciones = {d["fotograma"]: d for d in datos}
    inicio, fin = informe["fotograma_t0"], informe["fin"]
    actual = inicio
    reproduciendo = False
    error_lectura = False
    imagen_grafico = cv2.imread(str(ruta_graficos))

    def dibujar(numero):
        nonlocal actual, error_lectura
        actual = int(float(numero))
        cap.set(cv2.CAP_PROP_POS_FRAMES, actual)
        ok, imagen = cap.read()
        if not ok:
            error_lectura = True
            estado.set(f"No se pudo leer el cuadro {actual}.")
            return
        error_lectura = False
        puntos = [(round(d["x"]), round(d["y"])) for d in datos if d["fotograma"] <= actual]
        if puntos:
            cv2.polylines(imagen, [np.asarray(puntos, np.int32)], False, (0, 0, 255), 3)
        dato = mediciones.get(actual)
        tiempo = (actual-inicio)/informe["fps_fisicos"]
        detalle = "Sin medición del objeto en este cuadro."
        if dato:
            cv2.circle(imagen, (round(dato["x"]), round(dato["y"])), 9, (0, 255, 0), 3)
            dibujar_dcl(imagen, dato, informe["eje_y"])
            dibujar_resultante(imagen, dato, informe)
            detalle = (f"x = {dato['x_m']:.3f} m; y = {dato['y_m']:.3f} m\n"
                       f"vx = {dato['vx_ajuste_m_s']:.3f}; vy = {dato['vy_ajuste_m_s']:.3f} m/s\n"
                       f"Rapidez = {dato['rapidez_m_s']:.3f} m/s\n"
                       f"ax = {dato['ax_ajuste_m_s2']:.3f}; ay = {dato['ay_ajuste_m_s2']:.3f} m/s² (modelo)")
        detalle += "\n" + "\n".join(lineas_dinamica(dato, informe))
        estado.set(f"Cuadro {actual} | tiempo real = {tiempo:.4f} s\n{detalle}\n"
                   f"Reproducción lenta ×{informe['factor_lento']:.3g}; "
                   f"FPS físicos: {informe['fps_fisicos']:g}")
        vista.image = foto(imagen, max(300, izquierda.winfo_width()-20),
                           max(300, izquierda.winfo_height()-160))
        vista.configure(image=vista.image)

    control = ttk.Scale(izquierda, from_=inicio, to=fin, command=dibujar)
    control.pack(fill="x")
    boton = ttk.Button(izquierda)
    boton.pack(pady=5)

    def alternar():
        nonlocal reproduciendo
        reproduciendo = not reproduciendo
        if reproduciendo and actual >= fin:
            control.set(inicio)
        boton.configure(text="Pausar" if reproduciendo else "Reproducir video")

    boton.configure(text="Reproducir video", command=alternar)

    def avanzar():
        nonlocal reproduciendo
        if reproduciendo:
            if actual < fin and not error_lectura:
                control.set(actual+1)
            else:
                reproduciendo = False
                boton.configure(text="Reproducir video")
        root.after(max(1, round(1000/informe["fps_reproduccion"])), avanzar)

    try:
        root.update_idletasks()
        if imagen_grafico is not None:
            grafico.image = foto(imagen_grafico, max(600, derecha.winfo_width()-20), 460)
            grafico.configure(image=grafico.image)
        control.set(inicio)
        avanzar()
        root.mainloop()
    finally:
        cap.release()
        try:
            root.destroy()
        except tk.TclError:
            pass


def generar_graficos(datos, vert, hor, ruta_salida, mostrar=False):
    import matplotlib
    if not mostrar:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = np.asarray([d["tiempo_s"] for d in datos])
    x = np.asarray([d["x_m"] for d in datos])
    y = np.asarray([d["y_m"] for d in datos])
    tt = np.linspace(t.min(), t.max(), 300)
    xx = hor["x0"] + hor["vx"]*tt
    yy = vert["y0"] + vert["v0y"]*tt - .5*vert["g"]*tt**2
    fig, ejes = plt.subplots(3, 3, figsize=(15, 11), constrained_layout=True)
    try:
        ax = ejes[0, 0]
        ax.scatter(x, y, s=15, label="Mediciones")
        ax.plot(xx, yy, label="Modelo ideal")
        ax.set(xlabel="x (m)", ylabel="y (m)", title="Trayectoria", aspect="equal")
        for ax, valores, curva, eje in [(ejes[0, 1], x, xx, "x"), (ejes[0, 2], y, yy, "y")]:
            ax.errorbar(t, valores, yerr=[d[f"sigma_{eje}_m"] for d in datos],
                        fmt=".", label="Datos ± 1σ")
            ax.plot(tt, curva, label="Ajuste")
            ax.set(xlabel="t (s)", ylabel=f"{eje} (m)", title=f"Posición {eje}")
        ax = ejes[1, 0]
        ax.plot(tt, np.full_like(tt, hor["vx"]), label="vx del ajuste")
        ax.plot(tt, vert["v0y"]-vert["g"]*tt, label="vy del ajuste")
        ax.set(xlabel="t (s)", ylabel="Velocidad (m/s)", title="Velocidades del modelo")
        for ax, residuos, eje in [
            (ejes[1, 1], x-(hor["x0"]+hor["vx"]*t), "x"),
            (ejes[1, 2], y-(vert["y0"]+vert["v0y"]*t-.5*vert["g"]*t*t), "y")]:
            ax.scatter(t, residuos, s=15, label="Medido − ajuste")
            ax.axhline(0, color="gray", linestyle="--")
            ax.set(xlabel="t (s)", ylabel="Residuo (m)", title=f"Residuos {eje}")
        ax = ejes[2, 0]
        ax.plot(tt, np.zeros_like(tt), label="ax = 0 (modelo)")
        ax.plot(tt, np.full_like(tt, -vert["g"]), label="ay del ajuste")
        ax.set(xlabel="t (s)", ylabel="Aceleración (m/s²)", title="Aceleración del modelo")
        ax = ejes[2, 1]
        ax.plot(tt, np.hypot(hor["vx"], vert["v0y"]-vert["g"]*tt), label="Rapidez")
        ax.set(xlabel="t (s)", ylabel="Rapidez (m/s)", title="Módulo de la velocidad")
        ejes[2, 2].axis("off")
        for ax in ejes.flat:
            if not ax.axison:
                continue
            ax.grid(alpha=.3)
            ax.legend(fontsize=8)
        fig.suptitle(f"g experimental = {vert['g']:.3f} ± {vert['sigma_g']:.3f} m/s² (1σ)\n"
                 f"Altura inicial = {vert['y0']:.3f} m | "
                 f"v inicial: ({hor['vx']:.3f}, {vert['v0y']:.3f}) m/s")
        fig.savefig(ruta_salida, dpi=160)
        if mostrar:
            plt.show()
    finally:
        plt.close(fig)
