"""Magnitudes traslacionales por cuadro a partir de un ajuste libre en ambos ejes."""
import numpy as np

from cinematica import ajustar_vertical
from cuerpo_libre import describir_dcl


def validar_parametros(masa, g):
    if masa is not None and (not np.isfinite(masa) or masa <= 0):
        raise ValueError("La masa debe ser positiva y finita, en kg.")
    if not np.isfinite(g) or g <= 0:
        raise ValueError("La gravedad de referencia debe ser positiva y finita.")


def agregar_dinamica(filas, informe, masa=None, g=9.81):
    """Ajuste de aceleración constante libre; en vivo recibe solo el prefijo disponible.

    No atribuye la fuerza residual al aire. Las filas quedan planas para exportar CSV.
    Energías, trabajo e impulso usan el mismo ajuste, con U=0 en la posición inicial.
    """
    validar_parametros(masa, g)
    signo = -1 if "arriba" in informe["eje_y"] else 1
    dcl = describir_dcl("oblicuo" if signo == -1 else "caida")
    dcl.update(masa_kg=masa, g_referencia_m_s2=g)
    dcl["nota"] = ("DCL ideal sin aire. El peso usa la masa ingresada y g de referencia; "
                   "la fuerza neta se infiere por separado del ajuste, no es otra interacción. "
                   "La diferencia F_neta - peso no demuestra arrastre. No modela contactos.")
    informe["diagrama_cuerpo_libre"] = dcl
    meta = {"masa_kg": masa, "g_referencia_m_s2": g,
            "metodo": "Ajuste cuadrático libre en x e y: aceleración constante en el tramo; "
                      "en vivo se recalcula solo con las detecciones disponibles.",
            "referencias": "U=0, trabajo=0 e impulso=0 en la primera posición ajustada. "
                           "Energías y trabajo calculados con posiciones y velocidades del mismo ajuste.",
            "limites": "Magnitudes inferidas, no fuerzas medidas directamente. Incertidumbre de fuerzas "
                       "solo estadística; no incluye errores de masa, perspectiva, escala o reloj. "
                       "Sin medición del giro no se calcula dinámica rotacional ni energía de rotación."}
    informe["dinamica_por_cuadro"] = meta
    for fila in filas:
        fila["peso_N"] = None if masa is None else float(masa*g)
        fila["peso_N_kg"] = float(g)
    if not informe.get("tiempo_fisico_confirmado", True):
        meta["estado"] = "Faltan FPS físicos: solo se calcula el peso o peso por kg"
        return
    if masa is None:
        # Calcular magnitudes específicas sin atribuir una masa medida al objeto.
        especificas = [dict(f) for f in filas]
        auxiliar = dict(informe)
        agregar_dinamica(especificas, auxiliar, 1., g)
        conversion = {"_N": "_N_kg", "_J": "_J_kg", "_W": "_W_kg",
                      "_N_s": "_N_s_kg", "_kg_m_s": "_m_s"}
        for fila, calculada in zip(filas, especificas):
            for clave, valor in calculada.items():
                if clave in fila:
                    continue
                nueva = clave
                for sufijo, reemplazo in conversion.items():
                    if clave.endswith(sufijo):
                        nueva = clave[:-len(sufijo)] + reemplazo
                        break
                fila[nueva] = valor
        meta["estado"] = "Calculado por kg; masa desconocida"
        meta["muestras"] = [{k: v for k, v in filas[i].items() if k not in ('x', 'y')}
                            for i in sorted({0, len(filas)//2, len(filas)-1})]
        return
    meta["estado"] = "Calculado"
    t = np.array([f["tiempo_s"] for f in filas])
    ajustes = [ajustar_vertical(t, [f[k] for f in filas]) for k in ("x_m", "y_m")]
    ax, ay = [-a["g"] for a in ajustes]
    vx, vy = [a["v0y"]-a["g"]*t for a in ajustes]
    x, y = [a["y0"]+a["v0y"]*t-.5*a["g"]*t*t for a in ajustes]
    fx, fy = masa*ax, masa*ay
    k = .5*masa*(vx*vx+vy*vy)
    u = -signo*masa*g*(y-y[0])
    for i, fila in enumerate(filas):
        valores = dict(fx_neta_N=fx, fy_neta_N=fy,
            sigma_fx_N=masa*ajustes[0]["sigma_g"], sigma_fy_N=masa*ajustes[1]["sigma_g"],
            fx_residual_N=fx, fy_residual_N=fy-signo*masa*g,
            vx_dinamica_m_s=vx[i], vy_dinamica_m_s=vy[i],
            ax_dinamica_m_s2=ax, ay_dinamica_m_s2=ay,
            px_kg_m_s=masa*vx[i], py_kg_m_s=masa*vy[i],
            impulso_x_N_s=masa*(vx[i]-vx[0]), impulso_y_N_s=masa*(vy[i]-vy[0]),
            energia_cinetica_J=k[i], energia_potencial_J=u[i], energia_mecanica_J=k[i]+u[i],
            trabajo_neto_J=fx*(x[i]-x[0])+fy*(y[i]-y[0]),
            trabajo_peso_J=-u[i], trabajo_residual_J=k[i]-k[0]+u[i],
            potencia_neta_W=fx*vx[i]+fy*vy[i], potencia_peso_W=signo*masa*g*vy[i])
        fila.update({clave: float(valor) for clave, valor in valores.items()})
    claves = ["fotograma", "tiempo_s", "peso_N", *valores]
    meta["muestras"] = [{k: filas[i][k] for k in claves}
                        for i in sorted({0, len(filas)//2, len(filas)-1})]
    meta["serie_completa"] = "mediciones.csv: una fila por detección; muestras JSON de inicio, mitad y fin"


def lineas_dinamica(dato, informe):
    meta = informe.get("dinamica_por_cuadro")
    if not meta:
        return []
    masa = meta["masa_kg"]
    titulo = "DINAMICA | " + (f"m={masa:g} kg | g ref={meta['g_referencia_m_s2']:g}" if masa else "Por kg (masa desconocida)")
    if not dato:
        return [titulo, "Sin deteccion: no se muestran magnitudes de otro cuadro."]
    peso = dato.get("peso_N")
    if "fx_neta_N_kg" in dato:
        return [titulo,
                f"P/m={dato['peso_N_kg']:.3f} N/kg hacia abajo",
                f"F/m=({dato['fx_neta_N_kg']:.3f}, {dato['fy_neta_N_kg']:.3f}) N/kg (ajuste)",
                f"Ec/m={dato['energia_cinetica_J_kg']:.3f} J/kg | Ep/m={dato['energia_potencial_J_kg']:.3f} J/kg",
                f"Em/m={dato['energia_mecanica_J_kg']:.3f} J/kg | W/m={dato['trabajo_neto_J_kg']:.3f} J/kg",
                "Ep=0 al inicio. Multiplicar por la masa en kg para obtener N y J."]
    if "fx_neta_N" not in dato:
        return [titulo, "Peso P = mg" if peso is None else f"Peso = {peso:.3f} N hacia abajo", meta["estado"]]
    return [titulo,
        f"P={peso:.3f} N | F neta=({dato['fx_neta_N']:.3f}, {dato['fy_neta_N']:.3f}) N (ajuste)",
        f"F residual=({dato['fx_residual_N']:.3f}, {dato['fy_residual_N']:.3f}) N; no identifica aire",
        f"p=({dato['px_kg_m_s']:.3f}, {dato['py_kg_m_s']:.3f}) kg m/s | I=({dato['impulso_x_N_s']:.3f}, {dato['impulso_y_N_s']:.3f}) N s",
        f"Ec={dato['energia_cinetica_J']:.3f} J | Ep={dato['energia_potencial_J']:.3f} J | Em={dato['energia_mecanica_J']:.3f} J",
        f"W neto={dato['trabajo_neto_J']:.3f} J | W peso={dato['trabajo_peso_J']:.3f} J | Pot={dato['potencia_neta_W']:.3f} W",
        "U=0 e I=0 al inicio. Fuerzas constantes del ajuste; energias y p por cuadro."]
