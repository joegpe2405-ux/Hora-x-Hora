"""Los reportes no deben hacer una consulta por hora ni fallar con un año completo de datos."""
from datetime import date, time, timedelta

import pytest

from catalogo.models import Linea
from horaxhora.captura import guardar_registro
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.models import HojaTurno, RegistroHora
from horaxhora.indicadores import agrupar, calcular, pareto_defectos, pareto_paros, problemas, registros_filtrados

DIA = date(2026, 11, 3)


@pytest.fixture
def turno_con_faltantes(lin2, lider, defectos, categorias):
    """5 horas: 2 justificadas (paro + problema), 2 sin justificar, 1 que cumple."""
    h = obtener_o_generar_hoja(lin2, DIA, 2)
    mop, mantto = defectos["MOP NG"].pk, categorias["Mantto"].pk
    datos = {8: (200, 3, 25, "Falta de energía"), 9: (300, 2, 0, ""), 10: (180, 3, 30, "Banco en helio"),
             11: (100, 0, 10, ""), 12: (300, 1, 0, "")}
    for orden, (real, ng, paro, problema) in datos.items():
        guardar_registro(h.registros.get(orden=orden), lider, real=real, defectos={mop: ng},
                         paros={mantto: paro}, problema=problema)
    return h


def test_calcular_no_consulta_hora_por_hora(turno_con_faltantes, django_assert_max_num_queries):
    regs = registros_filtrados(DIA, DIA)
    with django_assert_max_num_queries(2):
        i = calcular(regs)
    assert i.sin_justificar == 2
    assert (i.real, i.ng, i.minutos_paro) == (1080, 9, 65)


def test_agrupar_y_problemas_no_consultan_hora_por_hora(turno_con_faltantes, django_assert_max_num_queries):
    regs = registros_filtrados(DIA, DIA)
    with django_assert_max_num_queries(2):
        grupos = agrupar(regs, "linea")
    assert grupos[0][1].sin_justificar == 2
    with django_assert_max_num_queries(2):
        lista = problemas(regs)
    assert [r.orden for r in lista] == [8, 9, 10, 11]  # con problema escrito o sin justificar


def test_reporte_de_un_anio_completo_no_falla(db):
    """Un año de todas las líneas son >32,766 horas: el límite de variables de SQLite."""
    lineas = list(Linea.objects.all())
    inicio = date(2025, 1, 1)
    hojas = HojaTurno.objects.bulk_create(
        HojaTurno(linea=l, fecha=inicio + timedelta(d), turno=t)
        for d in range(230) for l in lineas for t in (1, 2)
    )
    RegistroHora.objects.bulk_create(
        (RegistroHora(hoja=h, orden=o, hora_inicio=time(6), hora_fin=time(7), minutos=60, meta=350, real=350)
         for h in hojas for o in range(1, 13)),
        batch_size=2000,
    )
    regs = registros_filtrados(inicio, inicio + timedelta(229))
    i = calcular(regs)
    assert i.real == 350 * 12 * len(hojas) and len(hojas) * 12 > 32766
    assert len(agrupar(regs, "mes")) == 8
    assert list(problemas(regs)) == [] and pareto_paros(regs) == [] and pareto_defectos(regs) == []


def test_pagina_de_paros_muestra_las_mas_recientes_y_avisa(client, turno_con_faltantes, monkeypatch):
    from horaxhora import views_reportes as views
    monkeypatch.setattr(views, "LIMITE_LISTA", 2)
    html = client.get("/horaxhora/reportes/paros/?desde=2026-11-03&hasta=2026-11-03").content.decode()
    assert "Se muestran las 2 más recientes de 4" in html
    assert "Banco en helio" in html and "Falta de energía" not in html  # orden 10 sí, orden 8 no
    xlsx = client.get("/horaxhora/reportes/paros/?desde=2026-11-03&hasta=2026-11-03&formato=xlsx")
    from io import BytesIO
    from openpyxl import load_workbook
    assert load_workbook(BytesIO(xlsx.content)).active.max_row == 5  # encabezado + las 4 completas
