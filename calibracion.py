"""Calibración plana de coordenadas de video a metros.

La escala obtenida con una referencia solo es válida si esta y la trayectoria
están en el mismo plano. Se supone que la cámara está perpendicular a ese
plano; una regla no corrige perspectiva ni distorsión de lente.

Uso básico desde Python::

    from calibracion import calibrar_video, convertir_datos
    cal = calibrar_video("caida_libre.mp4", longitud_real_m=0.30)
    datos_m = convertir_datos(datos_de_deteccion, cal)

La longitud_real_m y los puntos de calibración deben ser mediciones reales.
"""

from math import hypot, isfinite
from math import sqrt
from pathlib import Path
from typing import Any, Mapping, Sequence

import cv2


def _par(valor: float | Sequence[float], nombre: str) -> tuple[float, float]:
    """Normaliza una incertidumbre escalar o por eje a (x, y)."""
    if isinstance(valor, (int, float)):
        resultado = (float(valor), float(valor))
    else:
        if len(valor) != 2:
            raise ValueError(f"{nombre} debe ser un número o un par (x, y).")
        resultado = (float(valor[0]), float(valor[1]))
    if any(not isfinite(v) or v < 0 for v in resultado):
        raise ValueError(f"{nombre} debe contener valores finitos no negativos.")
    return resultado


def _capturar_puntos(fotograma: Any, cantidad: int) -> list[tuple[float, float]]:
    """Permite seleccionar puntos con clic izquierdo; Esc cancela."""
    puntos: list[tuple[float, float]] = []
    ventana = "Calibracion: seleccione puntos (Esc para cancelar)"
    vista = fotograma.copy()

    def al_hacer_clic(evento: int, x: int, y: int, _flags: int, _param: Any) -> None:
        if evento == cv2.EVENT_LBUTTONDOWN and len(puntos) < cantidad:
            puntos.append((float(x), float(y)))

    cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
    alto, ancho = fotograma.shape[:2]
    escala = min(1., 850 / alto, 1200 / ancho)
    cv2.resizeWindow(ventana, round(ancho * escala), round(alto * escala))
    cv2.setMouseCallback(ventana, al_hacer_clic)
    try:
        while True:
            vista = fotograma.copy()
            for i, (x, y) in enumerate(puntos, start=1):
                cv2.circle(vista, (int(x), int(y)), 6, (0, 0, 255), -1)
                cv2.putText(vista, str(i), (int(x) + 8, int(y) - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            instruccion = f"Clic en {cantidad} punto(s): {len(puntos)}/{cantidad}"
            cv2.putText(vista, instruccion, (15, 30), cv2.FONT_HERSHEY_SIMPLEX,
                        0.7, (0, 255, 0), 2)
            cv2.imshow(ventana, vista)
            tecla = cv2.waitKey(20) & 0xFF
            if tecla == 27 or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                raise ValueError("Selección cancelada con Esc.")
            if len(puntos) == cantidad:
                # Da tiempo a ver los marcadores antes de cerrar.
                cv2.waitKey(300)
                break
    finally:
        cv2.destroyWindow(ventana)
    return puntos


def calibrar_video(
    ruta_video: str | Path = "caida_libre.mp4",
    longitud_real_m: float | None = None,
    origen_px: Sequence[float] | None = None,
    *,
    puntos_referencia_px: Sequence[Sequence[float]] | None = None,
    sigma_longitud_m: float = 0.0,
    sigma_px: float | Sequence[float] = 0.0,
    sigma_origen_px: float | Sequence[float] = 0.0,
    fotograma: int = 0,
) -> dict[str, Any]:
    """Crea calibración usando dos extremos de una longitud conocida.

    Si no se pasan puntos, los selecciona con el mouse en el fotograma indicado.
    Si ``origen_px`` se omite, se selecciona un tercer punto en una ventana.
    Si ``longitud_real_m`` se omite, se solicita por consola; no se inventa.
    Las incertidumbres son desviaciones estándar (metros o píxeles).
    """
    ruta = Path(ruta_video)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el video: '{ruta}'. Indique una ruta válida.")

    cap = cv2.VideoCapture(str(ruta))
    try:
        if not cap.isOpened():
            raise OSError( f"No se pudo abrir el video '{ruta}'. Compruebe que sea legible.")
        if not 0 <= fotograma < int(cap.get(cv2.CAP_PROP_FRAME_COUNT)):
            raise ValueError("Fotograma de calibración fuera del video.")
        cap.set(cv2.CAP_PROP_POS_FRAMES, fotograma)
        ok, imagen = cap.read()
        if not ok or imagen is None:
            raise OSError(f"El video '{ruta}' se abrió, pero no se pudo leer ningún fotograma.")
    finally:
        cap.release()

    if longitud_real_m is None:
        try:
            longitud_real_m = float(input("Longitud real entre los dos puntos (metros): "))
        except (ValueError, EOFError) as exc:
            raise ValueError("Ingrese una longitud real numérica y positiva en metros.") from exc
    longitud_real_m = float(longitud_real_m)
    if not isfinite(longitud_real_m) or longitud_real_m <= 0:
        raise ValueError("La longitud real debe ser un número finito mayor que cero.")

    if puntos_referencia_px is None:
        print("Seleccione los dos extremos de la referencia de longitud conocida.")
        puntos_referencia_px = _capturar_puntos(imagen, 2)
    if len(puntos_referencia_px) != 2:
        raise ValueError("La selección de referencia debe contener exactamente dos puntos.")
    try:
        p1 = (float(puntos_referencia_px[0][0]), float(puntos_referencia_px[0][1]))
        p2 = (float(puntos_referencia_px[1][0]), float(puntos_referencia_px[1][1]))
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError("Los puntos de referencia deben ser pares (x, y) en píxeles.") from exc
    if not all(isfinite(v) for v in (*p1, *p2)):
        raise ValueError("Los puntos de referencia deben contener coordenadas finitas.")
    distancia_px = hypot(p2[0] - p1[0], p2[1] - p1[1])
    if distancia_px == 0:
        raise ValueError("Los puntos de calibración coinciden; seleccione dos puntos distintos.")

    if origen_px is None:
        print("Seleccione el origen; se recomienda un punto al nivel del piso.")
        origen_px = _capturar_puntos(imagen, 1)[0]
    try:
        origen = (float(origen_px[0]), float(origen_px[1]))
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError("El origen debe ser un par (x, y) en píxeles.") from exc
    if not all(isfinite(v) for v in origen):
        raise ValueError("El origen debe contener coordenadas finitas.")

    sigma_longitud_m = float(sigma_longitud_m)
    if not isfinite(sigma_longitud_m) or sigma_longitud_m < 0:
        raise ValueError("sigma_longitud_m debe ser finita y no negativa.")
    sigma_px_xy = _par(sigma_px, "sigma_px")
    sigma_origen_xy = _par(sigma_origen_px, "sigma_origen_px")
    escala = longitud_real_m / distancia_px
    if not isfinite(escala) or escala <= 0:
        raise ValueError("La escala calculada es nula o inválida; revise los puntos y la longitud.")
    escala_px_por_m = distancia_px / longitud_real_m
    sigma_escala_relativa = hypot(
        sigma_longitud_m / longitud_real_m,
        sqrt(2) * hypot((p2[0] - p1[0]) * sigma_px_xy[0],
                        (p2[1] - p1[1]) * sigma_px_xy[1]) / distancia_px**2,
    )
    return {
        "origen_px": origen,
        "escala_m_por_px": escala,
        "escala_px_por_m": escala_px_por_m,
        "sigma_escala_px_por_m": escala_px_por_m * sigma_escala_relativa,
        "longitud_real_m": longitud_real_m,
        "distancia_referencia_px": distancia_px,
        "sigma_longitud_m": sigma_longitud_m,
        "sigma_px": sigma_px_xy,
        "sigma_origen_px": sigma_origen_xy,
        "sigma_escala_relativa": sigma_escala_relativa,
        "fotograma": fotograma,
    }


def convertir_datos(
    datos: Sequence[Mapping[str, Any]], calibracion: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Convierte registros ``{fotograma, x, y, ...}`` a metros.

    Conserva todas las claves originales, incluido ``fotograma``; agrega
    ``x_m``, ``y_m``, ``sigma_x_m`` y ``sigma_y_m``. El eje y queda positivo
    hacia arriba. Las incertidumbres se propagan suponiendo errores
    independientes y una escala común derivada de la longitud de referencia.
    """
    try:
        ox, oy = (float(v) for v in calibracion["origen_px"])
        escala = float(calibracion["escala_m_por_px"])
        sigma_l = float(calibracion.get("sigma_longitud_m", 0.0))
        longitud = float(calibracion["longitud_real_m"])
        sigma_px = _par(calibracion.get("sigma_px", 0.0), "sigma_px")
        sigma_origen = _par(calibracion.get("sigma_origen_px", 0.0), "sigma_origen_px")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Calibración incompleta o inválida; use calibrar_video().") from exc
    if not all(isfinite(v) for v in (ox, oy, escala, sigma_l, longitud)) or escala <= 0 or longitud <= 0:
        raise ValueError("La calibración contiene una escala o longitud inválida.")
    if sigma_l < 0:
        raise ValueError("sigma_longitud_m debe ser no negativa.")
    # Si no está almacenada (calibraciones hechas a mano), se propaga al
    # menos la incertidumbre de la longitud real.
    sigma_escala_rel = float(
        calibracion.get("sigma_escala_relativa", sigma_l / longitud)
    )
    if not isfinite(sigma_escala_rel) or sigma_escala_rel < 0:
        raise ValueError("sigma_escala_relativa debe ser finita y no negativa.")

    resultado: list[dict[str, Any]] = []
    for indice, dato in enumerate(datos):
        if "x" not in dato or "y" not in dato:
            raise ValueError(f"El dato {indice} debe incluir las coordenadas en píxeles 'x' e 'y'.")
        try:
            x_px, y_px = float(dato["x"]), float(dato["y"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Coordenadas x/y inválidas en el dato {indice}.") from exc
        if not isfinite(x_px) or not isfinite(y_px):
            raise ValueError(f"Coordenadas x/y no finitas en el dato {indice}.")
        dx, dy = x_px - ox, oy - y_px
        x_m, y_m = dx * escala, dy * escala
        sx = escala * hypot(sigma_px[0], sigma_origen[0])
        sy = escala * hypot(sigma_px[1], sigma_origen[1])
        sx = hypot(sx, abs(x_m) * sigma_escala_rel)
        sy = hypot(sy, abs(y_m) * sigma_escala_rel)
        fila = dict(dato)
        # Escala y origen son errores comunes: se propagan después del ajuste.
        fila.update(x_m=x_m, y_m=y_m, sigma_x_m=sx, sigma_y_m=sy,
                    sigma_x_ind_m=escala * sigma_px[0],
                    sigma_y_ind_m=escala * sigma_px[1])
        resultado.append(fila)
    return resultado
