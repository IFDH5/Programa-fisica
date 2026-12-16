"""DCL del modelo ideal de vuelo, independiente del ajuste cinemático y de la IA."""


def describir_dcl(tipo):
    """Metadatos para el informe y el tutor; no son fuerzas medidas del video."""
    arriba = tipo == "oblicuo"
    return {
        "modelo": "Vuelo libre ideal sin resistencia del aire",
        "alcance": "Tramo en vuelo, sin contacto con mano, aro ni suelo",
        "fuerzas": [{"nombre": "peso", "expresion": "P = m*g",
                     "direccion": "vertical hacia abajo", "agente": "Tierra"}],
        "masa_kg": None,
        "g_referencia_m_s2": 9.81,
        "ecuaciones": "Fx = 0; Fy = -m*g" if arriba else "Fx = 0; Fy = m*g",
        "segunda_ley_ideal": "ax = 0; ay = -g" if arriba else "ax = 0; ay = g",
        "fuerzas_ausentes": "Sin aire ni contacto: arrastre = 0, normal = 0, fuerza de mano = 0.",
        "nota": "DCL teórico: g=9.81 m/s² es una referencia, no la aceleración medida. "
                "Sin masa medida no se calcula el peso en newtons. El peso sigue hacia abajo "
                "en ascenso, en la cima y en descenso. No hay fuerza de lanzamiento tras soltar "
                "la pelota; velocidad y aceleración no son fuerzas. No modela contactos ni rebotes."
    }


def dibujar_panel_dcl(imagen, dato, eje_y="positivo hacia arriba"):
    """DCL legible en la esquina superior derecha, superpuesto al video."""
    import cv2
    import numpy as np
    alto, ancho = imagen.shape[:2]
    escala = min(1.4, ancho/700, alto/500)
    w, h = round(360*escala), round(265*escala)
    izquierda, arriba = ancho-w-8, 8
    cv2.rectangle(imagen, (izquierda, arriba), (ancho-8, arriba+h), (25, 25, 25), -1)
    color = (40, 170, 255)
    def texto(valor, x, y, color_texto=(240, 240, 240)):
        cv2.putText(imagen, valor, (izquierda+round(x*escala), arriba+round(y*escala)),
                    0, .47*escala, color_texto, 1, cv2.LINE_AA)
    texto("DIAGRAMA DE CUERPO LIBRE", 12, 24)
    texto("Vuelo libre sin aire", 12, 46)
    if dato is None:
        texto("Sin deteccion en este cuadro", 12, 95)
        return
    cx, cy = izquierda+round(45*escala), arriba+round(76*escala)
    punta = cy+round(65*escala)
    cv2.circle(imagen, (cx, cy), max(3, round(9*escala)), color, -1, cv2.LINE_AA)
    cv2.line(imagen, (cx, cy), (cx, punta), color, max(1, round(3*escala)), cv2.LINE_AA)
    cv2.fillConvexPoly(imagen, np.array([(cx, punta), (cx-round(7*escala), punta-round(12*escala)),
                                       (cx+round(7*escala), punta-round(12*escala))], np.int32), color)
    peso = dato.get("peso_N")
    texto(f"P/m = {dato['peso_N_kg']:.3f} N/kg" if peso is None and 'peso_N_kg' in dato
          else "P = mg" if peso is None else f"P = {peso:.3f} N", 78, 96, color)
    texto("Tierra sobre la pelota", 78, 119)
    texto("Peso siempre hacia abajo", 78, 143)
    positivo_arriba = "arriba" in eje_y
    signo = -1 if positivo_arriba else 1
    texto("Ejes: x derecha; y " + ("arriba" if positivo_arriba else "abajo"), 12, 167)
    fy = ("-mg" if positivo_arriba else "+mg") if peso is None else f"{signo*peso:+.3f} N"
    texto(f"Fx = Px = 0; Fy = Py = {fy}", 12, 190)
    texto("Newton ideal: ax = 0; ay = " + ("-g" if positivo_arriba else "+g"), 12, 213)
    texto("Sin contacto: normal = 0; mano = 0", 12, 236)
    texto("Sin aire: arrastre = 0", 12, 256)


def dibujar_dcl(imagen, dato, eje_y="positivo hacia arriba"):
    """Dibuja sobre la detección actual; nunca arrastra una posición vieja a otro cuadro."""
    import cv2
    dibujar_panel_dcl(imagen, dato, eje_y)
    if dato is None:
        return
    alto, ancho = imagen.shape[:2]
    centro = (round(dato["x"]), round(dato["y"]))
    if not (0 <= centro[0] < ancho and 0 <= centro[1] < alto):
        return
    longitud = max(25, round(min(alto, ancho)*.14))
    extremo = (centro[0], min(alto-2, centro[1]+longitud))
    color = (40, 170, 255)
    cv2.arrowedLine(imagen, centro, extremo, (15, 15, 15), 7, cv2.LINE_AA, tipLength=.23)
    cv2.arrowedLine(imagen, centro, extremo, color, 3, cv2.LINE_AA, tipLength=.23)
    cv2.circle(imagen, centro, 5, color, -1, cv2.LINE_AA)
    escala = max(.4, min(1., ancho/1000))
    texto = "P = mg" if dato.get("peso_N") is None else f"P = {dato['peso_N']:.3f} N"
    (w, h), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, escala, 2)
    x = max(2, min(ancho-w-3, centro[0]+12))
    y = max(h+3, min(alto-5, centro[1]+longitud//2))
    cv2.putText(imagen, texto, (x, y), 0, escala, (15, 15, 15), 5, cv2.LINE_AA)
    cv2.putText(imagen, texto, (x, y), 0, escala, color, 2, cv2.LINE_AA)
    leyenda = "DCL: vuelo sin aire | Peso hacia abajo"
    cv2.putText(imagen, leyenda, (8, max(18, round(28*escala))), 0,
                escala*.7, (15, 15, 15), 4, cv2.LINE_AA)
    cv2.putText(imagen, leyenda, (8, max(18, round(28*escala))), 0,
                escala*.7, color, 1, cv2.LINE_AA)


def dibujar_resultante(imagen, dato, informe):
    """Recuadro independiente: la resultante no se suma al peso en el DCL."""
    import cv2
    import math
    if not dato or "fx_neta_N" not in dato:
        return
    alto, ancho = imagen.shape[:2]
    escala = min(1., ancho/600, alto/450)
    w, h = round(370*escala), round(160*escala)
    y0 = alto-h
    cv2.rectangle(imagen, (0, y0), (w, alto), (25, 25, 25), -1)
    fx, fy = dato["fx_neta_N"], dato["fy_neta_N"]
    fy_pantalla = -fy if "arriba" in informe["eje_y"] else fy
    norma = math.hypot(fx, fy)
    centro = (round(65*escala), y0+round(85*escala))
    longitud = 45*escala
    if norma > 1e-12:
        fin = (round(centro[0]+longitud*fx/norma), round(centro[1]+longitud*fy_pantalla/norma))
        cv2.arrowedLine(imagen, centro, fin, (255, 200, 80), 2, cv2.LINE_AA, tipLength=.25)
    for i, texto in enumerate(["RESULTANTE DEL AJUSTE (no otra fuerza)",
                              f"|F neta| = {norma:.3f} N", "F = m a; flecha de direccion"]):
        posicion = (round((8 if i == 0 else 115)*escala), y0+round((22+i*40)*escala))
        cv2.putText(imagen, texto, posicion, 0, .45*escala, (255, 220, 130), 1, cv2.LINE_AA)
