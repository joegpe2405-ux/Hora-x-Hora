"""Pruebas de los hallazgos de la revisión final."""
from datetime import date, time

import pytest
from django.contrib import admin
from django.urls import reverse

from catalogo.models import Linea
from conftest import aware
from horaxhora.admin import BitacoraAdmin, RegistroInline
from horaxhora.captura import guardar_registro, marcar_sin_produccion
from horaxhora.generacion import obtener_o_generar_hoja, ubicar
from horaxhora.models import Bitacora, HojaTurno
from horaxhora.indicadores import calcular, registros_filtrados


# C-1: el bloqueo de PIN también aplica a la confirmación de hojas
def test_confirmar_hoja_bloquea_tras_5_pins_incorrectos(client, lin2, lider):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    url = reverse("hoja:confirmar", args=[h.pk])
    for _ in range(5):
        client.post(url, {"usuario": lider.pk, "pin": "0000", "accion": "lider"})
    r = client.post(url, {"usuario": lider.pk, "pin": "4821", "accion": "lider"}, follow=True)
    h.refresh_from_db()
    assert h.estado == HojaTurno.Estado.ABIERTA
    assert "Demasiados intentos" in r.content.decode()


def test_bloqueo_compartido_entre_captura_y_confirmacion(client, lin2, lider):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    client.force_login(lider)
    for _ in range(5):
        client.post(reverse("hoja:confirmar", args=[h.pk]), {"pin": "0000", "accion": "lider"})
    client.logout()
    r = client.post(reverse("reportes:entrar"), {"usuario": lider.username, "pin": "4821"})
    assert "Demasiados intentos" in r.content.decode()


# I-1: la sesión de captura dura más en el servidor que el temporizador de pantalla
def test_sesion_de_captura_dura_10_minutos(client, lider):
    client.post(reverse("reportes:entrar"), {"usuario": lider.username, "pin": "4821"})
    assert client.session.get_expiry_age() == 600


# I-2: al inicio de una hora se abre la hora que acaba de terminar
def test_a_las_12_02_abre_bloque_11_a_12(lin2):
    _, reg = ubicar(lin2, aware(2026, 11, 3, 12, 2))
    assert reg.hora_inicio == time(11, 0)


def test_a_las_12_30_abre_bloque_12_a_13(lin2):
    _, reg = ubicar(lin2, aware(2026, 11, 3, 12, 30))
    assert reg.hora_inicio == time(12, 0)


def test_al_iniciar_turno1_no_regresa_al_turno2_anterior(lin2):
    hoja, reg = ubicar(lin2, aware(2026, 11, 3, 6, 20))
    assert (hoja.turno, reg.hora_inicio) == (1, time(6, 15))


# I-3: cambiar la meta de la línea no altera indicadores históricos
def test_desempeno_historico_no_cambia_con_meta_de_linea(lin2, lider):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    guardar_registro(h.registros.get(orden=2), lider, real=350, defectos={}, paros={}, problema="")
    antes = calcular(registros_filtrados(date(2026, 11, 3), date(2026, 11, 3))).desempeno
    Linea.objects.filter(pk=lin2.pk).update(meta_hora=400)
    despues = calcular(registros_filtrados(date(2026, 11, 3), date(2026, 11, 3))).desempeno
    assert antes == despues


# I-4: el encabezado no se cambia en hojas que no se pueden editar, y queda en bitácora
def test_encabezado_no_cambia_en_hoja_sin_produccion(client, lin2, lider, defectos, categorias):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    marcar_sin_produccion(h, lider)
    client.post(reverse("reportes:entrar"), {"usuario": lider.username, "pin": "4821"})
    datos = {"real": "350", "problema": "", "supervisor": "Alguien"}
    datos.update({f"defecto_{t.pk}": "0" for t in defectos.values()})
    datos.update({f"paro_{c.pk}": "0" for c in categorias.values()})
    client.post(reverse("captura:hora", args=["LIN2", h.registros.get(orden=2).pk]), datos)
    h.refresh_from_db()
    assert h.supervisor == ""


def test_encabezado_queda_en_bitacora(lin2, lider):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    guardar_registro(h.registros.get(orden=2), lider, real=350, defectos={}, paros={}, problema="",
                     encabezado={"supervisor": "Paola Ríos", "num_personas": 5})
    h.refresh_from_db()
    assert h.supervisor == "Paola Ríos" and h.num_personas == 5
    assert Bitacora.objects.filter(hoja=h, campo="supervisor", valor_nuevo="Paola Ríos").exists()


# I-5: el admin no edita registros fuera de la bitácora ni borra la bitácora
def test_admin_no_edita_registros_ni_borra_bitacora(rf, admin_user):
    inline = RegistroInline(HojaTurno, admin.site)
    assert {"real", "meta", "modelo", "problema"} <= set(inline.get_readonly_fields(rf.get("/")))
    request = rf.get("/")
    request.user = admin_user
    assert BitacoraAdmin(Bitacora, admin.site).has_delete_permission(request) is False
