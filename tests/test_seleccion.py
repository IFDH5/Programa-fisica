"""Selección coherente del video, modelo y carpeta de resultados."""
import unittest
from pathlib import Path
from unittest.mock import patch

from main import crear_parser, ejecutar, preparar_experimento


class SeleccionTests(unittest.TestCase):
    def test_selector_basket_no_usa_perfil_caida(self):
        args = crear_parser().parse_args([])
        with patch("main.seleccionar_experimento", return_value="oblicuo"):
            self.assertTrue(preparar_experimento(args))
        self.assertEqual(Path(args.video).name, "tiro_oblicuo.mp4")
        self.assertEqual(args.tipo, "oblicuo")
        self.assertEqual(args.metodo, "auto")
        self.assertEqual(args.salida, Path("resultados/tiro_oblicuo"))

    def test_ruta_reconocida_y_salidas_separadas(self):
        caida = crear_parser().parse_args(["--tipo", "caida", "--no-mostrar"])
        basket = crear_parser().parse_args(["tiro_oblicuo.mp4", "--no-mostrar"])
        with patch("main.seleccionar_experimento") as selector:
            preparar_experimento(caida)
            preparar_experimento(basket)
            selector.assert_not_called()
        self.assertEqual(caida.metodo, "auto")
        self.assertEqual(basket.tipo, "oblicuo")
        self.assertNotEqual(caida.salida, basket.salida)

    def test_rechaza_tipo_cruzado(self):
        args = crear_parser().parse_args(["tiro_oblicuo.mp4", "--tipo", "caida"])
        with self.assertRaisesRegex(ValueError, "no corresponde"):
            preparar_experimento(args)

    def test_cancelar_no_inicia_medicion(self):
        args = crear_parser().parse_args([])
        with patch("main.seleccionar_experimento", return_value=None), \
                patch("main.obtener_metadatos") as leer:
            self.assertIsNone(ejecutar(args))
            leer.assert_not_called()

    def test_sin_ventanas_requiere_eleccion(self):
        args = crear_parser().parse_args(["--no-mostrar"])
        with patch("main.seleccionar_experimento") as selector:
            with self.assertRaisesRegex(ValueError, "Indique --tipo"):
                preparar_experimento(args)
            selector.assert_not_called()


if __name__ == "__main__":
    unittest.main()
