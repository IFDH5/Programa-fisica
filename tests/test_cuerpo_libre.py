"""Regresiones físicas y de sincronización del DCL sobre los MP4 incluidos."""
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from automatico import cargar_perfil, medir_video, calcular_resultados
from basket import medir_basket, calcular_basket
from cuerpo_libre import dibujar_dcl, dibujar_panel_dcl
from visualizacion import componer_resultados

BASE = Path(__file__).resolve().parents[1]


class CuerpoLibreTests(unittest.TestCase):
    def test_componentes_respetan_ejes_y_solo_peso(self):
        for eje, esperado in [("positivo hacia arriba", "-5.886"), ("positivo hacia abajo", "+5.886")]:
            with patch("cv2.putText", wraps=cv2.putText) as texto:
                dibujar_panel_dcl(np.zeros((720, 1280, 3), np.uint8), {"peso_N": 5.886}, eje)
                rotulos = [c.args[1] for c in texto.call_args_list]
                self.assertTrue(any("Fy = Py = " + esperado in s for s in rotulos))
                self.assertIn("Sin contacto: normal = 0; mano = 0", rotulos)
                self.assertIn("Sin aire: arrastre = 0", rotulos)

    def test_peso_siempre_hacia_abajo_y_sigue_centro(self):
        imagen = np.zeros((480, 640, 3), np.uint8)
        for x, y, vy in [(100, 300, 2), (200, 100, 0), (300, 250, -2)]:
            with patch("cv2.arrowedLine", wraps=cv2.arrowedLine) as flecha:
                dibujar_dcl(imagen, {"x": x, "y": y, "vy_m_s": vy})
                origen, extremo = flecha.call_args.args[1:3]
                self.assertEqual(origen, (x, y))
                self.assertEqual(extremo[0], x)
                self.assertGreater(extremo[1], y)

    def test_videos_reales_informe_y_sin_deteccion_no_hay_flecha(self):
        for tipo, nombre in [("caida", "caida_libre.mp4"), ("oblicuo", "tiro_oblicuo.mp4")]:
            with self.subTest(tipo=tipo):
                ruta = BASE / nombre
                perfil = cargar_perfil(ruta, tipo)
                if tipo == "caida":
                    datos, informe = calcular_resultados(medir_video(ruta, perfil), perfil)
                else:
                    datos, informe = calcular_basket(medir_basket(ruta, perfil), perfil, 30)
                dcl = informe["diagrama_cuerpo_libre"]
                self.assertEqual(len(dcl["fuerzas"]), 1)
                self.assertIsNone(dcl["masa_kg"])
                self.assertEqual(dcl["ecuaciones"], "Fx = 0; Fy = -m*g" if tipo == "oblicuo" else "Fx = 0; Fy = m*g")
                cap = cv2.VideoCapture(str(ruta))
                try:
                    dato = datos[len(datos)//2]
                    cap.set(cv2.CAP_PROP_POS_FRAMES, dato["fotograma"])
                    ok, imagen = cap.read()
                    self.assertTrue(ok)
                    with patch("cv2.arrowedLine", wraps=cv2.arrowedLine) as flecha:
                        componer_resultados(imagen, dato["fotograma"], datos, informe, None)
                        self.assertEqual(flecha.call_args.args[1], (round(dato["x"]), round(dato["y"])))
                        flecha.reset_mock()
                        componer_resultados(imagen, informe["fin"]+1, datos, informe, None)
                        flecha.assert_not_called()
                finally:
                    cap.release()
