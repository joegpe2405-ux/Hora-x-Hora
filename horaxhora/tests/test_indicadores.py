from datetime import date
from decimal import Decimal

import pytest

from horaxhora.captura import guardar_registro, marcar_sin_produccion
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.indicadores import (
    agrupar, calcular, pareto_defectos, pareto_paros, problemas, registros_filtrados,
)

DIA = date(2026, 11, 3)


@pytest.fixture
def ejemplo(lin2, lider, defectos, categorias):
    """Turno 2 del 3-Nov de la hoja física."""
    h = obtener_o_generar_hoja(lin2, DIA, 2)
    mop, mantto = defectos["MOP NG"].pk, categorias["Mantto"].pk
    datos = {8: (200, 3, 25, "Falta de energía; inicio 1:10"), 9: (350, 2, 0, ""), 10: (180, 3, 30, "Paro por banco en helio"),
             11: (263, 3, 0, ""), 12: (287, 1, 0, "")}
    for orden, (real, ng, paro, problema) in datos.items():
        guardar_registro(h.registros.get(orden=orden), lider, real=real, defectos={mop: ng},
                         paros={mantto: paro}, problema=problema)
    return h


def test_indicadores_hoja_ejemplo(ejemplo):
    regs = registros_filtrados(DIA, DIA, ["LIN2"], 2)
    i = calcular(regs)
    # Real = piezas buenas; NG aparte: total = 1280 + 12
    assert (i.real, i.ng, i.buenas, i.total) == (1280, 12, 1280, 1292)
    assert i.meta == 350 * 3 + 263 * 2
    assert i.eficiencia == Decimal("0.8122")  # 1280 / 1576
    assert (i.minutos_programados, i.minutos_paro) == (270, 55)
    assert i.disponibilidad == Decimal("0.7963")
    assert i.desempeno == Decimal("1.0293")  # total / capacidad (con la meta guardada de cada bloque)
    assert i.calidad == Decimal("0.9907")    # FTQ = 1280 / 1292


def test_paretos(ejemplo):
    regs = registros_filtrados(DIA, DIA)
    assert pareto_paros(regs)[0] == ("Mantto", 55)
    assert pareto_defectos(regs)[0] == ("MOP NG", 12)


def test_problemas_lista_textos(ejemplo):
    textos = [r.problema for r in problemas(registros_filtrados(DIA, DIA))]
    assert "Paro por banco en helio" in textos and len(textos) == 2


def test_sin_capturar_no_cuenta_como_faltante(ejemplo):
    i = calcular(registros_filtrados(DIA, DIA, ["LIN2"]))
    assert i.meta == 1576  # los bloques sin capturar no suman meta


def test_sin_produccion_excluida(lin2, lider, ejemplo):
    h1 = obtener_o_generar_hoja(lin2, DIA, 1)
    marcar_sin_produccion(h1, lider)
    assert calcular(registros_filtrados(DIA, DIA)).meta == 1576


def test_denominador_cero_da_none(db):
    i = calcular(registros_filtrados(DIA, DIA))
    assert i.eficiencia is None and i.calidad is None and i.real == 0


def test_agrupar_por_linea_y_turno(ejemplo):
    por_linea = dict(agrupar(registros_filtrados(DIA, DIA), "linea"))
    assert por_linea["LIN2"].real == 1280
    por_turno = dict(agrupar(registros_filtrados(DIA, DIA), "turno"))
    assert list(por_turno) == ["Turno 2"]


def test_agrupar_por_dia_usa_fecha_de_produccion(ejemplo):
    por_dia = dict(agrupar(registros_filtrados(DIA, DIA), "dia"))
    assert list(por_dia) == ["03/11/2026"]


def test_produccion_diaria(ejemplo):
    from horaxhora.indicadores import produccion_diaria
    p = produccion_diaria(registros_filtrados(DIA, DIA))
    assert p["real"] == 1280 and p["meta"] == 350 * 3 + 263 * 2
    assert p["num_dias"] == 1 and p["dias_cumplen"] == 0
    assert p["matriz"][DIA]["LIN2"]["real"] == 1280
    assert p["lineas"][0][1] == ["LIN2"]


def test_vista_produccion_y_excel(client, ejemplo):
    url = f"/horaxhora/reportes/produccion/?desde={DIA}&hasta={DIA}"
    r = client.get(url)
    assert r.status_code == 200 and "1,280" in r.content.decode()
    r = client.get(url + "&formato=xlsx")
    assert r.status_code == 200 and "spreadsheet" in r["Content-Type"]


def test_vista_produccion_sin_datos(client, db):
    assert client.get("/horaxhora/reportes/produccion/").status_code == 200
