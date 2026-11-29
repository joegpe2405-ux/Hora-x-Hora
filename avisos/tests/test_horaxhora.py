"""Reporte de Hora x Hora a DingTalk: la hora por línea, el acumulado del día y su minuto de envío propio."""
from datetime import date, datetime, timedelta

import pytest
from django.utils import timezone

from avisos import dingtalk, programador
from avisos.models import EnvioDingTalk, RobotDingTalk
from avisos.tests.test_dingtalk import SECRETO, WEBHOOK
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.models import DefectoHora, HojaTurno, ParoHora, RegistroHora

pytestmark = pytest.mark.django_db
DIA = date(2026, 11, 24)


def local(*a):
    return timezone.make_aware(datetime(*a))


@pytest.fixture
def capturas(lin2, lin3, defectos, categorias):
    """LIN2 capturó todas sus horas del turno 1 hasta las 12:00 (la de 11–12 bajo meta con paro); LIN3 no
    capturó la de 11–12."""
    hasta = local(2026, 11, 24, 12)
    for linea in (lin2, lin3):
        hoja = obtener_o_generar_hoja(linea, DIA, 1)
        for r in hoja.registros.all():
            if r.fin_dt > hasta:
                continue
            if linea == lin3 and r.fin_dt == hasta:
                continue
            ultima = r.fin_dt == hasta
            r.real = r.meta - 10 if ultima else r.meta
            r.problema = "Falta de material   en estación 3" if ultima else ""
            r.save()
            if ultima:
                ParoHora.objects.create(registro=r, categoria=next(iter(categorias.values())), minutos=12)
                DefectoHora.objects.create(registro=r, tipo=next(iter(defectos.values())), cantidad=3)
    return hasta


def _texto(barras=False, momento=None):
    r = RobotDingTalk(inicio_del_dia=0, barras_texto=barras)
    return programador.armar(r, "horaxhora", timezone.localtime(momento or local(2026, 11, 24, 12, 25)))


def test_reporte_de_la_hora_y_del_dia(capturas):
    rep = _texto()
    t = rep.texto
    print(t)
    assert rep.titulo == "Hora x Hora 11:00 a 12:00" and rep.hubo_movimiento
    reg = RegistroHora.objects.get(hoja__linea__codigo="LIN2", hoja__fecha=DIA, problema__gt="")
    assert f"- ⚠️ LIN2: {reg.real} / {reg.meta} (" in t
    assert "NG 3 · paro 12 min · Falta de material en estación 3" in t       # espacios de más se limpian
    assert "- ⏳ LIN3: sin capturar" in t
    assert "**Hoy desde las 00:00**" in t and "- Total: " in t and "- Por línea: LIN2 " in t
    assert "- Paros principales: " in t and "12 min" in t and "- Defectos principales: " in t
    assert "- ⏳ 1 hora(s) sin capturar" in t


def test_barras_de_avance(capturas):
    t = _texto(barras=True).texto
    assert "**Avance contra la meta** (🟩 hecho · ⬜ falta)" in t and "- Por línea:" not in t
    assert "- 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% · LIN3" in t     # capturó todo lo anterior a la meta
    assert "🟩🟩🟩🟩🟩🟩🟩🟩🟩⬜" in t and "· LIN2" in t   # LIN2 quedó un poco abajo: no se llena


def test_sin_produccion_y_sin_hojas(lin2):
    rep = _texto()
    assert not rep.hubo_movimiento and "- Sin horas programadas" in rep.texto
    hoja = obtener_o_generar_hoja(lin2, DIA, 1)
    HojaTurno.objects.filter(pk=hoja.pk).update(estado=HojaTurno.Estado.SIN_PRODUCCION)
    assert "LIN2" not in _texto().texto


def test_cada_reporte_sale_a_su_minuto(capturas, monkeypatch):
    RobotDingTalk.objects.create(nombre="Planta", webhook=WEBHOOK, secreto=SECRETO, minuto=5,
                                 reporte_horaxhora=True, minuto_horaxhora=25)
    titulos = []
    monkeypatch.setattr(dingtalk, "enviar_markdown", lambda w, s, titulo, texto, p: titulos.append(titulo) or "ok")
    programador.revisar(local(2026, 11, 24, 12, 6))
    assert titulos == ["Desensamble 11:00 a 12:00"]
    programador.revisar(local(2026, 11, 24, 12, 26))
    programador.revisar(local(2026, 11, 24, 12, 27))
    assert titulos == ["Desensamble 11:00 a 12:00", "Hora x Hora 11:00 a 12:00"]
    assert set(EnvioDingTalk.objects.values_list("reporte", flat=True)) == {"desensamble", "horaxhora"}


def test_prueba_manda_los_dos(monkeypatch, lin2):
    robot = RobotDingTalk.objects.create(nombre="Planta", webhook=WEBHOOK, secreto=SECRETO, reporte_horaxhora=True)
    titulos = []
    monkeypatch.setattr(dingtalk, "enviar_markdown", lambda w, s, titulo, texto, p: titulos.append(titulo) or "ok")
    ok, _ = programador.prueba(robot)
    assert ok and [t.split(" ")[2] for t in titulos] == ["Desensamble", "Hora"]
    assert EnvioDingTalk.objects.filter(reporte="prueba").count() == 2
