"""Cinemática ideal en metros y segundos, con y positivo hacia arriba."""
import numpy as np
from scipy.signal import savgol_filter

UMBRAL_ATIPICO = 5.        # veces la dispersión típica de los residuos
MIN_GL_RESISTENCIA = 3     # grados de libertad mínimos por mitad (si no hay sigma declarada)

def _datos(t, posicion, minimo=2):
    t, posicion = np.asarray(t, dtype=float), np.asarray(posicion, dtype=float)
    if t.ndim != 1 or posicion.shape != t.shape or len(t) < minimo:
        raise ValueError(f"Se necesitan al menos {minimo} tiempos y posiciones del mismo largo.")
    if not np.all(np.isfinite(t)) or not np.all(np.isfinite(posicion)):
        raise ValueError("Los datos deben ser finitos.")
    if np.any(np.diff(t) <= 0):
        raise ValueError("Los tiempos deben ser estrictamente crecientes.")
    return t, posicion


def calcular_velocidad(t, posicion, ventana=7, orden=2):
    """Velocidad: Savitzky-Golay filtra y deriva en un solo paso (deriv=1).

    Si los tiempos no son uniformes o hay muy pocos puntos, usa diferencias finitas sin filtrar.
    """
    t, posicion = _datos(t, posicion)
    pasos = np.diff(t)
    ventana = min(ventana, len(t))
    if ventana % 2 == 0:
        ventana -= 1
    uniforme = np.ptp(pasos) <= 1e-3 * np.mean(pasos)
    if uniforme and ventana > orden:
        return savgol_filter(posicion, ventana, orden, deriv=1, delta=float(np.mean(pasos)))
    return np.gradient(posicion, t, edge_order=2 if len(t) >= 3 else 1)


def calcular_aceleracion(t, posicion, ventana=7, orden=2):
    """Aceleración a partir de la POSICIÓN (segunda derivada con Savitzky-Golay, deriv=2).

    Ya no deriva dos veces: eso amplificaba el ruido. Si los tiempos no son uniformes
    o hay muy pocos puntos, cae a diferencias finitas dobles (mucho más ruidosas).
    """
    if orden < 2:
        raise ValueError("Para la segunda derivada el orden del polinomio debe ser al menos 2.")
    t, posicion = _datos(t, posicion, 3)
    pasos = np.diff(t)
    ventana = min(ventana, len(t))
    if ventana % 2 == 0:
        ventana -= 1
    uniforme = np.ptp(pasos) <= 1e-3 * np.mean(pasos)
    if uniforme and ventana > orden:
        return savgol_filter(posicion, ventana, orden, deriv=2, delta=float(np.mean(pasos)))
    return np.gradient(np.gradient(posicion, t, edge_order=2), t, edge_order=2)

def filtrar(posicion, ventana=7, orden=2, t=None):
    """Savitzky-Golay para SUAVIZAR posiciones (gráficos y visualización).

    No usar su salida como entrada de ajustar_vertical / ajustar_horizontal: esos
    ajustes deben hacerse sobre los datos sin filtrar, o las incertidumbres quedan subestimadas.

    Exige muestras espaciadas uniformemente. Si se pasa t, se verifica (tolerancia 0,1 %,
    para no rechazar tiempos redondeados a milisegundos); con cuadros perdidos el filtro
    distorsiona la señal.
    """
    posicion = np.asarray(posicion, dtype=float)
    if t is not None:
        t = np.asarray(t, dtype=float)
        if t.shape != posicion.shape or len(t) < 2 or not np.all(np.isfinite(t)):
            raise ValueError("t debe tener el mismo largo que las posiciones y ser finito.")
        pasos = np.diff(t)
        if np.any(pasos <= 0) or np.ptp(pasos) > 1e-3*np.mean(pasos):
            raise ValueError("Los tiempos no están espaciados de forma uniforme (hay cuadros perdidos): "
                             "Savitzky-Golay no es válido en ese caso.")
    if posicion.ndim != 1 or not len(posicion) or not np.all(np.isfinite(posicion)):
        raise ValueError("Se requiere un vector no vacío de posiciones finitas.")
    if not isinstance(ventana, int) or not isinstance(orden, int) or ventana < 1 or orden < 0:
        raise ValueError("Ventana y orden deben ser enteros válidos.")
    ventana = min(ventana, len(posicion))
    if ventana % 2 == 0:
        ventana -= 1
    if ventana <= orden:
        return posicion.copy()
    return savgol_filter(posicion, ventana, orden)


def _parabola(t, y0, v0, a):
    return y0 + v0 * np.asarray(t) + .5 * a * np.asarray(t)**2


def _recta(t, y0, v0):
    return y0 + v0 * np.asarray(t)


def _ajustar(t, posicion, sigma, vertical):
    cantidad = 3 if vertical else 2
    t, posicion = _datos(t, posicion, cantidad + 1)
    # Centrar y normalizar evita mal condicionamiento por el origen temporal.
    centro, escala = t.mean(), np.ptp(t)
    u = (t - centro) / escala
    matriz = np.column_stack([np.ones(len(t)), u, .5*u*u] if vertical
                             else [np.ones(len(t)), u])
    if sigma is None:
        pesos = np.ones(len(t))
    else:
        sigma = np.broadcast_to(np.asarray(sigma, dtype=float), t.shape)
        if np.any(~np.isfinite(sigma)) or np.any(sigma <= 0):
            raise ValueError("Las incertidumbres del ajuste deben ser positivas y finitas.")
        pesos = 1 / sigma
    a, b = matriz * pesos[:, None], posicion * pesos
    parametros, _, rango, _ = np.linalg.lstsq(a, b, rcond=None)
    if rango != cantidad:
        raise ValueError("No hay información suficiente para ajustar la trayectoria.")
    inversa = np.linalg.pinv(a)
    cov = inversa @ inversa.T
    residuos = posicion - matriz @ parametros
    dof = len(t) - cantidad
    factor = 1.
    if sigma is None:
        cov *= np.sum(residuos**2) / dof
    else:
        chi2_red = float(np.sum((residuos/sigma)**2) / dof)
        if chi2_red > 1.:
            factor = float(np.sqrt(chi2_red))
            cov *= chi2_red
    transformacion = np.array([[1, -centro/escala], [0, 1/escala]])
    if vertical:
        transformacion = np.array([[1, -centro/escala, .5*(centro/escala)**2],
                                  [0, 1/escala, -centro/escala**2],
                                  [0, 0, 1/escala**2]])
    parametros = transformacion @ parametros
    cov = transformacion @ cov @ transformacion.T

    residuo_max_relativo, indice_max = None, None
    if dof >= 3:
        z = residuos if sigma is None else residuos / sigma
        dispersion = 1.4826 * np.median(np.abs(z - np.median(z)))
        if dispersion > 0:
            relativos = np.abs(z - np.median(z)) / dispersion
            indice_max = int(np.argmax(relativos))
            residuo_max_relativo = float(relativos[indice_max])

    diagnostico = {"rmse_m": float(np.sqrt(np.mean(residuos**2))),
                   "grados_libertad": dof,
                   "chi2_reducido": None if sigma is None else float(np.sum((residuos/sigma)**2)/dof),
                   "factor_ampliacion": factor,
                   "residuo_max_relativo": residuo_max_relativo,
                   "indice_residuo_max": indice_max,
                   "atipico_sospechoso": bool(residuo_max_relativo is not None
                                              and residuo_max_relativo > UMBRAL_ATIPICO)}
    return parametros, cov, diagnostico


def ajustar_vertical(t, y, sigma_y=None):
    """MÉTODO OFICIAL para y0, v0y y g: ajuste parabólico por mínimos cuadrados.

    Usar siempre posiciones SIN filtrar. Si se le pasan datos ya suavizados con filtrar(),
    los residuos quedan correlacionados y más chicos de lo real, y sigma_g y chi2_reducido
    salen subestimados. La velocidad y la aceleración calculadas con Savitzky-Golay
    (calcular_velocidad / calcular_aceleracion) son solo para graficar o verificar.
    """
    parametros, cov, diagnostico = _ajustar(t, y, sigma_y, True)
    y0, v0y, a = parametros
    errores = np.sqrt(np.maximum(np.diag(cov), 0))
    return dict(y0=y0, v0y=v0y, g=-a, sigma_y0=errores[0],
                sigma_v0y=errores[1], sigma_g=errores[2], cov=cov, **diagnostico)


def ajustar_horizontal(t, x, sigma_x=None):
    parametros, cov, diagnostico = _ajustar(t, x, sigma_x, False)
    errores = np.sqrt(np.maximum(np.diag(cov), 0))
    return dict(x0=parametros[0], vx=parametros[1], sigma_x0=errores[0],
                sigma_vx=errores[1], cov=cov, **diagnostico)


def propagar_calibracion(vert, hor, calibracion, sigma_fps_relativa=0.):
    """Agrega una sola vez los errores comunes de escala, origen y (opcional) FPS.

    sigma_fps_relativa: incertidumbre relativa de los FPS de adquisición. Con t = n/FPS, las
    velocidades escalan como FPS y las aceleraciones como FPS², así que un 1 % de error en los
    FPS es un 2 % en g. Defecto 0: sin incertidumbre temporal, como antes.

    Entradas: ajustes con errores independientes de localización únicamente.
    Covarianza conjunta en orden (y0, v0y, a, x0, vx).
    """
    cov = np.zeros((5, 5))
    cov[:3, :3], cov[3:, 3:] = vert["cov"], hor["cov"]
    media = np.array([vert["y0"], vert["v0y"], -vert["g"], hor["x0"], hor["vx"]])
    cov += np.outer(media, media) * calibracion["sigma_escala_relativa"]**2
    if not np.isfinite(sigma_fps_relativa) or sigma_fps_relativa < 0:
        raise ValueError("La incertidumbre relativa de los FPS debe ser no negativa y finita.")
    efecto_tiempo = np.array([0., 1., 2., 0., 1.]) * media * sigma_fps_relativa   # y0, v0y, a, x0, vx
    cov += np.outer(efecto_tiempo, efecto_tiempo)
    sx, sy = np.asarray(calibracion["sigma_origen_px"]) * calibracion["escala_m_por_px"]
    cov[0, 0] += sy**2
    cov[3, 3] += sx**2
    vert, hor = dict(vert), dict(hor)
    vert["cov"], hor["cov"] = cov[:3, :3], cov[3:, 3:]
    vert["sigma_y0"], vert["sigma_v0y"], vert["sigma_g"] = np.sqrt(np.diag(cov)[:3])
    hor["sigma_x0"], hor["sigma_vx"] = np.sqrt(np.diag(cov)[3:])
    return vert, hor, cov

def _magnitudes(y0, v0y, g, x0, vx, y_piso):
    valores = [y0, v0y, g, x0, vx, y_piso]
    if not np.all(np.isfinite(valores)) or g <= 0:
        raise ValueError("Se requiere g positiva y parámetros finitos.")
    if y0 < y_piso:
        raise ValueError("La altura inicial está por debajo del nivel final elegido.")
    raiz = np.sqrt(v0y*v0y + 2*g*(y0-y_piso))
    # Evita cancelación numérica en un lanzamiento descendente.
    t_vuelo = (v0y + raiz)/g if v0y >= 0 else 2*(y0-y_piso)/(raiz-v0y)
    desplazamiento = vx * t_vuelo
    return {"v0": np.hypot(vx, v0y), "angulo": np.degrees(np.arctan2(v0y, vx)),
            "t_subida": max(v0y, 0)/g, "h_max": y0 + max(v0y, 0)**2/(2*g),
            "t_vuelo": t_vuelo, "alcance": abs(desplazamiento),
            "desplazamiento_x": desplazamiento, "x_final": x0+desplazamiento}


def magnitudes_lanzamiento(vert, hor, y_piso=0., n=10000, semilla=None, cov_conjunta=None):
    """Predicciones ideales desde t=0 hasta y_piso (nivel del centro al impactar).

    Incertidumbre Monte Carlo; el nivel final se considera conocido exactamente.
    """
    if not isinstance(n, int) or n < 100:
        raise ValueError("Use al menos 100 muestras Monte Carlo.")
    media = [vert["y0"], vert["v0y"], -vert["g"], hor["x0"], hor["vx"]]
    nominal = _magnitudes(media[0], media[1], -media[2], media[3], media[4], y_piso)
    if cov_conjunta is None:
        cov_conjunta = np.zeros((5, 5))
        cov_conjunta[:3, :3] = vert["cov"]
        cov_conjunta[3:, 3:] = hor["cov"]
    cov_conjunta = np.asarray(cov_conjunta, dtype=float)
    if cov_conjunta.shape != (5, 5) or not np.all(np.isfinite(cov_conjunta)):
        raise ValueError("Covarianza inválida.")
    muestras = np.random.default_rng(semilla).multivariate_normal(media, cov_conjunta, size=n,
                                                                check_valid="raise")
    resultados = {k: [] for k in nominal}
    validas = 0
    for y0, v0y, a, x0, vx in muestras:
        try:
            r = _magnitudes(y0, v0y, -a, x0, vx, y_piso)
        except ValueError:
            continue
        validas += 1
        for k, valor in r.items():
            if k == "angulo":
                valor = nominal[k] + (valor - nominal[k] + 180) % 360 - 180
            resultados[k].append(valor)
    if validas < .9*n:
        raise ValueError("Más del 10% de las muestras no son físicas; revise escala, piso y ajuste.")
    salida = dict(nominal)
    salida.update({"sigma_"+k: float(np.std(v, ddof=1)) for k, v in resultados.items()})
    salida["fraccion_muestras_validas"] = validas/n
    return salida


def evaluar_resistencia_aire(t, x, sigma_x=None, umbral=2.):
    """Busca disminución de |vx|; no demuestra resistencia del aire.

    Sin sigma declarada, cada mitad necesita al menos MIN_GL_RESISTENCIA grados de libertad
    (≈ 10 puntos en total); con menos, la incertidumbre estimada por residuos no es confiable
    y no se afirma ningún indicio.
    """
    t, x = _datos(t, x, 6)
    if not np.isfinite(umbral) or umbral <= 0:
        raise ValueError("El umbral debe ser positivo.")
    mitad = len(t)//2
    sigma = None if sigma_x is None else np.broadcast_to(np.asarray(sigma_x, float), t.shape)
    ini = ajustar_horizontal(t[:mitad], x[:mitad], None if sigma is None else sigma[:mitad])
    fin = ajustar_horizontal(t[mitad:], x[mitad:], None if sigma is None else sigma[mitad:])
    diferencia = abs(ini["vx"]) - abs(fin["vx"])
    error = np.hypot(ini["sigma_vx"], fin["sigma_vx"])
    z = float(diferencia/error) if error > 0 else None
    mismo_sentido = ini["vx"] * fin["vx"] > 0
    gl_min = min(ini["grados_libertad"], fin["grados_libertad"])
    confiable = bool(sigma is not None or gl_min >= MIN_GL_RESISTENCIA)
    if confiable:
        interpretacion = "Indicio de desaceleración horizontal; revisar seguimiento y perspectiva."
    else:
        interpretacion = (f"Pocos datos para evaluar la desaceleración horizontal (cada mitad tiene {gl_min} "
                          f"grado(s) de libertad; se piden al menos {MIN_GL_RESISTENCIA} o declarar sigma): "
                          "no se confirma ni se descarta.")
    return dict(vx_inicio=ini["vx"], vx_fin=fin["vx"], sigma_vx_inicio=ini["sigma_vx"],
                sigma_vx_fin=fin["sigma_vx"], z=z, grados_libertad_min=gl_min, confiable=confiable,
                hay_indicios=bool(confiable and mismo_sentido and z is not None and z > umbral),
                interpretacion=interpretacion)
