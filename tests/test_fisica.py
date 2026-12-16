"""Regresiones físicas e integración con un video sintético de valores conocidos."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from types import SimpleNamespace, ModuleType

import cv2
import numpy as np

from calibracion import calibrar_video
from cinematica import (ajustar_horizontal, ajustar_vertical, calcular_velocidad,
                        filtrar, magnitudes_lanzamiento, evaluar_resistencia_aire)
from comparacion import comparar_gravedad
from main import analizar_datos, crear_parser, ejecutar
from video import obtener_metadatos
from deteccion import procesar_video_yolo


class FisicaTests(unittest.TestCase):
    def setUp(self):
        self.t = np.linspace(0, 1, 61)
        self.cal = {"origen_px": (100., 500.), "escala_m_por_px": .01,
                    "longitud_real_m": 1., "sigma_longitud_m": 0.,
                    "sigma_px": (1., 1.), "sigma_origen_px": (0., 0.),
                    "sigma_escala_relativa": .02}

    def trayectoria(self, vx=3., vy=4., altura=2., inicio=10):
        return [{"fotograma": inicio+i, "x": 100+(vx*t)/.01,
                 "y": 500-(altura+vy*t-.5*9.81*t*t)/.01} for i, t in enumerate(self.t)]

    def test_tiro_oblicuo_y_error_comun_escala(self):
        filas, resultado = analizar_datos(self.trayectoria(), self.cal, 60, 10, tipo="oblicuo")
        self.assertAlmostEqual(resultado["vertical"]["g"], 9.81, places=9)
        self.assertAlmostEqual(resultado["magnitudes"]["v0"], 5., places=9)
        self.assertAlmostEqual(resultado["magnitudes"]["angulo"], 53.130102354, places=7)
        self.assertGreaterEqual(resultado["vertical"]["sigma_g"], 9.81*.02)
        self.assertAlmostEqual(filas[0]["tiempo_s"], 0.)
        self.assertGreater(resultado["covarianza_conjunta"][1, 4], 0.)

    def test_caida_desde_reposo_con_cuadros_perdidos(self):
        datos = self.trayectoria(vx=0., vy=0., altura=10.)
        datos = [d for i, d in enumerate(datos) if i % 3 != 1]
        filas, resultado = analizar_datos(datos, self.cal, 60, 10)
        self.assertAlmostEqual(resultado["vertical"]["g"], 9.81, places=9)
        self.assertAlmostEqual(filas[1]["tiempo_s"], 2/60)
        self.assertTrue(resultado["comparacion"]["v0y_compatible_con_cero"])

    def test_alcance_hacia_izquierda(self):
        _, resultado = analizar_datos(self.trayectoria(vx=-3.), self.cal, 60, 10, tipo="oblicuo")
        m = resultado["magnitudes"]
        esperado = (4+np.sqrt(16+2*9.81*2))/9.81
        self.assertAlmostEqual(m["t_vuelo"], esperado)
        self.assertAlmostEqual(m["alcance"], 3*esperado)
        self.assertLess(m["desplazamiento_x"], 0)

    def test_desaceleracion_en_ambos_sentidos(self):
        for signo in (1, -1):
            x = signo*(5*self.t-self.t**2)
            resultado = evaluar_resistencia_aire(self.t, x, .001)
            self.assertTrue(resultado["hay_indicios"])

    def test_entradas_invalidas_y_series_cortas(self):
        with self.assertRaises(ValueError):
            calcular_velocidad([0, 0], [1, 2])
        with self.assertRaises(ValueError):
            ajustar_vertical(self.t, self.t**2, 0)
        with self.assertRaises(ValueError):
            analizar_datos(self.trayectoria(), self.cal, 0, 10)
        np.testing.assert_array_equal(filtrar([1, 2]), [1, 2])
        vert = ajustar_vertical(self.t, self.t**2, .01)
        hor = ajustar_horizontal(self.t, self.t, .01)
        with self.assertRaises(ValueError):
            magnitudes_lanzamiento(vert, hor)
        self.assertIsNone(comparar_gravedad(9.81, 0)["z"])

    def test_derivada_con_tiempos_irregulares(self):
        t = np.array([0., .1, .4, .8, 1.])
        np.testing.assert_allclose(calcular_velocidad(t, 2+3*t-4.905*t*t), 3-9.81*t, atol=1e-12)

    def test_calibracion_incertidumbre_proyectada(self):
        # Referencia horizontal: su longitud no depende, a primer orden, del error vertical.
        imagen = np.zeros((100, 100, 3), np.uint8)
        with patch("calibracion.Path.is_file", return_value=True), patch("calibracion.cv2.VideoCapture") as ctor:
            cap = ctor.return_value
            cap.isOpened.return_value = True
            cap.get.return_value = 10
            cap.read.return_value = (True, imagen)
            cal = calibrar_video("video.mp4", 1., (0, 0),
                                 puntos_referencia_px=[(0, 0), (100, 0)], sigma_px=(1, 20))
        self.assertAlmostEqual(cal["sigma_escala_relativa"], np.sqrt(2)/100)

    def test_seguimiento_no_cambia_id_si_cambia_orden_o_se_pierde(self):
        class Cajas(list):
            @property
            def id(self):
                return np.array([c.id.item() for c in self])

        def caja(identificador, x):
            return SimpleNamespace(id=np.array(identificador), cls=np.array(0),
                                   conf=np.array(.9), xyxy=np.array([[x, 0., x+10, 10.]]))

        modelo = MagicMock()
        modelo.track.side_effect = [[SimpleNamespace(boxes=Cajas(cajas))] for cajas in [
            [caja(7, 0), caja(9, 50)], [caja(9, 50), caja(7, 2)],
            [caja(9, 50)], [caja(7, 6)]]]
        modulo = ModuleType("ultralytics")
        modulo.YOLO = MagicMock(return_value=modelo)
        with patch.dict("sys.modules", {"ultralytics": modulo}), \
             patch("deteccion._intervalo", return_value=3), \
             patch("deteccion.leer_fotograma", return_value=np.zeros((64, 64, 3), np.uint8)), \
             patch("deteccion.cv2.VideoCapture") as ctor:
            ctor.return_value.read.return_value = (True, np.zeros((64, 64, 3), np.uint8))
            datos = procesar_video_yolo("video.mp4", punto_objeto=(5, 5))
        self.assertEqual([d["id"] for d in datos], [7, 7, 7])
        self.assertEqual([d["fotograma"] for d in datos], [0, 1, 3])
        self.assertEqual([d["x"] for d in datos], [5, 7, 11])

    def test_integracion_csv_video_y_archivos_salida(self):
        with tempfile.TemporaryDirectory() as directorio:
            carpeta = Path(directorio)
            video = carpeta / "prueba.avi"
            escritor = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 60., (64, 64))
            self.assertTrue(escritor.isOpened(), "Se requiere el codec MJPG para la prueba.")
            try:
                for _ in range(61):
                    escritor.write(np.zeros((64, 64, 3), np.uint8))
            finally:
                escritor.release()
            datos = carpeta / "datos.csv"
            with datos.open("w", newline="") as archivo:
                writer = csv.DictWriter(archivo, fieldnames=["fotograma", "x", "y"])
                writer.writeheader()
                # Trayectoria ideal dentro de la imagen, escala 1 m/px.
                writer.writerows({"fotograma": i, "x": 10+3*t,
                                  "y": 40-(10+4*t-4.905*t*t)} for i, t in enumerate(self.t))
            salida = carpeta / "salida"
            args = crear_parser().parse_args([str(video), "--inicio", "0", "--fin", "60",
                "--tipo", "oblicuo", "--datos-csv", str(datos), "--longitud", "10",
                "--referencia", "0", "0", "10", "0", "--origen", "10", "40",
                "--sigma-px", "0.001", "--salida", str(salida), "--factor-lento", "1", "--no-mostrar"])
            with contextlib.redirect_stdout(io.StringIO()):
                ejecutar(args)
            resultado = json.loads((salida / "resultados.json").read_text(encoding="utf-8"))
            self.assertAlmostEqual(resultado["vertical"]["g"], 9.81, places=8)
            for nombre in ("mediciones.csv", "resumen.txt", "graficos.png"):
                self.assertGreater((salida / nombre).stat().st_size, 0)
            self.assertEqual(obtener_metadatos(video)["fotogramas"], 61)
            # Reutiliza un informe real de main como referencia del otro grupo.
            args.grupo7_json = salida / "resultados.json"
            args.salida = carpeta / "comparado"
            with contextlib.redirect_stdout(io.StringIO()):
                ejecutar(args)
            comparado = json.loads((args.salida / "resultados.json").read_text(encoding="utf-8"))
            self.assertTrue(comparado["comparacion_grupo7"]["parametros"]["g"]["compatible"])
            self.assertIn("COMPARACIÓN CON GRUPO 7", (args.salida / "resumen.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
