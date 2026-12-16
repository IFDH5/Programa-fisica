"""Regresiones de entradas inválidas y ejecución sin interfaz."""
import unittest
from unittest.mock import patch

from main import crear_parser, ejecutar
from basket import calcular_basket


class CorreccionesTests(unittest.TestCase):
    def test_fps_invalido_no_inicia_medicion_ni_selector(self):
        for valor in ('0', '-5', 'nan', 'inf'):
            with self.subTest(fps=valor):
                args = crear_parser().parse_args(['--fps', valor])
                with patch('main.seleccionar_experimento') as selector, \
                     patch('automatico.ejecutar_automatico') as medir:
                    with self.assertRaisesRegex(ValueError, 'FPS'):
                        ejecutar(args)
                    selector.assert_not_called()
                    medir.assert_not_called()

    def test_fps_y_factor_no_se_combinan(self):
        args = crear_parser().parse_args(['--fps', '60', '--factor-lento', '2'])
        with self.assertRaisesRegex(ValueError, 'no ambos'):
            ejecutar(args)

    def test_intervalo_incompleto_se_rechaza_tambien_en_auto(self):
        args = crear_parser().parse_args(['--tipo', 'oblicuo', '--inicio', '400', '--no-mostrar'])
        with self.assertRaisesRegex(ValueError, 'juntos'):
            ejecutar(args)

    def test_sin_ventanas_exige_calibracion_completa(self):
        args = crear_parser().parse_args(['--tipo', 'caida', '--metodo', 'opencv', '--no-mostrar'])
        with patch('main.obtener_metadatos') as leer:
            with self.assertRaisesRegex(ValueError, '--referencia'):
                ejecutar(args)
            leer.assert_not_called()

    def test_sin_ventanas_no_solicita_roi(self):
        args = crear_parser().parse_args(['--tipo', 'caida', '--metodo', 'opencv', '--no-mostrar',
            '--inicio', '3', '--fin', '30', '--longitud', '1', '--referencia', '0', '0', '0', '100',
            '--origen', '0', '0', '--factor-lento', '1'])
        with patch('main.calibrar_video') as calibrar:
            with self.assertRaisesRegex(ValueError, '--roi'):
                ejecutar(args)
            calibrar.assert_not_called()

    def test_opencv_directo_sin_roi_no_abre_selector(self):
        from deteccion import procesar_video_opencv
        with patch('deteccion._intervalo', return_value=10), \
             patch('deteccion.leer_fotograma') as leer, patch('cv2.selectROI') as seleccionar:
            import numpy as np
            leer.return_value = np.zeros((100, 100, 3), dtype=np.uint8)
            with self.assertRaisesRegex(ValueError, 'ROI'):
                procesar_video_opencv('prueba.mp4', mostrar=False)
            seleccionar.assert_not_called()

    def test_comparacion_auto_no_se_ignora(self):
        args = crear_parser().parse_args(['--tipo', 'caida', '--no-mostrar', '--grupo7-json', 'grupo.json'])
        with self.assertRaisesRegex(ValueError, 'comparación'):
            ejecutar(args)

    def test_rapidez_difiere_de_componente_vertical(self):
        perfil = {'diametro_supuesto_m': .24, 'diametro_referencia_px': 48}
        # vx=3 m/s; vy inicial=4 m/s: rapidez inicial=5 m/s.
        datos = [{'fotograma': i, 'x': 100+600*(i/30),
                  'y': 500-(4*(i/30)-4.9*(i/30)**2)/.005} for i in range(20)]
        filas, informe = calcular_basket(datos, perfil, 30, True)
        self.assertAlmostEqual(informe['velocidad_inicial_m_s'], 4)
        self.assertAlmostEqual(informe['rapidez_inicial_m_s'], 5)
        self.assertAlmostEqual(filas[0]['rapidez_m_s'], 5)


if __name__ == '__main__':
    unittest.main()
