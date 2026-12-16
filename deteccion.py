"""Seguimiento por ID de YOLO o marcado manual para objetos no reconocidos."""
import cv2
import numpy as np
from pathlib import Path
from video import obtener_metadatos, leer_fotograma


def procesar_video_opencv(ruta_video, inicio=0, fin=None, *, roi=None,
                          confianza=.65, mostrar=True, subpixel=False):
    """Sigue una plantilla del objeto en una región cercana a su posición previa.

    No presupone una trayectoria parabólica. Detiene el seguimiento si la
    semejanza cae bajo el umbral; las posiciones deben revisarse visualmente.
    La ROI usa coordenadas originales del video (x, y, ancho, alto).

    La "confianza" de cada dato es la correlación normalizada de la plantilla
    (metrica_confianza = "correlacion_plantilla"); no es comparable con la de YOLO.
    Con subpixel=True el centro se refina por debajo del píxel (parábola sobre el pico de la
    correlación); sin él, las posiciones son enteras (más 0,5 si el ancho o el alto es impar).
    """
    fin = _intervalo(ruta_video, inicio, fin)
    if not 0 < confianza <= 1:
        raise ValueError("La confianza debe estar entre 0 y 1.")
    imagen = leer_fotograma(ruta_video, inicio)
    alto, ancho = imagen.shape[:2]
    if roi is None:
        if not mostrar:
            raise ValueError("Indique una ROI para seguir el objeto sin abrir ventanas.")
        titulo = "Encierre SOLO el objeto; Enter confirma; Esc cancela"
        escala = min(1., 850 / alto, 1200 / ancho)
        vista = cv2.resize(imagen, None, fx=escala, fy=escala)
        seleccion = cv2.selectROI(titulo, vista, showCrosshair=True, fromCenter=False)
        cv2.destroyAllWindows()
        roi = [round(v / escala) for v in seleccion]
    if len(roi) != 4 or not np.all(np.isfinite(roi)):
        raise ValueError("La ROI debe contener x, y, ancho y alto finitos.")
    x, y, w, h = map(int, roi)
    if x < 0 or y < 0 or w < 3 or h < 3 or x+w > ancho or y+h > alto:
        raise ValueError("Seleccione un rectángulo válido alrededor del objeto dentro del video.")
    plantilla = cv2.cvtColor(imagen[y:y+h, x:x+w], cv2.COLOR_BGR2GRAY)
    if plantilla.std() < 2:
        raise ValueError("El objeto seleccionado no tiene contraste suficiente; incluya su contorno.")
    cap = cv2.VideoCapture(str(ruta_video))
    cap.set(cv2.CAP_PROP_POS_FRAMES, inicio)
    datos, trayectoria = [], []
    ventana = "Seguimiento: revise el objeto; Esc cancela"
    radio = max(80, 3 * max(w, h))
    try:
        if mostrar:
            cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(ventana, min(ancho, 650), min(alto, 850))
        for numero in range(inicio, fin + 1):
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo leer el cuadro {numero}.")
            similitud = 1.
            dx = dy = 0.
            if numero != inicio:
                izquierda, arriba = max(0, x-radio), max(0, y-radio)
                derecha, abajo = min(ancho, x+w+radio), min(alto, y+h+radio)
                gris = cv2.cvtColor(imagen[arriba:abajo, izquierda:derecha], cv2.COLOR_BGR2GRAY)
                mapa = cv2.matchTemplate(gris, plantilla, cv2.TM_CCOEFF_NORMED)
                _, similitud, _, posicion = cv2.minMaxLoc(mapa)
                if not np.isfinite(similitud) or similitud < confianza:
                    print(f"Seguimiento detenido en cuadro {numero}: semejanza {similitud:.2f}. "
                          "Revise el tramo o use --metodo manual.")
                    break
                x, y = izquierda + posicion[0], arriba + posicion[1]
                if subpixel:
                    # La ventana de búsqueda sigue usando la posición entera (x, y).
                    dx, dy = _refinar_pico(mapa, posicion)
            datos.append({"fotograma": numero, "x": x+w/2+dx, "y": y+h/2+dy,
                          "confianza": float(similitud), "metrica_confianza": "correlacion_plantilla"})
            trayectoria.append((int(x+w/2), int(y+h/2)))
            if mostrar:
                cv2.rectangle(imagen, (x, y), (x+w, y+h), (0, 255, 0), 2)
                cv2.polylines(imagen, [np.asarray(trayectoria, dtype=np.int32)], False, (0, 0, 255), 2)
                cv2.putText(imagen, f"Cuadro {numero} | semejanza {similitud:.2f}",
                            (15, 35), cv2.FONT_HERSHEY_SIMPLEX, .7, (0, 255, 0), 2)
                cv2.imshow(ventana, imagen)
                if cv2.waitKey(33) & 0xFF == 27 or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                    raise ValueError("Seguimiento cancelado.")
    finally:
        cap.release()
        if mostrar:
            cv2.destroyAllWindows()
    return datos


def _refinar_pico(mapa, posicion):
    """Desplazamiento subpíxel (dx, dy) del máximo de la correlación: una parábola por eje.

    Con (a, c, b) los valores de la correlación en el vecino anterior, el pico y el siguiente, el
    vértice queda en 0.5·(a − b)/(a − 2c + b), recortado a ±0.5 px. Devuelve 0 en un eje si el pico
    toca el borde del mapa o si la parábola no es cóncava (no hay máximo que refinar).
    """
    px, py = posicion
    alto, ancho = mapa.shape
    c = float(mapa[py, px])
    dx = dy = 0.
    if 0 < px < ancho - 1:
        a, b = float(mapa[py, px-1]), float(mapa[py, px+1])
        curvatura = a - 2*c + b
        if curvatura < -1e-12:
            dx = float(np.clip(.5*(a-b)/curvatura, -.5, .5))
    if 0 < py < alto - 1:
        a, b = float(mapa[py-1, px]), float(mapa[py+1, px])
        curvatura = a - 2*c + b
        if curvatura < -1e-12:
            dy = float(np.clip(.5*(a-b)/curvatura, -.5, .5))
    return dx, dy


def _intervalo(ruta, inicio, fin):
    meta = obtener_metadatos(ruta)
    fin = meta["fotogramas"] - 1 if fin is None else fin
    if not 0 <= inicio < fin < meta["fotogramas"]:
        raise ValueError("El intervalo debe cumplir 0 <= inicio < fin < cantidad de cuadros.")
    return fin


def _elegir_centro(imagen, titulo):
    roi = cv2.selectROI(titulo, imagen, showCrosshair=True, fromCenter=False)
    cv2.destroyAllWindows()
    x, y, w, h = roi
    if w <= 0 or h <= 0:
        raise ValueError("Selección cancelada. Dibuje un rectángulo sobre el objeto.")
    return x + w / 2, y + h / 2


def procesar_video_yolo(ruta_video, inicio=0, fin=None, *, modelo_path=None,
                        confianza=0.25, punto_objeto=None):
    """Selecciona el ID inicial y nunca lo sustituye por otra detección.

    Si se pierde ese ID, el cuadro se omite conservando su número original.
    El modelo debe reconocer el objeto en el primer cuadro seleccionado.

    La "confianza" de cada dato es el puntaje del detector (metrica_confianza = "puntaje_yolo");
    no es comparable con la correlación de la plantilla de OpenCV.
    """
    from ultralytics import YOLO
    fin = _intervalo(ruta_video, inicio, fin)
    if not 0 < confianza <= 1:
        raise ValueError("La confianza debe estar entre 0 y 1.")
    modelo = YOLO(str(modelo_path or Path(__file__).with_name("yolov8n.pt")))
    imagen = leer_fotograma(ruta_video, inicio)
    punto = punto_objeto if punto_objeto is not None else _elegir_centro(
        imagen, "Seleccione el objeto y confirme con Enter")
    cap = cv2.VideoCapture(str(ruta_video))
    cap.set(cv2.CAP_PROP_POS_FRAMES, inicio)
    datos, objetivo = [], None
    try:
        for numero in range(inicio, fin + 1):
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo leer el cuadro {numero}.")
            resultado = next(iter(modelo.track(
                imagen, persist=True, conf=confianza, verbose=False
            )))
            cajas = resultado.boxes
            candidatos = []
            if cajas is not None and cajas.id is not None:
                for caja in cajas:
                    x1, y1, x2, y2 = caja.xyxy[0].tolist()
                    if caja.id is not None:
                        candidatos.append({"fotograma": numero, "id": int(caja.id.item()),
                            "clase": int(caja.cls.item()), "confianza": float(caja.conf.item()),
                            "metrica_confianza": "puntaje_yolo",
                            "x": (x1 + x2) / 2, "y": (y1 + y2) / 2,
                            "x1": x1, "y1": y1, "x2": x2, "y2": y2})
            if objetivo is None:
                dentro = [c for c in candidatos if c["x1"] <= punto[0] <= c["x2"]
                          and c["y1"] <= punto[1] <= c["y2"]]
                if not dentro:
                    raise ValueError("YOLO no reconoce el objeto elegido. Use --metodo manual.")
                elegido = min(dentro, key=lambda c: (c["x"]-punto[0])**2 + (c["y"]-punto[1])**2)
                objetivo = elegido["id"]
            datos.extend(c for c in candidatos if c["id"] == objetivo)
    finally:
        cap.release()
    return datos


def procesar_video_manual(ruta_video, inicio=0, fin=None, paso=1):
    """Un clic por cuadro; Enter confirma, Espacio omite, Esc cancela."""
    fin = _intervalo(ruta_video, inicio, fin)
    if paso < 1:
        raise ValueError("El paso debe ser al menos 1.")
    ventana = "Centro: clic + Enter; Espacio omite; Esc cancela"
    cap = cv2.VideoCapture(str(ruta_video))
    datos, punto = [], []
    cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)

    def clic(evento, x, y, _flags, _param):
        if evento == cv2.EVENT_LBUTTONDOWN:
            punto[:] = [x, y]

    cv2.setMouseCallback(ventana, clic)
    try:
        for numero in range(inicio, fin + 1, paso):
            cap.set(cv2.CAP_PROP_POS_FRAMES, numero)
            ok, imagen = cap.read()
            if not ok:
                raise ValueError(f"No se pudo leer el cuadro {numero}.")
            punto.clear()
            while True:
                vista = imagen.copy()
                cv2.putText(vista, f"Cuadro {numero}", (15, 30), cv2.FONT_HERSHEY_SIMPLEX,
                            .7, (0, 255, 0), 2)
                if punto:
                    cv2.circle(vista, tuple(punto), 4, (0, 0, 255), -1)
                cv2.imshow(ventana, vista)
                tecla = cv2.waitKey(20) & 0xFF
                if tecla == 27 or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                    raise ValueError("Marcado cancelado.")
                if tecla == 32:
                    break
                if tecla in (10, 13) and punto:
                    datos.append({"fotograma": numero, "x": float(punto[0]), "y": float(punto[1])})
                    break
    finally:
        cap.release()
        cv2.destroyAllWindows()
    return datos


def estimar_sigma_px(datos, k_atipico=5., minimo_ventanas=5):
    """Error de localización típico (1 sigma, en píxeles) estimado de los propios datos.

    No supone ninguna ley física: en ventanas de 4 cuadros igualmente espaciados, la tercera diferencia
    x[i+3] - 3·x[i+2] + 3·x[i+1] - x[i] anula toda trayectoria de grado <= 2 (vuelo libre) y deja solo
    ruido, de varianza 20·sigma² si los errores son independientes. Se usa 1,4826·MAD para que los saltos
    del seguimiento (cambio de objeto, plantilla degradada) no inflen sigma; esos saltos se cuentan aparte
    como ventanas atípicas (|d3 - mediana| > k_atipico·sqrt(20)·sigma). Si las posiciones son discretas
    (múltiplos de 0,5 px: OpenCV sin subpíxel y clic manual), sigma no baja de 1/sqrt(12) px, el error de
    redondeo, porque el MAD da 0 cuando casi no hay movimiento en ese eje.

    Úsela solo dentro del vuelo libre: rebotes o choques en el tramo la inflan. No detecta sesgos lentos
    (deriva suave de la plantilla). Con huecos solo cuentan las ventanas de cuadros igualmente espaciados.
    sigma_px es un par (x, y) que calibrar_video acepta tal cual; cuadros_atipicos son los primeros cuadros
    de cada ventana atípica (un solo punto malo marca hasta 4 ventanas).
    """
    try:
        filas = sorted(datos, key=lambda d: d["fotograma"])
        cuadros = np.array([d["fotograma"] for d in filas], dtype=float)
        posiciones = {"x": np.array([d["x"] for d in filas], dtype=float),
                      "y": np.array([d["y"] for d in filas], dtype=float)}
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Cada dato necesita fotograma, x e y numéricos.") from exc
    if not np.isfinite(k_atipico) or k_atipico <= 0 or minimo_ventanas < 1:
        raise ValueError("k_atipico debe ser positivo y minimo_ventanas al menos 1.")
    if not np.all(np.isfinite(cuadros)) or not all(np.all(np.isfinite(v)) for v in posiciones.values()):
        raise ValueError("Los fotogramas y las posiciones deben ser finitos.")
    pasos = np.diff(cuadros)
    if np.any(pasos <= 0):
        raise ValueError("Los fotogramas deben ser únicos.")
    inicios = np.flatnonzero((pasos[:-2] == pasos[1:-1]) & (pasos[1:-1] == pasos[2:]))
    if len(inicios) < minimo_ventanas:
        raise ValueError(f"Se necesitan al menos {minimo_ventanas} ventanas de 4 cuadros igualmente "
                         f"espaciados; hay {len(inicios)}.")
    sigma, robusta, discretas = {}, {}, {}
    atipica = np.zeros(len(inicios), dtype=bool)
    for eje, v in posiciones.items():
        d3 = v[inicios+3] - 3*v[inicios+2] + 3*v[inicios+1] - v[inicios]
        centro = np.median(d3)
        robusta[eje] = float(1.4826*np.median(np.abs(d3-centro))/np.sqrt(20))
        discretas[eje] = bool(np.all(np.abs(2*v - np.round(2*v)) < 1e-9))
        sigma[eje] = max(robusta[eje], 1/np.sqrt(12) if discretas[eje] else 0.)
        limite = max(k_atipico*np.sqrt(20)*sigma[eje], 1e-6)
        atipica |= np.abs(d3-centro) > limite
    return {"sigma_px": (float(sigma["x"]), float(sigma["y"])),
            "sigma_x_px": float(sigma["x"]), "sigma_y_px": float(sigma["y"]),
            "sigma_robusta_px": (robusta["x"], robusta["y"]),
            "posiciones_discretas": (discretas["x"], discretas["y"]),
            "ventanas": len(inicios), "ventanas_atipicas": int(atipica.sum()),
            "cuadros_atipicos": [int(cuadros[i]) for i in inicios[atipica]]}


def resumir_cobertura(datos, inicio, fin, paso=1):
    """Qué parte de [inicio, fin] quedó medida y dónde están los huecos.

    paso es el del marcado manual (cada cuántos cuadros se pidió un dato). cuadros_faltantes incluye
    los del principio y del final; uniforme significa que no hay huecos entre el primer y el último dato
    (lo que exigen el filtro de cinemática.py y los ajustes con muestreo regular). cortado_antes_del_fin
    es como se manifiesta el seguimiento OpenCV al detenerse por baja semejanza. racha_mas_larga es el
    tramo consecutivo más largo (el primero si hay empate).
    """
    if not all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in (inicio, fin, paso)):
        raise ValueError("inicio, fin y paso deben ser enteros.")
    if paso < 1 or not 0 <= inicio < fin:
        raise ValueError("Se requiere paso >= 1 y 0 <= inicio < fin.")
    esperados = list(range(inicio, fin + 1, paso))
    cuadros = []
    try:
        for dato in datos:
            numero = dato["fotograma"]
            if numero != int(numero):
                raise ValueError("Los fotogramas deben ser enteros.")
            cuadros.append(int(numero))
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Cada dato necesita un fotograma numérico.") from exc
    presentes = sorted(set(cuadros))
    conjunto, esperado_conjunto = set(presentes), set(esperados)
    fuera = [f for f in presentes if f not in esperado_conjunto]
    if fuera:
        raise ValueError(f"Hay fotogramas fuera del intervalo o del paso indicado: {fuera[:5]}.")
    faltantes = [f for f in esperados if f not in conjunto]
    rachas = []
    for f in presentes:
        if rachas and f - rachas[-1][1] == paso:
            rachas[-1][1] = f
        else:
            rachas.append([f, f])
    larga = max(rachas, key=lambda r: (r[1] - r[0], -r[0])) if rachas else None
    huecos_internos = bool(presentes) and any(presentes[0] < f < presentes[-1] for f in faltantes)
    return {"cuadros_esperados": len(esperados), "cuadros_medidos": len(presentes),
            "cobertura": len(presentes) / len(esperados), "cuadros_faltantes": faltantes,
            "primer_cuadro": presentes[0] if presentes else None,
            "ultimo_cuadro": presentes[-1] if presentes else None,
            "empieza_despues_del_inicio": not presentes or presentes[0] > inicio,
            "cortado_antes_del_fin": not presentes or presentes[-1] < esperados[-1],
            "uniforme": bool(presentes) and not huecos_internos,
            "racha_mas_larga": None if larga is None else
            {"inicio": larga[0], "fin": larga[1], "longitud": (larga[1] - larga[0]) // paso + 1}}

