"""Reportes filtrados por la planta del switch y comparativo entre plantas."""
from datetime import date
from decimal import Decimal

import pytest

from catalogo.models import Linea, Planta
from horaxhora.models import ObjetivoOEE
from catalogo.plantas import COOKIE
from horaxhora.captura import guardar_registro
from horaxhora.generacion import obtener_o_generar_hoja

DIA = date(2026, 11, 3)
RANGO = {"desde": "2026-11-03", "hasta": "2026-11-03"}


@pytest.fixture
def capturas(lin2, admin_user):
    """Una hora en LIN2 (Planta 1, real 300) y una en LIN5 (Planta 2, real 200)."""
    lin5 = Linea.objects.get(codigo="LIN5")
    for linea, real in ((lin2, 300), (lin5, 200)):
        hoja = obtener_o_generar_hoja(linea, DIA, 1)
        guardar_registro(hoja.registros.get(orden=2), admin_user, real, {}, {}, "")


def test_oee_filtra_por_planta(client, capturas):
    client.cookies[COOKIE] = "P1"
    assert client.get("/horaxhora/reportes/oee/", RANGO).context["total"].real == 300
    client.cookies[COOKIE] = "P2"
    assert client.get("/horaxhora/reportes/oee/", RANGO).context["total"].real == 200


def test_oee_con_todas_suma_ambas(client, capturas):
    assert client.get("/horaxhora/reportes/oee/", RANGO).context["total"].real == 500


def test_linea_de_otra_planta_da_vacio_sin_error(client, capturas):
    client.cookies[COOKIE] = "P1"
    r = client.get("/horaxhora/reportes/oee/", {**RANGO, "linea": "LIN5"})
    assert r.status_code == 200 and r.context["total"].real == 0


def test_filtro_de_lineas_solo_ofrece_las_de_la_planta(client, capturas):
    client.cookies[COOKIE] = "P2"
    codigos = [l.codigo for l in client.get("/horaxhora/reportes/oee/", RANGO).context["todas_lineas"]]
    assert codigos == ["LIN5"]


def test_comparativo_por_planta(client, capturas):
    r = client.get("/horaxhora/reportes/comparativo/", RANGO)
    assert [(g, i.real) for g, i in r.context["por_planta"]] == [("Planta 1", 300), ("Planta 2", 200)]
    assert "Por planta" in r.content.decode()


def test_excel_lleva_la_planta_en_el_nombre(client, capturas):
    client.cookies[COOKIE] = "P2"
    r = client.get("/horaxhora/reportes/oee/", {**RANGO, "formato": "xlsx"})
    assert "hora-x-hora-oee-P2-20261103_20261103.xlsx" in r["Content-Disposition"]


def test_objetivo_usa_el_de_la_planta(client, capturas):
    ObjetivoOEE.objects.create(anio=2026, mes=11, planta=Planta.objects.get(codigo="P2"), porcentaje=75)
    client.cookies[COOKIE] = "P2"
    assert client.get("/horaxhora/reportes/oee/", RANGO).context["objetivo"] == Decimal("0.75")
    client.cookies[COOKIE] = "P1"
    assert client.get("/horaxhora/reportes/oee/", RANGO).context["objetivo"] == Decimal("0.68")
