import io

import openpyxl
import pytest
from django.urls import reverse


@pytest.mark.parametrize("nombre", ["tablero", "oee", "paros", "defectos", "comparativo"])
def test_paginas_de_reportes_responden(client, db, nombre):
    assert client.get(reverse(f"reportes:{nombre}")).status_code == 200


def test_tablero_muestra_6_lineas(client, db):
    html = client.get(reverse("reportes:tablero")).content.decode()
    for codigo in ["LIN2", "LIN3", "LIN4", "EMP1", "EMP2", "EMP3"]:
        assert codigo in html


def test_export_xlsx(client, db):
    r = client.get(reverse("reportes:oee"), {"desde": "2026-11-03", "hasta": "2026-11-03", "formato": "xlsx"})
    assert r["Content-Type"].startswith("application/vnd.openxmlformats")
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    assert ws["A1"].value == "Grupo"


def test_filtro_fechas_invalidas_no_truena(client, db):
    r = client.get(reverse("reportes:oee"), {"desde": "basura", "hasta": "2026-13-45"})
    assert r.status_code == 200
