"""Comparación física y con mediciones independientes del Grupo 7."""
import json
import math
import os
import numpy as np
from sympy import Symbol, diff, lambdify


def _numero(valor, nombre, no_negativo=False):
    try:
        valor = float(valor)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{nombre} debe ser numérico.") from exc
    if not math.isfinite(valor) or (no_negativo and valor < 0):
        raise ValueError(f"{nombre} debe ser finito" + (" y no negativo." if no_negativo else "."))
    return valor


def comparar_gravedad(g, sigma_g, g_referencia=9.81, sigma_referencia=0., umbral=2.):
    g = _numero(g, "g")
    sigma_g = _numero(sigma_g, "sigma_g", True)
    g_referencia = _numero(g_referencia, "g_referencia")
    sigma_referencia = _numero(sigma_referencia, "sigma_referencia", True)
    umbral = _numero(umbral, "umbral")
    if g_referencia <= 0 or umbral <= 0:
        raise ValueError("Referencia y umbral deben ser positivos.")
    diferencia = g - g_referencia
    sigma = math.hypot(sigma_g, sigma_referencia)
    z = diferencia / sigma if sigma > 0 else None
    return {"g_referencia_m_s2": g_referencia, "diferencia_m_s2": diferencia,
            "error_porcentual": abs(diferencia)/g_referencia*100,
            "z": z, "umbral_sigma": umbral,
            "compatible": abs(z) <= umbral if z is not None else None}


def comparar_modelo(vert, hor, tipo="caida", g_referencia=9.81):
    if tipo not in ("caida", "oblicuo"):
        raise ValueError("El tipo debe ser caida u oblicuo.")
    resultado = {"gravedad": comparar_gravedad(vert["g"], vert["sigma_g"], g_referencia),
                 "tipo": tipo, "observaciones": []}
    notas = resultado["observaciones"]
    if vert["g"] <= 0:
        notas.append("La aceleración vertical no corresponde a gravedad hacia abajo.")
    if tipo == "caida":
        for nombre, valor, sigma in [("vx", hor["vx"], hor["sigma_vx"]),
                                     ("v0y", vert["v0y"], vert["sigma_v0y"])]:
            valor, sigma = _numero(valor, nombre), _numero(sigma, "sigma_"+nombre, True)
            compatible = abs(valor) <= 2*sigma if sigma > 0 else None
            resultado[nombre+"_compatible_con_cero"] = compatible
            if compatible is False:
                notas.append(f"{nombre} no es compatible con cero a 2 sigma: revise inicio o caída desde reposo.")
    for eje, ajuste in [("vertical", vert), ("horizontal", hor)]:
        chi = ajuste.get("chi2_reducido")
        if chi is not None and _numero(chi, "chi2_reducido", True) > 3:
            notas.append(f"Ajuste {eje} con chi cuadrado reducido alto ({chi:.2f}); revise datos e incertidumbres.")
    return resultado


def _trayectoria(datos, nombre):
    if not isinstance(datos, (list, tuple)) or len(datos) < 2:
        raise ValueError(f"{nombre}: se requieren al menos dos mediciones.")
    filas = []
    for fila in datos:
        if not isinstance(fila, dict):
            raise ValueError(f"{nombre}: cada medición debe ser un diccionario.")
        try:
            t = _numero(fila.get("tiempo_s", fila.get("t")), "tiempo_s/t")
            if "tiempo_s" in fila and "t" in fila and t != _numero(fila["t"], "t"):
                raise ValueError("tiempo_s y t no coinciden.")
            filas.append([t, _numero(fila["x_m"], "x_m"), _numero(fila["y_m"], "y_m"),
                          np.nan if fila.get("sigma_x_m") is None else _numero(fila["sigma_x_m"], "sigma_x_m", True),
                          np.nan if fila.get("sigma_y_m") is None else _numero(fila["sigma_y_m"], "sigma_y_m", True)])
        except KeyError as exc:
            raise ValueError(f"{nombre}: falta la columna {exc.args[0]}.") from exc
    matriz = np.asarray(filas)
    if np.any(np.diff(matriz[:, 0]) <= 0):
        raise ValueError(f"{nombre}: los tiempos deben ser únicos y estrictamente crecientes.")
    return matriz


def comparar_trayectorias(datos_agente, datos_grupo7):
    """Compara en el intervalo común, sin extrapolar ni inventar errores."""
    agente, grupo = _trayectoria(datos_agente, "Agente"), _trayectoria(datos_grupo7, "Grupo 7")
    mascara = (agente[:, 0] >= grupo[0, 0]) & (agente[:, 0] <= grupo[-1, 0])
    comunes = agente[mascara]
    if len(comunes) < 2:
        raise ValueError("Se necesitan al menos dos puntos del agente en el intervalo temporal común.")
    resultado = {"puntos_comparados": len(comunes), "puntos_excluidos": int((~mascara).sum()),
                 "intervalo_s": [float(comunes[0, 0]), float(comunes[-1, 0])],
                 "criterio": "Todos los puntos con incertidumbre conocida dentro de 2 sigma; diagnóstico, no test global."}
    estados = []
    for eje, columna, error in [("x", 1, 3), ("y", 2, 4)]:
        valores = np.interp(comunes[:, 0], grupo[:, 0], grupo[:, columna])
        sigmas = np.interp(comunes[:, 0], grupo[:, 0], grupo[:, error])
        diferencias = comunes[:, columna] - valores
        combinadas = np.hypot(comunes[:, error], sigmas)
        validos = np.isfinite(combinadas) & (combinadas > 0)
        z = np.abs(diferencias[validos])/combinadas[validos]
        resultado.update({f"rmse_{eje}_m": float(np.sqrt(np.mean(diferencias**2))),
                          f"diff_{eje}_promedio_m": float(np.mean(diferencias)),
                          f"z_{eje}_medio": float(np.mean(z)) if len(z) else None,
                          f"z_{eje}_maximo": float(np.max(z)) if len(z) else None,
                          f"puntos_con_z_{eje}": int(validos.sum()),
                          f"fraccion_compatible_{eje}": float(np.mean(z <= 2)) if len(z) else None})
        estados.append(False if np.any(z > 2) else (True if np.all(validos) else None))
    resultado["compatibles"] = False if False in estados else (True if all(s is True for s in estados) else None)
    return resultado


def _parametros(resultado):
    if not isinstance(resultado, dict):
        raise ValueError("Los resultados cinemáticos deben ser un diccionario.")
    planos = dict(resultado)
    for seccion in ("vertical", "horizontal", "magnitudes"):
        datos = resultado.get(seccion)
        if datos is not None:
            if not isinstance(datos, dict):
                raise ValueError(f"La sección {seccion} debe ser un diccionario.")
            planos.update(datos)
    return planos


def comparar_parametros_cinematicos(res_agente, res_grupo7):
    """Acepta parámetros planos, informes resultados.json o filas del .txt del Grupo 7."""
    agente, grupo = _parametros(res_agente), _parametros(res_grupo7)
    comparacion = {}
    for clave in ("g", "vx", "v0y", "v0", "h_max", "alcance", "t_vuelo", "sig_x", "sig_y"):
        if clave not in agente or clave not in grupo:
            continue
        a, b = _numero(agente[clave], clave), _numero(grupo[clave], clave)
        errores = [r.get("sigma_" + clave) for r in (agente, grupo)]
        errores = [None if e is None else _numero(e, "sigma_" + clave, True) for e in errores]
        sigma = math.hypot(*errores) if all(e is not None for e in errores) else None
        diff = a - b
        z = abs(diff) / sigma if sigma is not None and sigma > 0 else None
        diff_pct = (abs(diff) / abs(b) * 100) if b != 0 else None
        comparacion[clave] = {
            "agente": a,
            "grupo7": b,
            "diferencia": diff,
            "diferencia_absoluta": abs(diff),
            "diferencia_porcentual": diff_pct,
            "sigma_combinada": sigma,
            "z_score": z,
            "compatible": z <= 2 if z is not None else None,
        }
    if not comparacion:
        raise ValueError("No hay parámetros cinemáticos comunes para comparar.")
    return comparacion


def cargar_datos_grupo7_json(ruta_archivo):
    """Lee una lista de mediciones, un informe de main o un objeto combinado."""
    try:
        with open(ruta_archivo, encoding="utf-8-sig") as archivo:
            datos = json.load(archivo)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON del Grupo 7 inválido: {exc.msg} (línea {exc.lineno}).") from exc
    if not isinstance(datos, (list, dict)) or not datos:
        raise ValueError("El JSON del Grupo 7 debe ser una lista u objeto no vacío.")
    return datos


def cargar_datos_grupo7_txt(ruta_archivo, nombre_video=None):
    """Lee la tabla en .txt del Grupo 7 y devuelve los parámetros del video pedido."""
    registros = {}
    with open(ruta_archivo, encoding="utf-8-sig") as archivo:
        for linea in archivo:
            partes = linea.strip().split()
            if not partes or partes[0] == "video" or partes[0].startswith("-"):
                continue
            if len(partes) < 8:
                continue

            vid = partes[0]
            g_bruto = _numero(partes[6], f"{vid}.g")
            g_limp = g_bruto if partes[7] == "-" else _numero(partes[7], f"{vid}.g_limp")
            v0x = _numero(partes[4], f"{vid}.v0x")
            v0y = _numero(partes[5], f"{vid}.v0y")

            registros[vid] = {
                "video": vid,
                "n": int(_numero(partes[1], f"{vid}.n", True)),
                "sig_x": _numero(partes[2], f"{vid}.sig_x", True),
                "sig_y": _numero(partes[3], f"{vid}.sig_y", True),
                "vx": v0x,
                "v0x": v0x,
                "v0y": v0y,
                "g": g_limp,
                "g_sin_limpiar": g_bruto,
                "outliers": partes[8] if len(partes) > 8 else None,
            }

    if not registros:
        raise ValueError("No se encontraron registros válidos en el archivo .txt del Grupo 7.")

    if nombre_video is not None:
        clave = os.path.splitext(os.path.basename(nombre_video))[0]
        if clave not in registros:
            coincidencias = [v for k, v in registros.items() if k.lower() == clave.lower()]
            if len(coincidencias) == 1:
                return coincidencias[0]
            raise ValueError(f"El video '{clave}' no figura en {ruta_archivo}.")
        return registros[clave]

    return registros


def comparar_con_grupo7(filas, informe, datos_grupo7, nombre_video=None):
    """Integra los formatos soportados (.txt, .json, list o dict) en un único resultado."""
    if isinstance(datos_grupo7, (str, os.PathLike)):
        ruta = str(datos_grupo7)
        if ruta.lower().endswith(".txt"):
            if nombre_video is None and isinstance(informe, dict):
                nombre_video = informe.get("video") or informe.get("archivo")
            datos_grupo7 = cargar_datos_grupo7_txt(ruta, nombre_video=nombre_video)
        elif ruta.lower().endswith(".json"):
            datos_grupo7 = cargar_datos_grupo7_json(ruta)

    resultado = {}
    if isinstance(datos_grupo7, list):
        resultado["trayectoria"] = comparar_trayectorias(filas, datos_grupo7)
    elif isinstance(datos_grupo7, dict):
        if "mediciones" in datos_grupo7:
            resultado["trayectoria"] = comparar_trayectorias(filas, datos_grupo7["mediciones"])
        if "parametros" in datos_grupo7:
            resultado["parametros"] = comparar_parametros_cinematicos(informe, datos_grupo7["parametros"])
        elif "mediciones" not in datos_grupo7 or any(k in datos_grupo7 for k in ("vertical", "horizontal", "magnitudes", "g", "vx")):
            resultado["parametros"] = comparar_parametros_cinematicos(informe, datos_grupo7)
    if not resultado:
        raise ValueError("No hay datos del Grupo 7 para comparar.")
    return resultado


def formatear_medicion(valor, error, unidad="m"):
    """Formatea una medición según las reglas de la cátedra: [valor ± error] unidad."""
    valor = _numero(valor, "valor")
    error = _numero(error, "error", no_negativo=True)
    if error == 0:
        return f"[{valor}] {unidad}"
    error_1sig = float('%.1g' % error)
    decimales = int(np.ceil(-np.log10(error_1sig))) if error_1sig < 1 else 0
    valor_red = round(valor, decimales)
    return f"[{valor_red:.{decimales}f} \u00B1 {error_1sig:.{decimales}f}] {unidad}"


def propagar_error_g_caida(y_val, error_y, t_val, error_t):
    """Calcula g = 2*y / t^2 y propaga su error analítico usando SymPy."""
    y_val = _numero(y_val, "y_val", no_negativo=True)
    error_y = _numero(error_y, "error_y", no_negativo=True)
    t_val = _numero(t_val, "t_val")
    error_t = _numero(error_t, "error_t", no_negativo=True)
    if t_val <= 0:
        raise ValueError("El tiempo debe ser estrictamente positivo.")

    y_sym, t_sym = Symbol('y'), Symbol('t')
    g_sym = 2 * y_sym / (t_sym**2)
    dg_dy = diff(g_sym, y_sym)
    dg_dt = diff(g_sym, t_sym)

    g_func = lambdify((y_sym, t_sym), g_sym)
    dg_dy_func = lambdify((y_sym, t_sym), dg_dy)
    dg_dt_func = lambdify((y_sym, t_sym), dg_dt)

    g_calculado = float(g_func(y_val, t_val))
    sigma_g = float(np.sqrt(
        (dg_dy_func(y_val, t_val) * error_y)**2 +
        (dg_dt_func(y_val, t_val) * error_t)**2
    ))
    return {
        "g_m_s2": g_calculado,
        "sigma_g": sigma_g,
        "formato_formal": formatear_medicion(g_calculado, sigma_g, "m/s²")
    }