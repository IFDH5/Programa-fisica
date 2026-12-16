"""Pruebas del seguimiento con imágenes controladas, no mediciones reales."""
import unittest
from unittest.mock import patch

import numpy as np

from deteccion import procesar_video_opencv
from main import crear_parser
from video import resolver_fps


class SeguimientoTests(unittest.TestCase):
    def seguir(self, cuadros):
        with patch("deteccion._intervalo", return_value=10+len(cuadros)-1), \
                patch("deteccion.leer_fotograma", return_value=cuadros[0]), \
                patch("deteccion.cv2.VideoCapture") as captura:
            captura.return_value.read.side_effect = [(True, c.copy()) for c in cuadros]
            datos = procesar_video_opencv("prueba.mp4", inicio=10,
                                          roi=(30, 20, 16, 16), mostrar=False)
            captura.return_value.release.assert_called_once()
            return datos

    def imagenes(self):
        textura = np.random.default_rng(7).integers(30, 255, (16, 16, 3), dtype=np.uint8)
        cuadros = []
        for i in range(20):
            imagen = np.zeros((260, 260, 3), dtype=np.uint8)
            y = 20 + i*i//3
            imagen[y:y+16, 30:46] = textura
            cuadros.append(imagen)
        return cuadros

    def test_posiciones_y_numeracion_original(self):
        cuadros = self.imagenes()
        # El intervalo simulado empieza en 10 y contiene todos los cuadros.
        with patch("deteccion._intervalo", return_value=29), \
                patch("deteccion.leer_fotograma", return_value=cuadros[0]), \
                patch("deteccion.cv2.VideoCapture") as captura:
            captura.return_value.read.side_effect = [(True, c) for c in cuadros]
            datos = procesar_video_opencv("prueba.mp4", inicio=10,
                                          roi=(30, 20, 16, 16), mostrar=False)
        self.assertEqual(len(datos), 20)
        for i, dato in enumerate(datos):
            self.assertEqual(dato["fotograma"], 10+i)
            self.assertEqual(dato["x"], 38)
            self.assertEqual(dato["y"], 28+i*i//3)

    def test_detiene_si_desaparece(self):
        cuadros = self.imagenes()
        cuadros[2][:] = 0
        datos = self.seguir(cuadros)
        self.assertEqual(len(datos), 2)

    def test_main_predeterminado(self):
        args = crear_parser().parse_args([])
        self.assertEqual(args.metodo, "auto")
        self.assertTrue(args.mostrar)
        self.assertFalse(crear_parser().parse_args(["--no-mostrar"]).mostrar)

    def test_camara_lenta_tiempo_fisico(self):
        self.assertEqual(resolver_fps(30, factor_lento=8), 240)
        self.assertEqual(resolver_fps(30, fps_fisicos=120), 120)
        self.assertEqual(resolver_fps(30, factor_lento=1), 30)
        for opciones in ({}, {"factor_lento": 0}, {"factor_lento": float("nan")},
                         {"fps_fisicos": -1}, {"fps_fisicos": 120, "factor_lento": 4}):
            with self.assertRaises(ValueError):
                resolver_fps(30, interactivo=False, **opciones)

    def test_aceleracion_cambia_con_cuadrado_del_factor(self):
        from cinematica import ajustar_vertical
        cuadros = np.arange(30)
        posiciones = 3 - .5*9.81*(cuadros/120)**2
        lento = ajustar_vertical(cuadros/30, posiciones)
        real = ajustar_vertical(cuadros/resolver_fps(30, factor_lento=4), posiciones)
        self.assertAlmostEqual(real["g"], 9.81)
        self.assertAlmostEqual(real["g"], lento["g"]*16)


if __name__ == "__main__":
    unittest.main()
