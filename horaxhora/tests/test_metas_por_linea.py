"""Metas por duración de bloque tomadas de las hojas físicas de LIN3 y LIN4 (docs/LIN3.jpeg, docs/LIN4.jpeg)."""
from datetime import date

import pytest

from horaxhora.metas import meta_de_linea
from catalogo.models import Linea
from horaxhora.generacion import obtener_o_generar_hoja

DIA = date(2026, 11, 3)


@pytest.mark.parametrize("codigo,metas", [
    ("LIN3", {60: 270, 45: 202, 30: 135}),
    ("LIN4", {60: 257, 45: 193, 30: 129}),
    ("LIN2", {60: 350, 45: 263, 30: 175}),  # sin cambios
])
def test_metas_por_duracion_como_en_la_hoja(db, codigo, metas):
    linea = Linea.objects.get(codigo=codigo)
    assert {m: meta_de_linea(linea, m) for m in metas} == metas


@pytest.mark.parametrize("codigo,total", [("LIN3", 2833), ("LIN4", 2700), ("LIN2", 3677)])
def test_total_del_turno_como_en_la_hoja(db, codigo, total):
    linea = Linea.objects.get(codigo=codigo)
    for turno in (1, 2):
        hoja = obtener_o_generar_hoja(linea, DIA, turno)
        assert sum(r.meta for r in hoja.registros.all()) == total


def test_ritmo_att_de_la_hoja(db):
    assert str(Linea.objects.get(codigo="LIN3").ritmo_att_seg) == "13.38"
    assert str(Linea.objects.get(codigo="LIN4").ritmo_att_seg) == "14.00"

