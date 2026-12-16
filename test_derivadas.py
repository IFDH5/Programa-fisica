"""Tests de calcular_velocidad y calcular_aceleracion (cinematica.py).

Se puede correr con:  pytest test_derivadas.py   o   python test_derivadas.py
"""
import numpy as np

from cinematica import calcular_velocidad, calcular_aceleracion

G = 9.81
Y0, V0 = 1.5, 4.0


def _tiro(fps=30, duracion=1.0):
    t = np.arange(0, duracion, 1/fps)
    return t, Y0 + V0*t - 0.5*G*t**2


def test_velocidad_exacta_sin_ruido():
    t, y = _tiro()
    assert np.allclose(calcular_velocidad(t, y), V0 - G*t, atol=1e-6)


def test_aceleracion_exacta_sin_ruido():
    t, y = _tiro()
    assert np.allclose(calcular_aceleracion(t, y), -G, atol=1e-6)


def test_aceleracion_con_ruido_es_razonable():
    t, y = _tiro()
    y_ruido = y + np.random.default_rng(1).normal(0, 0.005, len(t))   # 5 mm de ruido
    a = calcular_aceleracion(t, y_ruido)
    assert abs(a.mean() - (-G)) < 1.0      # promedio cerca de -9,81
    assert a.min() > -14 and a.max() < -5  # sin saltos enormes


def test_mejora_respecto_a_derivar_dos_veces():
    t, y = _tiro()
    y_ruido = y + np.random.default_rng(1).normal(0, 0.005, len(t))
    a_vieja = np.gradient(np.gradient(y_ruido, t, edge_order=2), t, edge_order=2)
    a_nueva = calcular_aceleracion(t, y_ruido)
    assert np.std(a_nueva) < np.std(a_vieja)


def test_tiempos_no_uniformes_no_falla():
    t, y = _tiro()
    t, y = np.delete(t, [5, 6, 14]), np.delete(y, [5, 6, 14])   # cuadros perdidos
    assert calcular_velocidad(t, y).shape == t.shape
    assert calcular_aceleracion(t, y).shape == t.shape


def test_orden_menor_a_2_en_aceleracion():
    t, y = _tiro()
    try:
        calcular_aceleracion(t, y, orden=1)
    except ValueError:
        return
    raise AssertionError("Debía lanzar ValueError con orden < 2.")


def test_pocos_puntos():
    try:
        calcular_aceleracion([0, 1], [0, 1])
    except ValueError:
        return
    raise AssertionError("Debía lanzar ValueError con menos de 3 puntos.")


if __name__ == "__main__":
    pruebas = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for prueba in pruebas:
        prueba()
        print("OK ", prueba.__name__)
    print(f"{len(pruebas)} pruebas pasaron.")