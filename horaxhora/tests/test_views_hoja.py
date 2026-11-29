from datetime import date

import pytest
from django.urls import reverse

from horaxhora.captura import guardar_registro
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.models import HojaTurno
from horaxhora.resumen import filas_hoja


@pytest.fixture
def hoja2(lin2, lider, defectos, categorias):
    """Turno 2 del 3-Nov de la hoja física (solo se capturó desde la 01:00)."""
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 2)
    mop, mantto = defectos["MOP NG"].pk, categorias["Mantto"].pk
    datos = {8: (200, 3, 25, "Inicio 1:10 am"), 9: (350, 2, 0, "OK"), 10: (180, 3, 30, "Paro por banco en helio"),
             11: (263, 3, 0, "OK"), 12: (287, 1, 0, "OK")}
    for orden, (real, ng, paro, problema) in datos.items():
        guardar_registro(h.registros.get(orden=orden), lider, real=real, defectos={mop: ng},
                         paros={mantto: paro}, problema=problema)
    return h


def test_acumulados_y_estados(hoja2):
    filas = filas_hoja(hoja2)
    f1, f2 = filas[7], filas[8]
    assert (f1["real_acum"], f2["real_acum"]) == (200, 550)
    assert f1["estado"] == "bajo" and f2["estado"] == "ok"
    assert filas[0]["estado"] == "sin_capturar" and filas[0]["real_acum"] == 0
    assert filas[-1]["meta_acum"] == 3677
    assert filas[-1]["real_acum"] == 1280
    assert filas[-1]["defectos_acum"]["MOP NG"] == 12
    assert f1["paros"]["Mantto"] == 25


def url_detalle(h):
    return reverse("hoja:detalle", args=[h.linea.codigo, h.fecha.isoformat(), h.turno])


def test_detalle_sin_sesion_pide_usuario_y_pin(anonimo, hoja2):
    r = anonimo.get(url_detalle(hoja2))
    assert r.status_code == 302 and r["Location"].startswith("/horaxhora/entrar/")


def test_lider_ve_la_hoja_de_su_linea_pero_no_la_de_otra(anonimo, hoja2, lider, lin3):
    anonimo.force_login(lider)
    assert anonimo.get(url_detalle(hoja2)).status_code == 200
    assert anonimo.get(reverse("hoja:detalle", args=["LIN3", "2026-11-03", 1])).status_code == 404


def test_detalle_visible_para_el_gerente(client, hoja2):
    r = client.get(url_detalle(hoja2))
    assert r.status_code == 200
    html = r.content.decode()
    assert "Paro por banco en helio" in html and "3677" in html


def test_detalle_genera_hoja_si_no_existe(client, lin2):
    r = client.get(reverse("hoja:detalle", args=["LIN2", "2026-12-01", 1]))
    assert r.status_code == 200
    assert HojaTurno.objects.filter(fecha=date(2026, 12, 1), turno=1).exists()


def test_imprimir_muestra_ambos_turnos(client, hoja2):
    r = client.get(reverse("hoja:imprimir", args=["LIN2", "2026-11-03"]))
    html = r.content.decode()
    assert r.status_code == 200 and "6:15" in html and "18:15" in html


def confirmar(client, h, usuario, pin, accion):
    """Confirma quien está en sesión (entra con su usuario y PIN) y firma con su PIN."""
    client.post(reverse("reportes:entrar"), {"usuario": usuario.username, "pin": usuario._pin})
    return client.post(reverse("hoja:confirmar", args=[h.pk]), {"pin": pin, "accion": accion}, follow=True)


def test_lider_y_gerente_confirman_con_pin(client, hoja2, lider, gerente):
    confirmar(client, hoja2, lider, "4821", "lider")
    hoja2.refresh_from_db()
    assert hoja2.estado == HojaTurno.Estado.CONFIRMADA_LIDER
    assert "_auth_user_id" not in client.session  # PC compartida: el líder confirma y se cierra su sesión
    confirmar(client, hoja2, gerente, "9090", "gerente")
    hoja2.refresh_from_db()
    assert hoja2.estado == HojaTurno.Estado.CONFIRMADA_GERENTE
    assert hoja2.confirmada_lider_por == lider and hoja2.confirmada_gerente_por == gerente


def test_pin_incorrecto_no_confirma(client, hoja2, lider):
    r = confirmar(client, hoja2, lider, "0000", "lider")
    hoja2.refresh_from_db()
    assert hoja2.estado == HojaTurno.Estado.ABIERTA
    assert "PIN incorrecto" in r.content.decode()


def test_lider_no_puede_confirmar_como_gerente(client, hoja2, lider):
    confirmar(client, hoja2, lider, "4821", "lider")
    r = confirmar(client, hoja2, lider, "4821", "gerente")
    hoja2.refresh_from_db()
    assert hoja2.estado == HojaTurno.Estado.CONFIRMADA_LIDER
    assert "Solo el gerente" in r.content.decode()


def test_marcar_sin_produccion_desde_hoja(client, lin2, lider):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 8), 1)
    confirmar(client, h, lider, "4821", "sin_produccion")
    h.refresh_from_db()
    assert h.estado == HojaTurno.Estado.SIN_PRODUCCION
