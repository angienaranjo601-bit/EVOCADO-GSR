"""Pruebas de regresión para el núcleo científico de EVOCADO GSR."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from evocado_gsr_app import SignalProcessor, __version__


class SignalProcessorTests(unittest.TestCase):
    def crear_procesador_sintetico(self):
        procesador = SignalProcessor()
        procesador.fs = 100
        n = 2000
        procesador.eda = (
            np.sin(np.linspace(0, 12, n)) + np.linspace(0, 0.2, n)
        )
        procesador.eda_raw = procesador.eda.copy()
        procesador.pulso = np.zeros(n)
        procesador.pulso_raw = procesador.pulso.copy()
        procesador.tiempo = np.arange(n) / procesador.fs
        procesador.picos_indices = np.array(
            [300, 500, 700, 900, 1100, 1300, 1500]
        )
        return procesador

    def test_conserva_primera_fila_con_valores_iguales(self):
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "entrada.csv"
            archivo.write_text("0,0\n1,2\n2,4\n", encoding="utf-8")
            procesador = SignalProcessor()
            ok, datos, _, _ = procesador.cargar_datos_preview(str(archivo))

        self.assertTrue(ok)
        self.assertEqual(datos.shape, (3, 2))
        np.testing.assert_array_equal(datos[0], [0.0, 0.0])

    def test_acepta_coma_decimal_con_punto_y_coma(self):
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "entrada.csv"
            archivo.write_text(
                "EDA;Pulso\n0,10;1,20\n0,20;1,40\n0,30;1,10\n",
                encoding="utf-8",
            )
            procesador = SignalProcessor()
            ok, datos, _, delimitador = procesador.cargar_datos_preview(str(archivo))
            cargado, _ = procesador.cargar_datos(
                str(archivo),
                delimiter=delimitador,
                skip_header=procesador.skip_header_biopac,
                col_eda=0,
                col_pulso=1,
            )

        self.assertTrue(ok)
        self.assertTrue(cargado)
        self.assertEqual(delimitador, ";")
        np.testing.assert_allclose(datos[:, 0], [0.1, 0.2, 0.3])

    def test_umbral_binario_es_adaptativo(self):
        procesador = SignalProcessor()
        procesador.fs = 100
        procesador.pulso = np.zeros(100)
        procesador.pulso[10:20] = 0.2
        procesador.pulso[50:60] = 0.2

        ok, _ = procesador.detectar_picos()

        self.assertTrue(ok)
        np.testing.assert_array_equal(procesador.picos_indices, [10, 50])

    def test_rechaza_pta_sin_ventanas_completas(self):
        procesador = SignalProcessor()
        procesador.fs = 100
        procesador.eda = np.arange(100, dtype=float)
        procesador.picos_indices = np.array([0, 99])

        ok, mensaje = procesador.calcular_pta(-500, 500, 100, "global")

        self.assertFalse(ok)
        self.assertIn("Ningún pico", mensaje)

    def test_cinco_metodos_pta(self):
        metodos = (
            "por_pico",
            "global",
            "por_ventana",
            "z_mediana_global",
            "z_mediana_por_pico",
        )
        for metodo in metodos:
            with self.subTest(metodo=metodo):
                procesador = self.crear_procesador_sintetico()
                ok, _ = procesador.calcular_pta(-300, 300, 100, metodo)
                self.assertTrue(ok)
                self.assertEqual(procesador.num_picos_validos, 7)
                self.assertTrue(np.all(np.isfinite(procesador.pta_promedio)))

    def test_exporta_metadatos_reproducibles(self):
        procesador = self.crear_procesador_sintetico()
        ok, _ = procesador.calcular_pta(-300, 300, 100, "global")
        self.assertTrue(ok)

        with tempfile.TemporaryDirectory() as carpeta:
            salida = Path(carpeta) / "resultado.xlsx"
            exportado, _ = procesador.exportar_excel(str(salida))
            info = pd.read_excel(salida, sheet_name="Info_Analisis")

        self.assertTrue(exportado)
        metadata = dict(zip(info["Parámetro"], info["Valor"]))
        self.assertEqual(str(metadata["Versión"]), __version__)
        self.assertEqual(metadata["Método de normalización Z"], "Z global")
        self.assertEqual(int(metadata["Ventanas PTA válidas"]), 7)

    def test_valida_nyquist(self):
        procesador = SignalProcessor()
        procesador.fs = 100
        senal = np.sin(np.linspace(0, 10, 1000))
        with self.assertRaises(ValueError):
            procesador.filtro_paso_bajo(senal, cutoff=50, order=4)

    def test_filtros_son_atomicos(self):
        procesador = SignalProcessor()
        procesador.fs = 100
        procesador.eda_raw = np.sin(np.linspace(0, 10, 1000))
        procesador.pulso_raw = np.cos(np.linspace(0, 10, 1000))
        procesador.eda = np.full(1000, 7.0)
        procesador.pulso = np.full(1000, 8.0)
        config_valida = {
            "tipo": "lowpass", "cutoff_low": 0.5, "cutoff_high": 5,
            "order": 4, "notch_freq": 60,
        }
        config_invalida = {
            "tipo": "highpass", "cutoff_low": 60, "cutoff_high": 5,
            "order": 4, "notch_freq": 60,
        }

        with self.assertRaises(ValueError):
            procesador.aplicar_filtros(config_valida, config_invalida)

        np.testing.assert_array_equal(procesador.eda, np.full(1000, 7.0))
        np.testing.assert_array_equal(procesador.pulso, np.full(1000, 8.0))


if __name__ == "__main__":
    unittest.main()
