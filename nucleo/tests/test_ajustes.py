"""Administración → General: ajustes. Lo que antes estaba fijo en el programa se cambia aquí."""
from datetime import date

import pytest
from django.test import Client
from django.urls import reverse

from cuentas.models import Usuario
from nucleo.models import Ajustes, ajustes


def _guardar(**valores):
    a = Ajustes.cargar()
    for k, v in valores.items():
        setattr(a, k, v)
    a.save()


def test_sin_cambios_quedan_los_valores_de_siempre(db):
    a = ajustes()
    assert (a.pin_intentos, a.hxh_sesion_lider_min, a.hxh_inactividad_min, a.hxh_gracia_min, a.respaldos_dias,
            a.respaldos_meses, a.docs_max_hojas, a.nombre) == (5, 10, 2, 20, 30, 24, 30, "Plataforma de Planta")


def test_pagina_de_ajustes_en_administracion(db):
    c = Client()
    c.force_login(Usuario.objects.create_superuser("jefe", password="x"))
    r = c.get("/admin/nucleo/ajustes/", follow=True)
    html = r.content.decode()
    assert r.status_code == 200 and "Seguridad del PIN" in html and "Hora x Hora" in html
    datos = {"nombre_plataforma": "Planta 2emo", "pin_intentos": "5", "pin_bloqueo_min": "1",
             "hxh_sesion_lider_min": "10", "hxh_inactividad_min": "30", "hxh_cerrar_al_guardar": "on",
             "hxh_gracia_min": "20", "hxh_objetivo_oee": "70", "respaldos_dias": "30", "respaldos_meses": "12",
             "respaldos_horas": "48", "respaldos_carpeta_red": "", "docs_max_hojas": "30"}
    r = c.post(r.redirect_chain[-1][0], datos)
    html = r.content.decode()
    assert r.status_code == 200 and "No puede ser mayor" in html and "errorlist" in html
    assert Ajustes.cargar().respaldos_meses == 24  # 12 meses no se vale: no guardó nada
    datos.update(respaldos_meses="24", hxh_inactividad_min="3")
    assert c.post(f"/admin/nucleo/ajustes/1/change/", datos).status_code == 302
    assert "Planta 2emo" in c.get("/").content.decode()


def test_nombre_y_objetivo(db):
    from horaxhora.metas import objetivo_oee
    _guardar(hxh_objetivo_oee=75)
    assert objetivo_oee(None, 2026, 11) == 75


def test_intentos_de_pin(db, lider):
    from cuentas.pin import autenticar
    from django.test import RequestFactory
    _guardar(pin_intentos=3)
    req = RequestFactory().post("/")
    for _ in range(3):
        autenticar("laura", "0000", req)
    assert autenticar("laura", "4821", req) == (None, "Demasiados intentos. Espera un momento y vuelve a intentar.")


def test_sesion_y_pantalla_del_lider(client, lider, lin2):
    _guardar(hxh_sesion_lider_min=30, hxh_inactividad_min=5)
    client.post(reverse("reportes:entrar"), {"usuario": "laura", "pin": "4821"})
    assert client.session.get_expiry_age() == 30 * 60
    html = client.get(reverse("captura:lineas"), follow=True).content.decode()
    assert "300000" in html


def test_no_cerrar_al_guardar(client, lider, lin2, defectos, categorias):
    from horaxhora.generacion import obtener_o_generar_hoja
    _guardar(hxh_cerrar_al_guardar=False)
    reg = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1).registros.get(orden=2)
    client.post(reverse("reportes:entrar"), {"usuario": "laura", "pin": "4821"})
    d = {"real": "350", "problema": "", **{f"defecto_{t.pk}": "0" for t in defectos.values()},
         **{f"paro_{c.pk}": "0" for c in categorias.values()}}
    r = client.post(reverse("captura:hora", args=["LIN2", reg.pk]), d)
    assert "Guardado" in r.content.decode() and "_auth_user_id" in client.session


def test_gracia(db, lin2):
    from conftest import aware
    from horaxhora.generacion import ubicar
    assert str(ubicar(lin2, aware(2026, 11, 3, 12, 10))[1]) == "11:00–12:00"
    _guardar(hxh_gracia_min=5)
    assert str(ubicar(lin2, aware(2026, 11, 3, 12, 10))[1]) == "12:00–13:00"


def test_maximo_de_hojas(db, lider):
    lider.agregar_rol("documentos", "digitalizar")
    _guardar(docs_max_hojas=12)
    c = Client()
    c.force_login(lider)
    assert 'data-max-hojas="12"' in c.get("/documentos/").content.decode()
