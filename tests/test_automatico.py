"""Calibración temporal/espacial y detección sin introducir una caída prefijada."""
import unittest

import cv2
import numpy as np

from automatico import calcular_resultados, detectar_disco
from visualizacion import componer_resultados


class AutomaticoTests(unittest.TestCase):
    def setUp(self):
        self.perfil = {
            "rotulos_fotograma": [0, 20, 40, 60],
            "rotulos_tiempo_s": [0, .1, .2, .3],
            "regla_y_px": [100, 1100], "regla_m": [0, 2],
            "origen_x_px": 250,
            "hsv_inferior": [3, 140, 100], "hsv_superior": [25, 255, 255]}

    def test_recupera_aceleracion_no_prefijada_y_cuadros_faltantes(self):
        cuadros = np.array([0, 2, 5, 8, 10, 14, 20, 25, 31, 40, 50, 60])
        tiempos = cuadros/200
        datos = [{"fotograma": int(n), "x": 250., "y": 100+(0.2+1.5*t+.5*7*t*t)/.002}
                 for n, t in zip(cuadros, tiempos)]
        filas, informe = calcular_resultados(datos, self.perfil)
        self.assertAlmostEqual(informe["fps_fisicos"], 200)
        self.assertAlmostEqual(informe["aceleracion_m_s2"], 7)
        self.assertAlmostEqual(informe["posicion_inicial_m"][1], .2)
        self.assertAlmostEqual(informe["velocidad_inicial_m_s"], 1.5)
        self.assertAlmostEqual(informe["velocidad_final_m_s"], 3.6)
        self.assertAlmostEqual(informe["distancia_recorrida_m"], 1.5*.3+.5*7*.3**2)
        self.assertAlmostEqual(filas[-1]["tiempo_s"], .3)
        _, override = calcular_resultados(datos, self.perfil, fps=100)
        self.assertAlmostEqual(override["aceleracion_m_s2"], 7/4)

    def test_detecta_objeto_y_rechaza_borde_y_salto(self):
        imagen = np.zeros((500, 500, 3), np.uint8)
        cv2.circle(imagen, (250, 200), 35, (0, 140, 255), -1)
        # Distractor azul más grande: no pertenece al objeto naranja.
        cv2.circle(imagen, (100, 350), 60, (255, 0, 0), -1)
        centro = detectar_disco(imagen, self.perfil)
        self.assertIsNotNone(centro)
        np.testing.assert_allclose(centro, [250, 200], atol=1)
        self.assertIsNone(detectar_disco(imagen, self.perfil, anterior=(30, 30)))
        borde = np.zeros_like(imagen)
        cv2.circle(borde, (250, 490), 35, (0, 140, 255), -1)
        self.assertIsNone(detectar_disco(borde, self.perfil))

    def test_panel_sin_medicion_no_inventa_posicion(self):
        datos = [{"fotograma": n, "x": 250., "y": 100+n*n} for n in range(10)]
        datos, informe = calcular_resultados(datos, self.perfil)
        panel = componer_resultados(np.zeros((500, 500, 3), np.uint8), 12, datos, informe, None)
        self.assertEqual(panel.shape, (850, 1750, 3))


if __name__ == "__main__":
    unittest.main()
