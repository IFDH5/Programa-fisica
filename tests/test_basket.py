import unittest
from unittest.mock import patch

import cv2
import numpy as np

from basket import calcular_basket, detectar_pelota
from visualizacion import VistaEnVivo, componer_resultados, graficos_en_vivo


class BasketTests(unittest.TestCase):
    def setUp(self):
        self.perfil = {"diametro_supuesto_m": .24, "diametro_referencia_px": 48,
                       "radio_busqueda_px": 65, "hsv_inferior": [0, 65, 45],
                       "hsv_superior": [23, 230, 240]}
        self.datos = [{"fotograma": i, "x": 500-100*(i/30),
                       "y": 400-180*(i/30)+90*(i/30)**2} for i in range(25)]

    def test_tiempo_archivo_no_se_presenta_como_fisico(self):
        filas, informe = calcular_basket(self.datos, self.perfil, 30)
        self.assertIsNone(informe["fps_fisicos"])
        self.assertFalse(informe["tiempo_fisico_confirmado"])
        self.assertAlmostEqual(filas[-1]["tiempo_s"], .8)
        self.assertAlmostEqual(filas[-1]["vx_ajuste_m_s"], -.5)
        self.assertAlmostEqual(filas[-1]["ay_ajuste_m_s2"], -.9)
        rapidas, otro = calcular_basket(self.datos, self.perfil, 60, True)
        self.assertEqual(otro["fps_fisicos"], 60)
        self.assertAlmostEqual(rapidas[-1]["ay_ajuste_m_s2"], -3.6)
        self.assertNotIn("tiempo_s", self.datos[0])

    def test_fondo_estatico_y_ausencia_no_generan_deteccion(self):
        fondo = np.zeros((250, 250, 3), np.uint8)
        # Un distractor del mismo color ya presente en el fondo.
        cv2.circle(fondo, (165, 125), 20, (35, 100, 180), -1)
        imagen = fondo.copy()
        cv2.circle(imagen, (100, 125), 20, (35, 100, 180), -1)
        centro = detectar_pelota(imagen, fondo, np.array([125., 125.]), self.perfil)
        np.testing.assert_allclose(centro, [100, 125], atol=1)
        self.assertIsNone(detectar_pelota(fondo, fondo, np.array([125., 125.]), self.perfil))

    def test_panel_panoramico_y_graficos(self):
        filas, informe = calcular_basket(self.datos, self.perfil, 30)
        grafico = graficos_en_vivo(filas)
        panel = componer_resultados(np.zeros((1080, 1920, 3), np.uint8), 24, filas, informe, grafico)
        self.assertEqual(panel.shape, (850, 1900, 3))

    def test_vista_calcula_con_datos_actuales_y_cancela(self):
        calcular = lambda datos: calcular_basket(datos, self.perfil, 30)
        with patch("cv2.namedWindow"), patch("cv2.resizeWindow"), patch("cv2.imshow"), \
                patch("cv2.waitKey", return_value=27), patch("cv2.destroyAllWindows"):
            vista = VistaEnVivo(calcular, 30, "oblicuo")
            with self.assertRaisesRegex(ValueError, "cancelado"):
                vista(np.zeros((400, 600, 3), np.uint8), 5, self.datos[:6])
            vista.cerrar()


if __name__ == "__main__":
    unittest.main()
