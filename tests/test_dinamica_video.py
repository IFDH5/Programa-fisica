import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import cv2

from dinamica_video import agregar_dinamica, validar_parametros
from main import crear_parser, ejecutar
from visualizacion import componer_resultados
from automatico import cargar_perfil, medir_video, calcular_resultados
from basket import medir_basket, calcular_basket


class DinamicaVideoTests(unittest.TestCase):
    def trayectoria(self, signo, ax=0.):
        t = np.linspace(0, 1, 15)
        filas = [dict(fotograma=i, tiempo_s=float(s), x_m=2*s+.5*ax*s*s,
                      y_m=signo*(-3*s+4.905*s*s)) for i, s in enumerate(t)]
        informe = dict(eje_y="positivo hacia abajo" if signo == 1 else "positivo hacia arriba",
                       tiempo_fisico_confirmado=True)
        return filas, informe

    def test_newton_energia_trabajo_impulso_y_signos(self):
        for signo in (-1, 1):
            filas, informe = self.trayectoria(signo)
            agregar_dinamica(filas, informe, .6)
            inicial = filas[0]
            for f in filas:
                self.assertAlmostEqual(f["peso_N"], 5.886)
                self.assertAlmostEqual(f["fy_neta_N"], signo*5.886)
                self.assertAlmostEqual(f["fy_residual_N"], 0.)
                self.assertAlmostEqual(f["energia_mecanica_J"], inicial["energia_mecanica_J"])
                self.assertAlmostEqual(f["trabajo_neto_J"], f["energia_cinetica_J"]-inicial["energia_cinetica_J"])
                self.assertAlmostEqual(f["impulso_y_N_s"], f["fy_neta_N"]*f["tiempo_s"])
                self.assertAlmostEqual(f["potencia_neta_W"], f["fy_neta_N"]*f["vy_dinamica_m_s"])

    def test_no_impone_ax_cero_y_energia_residual(self):
        filas, informe = self.trayectoria(-1, ax=2.)
        agregar_dinamica(filas, informe, .5)
        self.assertAlmostEqual(filas[-1]["fx_neta_N"], 1.)
        self.assertAlmostEqual(filas[-1]["trabajo_residual_J"], 3.)
        self.assertAlmostEqual(filas[-1]["impulso_x_N_s"], 1.)

    def test_sin_reloj_o_masa_no_inventa_dinamica(self):
        for masa, reloj in [(None, True), (.6, False)]:
            filas, informe = self.trayectoria(-1)
            informe["tiempo_fisico_confirmado"] = reloj
            agregar_dinamica(filas, informe, masa)
            self.assertNotIn("fx_neta_N", filas[-1])
            self.assertNotIn("energia_cinetica_J", filas[-1])
            self.assertEqual(filas[-1]["peso_N"], None if masa is None else masa*9.81)

    def test_validacion_antes_de_abrir_video(self):
        for masa in (0., -1., float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                validar_parametros(masa, 9.81)
        args = crear_parser().parse_args(["--masa", "-1"])
        with patch("main.preparar_experimento") as abrir:
            with self.assertRaises(ValueError):
                ejecutar(args)
            abrir.assert_not_called()

    def test_magnitudes_por_kg_conservan_energia_y_trabajo(self):
        for signo in (-1, 1):
            filas, informe = self.trayectoria(signo)
            agregar_dinamica(filas, informe)
            self.assertIsNone(informe['dinamica_por_cuadro']['masa_kg'])
            for fila in filas:
                self.assertNotIn('fy_neta_N', fila)
                self.assertAlmostEqual(fila['fy_neta_N_kg'], signo*9.81)
                self.assertAlmostEqual(fila['energia_mecanica_J_kg'], filas[0]['energia_mecanica_J_kg'])
                self.assertAlmostEqual(fila['trabajo_neto_J_kg'],
                    fila['energia_cinetica_J_kg']-filas[0]['energia_cinetica_J_kg'])

    def test_exportacion_ambos_videos_con_masa(self):
        for tipo, fps in (("caida", None), ("oblicuo", None), ("oblicuo", 120)):
            with self.subTest(tipo=tipo, fps=fps), tempfile.TemporaryDirectory() as tmp:
                args = crear_parser().parse_args(["--tipo", tipo, "--masa", ".6",
                                                  "--no-mostrar", "--salida", tmp])
                args.fps = fps
                with contextlib.redirect_stdout(io.StringIO()):
                    informe = ejecutar(args)
                guardado = json.loads((Path(tmp)/"resultados.json").read_text(encoding="utf-8"))
                self.assertEqual(guardado["dinamica_por_cuadro"]["masa_kg"], .6)
                csv = (Path(tmp)/"mediciones.csv").read_text(encoding="utf-8")
                self.assertIn("peso_N", csv)
                if tipo == "caida" or fps is not None:
                    self.assertIn("energia_mecanica_J", csv)
                    self.assertIn("arrastre", informe["dinamica"])
                else:
                    self.assertNotIn("fx_neta_N", csv)
                    self.assertNotIn("dinamica", informe)
                # El informe completo debe entrar en una consulta local, sin exportar toda la serie.
                self.assertLess(len(json.dumps(guardado, ensure_ascii=False, indent=2)), 17500)

    def test_panel_con_fuerzas_en_ambos_videos(self):
        base = Path(__file__).resolve().parents[1]
        for tipo, nombre in (("caida", "caida_libre.mp4"), ("oblicuo", "tiro_oblicuo.mp4")):
            ruta = base/nombre
            perfil = cargar_perfil(ruta, tipo)
            if tipo == "caida":
                filas, informe = calcular_resultados(medir_video(ruta, perfil), perfil)
            else:
                filas, informe = calcular_basket(medir_basket(ruta, perfil), perfil, 120, True)
            agregar_dinamica(filas, informe, .6)
            cap = cv2.VideoCapture(str(ruta))
            try:
                fila = filas[len(filas)//2]
                cap.set(cv2.CAP_PROP_POS_FRAMES, fila["fotograma"])
                ok, imagen = cap.read()
                self.assertTrue(ok)
                with patch("cv2.putText", wraps=cv2.putText) as texto:
                    panel = componer_resultados(imagen, fila["fotograma"], filas, informe, None)
                    rotulos = [c.args[1] for c in texto.call_args_list]
                    self.assertTrue(any("Ec=" in s for s in rotulos))
                    self.assertTrue(any("RESULTANTE" in s for s in rotulos))
                    self.assertEqual(panel.shape[0], 850)
                    texto.reset_mock()
                    componer_resultados(imagen, informe["fin"]+1, filas, informe, None)
                    self.assertFalse(any("Ec=" in c.args[1] for c in texto.call_args_list))
            finally:
                cap.release()
