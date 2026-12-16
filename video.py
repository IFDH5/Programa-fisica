"""Lectura de video sin efectos secundarios al importar."""
from pathlib import Path
import math
import cv2
import numpy as np


def seleccionar_experimento():
    """Elige uno de los dos videos incluidos; cerrar cancela el análisis."""
    import tkinter as tk
    from tkinter import ttk

    elegido = None
    root = tk.Tk()
    root.title("Agente de física — elegir video")
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=24)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="¿Qué video querés medir?", font=("Segoe UI", 16, "bold")).pack(pady=(0, 12))
    ttk.Label(panel, text="Tiempo, posición (x, y), velocidad y aceleración.").pack(pady=(0, 18))

    def elegir(tipo):
        nonlocal elegido
        elegido = tipo
        root.destroy()

    ttk.Button(panel, text="Tiro oblicuo — tiro al aro de básquet",
               command=lambda: elegir("oblicuo")).pack(fill="x", pady=6)
    ttk.Label(panel, text="Seguimiento automático; escala aproximada y tiempo del video.").pack()
    ttk.Button(panel, text="Caída libre", command=lambda: elegir("caida")).pack(fill="x", pady=(18, 6))
    ttk.Label(panel, text="Detección automática con la regla y el reloj del video.").pack()
    root.mainloop()
    return elegido


def resolver_fps(fps_archivo, fps_fisicos=None, factor_lento=None, interactivo=True):
    """La escala temporal se declara, nunca se infiere suponiendo g=9.81."""
    if fps_fisicos is not None and factor_lento is not None:
        raise ValueError("Indique --fps o --factor-lento, no ambos.")
    if fps_fisicos is None and factor_lento is None:
        if not interactivo:
            raise ValueError("Indique --fps o --factor-lento (1 para velocidad normal).")
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        try:
            factor_lento = simpledialog.askfloat(
                "Tiempo real del video",
                f"El archivo se reproduce a {fps_archivo:g} FPS.\n\n"
                "¿Cuántas veces más lento se reproduce que el movimiento real?\n"
                "Ejemplo: velocidad 0.25x = factor 4; normal = 1.\n"
                "Use el factor conocido de grabación/exportación.\n"
                "Si no lo conoce, cancele y consulte la configuración original.",
                parent=root, minvalue=1.)
        finally:
            root.destroy()
        if factor_lento is None:
            raise ValueError("Falta la escala temporal real del video; análisis cancelado.")
    if factor_lento is not None:
        if not math.isfinite(factor_lento) or factor_lento < 1:
            raise ValueError("El factor de cámara lenta debe ser finito y al menos 1.")
        fps_fisicos = fps_archivo * factor_lento
    if fps_fisicos is None or not math.isfinite(fps_fisicos) or fps_fisicos <= 0:
        raise ValueError("Los FPS físicos deben ser positivos y finitos.")
    return fps_fisicos


def resolver_masa(masa=None, sigma_masa=0., interactivo=True):
    """La masa se declara, nunca se supone, y es opcional.

    Sin masa, la dinámica se informa por unidad de masa. Devuelve (masa_kg, sigma_masa_kg);
    masa es None si no se conoce: diálogo cancelado, o falta el dato sin modo interactivo.
    """
    sigma_masa = 0. if sigma_masa is None else float(sigma_masa)
    if not math.isfinite(sigma_masa) or sigma_masa < 0:
        raise ValueError("La incertidumbre de la masa debe ser finita y no negativa.")
    if masa is None and interactivo:
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        try:
            masa = simpledialog.askfloat(
                "Masa del objeto",
                "¿Cuál es la masa del objeto, en kilogramos?\n\n"
                "Con la masa se informan fuerzas en newtons y energías en joules.\n"
                "Si no la conoce, cancele: se informará por unidad de masa.",
                parent=root, minvalue=1e-9)
        finally:
            root.destroy()
    if masa is None:
        if sigma_masa > 0:
            raise ValueError("Indique la masa para declarar su incertidumbre.")
        return None, 0.
    masa = float(masa)
    if not math.isfinite(masa) or masa <= 0:
        raise ValueError("La masa debe ser positiva y finita.")
    return masa, sigma_masa


def fps_desde_rotulos(cuadros, tiempos_s):
    """FPS físicos y su incertidumbre a partir de un reloj visible en el video.

    Ajusta por mínimos cuadrados t = a·cuadro + b. FPS = 1/a y su incertidumbre relativa es la de la
    pendiente (sigma_a/a, con sigma_a² = s²/Sxx), que ya incluye el error de lectura de los rótulos
    porque s² sale de los residuos del ajuste. Solo se usa a: b depende del cuadro que se tome como t = 0.
    """
    cuadros, tiempos = np.asarray(cuadros, dtype=float), np.asarray(tiempos_s, dtype=float)
    if cuadros.ndim != 1 or tiempos.shape != cuadros.shape or len(cuadros) < 3:
        raise ValueError("Se necesitan al menos 3 rótulos, con un cuadro y un tiempo cada uno.")
    if not (np.all(np.isfinite(cuadros)) and np.all(np.isfinite(tiempos))):
        raise ValueError("Los cuadros y tiempos de los rótulos deben ser finitos.")
    dc = cuadros - cuadros.mean()
    suma = float(dc @ dc)
    if suma == 0:
        raise ValueError("Los rótulos deben estar en cuadros distintos.")
    pendiente = float(dc @ (tiempos - tiempos.mean()) / suma)
    if pendiente <= 0:
        raise ValueError("El tiempo de los rótulos debe crecer con el número de cuadro.")
    offset = float(tiempos.mean() - pendiente * cuadros.mean())
    residuos = tiempos - (pendiente * cuadros + offset)
    sigma_pendiente = math.sqrt(float(residuos @ residuos) / (len(cuadros) - 2) / suma)
    relativa = sigma_pendiente / pendiente
    return {"fps": 1 / pendiente, "sigma_fps": relativa / pendiente, "sigma_fps_relativa": relativa,
            "segundos_por_cuadro": pendiente, "offset_s": offset,
            "rmse_s": float(np.sqrt(np.mean(residuos**2))), "cantidad_rotulos": len(cuadros)}


def resolver_sigma_fps(sigma_relativa=0., factor_lento=None, sigma_factor_lento=None):
    """Incertidumbre relativa de los FPS físicos, declarada por el usuario; nunca inferida.

    Con FPS físicos conocidos, dé sigma_relativa (0.01 = 1 %). Con un factor de ralentización
    declarado como "8 ± 0.1", dé factor_lento y sigma_factor_lento: los FPS del archivo son exactos,
    así que la incertidumbre relativa de los FPS es la del factor. Defecto 0: sin incertidumbre
    temporal, como hasta ahora. El valor se pasa como sigma_fps_relativa al análisis.
    """
    sigma_relativa = 0. if sigma_relativa is None else float(sigma_relativa)
    if not math.isfinite(sigma_relativa) or sigma_relativa < 0:
        raise ValueError("La incertidumbre relativa de los FPS debe ser finita y no negativa.")
    if sigma_factor_lento is None:
        return sigma_relativa
    if sigma_relativa > 0:
        raise ValueError("Indique sigma_relativa o sigma_factor_lento, no ambos.")
    if factor_lento is None or not math.isfinite(factor_lento) or factor_lento < 1:
        raise ValueError("Para declarar la incertidumbre del factor indique un factor de cámara "
                         "lenta finito y al menos 1.")
    sigma_factor_lento = float(sigma_factor_lento)
    if not math.isfinite(sigma_factor_lento) or sigma_factor_lento < 0:
        raise ValueError("La incertidumbre del factor de cámara lenta debe ser finita y no negativa.")
    return sigma_factor_lento / factor_lento


def obtener_metadatos(ruta_video):
    ruta = Path(ruta_video)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el video: {ruta}")
    cap = cv2.VideoCapture(str(ruta))
    try:
        if not cap.isOpened():
            raise ValueError(f"No se pudo abrir: {ruta}")
        fps = cap.get(cv2.CAP_PROP_FPS)
        cantidad = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0 or cantidad < 1:
            raise ValueError("El video no tiene FPS o cantidad de fotogramas válidos.")
        return {"fps": fps, "fotogramas": cantidad, "duracion_s": cantidad / fps}
    finally:
        cap.release()


def leer_fotograma(ruta_video, numero=0):
    meta = obtener_metadatos(ruta_video)
    if not 0 <= numero < meta["fotogramas"]:
        raise ValueError("Fotograma fuera del video.")
    cap = cv2.VideoCapture(str(ruta_video))
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, numero)
        ok, imagen = cap.read()
        if not ok:
            raise ValueError(f"No se pudo leer el fotograma {numero}.")
        return imagen
    finally:
        cap.release()


def verificar_regularidad_temporal(ruta_video, tolerancia_relativa=.01, inicio=0, fin=None):
    """Busca cuadros desparejos con las marcas de tiempo (pts) que entrega OpenCV.

    Decodifica el video en orden: llamarla una vez, no por cuadro. Un paso entre cuadros es irregular
    si difiere de la mediana en más de tolerancia_relativa. Solo detecta irregularidades: si el backend
    de video inventara las marcas como n/FPS, un video irregular pasaría por regular; por eso el
    resultado dice "no se detectaron", no "FPS constantes". Con una instalación nueva conviene probarla
    con un video al que se le quitaron cuadros. regular es None si las marcas no crecen (no verificable).

    cuadros_irregulares: números de cuadro cuyo paso de llegada es irregular. cuadros_legibles solo se
    informa al recorrer el video completo; puede ser menor que el metadato (que a veces es una estimación).
    """
    if not math.isfinite(tolerancia_relativa) or tolerancia_relativa <= 0:
        raise ValueError("La tolerancia debe ser positiva y finita.")
    meta = obtener_metadatos(ruta_video)
    if not 0 <= inicio < meta["fotogramas"] or (fin is not None and fin <= inicio):
        raise ValueError("El intervalo debe cumplir 0 <= inicio < fin < cantidad de cuadros.")
    cap = cv2.VideoCapture(str(ruta_video))
    cuadros, marcas = [], []
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, inicio)
        numero = inicio
        while fin is None or numero <= fin:
            ok, _ = cap.read()
            if not ok:
                break
            cuadros.append(numero)
            marcas.append(cap.get(cv2.CAP_PROP_POS_MSEC))
            numero += 1
    finally:
        cap.release()
    if len(cuadros) < 3:
        raise ValueError("Se necesitan al menos 3 cuadros legibles para evaluar la regularidad temporal.")
    completo = inicio == 0 and fin is None
    resultado = {"regular": None, "cuadros_leidos": len(cuadros),
                 "cuadros_declarados": meta["fotogramas"],
                 "cuadros_legibles": len(cuadros) if completo else None,
                 "paso_mediano_ms": None, "desvio_max_relativo": None, "cuadros_irregulares": []}
    pasos = np.diff(marcas)
    if not np.all(np.isfinite(pasos)) or np.any(pasos <= 0):
        resultado["mensaje"] = ("El backend de video no entrega marcas de tiempo crecientes: "
                                "no se puede verificar la regularidad.")
        return resultado
    mediana = float(np.median(pasos))
    desvios = np.abs(pasos - mediana) / mediana
    irregulares = [cuadros[i + 1] for i in np.flatnonzero(desvios > tolerancia_relativa)]
    maximo = float(desvios.max())
    resultado.update(regular=not irregulares, paso_mediano_ms=mediana,
                     desvio_max_relativo=maximo, cuadros_irregulares=irregulares)
    if irregulares:
        mensaje = (f"{len(irregulares)} cuadros llegan con un paso distinto del habitual (desvío máximo "
                   f"{maximo:.3g} del paso): los FPS no son constantes y t = n/FPS no vale en ese tramo.")
    else:
        mensaje = (f"No se detectaron irregularidades en las marcas de tiempo ({len(cuadros)} cuadros; "
                   f"desvío máximo {maximo:.2g} del paso).")
    if completo and len(cuadros) != meta["fotogramas"]:
        mensaje += (f" El metadato declara {meta['fotogramas']} cuadros pero solo se pueden leer "
                    f"{len(cuadros)}.")
    resultado["mensaje"] = mensaje
    return resultado


def seleccionar_intervalo(ruta_video):
    """Selecciona primer y último cuadro de vuelo libre con un deslizador."""
    meta = obtener_metadatos(ruta_video)
    ventana = "Vuelo: INICIO y FIN con Enter; Esc cancela"
    cap = cv2.VideoCapture(str(ruta_video))
    puntos = []
    cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(ventana, 600, 850)
    cv2.createTrackbar("Fotograma", ventana, 0, meta["fotogramas"] - 1, lambda _: None)
    try:
        while len(puntos) < 2:
            numero = cv2.getTrackbarPos("Fotograma", ventana)
            cap.set(cv2.CAP_PROP_POS_FRAMES, numero)
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo leer el fotograma {numero}.")
            texto = f"{'INICIO' if not puntos else 'FIN'}: cuadro {numero} - Enter confirma"
            cv2.putText(imagen, texto, (15, 30), cv2.FONT_HERSHEY_SIMPLEX, .65, (0, 255, 0), 2)
            cv2.imshow(ventana, imagen)
            tecla = cv2.waitKey(30) & 0xFF
            if tecla == 27 or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                raise ValueError("Selección cancelada.")
            if tecla in (10, 13):
                if not puntos or numero > puntos[0]:
                    puntos.append(numero)
                else:
                    print("El final debe ser posterior al inicio.")
        return tuple(puntos)
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", nargs="?", default="caida_libre.mp4")
    print(obtener_metadatos(parser.parse_args().video))
