"""Regresiones de navegación del panel final para los dos videos."""
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from visualizacion import reproducir_analisis


class ReproduccionTests(unittest.TestCase):
    def test_arrastrar_atras_pausa_y_flechas_cambian_el_cuadro(self):
        for tipo, inicio, fin in [("caida", 3, 178), ("oblicuo", 390, 438)]:
            with self.subTest(tipo=tipo):
                cap = MagicMock()
                cap.isOpened.return_value = True
                cap.read.return_value = True, np.zeros((10, 10, 3), np.uint8)
                barra = {}
                mostrados = []
                eventos = iter(["arrastrar", -1, 2424832, 2555904, 32, -1, 27])

                def crear(nombre, ventana, posicion, maximo, callback):
                    self.assertEqual(maximo, fin-inicio)
                    barra["callback"] = callback
                    callback(posicion)  # OpenCV también notifica cambios programáticos.

                def esperar(_):
                    evento = next(eventos)
                    if evento == "arrastrar":
                        barra["callback"](2)
                        return -1
                    return evento

                def componer(imagen, numero, datos, informe, grafico):
                    mostrados.append(numero)
                    return imagen

                with patch("cv2.VideoCapture", return_value=cap), \
                        patch("cv2.imread", return_value=None), \
                        patch("cv2.namedWindow"), patch("cv2.resizeWindow"), \
                        patch("cv2.createTrackbar", side_effect=crear), \
                        patch("cv2.setTrackbarPos", side_effect=lambda n, v, p: barra["callback"](p)), \
                        patch("cv2.imshow"), patch("cv2.waitKeyEx", side_effect=esperar), \
                        patch("cv2.getWindowProperty", return_value=1), \
                        patch("cv2.destroyAllWindows"), \
                        patch("visualizacion.componer_resultados", side_effect=componer):
                    reproducir_analisis("video.mp4", [],
                                       dict(inicio=inicio, fin=fin, fps_reproduccion=30),
                                       "graficos.png", pausado=True)
                self.assertEqual(mostrados, [fin, inicio+2, inicio+2, inicio+1,
                                            inicio+2, inicio+2, inicio+3])
                cap.release.assert_called_once()


if __name__ == "__main__":
    unittest.main()
