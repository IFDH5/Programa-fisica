import json
import unittest

from comparacion import (comparar_trayectorias, comparar_parametros_cinematicos,
                         comparar_con_grupo7)


def trayectoria(tiempos, clave="tiempo_s", error=.1):
    return [{clave: t, "x_m": 2*t, "y_m": 3*t,
             "sigma_x_m": error, "sigma_y_m": error} for t in tiempos]


class ComparacionTests(unittest.TestCase):
    def test_interpolacion_solo_en_intervalo_comun_y_alias_tiempo(self):
        resultado = comparar_trayectorias(trayectoria([-1, 0, .5, 1, 2]), trayectoria([0, 1], "t"))
        self.assertEqual(resultado["puntos_comparados"], 3)
        self.assertEqual(resultado["puntos_excluidos"], 2)
        self.assertEqual(resultado["rmse_x_m"], 0)
        self.assertTrue(resultado["compatibles"])

    def test_sin_incertidumbre_no_afirma_compatibilidad(self):
        for error in (0, None):
            resultado = comparar_trayectorias(trayectoria([0, 1], error=error), trayectoria([0, 1], error=error))
            self.assertIsNone(resultado["compatibles"])
            self.assertIsNone(resultado["z_x_medio"])
            json.dumps(resultado, allow_nan=False)
        comparacion = comparar_parametros_cinematicos({"g": 9}, {"g": 10})["g"]
        self.assertIsNone(comparacion["compatible"])
        self.assertEqual(comparacion["diferencia"], -1)
        self.assertEqual(comparacion["diferencia_absoluta"], 1)
        json.dumps(comparacion, allow_nan=False)

    def test_no_oculta_un_punto_incompatible_en_el_promedio(self):
        agente = trayectoria(range(20))
        grupo = trayectoria(range(20))
        agente[5]["x_m"] += 1
        resultado = comparar_trayectorias(agente, grupo)
        self.assertLess(resultado["z_x_medio"], 2)
        self.assertFalse(resultado["compatibles"])

    def test_validacion_de_datos(self):
        for datos in ([], trayectoria([0, 0]), trayectoria([1, 0]), trayectoria([0, float("nan")]),
                      trayectoria([0, 1], error=-1)):
            with self.assertRaises(ValueError):
                comparar_trayectorias(datos, trayectoria([0, 1]))
        with self.assertRaises(ValueError):
            comparar_trayectorias(trayectoria([2, 3]), trayectoria([0, 1]))
        with self.assertRaises(ValueError):
            comparar_parametros_cinematicos({"g": 9, "sigma_g": -1}, {"g": 9})

    def test_informe_main_y_formato_combinado(self):
        informe = {"vertical": {"g": 9.81, "sigma_g": .1},
                   "horizontal": {"vx": 3, "sigma_vx": .1}, "magnitudes": None}
        grupo = {"mediciones": trayectoria([0, 1]), "parametros": informe}
        resultado = comparar_con_grupo7(trayectoria([0, 1]), informe, grupo)
        self.assertTrue(resultado["parametros"]["g"]["compatible"])
        self.assertTrue(resultado["trayectoria"]["compatibles"])
        json.dumps(resultado, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
