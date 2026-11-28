import json
import os
import sys
import pandas as pd

# Permitir importar el script desde la raíz del repositorio
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from EA2_Cabana_Marian_Ruiz_Santiago_Version_Python import limpiar_precio


def test_limpiar_precio_valido():
    assert limpiar_precio("$ 2.618.000") == 2618000
    assert limpiar_precio("$1.799.955") == 1799955


def test_limpiar_precio_no_valido():
    assert limpiar_precio("No aplica") is None
    assert limpiar_precio("Consultar") is None
    assert limpiar_precio("") is None


def test_csv_generado_y_columnas():
    ruta_csv = "portatiles_exito_doble_precio.csv"
    assert os.path.exists(ruta_csv), "El archivo CSV no fue generado."

    df = pd.read_csv(ruta_csv, sep=";")
    assert len(df) > 0, "El CSV está vacío."

    columnas_esperadas = {
        "Marca",
        "Computador",
        "Precio (Otros medios)",
        "Precio (Tarjeta Aliada)",
        "Descuento",
        "Ubicación",
    }
    assert columnas_esperadas.issubset(set(df.columns))


def test_json_web_valido():
    ruta_json = os.path.join("public", "data.json")
    assert os.path.exists(ruta_json), "El archivo public/data.json no fue generado."

    with open(ruta_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["total_productos"] > 0
    assert len(data["productos"]) == data["total_productos"]
    assert "ultima_actualizacion" in data