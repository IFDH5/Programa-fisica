"""Seguimiento sin clics de la primera toma del MP4 de básquet verificado."""
import cv2
import numpy as np

from cinematica import ajustar_horizontal, ajustar_vertical
from cuerpo_libre import describir_dcl
from video import leer_fotograma


def detectar_pelota(imagen, fondo, prediccion, perfil):
    """Color + cambio respecto al fondo; la predicción solo limita la búsqueda."""
    radio = perfil["radio_busqueda_px"]
    alto, ancho = imagen.shape[:2]
    x, y = np.maximum(0, (np.asarray(prediccion)-radio).astype(int))
    r, b = np.minimum([ancho, alto], (np.asarray(prediccion)+radio).astype(int))
    if r <= x or b <= y:
        return None
    recorte = imagen[y:b, x:r]
    mascara = cv2.inRange(cv2.cvtColor(recorte, cv2.COLOR_BGR2HSV),
                         np.array(perfil["hsv_inferior"]), np.array(perfil["hsv_superior"]))
    diferencia = np.max(cv2.absdiff(recorte, fondo[y:b, x:r]), axis=2)
    mascara[diferencia < 30] = 0
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidatos = []
    for contorno in contornos:
        area = cv2.contourArea(contorno)
        if not 350 < area < 3500:
            continue
        m = cv2.moments(contorno)
        centro = np.array([m["m10"]/area+x, m["m01"]/area+y])
        candidatos.append(centro)
    return min(candidatos, key=lambda p: np.linalg.norm(p-prediccion)) if candidatos else None


def medir_basket(ruta, perfil, inicio=None, fin=None, al_cuadro=None):
    inicio = perfil["inicio"] if inicio is None else inicio
    fin = perfil["fin"] if fin is None else fin
    if not perfil["inicio"] <= inicio < fin <= perfil["fin"]:
        raise ValueError("El perfil de básquet solo cubre el vuelo entre los cuadros "
                         f"{perfil['inicio']} y {perfil['fin']}. Para otro tramo use un método interactivo.")
    fondo = leer_fotograma(ruta, perfil["fotograma_fondo"])
    anterior = np.array(perfil["centro_inicial_px"], dtype=float)
    velocidad = np.zeros(2)
    cap = cv2.VideoCapture(str(ruta))
    cap.set(cv2.CAP_PROP_POS_FRAMES, perfil["inicio"])
    datos = []
    perdidos = 0
    try:
        for numero in range(perfil["inicio"], fin+1):
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo leer el cuadro {numero}.")
            centro = detectar_pelota(imagen, fondo, anterior+velocidad*(perdidos+1), perfil)
            if centro is None:
                perdidos += 1
                if perdidos > 3:
                    raise ValueError("Se perdió la pelota; no se generan posiciones estimadas como mediciones.")
            else:
                velocidad = .5*velocidad+.5*(centro-anterior)/(perdidos+1)
                anterior, perdidos = centro, 0
                if numero >= inicio:
                    datos.append({"fotograma": numero, "x": float(centro[0]), "y": float(centro[1])})
            if al_cuadro is not None and numero >= inicio:
                al_cuadro(imagen, numero, datos)
    finally:
        cap.release()
    if len(datos) < 6:
        raise ValueError("Se necesitan al menos 6 detecciones de la pelota.")
    return datos


def calcular_basket(datos, perfil, fps, tiempo_fisico=False):
    """Ajuste medido, sin imponer gravedad ni completar detecciones faltantes."""
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError("FPS inválidos.")
    escala = perfil["diametro_supuesto_m"]/perfil["diametro_referencia_px"]
    t = (np.array([d["fotograma"] for d in datos])-datos[0]["fotograma"])/fps
    x = (np.array([d["x"] for d in datos])-datos[0]["x"])*escala
    y = (datos[0]["y"]-np.array([d["y"] for d in datos]))*escala
    hor, vert = ajustar_horizontal(t, x), ajustar_vertical(t, y)
    vy = vert["v0y"]-vert["g"]*t
    rapidez = np.hypot(hor["vx"], vy)
    distancia = np.r_[0., np.cumsum(.5*(rapidez[1:]+rapidez[:-1])*np.diff(t))]
    filas = []
    for i, dato in enumerate(datos):
        filas.append(dict(dato, tiempo_s=float(t[i]), x_m=float(x[i]), y_m=float(y[i]),
                          x_ajuste_m=float(hor["x0"]+hor["vx"]*t[i]),
                          y_ajuste_m=float(vert["y0"]+vert["v0y"]*t[i]-.5*vert["g"]*t[i]**2),
                          vx_ajuste_m_s=float(hor["vx"]), vy_ajuste_m_s=float(vy[i]),
                          vy_m_s=float(vy[i]), rapidez_m_s=float(rapidez[i]),
                          ax_ajuste_m_s2=0., ay_ajuste_m_s2=float(-vert["g"]),
                          aceleracion_m_s2=float(-vert["g"]), distancia_m=float(distancia[i])))
    informe = dict(tipo="oblicuo", eje_y="positivo hacia arriba", cantidad_datos=len(datos),
                   inicio=datos[0]["fotograma"], fin=datos[-1]["fotograma"],
                   fps_fisicos=float(fps) if tiempo_fisico else None, fps_calculo=float(fps),
                   tiempo_fisico_confirmado=tiempo_fisico, duracion_s=float(t[-1]),
                   posicion_inicial_m=[float(hor["x0"]), float(vert["y0"])],
                   velocidad_inicial_m_s=float(vy[0]), velocidad_final_m_s=float(vy[-1]),
                   componente_velocidad_inicial="vertical (vy)",
                   rapidez_inicial_m_s=float(rapidez[0]), rapidez_final_m_s=float(rapidez[-1]),
                   vx_m_s=float(hor["vx"]), aceleracion_m_s2=float(-vert["g"]),
                   distancia_recorrida_m=float(distancia[-1]), perfil=perfil,
                   observaciones=[
                       "Escala aproximada: diámetro supuesto de pelota de 0.239 m; perspectiva no corregida.",
                       "Tiempo físico indicado por el usuario." if tiempo_fisico else
                       "Tiempo del archivo; cámara lenta desconocida. Velocidades y aceleraciones referidas a la reproducción.",
                       "Origen en la primera posición medida; x hacia la derecha, y hacia arriba.",
                       "Se analiza la primera toma, antes del contacto con el aro. No incluye la liberación exacta.",
                       "Velocidad y aceleración del ajuste ideal; ax=0 es un supuesto del modelo."])
    informe["diagrama_cuerpo_libre"] = describir_dcl("oblicuo")
    return filas, informe
