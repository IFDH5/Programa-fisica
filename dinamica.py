"""Dinámica analítica a partir de posiciones medidas (sin gráficos).

Unidades: metros, segundos y kilogramos; y positivo hacia arriba; t = 0 en el cuadro de inicio.
Se plantean tres preguntas, de la más general a la más específica:

1. Segunda ley de Newton sin suponer ningún modelo: aceleración libre (ax, ay) ajustada a cada
   eje, y qué parte de ella NO es gravedad. Con la masa, fuerza neta, peso y fuerza residual.
2. ¿Hay arrastre del aire? Se ajusta la trayectoria con la ecuación de movimiento
       a = -g·ŷ - c·|v|^(n-1)·v        (n = 2 cuadrático, n = 1 lineal)
   y se compara con el modelo sin aire (c = 0) con la misma g. c sale con su incertidumbre.
3. Balance de energía: energía mecánica disipada por el arrastre ajustado.

Todo se informa por unidad de masa (no hace falta conocerla) y, si se da la masa, también en
newtons y joules. Las conclusiones están formuladas como indicios, nunca como demostraciones.
"""
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from cinematica import ajustar_horizontal, ajustar_vertical

G_REF = 9.81
MODELOS = {'cuadratico': 2, 'lineal': 1}
UNIDAD_C = {'cuadratico': '1/m', 'lineal': '1/s'}
UMBRAL_Z = 2.
MIN_PUNTOS = 8


def _vector(valor, forma, nombre):
    """Convierte sigma (None, escalar o vector) en vector positivo; None si no se declaró."""
    if valor is None:
        return None
    valor = np.broadcast_to(np.asarray(valor, dtype=float), forma)
    if not np.all(np.isfinite(valor)) or np.any(valor <= 0):
        raise ValueError(f'La incertidumbre de {nombre} debe ser positiva y finita.')
    return valor


def _validar(t, x, y, sigma_x, sigma_y, g):
    t, x, y = (np.asarray(v, dtype=float) for v in (t, x, y))
    if t.ndim != 1 or x.shape != t.shape or y.shape != t.shape or len(t) < MIN_PUNTOS:
        raise ValueError(f'Se necesitan al menos {MIN_PUNTOS} tiempos y posiciones x, y del mismo largo.')
    if not (np.all(np.isfinite(t)) and np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
        raise ValueError('Los datos deben ser finitos.')
    if np.any(np.diff(t) <= 0) or t[0] < 0:
        raise ValueError('Los tiempos deben ser crecientes y no negativos (t = 0 es el cuadro de inicio).')
    if not np.isfinite(g) or g <= 0:
        raise ValueError('g debe ser positiva y finita.')
    if (sigma_x is None) != (sigma_y is None):
        raise ValueError('Declare la incertidumbre de ambos ejes o de ninguno.')
    return t, x, y, _vector(sigma_x, t.shape, 'x'), _vector(sigma_y, t.shape, 'y')


def _trayectoria(estado, c, n, g, t):
    """Integra la ecuación de movimiento desde t = 0. Devuelve un array (4, len(t)): x, y, vx, vy."""
    def derivada(_, s):
        vx, vy = s[2], s[3]
        arrastre = c * np.hypot(vx, vy)**(n - 1)
        return [vx, vy, -arrastre*vx, -g - arrastre*vy]
    solucion = solve_ivp(derivada, (0., t[-1]), estado, t_eval=t, method='DOP853', rtol=1e-10, atol=1e-12)
    if not solucion.success or solucion.y.shape[1] != len(t):
        raise ValueError('No se pudo integrar la trayectoria con estos parámetros.')
    return solucion.y


def _ajuste(t, x, y, sx, sy, g, n, p0, con_arrastre):
    """Mínimos cuadrados ponderados. Parámetros: x0, y0, vx0, vy0 y c (fijo en 0 si no hay arrastre)."""
    libres = 5 if con_arrastre else 4
    pesos_x = np.ones_like(t) if sx is None else 1/sx
    pesos_y = np.ones_like(t) if sy is None else 1/sy

    def residuos(p):
        c = p[4] if con_arrastre else 0.
        modelo = _trayectoria(p[:4], c, n, g, t)
        return np.concatenate([(modelo[0] - x)*pesos_x, (modelo[1] - y)*pesos_y])

    solucion = least_squares(residuos, p0[:libres], method='lm', x_scale='jac')
    if not solucion.success:
        raise ValueError('El ajuste con arrastre no convergió.')
    r = solucion.fun
    grados = 2*len(t) - libres
    cov = np.linalg.pinv(solucion.jac.T @ solucion.jac)
    absoluto = sx is not None and sy is not None
    if not absoluto:
        cov = cov * float(r @ r) / grados            # incertidumbre estimada a partir de los residuos
    p = np.append(solucion.x, 0.) if not con_arrastre else solucion.x
    if not con_arrastre:
        cov = np.pad(cov, ((0, 1), (0, 1)))
    return p, cov, float(r @ r), grados, absoluto


def ajustar_arrastre(t, x, y, sigma_x=None, sigma_y=None, g=G_REF, modelo='cuadratico'):
    """Ajusta la trayectoria con arrastre del aire y la compara con el modelo sin aire.

    Con sigma_x y sigma_y declaradas, las incertidumbres son absolutas (y se amplían por
    sqrt(chi2 reducido) si este supera 1, en 'factor_ampliacion'); sin ellas se estiman por los
    residuos. La g es la de referencia (fija): lo que se mide es el arrastre, no la gravedad.
    c = coeficiente de arrastre por unidad de masa: 1/m (cuadrático) o 1/s (lineal).
    """
    if modelo not in MODELOS:
        raise ValueError(f'Modelo de arrastre desconocido: {modelo!r}. Use {sorted(MODELOS)}.')
    n = MODELOS[modelo]
    t, x, y, sx, sy = _validar(t, x, y, sigma_x, sigma_y, g)
    ideal_x, ideal_y = ajustar_horizontal(t, x, sx), ajustar_vertical(t, y, sy)
    p0 = np.array([ideal_x['x0'], ideal_y['y0'], ideal_x['vx'], ideal_y['v0y'], 0.])
    p0[4] = 1e-4
    p, cov, chi2, grados, absoluto = _ajuste(t, x, y, sx, sy, g, n, p0, True)
    _, _, chi2_nulo, _, _ = _ajuste(t, x, y, sx, sy, g, n, p0, False)
    
    # Si los residuos son mayores que lo que declaran las sigma, estas están subestimadas: se amplían cov y errores.
    factor = 1.
    if absoluto and grados > 0:
        chi2_red = chi2 / grados
        if chi2_red > 1.:
            factor = float(np.sqrt(chi2_red))
            cov *= chi2_red

    errores = np.sqrt(np.maximum(np.diag(cov), 0))
    c, sigma_c = float(p[4]), float(errores[4])

    return {'modelo': modelo, 'g_usada': float(g), 'unidad_c': UNIDAD_C[modelo],
            'x0': float(p[0]), 'y0': float(p[1]), 'vx0': float(p[2]), 'vy0': float(p[3]),
            'sigma_x0': float(errores[0]), 'sigma_y0': float(errores[1]),
            'sigma_vx0': float(errores[2]), 'sigma_vy0': float(errores[3]),
            'c': c, 'sigma_c': sigma_c, 'z_c': c/sigma_c if sigma_c > 0 else None,
            'chi2': chi2, 'chi2_sin_arrastre': chi2_nulo, 'delta_chi2': chi2_nulo - chi2,
            'grados_libertad': grados, 'chi2_reducido': chi2/grados if absoluto else None,
            'incertidumbres_absolutas': absoluto, 'factor_ampliacion': factor,
            'cov': cov.tolist(), 't_final': float(t[-1]), 'n': n}


def _propagar(funcion, p, cov):
    """Valor e incertidumbre (lineal, derivadas numéricas centrales) de funcion(p)."""
    valor = float(funcion(p))
    gradiente = np.zeros(len(p))
    for i in range(len(p)):
        paso = 1e-6*max(abs(p[i]), 1e-3)
        arriba, abajo = np.array(p, float), np.array(p, float)
        arriba[i] += paso
        abajo[i] -= paso
        gradiente[i] = (funcion(arriba) - funcion(abajo)) / (2*paso)
    return valor, float(np.sqrt(max(gradiente @ np.asarray(cov) @ gradiente, 0.)))


def velocidad_terminal(ajuste):
    """Velocidad límite si hay arrastre positivo: sqrt(g/c) (cuadrático) o g/c (lineal). Si no, None."""
    c, sigma = ajuste['c'], ajuste['sigma_c']
    if c <= 0 or sigma <= 0:
        return None
    g, n = ajuste['g_usada'], ajuste['n']
    valor = np.sqrt(g/c) if n == 2 else g/c
    sigma_valor = valor * (0.5 if n == 2 else 1.) * sigma / c
    return {'valor_m_s': float(valor), 'sigma_m_s': float(sigma_valor)}


def balance_energia(ajuste, masa=None, sigma_escala_relativa=0., sigma_fps_relativa=0.):
    """Energía mecánica disipada por el arrastre ajustado, entre t = 0 y el último dato.

    Energía específica e = v²/2 + g·y (J/kg, con y = 0 en el origen elegido). La fracción se refiere a
    la energía disponible hasta el nivel final, v0²/2 + g·(y0 - y_final), que no depende del cero de y.
    """
    g, n, T = ajuste['g_usada'], ajuste['n'], ajuste['t_final']
    p = np.array([ajuste['x0'], ajuste['y0'], ajuste['vx0'], ajuste['vy0'], ajuste['c']])
    cov = np.asarray(ajuste['cov'])
    tt = np.array([0., T])

    def energias(q):
        s = _trayectoria(q[:4], q[4], n, g, tt)
        inicial = .5*(s[2, 0]**2 + s[3, 0]**2) + g*s[1, 0]
        final = .5*(s[2, 1]**2 + s[3, 1]**2) + g*s[1, 1]
        disponible = .5*(s[2, 0]**2 + s[3, 0]**2) + g*(s[1, 0] - s[1, 1])
        return inicial, final, disponible

    disipada, sigma_d = _propagar(lambda q: energias(q)[0] - energias(q)[1], p, cov)
    # NOTA: Como la covarianza ya viene escalada por el chi2 reducido en ajustar_arrastre,
    # no se debe multiplicar sigma_d nuevamente por el factor de ampliación.
    
    # La energía específica escala como L² y como FPS² (v² = (L·FPS)²).
    sigma_d = float(np.sqrt(sigma_d**2 + (2*disipada*sigma_escala_relativa)**2 + (2*disipada*sigma_fps_relativa)**2))
    inicial, final, disponible = energias(p)
    salida = {'energia_inicial_J_kg': float(inicial), 'energia_final_J_kg': float(final),
              'energia_disipada_J_kg': disipada, 'sigma_energia_disipada_J_kg': sigma_d,
              'energia_disponible_J_kg': float(disponible),
              'fraccion_disipada': disipada/disponible if disponible > 0 else None,
              'z_disipada': disipada/sigma_d if sigma_d > 0 else None}
    if masa is not None:
        salida.update(energia_disipada_J=disipada*masa, sigma_energia_disipada_J=sigma_d*masa)
    return salida


def fuerzas_netas(t, x, y, sigma_x=None, sigma_y=None, *, masa=None, sigma_masa=0., g=G_REF,
                  sigma_escala_relativa=0., sigma_fps_relativa=0.):
    """Segunda ley de Newton sin suponer modelo: aceleración libre ajustada a cada eje.

    La aceleración residual a - g·(-ŷ) es lo que NO explica la gravedad (arrastre, error de escala o
    de tiempo...). Con la masa se obtienen la fuerza neta, el peso y la fuerza residual en newtons.
    """
    t, x, y, sx, sy = _validar(t, x, y, sigma_x, sigma_y, g)
    ajuste_x, ajuste_y = ajustar_vertical(t, x, sx), ajustar_vertical(t, y, sy)   # parábola en cada eje
    ax, ay = -ajuste_x['g'], -ajuste_y['g']
    # Las aceleraciones medidas escalan como la longitud (L) y como FPS².
    relativa = np.hypot(sigma_escala_relativa, 2*sigma_fps_relativa)
    s_ax = float(np.hypot(ajuste_x['sigma_g'], ax*relativa))
    s_ay = float(np.hypot(ajuste_y['sigma_g'], ay*relativa))
    residual_y = ay + g
    salida = {'g_usada': float(g),
              'ax_m_s2': float(ax), 'sigma_ax_m_s2': s_ax, 'ay_m_s2': float(ay), 'sigma_ay_m_s2': s_ay,
              'aceleracion_residual_x_m_s2': float(ax), 'aceleracion_residual_y_m_s2': float(residual_y),
              'z_residual_x': float(ax/s_ax) if s_ax > 0 else None,
              'z_residual_y': float(residual_y/s_ay) if s_ay > 0 else None}
    if masa is not None:
        if not np.isfinite(masa) or masa <= 0 or not np.isfinite(sigma_masa) or sigma_masa < 0:
            raise ValueError('La masa debe ser positiva y su incertidumbre, no negativa.')
        def fuerza(a, s_a):
            return float(masa*a), float(np.hypot(masa*s_a, a*sigma_masa))
        salida['masa_kg'] = float(masa)
        salida['fuerza_neta_N'] = {'x': fuerza(ax, s_ax)[0], 'y': fuerza(ay, s_ay)[0],
                                   'sigma_x': fuerza(ax, s_ax)[1], 'sigma_y': fuerza(ay, s_ay)[1]}
        salida['peso_N'] = float(masa*g)
        salida['fuerza_residual_N'] = {'x': fuerza(ax, s_ax)[0], 'y': fuerza(residual_y, s_ay)[0],
                                       'sigma_x': fuerza(ax, s_ax)[1], 'sigma_y': fuerza(residual_y, s_ay)[1]}
    return salida

def _efecto_sistematico_energia(t, x, y, sigma_x, sigma_y, g, modelo, base, s_escala, s_fps):
    """Cuánto cambia la energía disipada si la escala o los FPS estuvieran mal por su incertidumbre.

    Se vuelven a ajustar los datos con la escala (o el tiempo) corregidos y se compara con el
    resultado base. Reemplaza a la aproximación 2·disipada·sigma, que da ~0 cuando la
    disipación medida es ~0 aunque el error de escala o de FPS sea importante.
    """
    t, x, y = (np.asarray(v, dtype=float) for v in (t, x, y))
    efectos = []
    for s_rel, (tt, xx, yy) in ((s_escala, (t, x*(1+s_escala), y*(1+s_escala))),
                                (s_fps, (t/(1+s_fps), x, y))):
        if s_rel:
            ajuste = ajustar_arrastre(tt, xx, yy, sigma_x, sigma_y, g, modelo)
            efectos.append(balance_energia(ajuste)['energia_disipada_J_kg'] - base)
    return float(np.sqrt(sum(e*e for e in efectos)))


def analizar_dinamica(t, x, y, sigma_x=None, sigma_y=None, *, masa=None, sigma_masa=0., g=G_REF,
                      sigma_escala_relativa=0., sigma_fps_relativa=0.):
    """Análisis dinámico completo. Devuelve un diccionario serializable (sin arrays)."""
    informe = {'g_usada': float(g), 'masa_kg': None if masa is None else float(masa), 'interpretacion': []}
    notas = informe['interpretacion']
    informe['fuerzas'] = fuerzas_netas(t, x, y, sigma_x, sigma_y, masa=masa, sigma_masa=sigma_masa, g=g,
                                       sigma_escala_relativa=sigma_escala_relativa,
                                       sigma_fps_relativa=sigma_fps_relativa)
    f = informe['fuerzas']
    for eje, z in (('horizontal', f['z_residual_x']), ('vertical', f['z_residual_y'])):
        if z is None:
            continue
        if abs(z) > UMBRAL_Z:
            notas.append(f'La aceleración {eje} difiere de lo que explica solo la gravedad (z = {z:.1f}): '
                         'puede deberse al aire, pero también a escala, perspectiva o tiempo mal calibrados.')
        else:
            notas.append(f'La aceleración {eje} es compatible con la de un movimiento solo bajo gravedad (z = {z:.1f}).')

    ajustes = {}
    for modelo in MODELOS:
        try:
            ajuste = ajustar_arrastre(t, x, y, sigma_x, sigma_y, g, modelo)
        except ValueError as exc:
            notas.append(f'No se pudo ajustar el modelo de arrastre {modelo}: {exc}')
            continue

        # Incertidumbre total: estadística (ya ampliada en ajustar_arrastre) más la sistemática.
        sigma_total = ajuste['sigma_c']
        sistematica = sigma_escala_relativa if ajuste['n'] == 2 else sigma_fps_relativa
        sigma_total = float(np.hypot(sigma_total, ajuste['c']*sistematica))
        ajuste['sigma_c_total'] = float(sigma_total)
        ajuste['z_c_total'] = ajuste['c']/sigma_total if sigma_total > 0 else None
        z = ajuste['z_c_total']
        ajuste['veredicto'] = ('sin_datos' if z is None else 'indicio_de_arrastre' if z > UMBRAL_Z
                               else 'valor_no_fisico' if z < -UMBRAL_Z else 'compatible_con_cero')
        ajuste['velocidad_terminal'] = velocidad_terminal(ajuste)
        ajustes[modelo] = ajuste
    informe['arrastre'] = {m: {k: v for k, v in a.items() if k != 'cov'} for m, a in ajustes.items()}

    con_indicio = {m: a for m, a in ajustes.items() if a['veredicto'] == 'indicio_de_arrastre'}
    no_fisicos = {m: a for m, a in ajustes.items() if a['veredicto'] == 'valor_no_fisico'}
    referencia = None
    if con_indicio:
        elegido = min(con_indicio, key=lambda m: con_indicio[m]['chi2'])
        a = referencia = ajustes[elegido]
        informe['modelo_preferido'] = elegido
        notas.append(f"Indicio de arrastre ({elegido}): c = {a['c']:.3g} ± {a['sigma_c_total']:.2g} {a['unidad_c']} "
                     f"(z = {a['z_c_total']:.1f}). Es un indicio, no una demostración: revise escala, perspectiva y FPS.")
    else:
        informe['modelo_preferido'] = 'ninguno'
        referencia = ajustes.get('cuadratico') or next(iter(ajustes.values()), None)
        if no_fisicos:
            a = next(iter(no_fisicos.values()))
            notas.append(f"El coeficiente de arrastre sale NEGATIVO (c = {a['c']:.3g} {a['unidad_c']}, "
                         f"z = {a['z_c_total']:.1f}): el objeto se acelera más de lo que permite g = {g:g}. "
                         "No es resistencia del aire: apunta a un error sistemático en la escala, los FPS, la "
                         "perspectiva o el valor de g usado.")
        elif ajustes:
            notas.append('Sin indicios de arrastre: c es compatible con cero con las incertidumbres declaradas.')
    if referencia is not None:
        # Energía: la incertidumbre estadística sale de balance_energia; la sistemática (escala y FPS),
        # de volver a ajustar los datos con la escala o el tiempo corregidos.
        energia = balance_energia(referencia, masa)
        sist = 0.
        if sigma_escala_relativa or sigma_fps_relativa:
            try:
                sist = _efecto_sistematico_energia(t, x, y, sigma_x, sigma_y, g, referencia['modelo'],
                                                   energia['energia_disipada_J_kg'],
                                                   sigma_escala_relativa, sigma_fps_relativa)
            except ValueError as exc:
                notas.append(f'No se pudo estimar el efecto de escala y FPS sobre la energía: {exc}')
        sigma_d = float(np.hypot(energia['sigma_energia_disipada_J_kg'], sist))
        energia['sigma_sistematica_J_kg'] = sist
        energia['sigma_energia_disipada_J_kg'] = sigma_d
        energia['z_disipada'] = energia['energia_disipada_J_kg']/sigma_d if sigma_d > 0 else None
        if masa is not None:
            energia['sigma_energia_disipada_J'] = sigma_d*masa
        informe['energia'] = energia
        z_e = energia['z_disipada']
        if z_e is not None and z_e < -UMBRAL_Z:
            notas.append('El balance de energía da una energía disipada NEGATIVA: la energía mecánica "aumenta", '
                         'lo cual no es físico. Es otra señal de error sistemático.')
        elif informe['modelo_preferido'] == 'ninguno' and z_e is not None and abs(z_e) <= UMBRAL_Z:
            notas.append('La energía disipada es compatible con cero.')
    return informe


def resumen_dinamica(informe):
    """Líneas de texto para el resumen del análisis (el contenido ya está interpretado y con cautelas)."""
    f = informe['fuerzas']
    lineas = ['DINÁMICA (por unidad de masa; con la masa, también en newtons y joules)',
              f"Aceleración libre: ax = {f['ax_m_s2']:.3g} +/- {f['sigma_ax_m_s2']:.2g} m/s²; "
              f"ay = {f['ay_m_s2']:.4g} +/- {f['sigma_ay_m_s2']:.2g} m/s²",
              f"Aceleración no gravitatoria: x = {f['aceleracion_residual_x_m_s2']:.3g} m/s²; "
              f"y = {f['aceleracion_residual_y_m_s2']:.3g} m/s² (g de referencia = {f['g_usada']:g})"]
    if 'fuerza_neta_N' in f:
        n, r = f['fuerza_neta_N'], f['fuerza_residual_N']
        lineas += [f"Masa = {f['masa_kg']:g} kg; peso = {f['peso_N']:.4g} N",
                   f"Fuerza neta: Fx = {n['x']:.3g} +/- {n['sigma_x']:.2g} N; Fy = {n['y']:.4g} +/- {n['sigma_y']:.2g} N",
                   f"Fuerza no gravitatoria: Fx = {r['x']:.3g} +/- {r['sigma_x']:.2g} N; "
                   f"Fy = {r['y']:.3g} +/- {r['sigma_y']:.2g} N"]
    for modelo, a in informe.get('arrastre', {}).items():
        lineas.append(f"Arrastre {modelo}: c = {a['c']:.3g} +/- {a['sigma_c_total']:.2g} {a['unidad_c']} "
                      f"(z = {a['z_c_total']:.1f}; {a['veredicto'].replace('_', ' ')})")
    e = informe.get('energia')
    if e:
        linea = (f"Energía mecánica disipada: {e['energia_disipada_J_kg']:.3g} +/- "
                 f"{e['sigma_energia_disipada_J_kg']:.2g} J/kg")
        if 'energia_disipada_J' in e:
            linea += f" = {e['energia_disipada_J']:.3g} +/- {e['sigma_energia_disipada_J']:.2g} J"
        lineas.append(linea)
    lineas.extend('Observación (dinámica): ' + nota for nota in informe['interpretacion'])
    return lineas
