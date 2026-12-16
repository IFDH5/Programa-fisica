"""Análisis sin clics del experimento incluido, calibrado con sus referencias visibles."""
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator

from cinematica import ajustar_horizontal, ajustar_vertical
from cuerpo_libre import describir_dcl
from video import obtener_metadatos


def cargar_perfil(ruta, tipo="caida"):
    nombre = "tiro_oblicuo.perfil.json" if tipo == "oblicuo" else "caida_libre.perfil.json"
    perfil = json.loads(Path(__file__).with_name(nombre).read_text(encoding="utf-8"))
    with Path(ruta).open("rb") as archivo:
        firma = hashlib.file_digest(archivo, "sha256").hexdigest()
    if firma != perfil["sha256"]:
        raise ValueError("El modo automático está calibrado para el MP4 incluido. "
                         "Para otro experimento use --metodo opencv o --metodo manual.")
    return perfil


def detectar_disco(imagen, perfil, anterior=None):
    """Segmenta color y forma; no utiliza el modelo de caída para crear posiciones."""
    hsv = cv2.cvtColor(imagen, cv2.COLOR_BGR2HSV)
    mascara = cv2.inRange(hsv, np.array(perfil["hsv_inferior"]), np.array(perfil["hsv_superior"]))
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidatos = []
    alto, ancho = imagen.shape[:2]
    for contorno in contornos:
        area = cv2.contourArea(contorno)
        x, y, w, h = cv2.boundingRect(contorno)
        perimetro = cv2.arcLength(contorno, True)
        if (not 1000 < area < 12000 or not .6 < w/h < 1.5 or perimetro == 0
                or 4*np.pi*area/perimetro**2 < .5):
            continue
        # Un centro de un objeto cortado por el borde no es una medición fiable.
        if x <= 0 or y <= 0 or x+w >= ancho or y+h >= alto:
            continue
        momentos = cv2.moments(contorno)
        cx, cy = momentos["m10"]/area, momentos["m01"]/area
        if anterior is not None and np.hypot(cx-anterior[0], cy-anterior[1]) > 100:
            continue
        candidatos.append((cx, cy, area))
    if not candidatos:
        return None
    if anterior is None:
        return max(candidatos, key=lambda p: p[2])[:2]
    return min(candidatos, key=lambda p: np.hypot(p[0]-anterior[0], p[1]-anterior[1]))[:2]


def medir_video(ruta, perfil, inicio=None, fin=None, al_cuadro=None):
    cap = cv2.VideoCapture(str(ruta))
    datos, anterior = [], None
    inicio = perfil["inicio"] if inicio is None else inicio
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fin = total-1 if fin is None else fin
    if not cap.isOpened() or not 0 <= inicio < fin < total:
        cap.release()
        raise ValueError("No se puede leer el video o el intervalo es inválido.")
    cap.set(cv2.CAP_PROP_POS_FRAMES, inicio)
    try:
        for numero in range(inicio, fin+1):
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo decodificar el cuadro {numero}.")
            centro = detectar_disco(imagen, perfil, anterior)
            if centro is not None:
                anterior = centro
                datos.append({"fotograma": numero, "x": centro[0], "y": centro[1]})
            if al_cuadro is not None:
                al_cuadro(imagen, numero, datos)
    finally:
        cap.release()
    if len(datos) < 10:
        raise ValueError("No se pudo seguir el disco en suficientes cuadros.")
    return datos


def calcular_resultados(datos, perfil, fps=None):
    cuadros_rotulo = np.asarray(perfil["rotulos_fotograma"])
    tiempos_rotulo = np.asarray(perfil["rotulos_tiempo_s"])
    segundos_por_cuadro, offset = np.polyfit(cuadros_rotulo, tiempos_rotulo, 1)
    error_t = float(np.sqrt(np.mean((segundos_por_cuadro*cuadros_rotulo+offset-tiempos_rotulo)**2)))
    if fps is not None:
        if not np.isfinite(fps) or fps <= 0:
            raise ValueError("FPS físicos inválidos.")
        segundos_por_cuadro = 1/fps
    calibrador = PchipInterpolator(perfil["regla_y_px"], perfil["regla_m"], extrapolate=True)
    escala_x = float(np.median(np.diff(perfil["regla_m"])/np.diff(perfil["regla_y_px"])))
    cuadros = np.array([d["fotograma"] for d in datos])
    t = (cuadros-cuadros[0])*segundos_por_cuadro
    x = (np.array([d["x"] for d in datos])-perfil["origen_x_px"])*escala_x
    y = calibrador([d["y"] for d in datos])
    hor = ajustar_horizontal(t, x)
    # La función existente usa y hacia arriba; aquí el eje sigue la regla, hacia abajo.
    vert = ajustar_vertical(t, -y)
    y0, v0, aceleracion = -vert["y0"], -vert["v0y"], vert["g"]
    vy = v0+aceleracion*t
    rapidez = np.hypot(hor["vx"], vy)
    distancias = np.concatenate(([0.], np.cumsum((rapidez[1:]+rapidez[:-1])*.5*np.diff(t))))
    for i, dato in enumerate(datos):
        dato.update(tiempo_s=float(t[i]), x_m=float(x[i]), y_m=float(y[i]),
                    x_ajuste_m=float(hor["x0"]+hor["vx"]*t[i]),
                    y_ajuste_m=float(y0+v0*t[i]+.5*aceleracion*t[i]**2),
                    vy_m_s=float(vy[i]), rapidez_m_s=float(rapidez[i]),
                    vx_ajuste_m_s=float(hor["vx"]), vy_ajuste_m_s=float(vy[i]),
                    ax_ajuste_m_s2=0., ay_ajuste_m_s2=float(aceleracion),
                    distancia_m=float(distancias[i]), aceleracion_m_s2=float(aceleracion))
    informe = {
        "tipo": "caida", "eje_y": "positivo hacia abajo",
        "diagrama_cuerpo_libre": describir_dcl("caida"),
        "cantidad_datos": len(datos), "inicio": int(cuadros[0]), "fin": int(cuadros[-1]),
        "fps_fisicos": float(1/segundos_por_cuadro), "duracion_s": float(t[-1]),
        "posicion_inicial_m": [float(hor["x0"]), float(y0)],
        "posicion_inicial_medida_m": [float(x[0]), float(y[0])],
        "velocidad_inicial_m_s": float(v0), "velocidad_final_m_s": float(vy[-1]),
        "componente_velocidad_inicial": "vertical (vy)",
        "rapidez_inicial_m_s": float(rapidez[0]), "rapidez_final_m_s": float(rapidez[-1]),
        "tiempo_fisico_confirmado": True,
        "fuente_tiempo": "FPS indicados por usuario" if fps is not None else "rótulos del video (estimado)",
        "vx_m_s": float(hor["vx"]), "distancia_recorrida_m": float(distancias[-1]),
        "descenso_medido_m": float(y[-1]-y[0]), "aceleracion_m_s2": float(aceleracion),
        "sigma_aceleracion_ajuste_m_s2": float(vert["sigma_g"]),
        "rmse_posicion_m": float(vert["rmse_m"]), "rmse_rotulos_s": error_t,
        "perfil": perfil,
        "observaciones": [
            "Eje y positivo hacia abajo desde el cero de la regla; x desde la vertical x=460 px.",
            "La posición y velocidad inicial corresponden al primer cuadro medido, no necesariamente a la liberación exacta.",
            "La distancia es la longitud de la trayectoria ajustada en el tramo observado, no hasta un impacto no visible.",
            "Calibración espacial a partir de las marcas visibles; extrapolación junto a los extremos de la regla.",
            "Tiempo estimado de los rótulos incrustados suponiendo ralentización uniforme."
            if fps is None else "Tiempo calculado con los FPS físicos indicados por el usuario.",
            "La incertidumbre del ajuste no incluye error de lectura de regla/reloj, perspectiva ni movimiento de cámara."
        ]}
    return datos, informe


def ejecutar_automatico(args):
    from dinamica_video import agregar_dinamica, validar_parametros, lineas_dinamica
    masa, g = getattr(args, "masa", None), getattr(args, "g_referencia", 9.81)
    validar_parametros(masa, g)
    from visualizacion import generar_graficos_automaticos, reproducir_analisis, VistaEnVivo
    from basket import medir_basket, calcular_basket
    perfil = cargar_perfil(args.video, args.tipo)
    meta = obtener_metadatos(args.video)
    if args.fps is not None and args.factor_lento is not None:
        raise ValueError("Indique --fps o --factor-lento, no ambos.")
    fps = args.fps
    if fps is not None and (not np.isfinite(fps) or fps <= 0):
        raise ValueError("Los FPS físicos deben ser positivos y finitos.")
    if args.factor_lento is not None:
        if not np.isfinite(args.factor_lento) or args.factor_lento < 1:
            raise ValueError("El factor de cámara lenta debe ser finito y al menos 1.")
        fps = meta["fps"]*args.factor_lento
    if args.tipo == "oblicuo":
        calcular = lambda datos: calcular_basket(datos, perfil, meta["fps"] if fps is None else fps, fps is not None)
        medir = medir_basket
    else:
        calcular = lambda datos: calcular_resultados([dict(d) for d in datos], perfil, fps)
        medir = medir_video
    calcular_cinematica = calcular
    def calcular(datos):
        filas, informe = calcular_cinematica(datos)
        agregar_dinamica(filas, informe, masa, g)
        return filas, informe
    print("Analizando automáticamente; los resultados se actualizan durante el video...")
    vista = VistaEnVivo(calcular, meta["fps"], args.tipo, masa, g) if args.mostrar else None
    try:
        datos = medir(args.video, perfil, args.inicio, args.fin, al_cuadro=vista)
    finally:
        if vista is not None:
            vista.cerrar()
    datos, informe = calcular(datos)
    informe.update(video=str(Path(args.video).resolve()), fps_reproduccion=meta["fps"])
    if masa is not None and informe.get("tiempo_fisico_confirmado", True) and len(datos) >= 8:
        from dinamica import analizar_dinamica
        signo = 1 if args.tipo == "oblicuo" else -1
        informe["dinamica"] = analizar_dinamica(
            [d["tiempo_s"] for d in datos], [d["x_m"] for d in datos],
            [signo*d["y_m"] for d in datos], masa=masa, g=g)
        informe["dinamica"]["ejes"] = "x hacia la derecha, y hacia arriba (análisis de arrastre)"
    args.salida.mkdir(parents=True, exist_ok=True)
    with (args.salida / "mediciones.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(datos[0]))
        escritor.writeheader()
        escritor.writerows(datos)
    (args.salida / "resultados.json").write_text(json.dumps(informe, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    texto = (f"ANÁLISIS AUTOMÁTICO — {args.tipo.upper()} ({informe['eje_y']})\n"
             f"Posición inicial (x, y): {informe['posicion_inicial_m']} m\n"
             f"Componente vertical inicial vy: {informe['velocidad_inicial_m_s']:.3f} m/s\n"
             f"Componente vertical final vy: {informe['velocidad_final_m_s']:.3f} m/s\n"
             f"Rapidez inicial: {datos[0]['rapidez_m_s']:.3f} m/s\n"
             f"Rapidez final: {datos[-1]['rapidez_m_s']:.3f} m/s\n"
             f"Distancia recorrida (modelo): {informe['distancia_recorrida_m']:.3f} m\n"
             f"Velocidad horizontal: {informe['vx_m_s']:.3f} m/s\n"
             f"Aceleración (modelo): ax = 0; ay = {informe['aceleracion_m_s2']:.3f} m/s²\n"
             f"Duración del tramo: {informe['duracion_s']:.4f} s\n"
             f"FPS de cálculo: {informe.get('fps_calculo', informe['fps_fisicos']):.3f}\n"
             + "\n".join(informe["observaciones"]) + "\n\nDIAGRAMA DE CUERPO LIBRE\n"
             + informe["diagrama_cuerpo_libre"]["modelo"] + "\n"
             + informe["diagrama_cuerpo_libre"]["ecuaciones"] + "\n"
             + informe["diagrama_cuerpo_libre"]["nota"])
    texto += "\n\n" + "\n".join(lineas_dinamica(datos[-1], informe))
    if "dinamica" in informe:
        texto += "\n" + "\n".join(informe["dinamica"]["interpretacion"])
    (args.salida / "resumen.txt").write_text(texto, encoding="utf-8")
    generar_graficos_automaticos(datos, args.salida / "graficos.png", tipo=args.tipo)
    print(texto)
    print(f"Resultados guardados en {args.salida.resolve()}")
    if args.mostrar:
        reproducir_analisis(args.video, datos, informe, args.salida / "graficos.png", pausado=True)
    return informe
