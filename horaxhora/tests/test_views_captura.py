from datetime import date

import pytest
from django.urls import reverse

from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.models import RegistroHora


@pytest.fixture
def reg(lin2):
    return obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1).registros.get(orden=2)  # meta 350


def entrar(client, usuario, pin, linea="LIN2"):
    return client.post(reverse("reportes:entrar"), {"usuario": usuario.username, "pin": pin}, follow=True)


def url_hora(reg, linea="LIN2"):
    return reverse("captura:hora", args=[linea, reg.pk])


def datos(defectos, categorias, real="350", **extra):
    d = {"real": real, "problema": ""}
    d.update({f"defecto_{t.pk}": "0" for t in defectos.values()})
    d.update({f"paro_{c.pk}": "0" for c in categorias.values()})
    d.update(extra)
    return d


def test_pantalla_de_lineas_del_administrador_muestra_todas(anonimo, admin_user):
    anonimo.post(reverse("reportes:entrar"), {"usuario": "admin1", "pin": "0000"})
    r = anonimo.get(reverse("captura:lineas"))
    assert r.status_code == 200
    for codigo in ["LIN2", "LIN3", "LIN4", "EMP1", "EMP2", "EMP3"]:
        assert codigo in r.content.decode()


def test_lider_solo_ve_sus_lineas(anonimo, lider, lin3):
    lider.lineas.add(lin3)
    entrar(anonimo, lider, "4821")
    html = anonimo.get(reverse("captura:lineas")).content.decode()
    assert "LIN2" in html and "LIN3" in html and "EMP1" not in html
    assert "¿Quién eres?" not in html  # ya no se elige el nombre: entró con su usuario


def test_lider_con_una_linea_va_directo_a_la_hora(anonimo, lider):
    entrar(anonimo, lider, "4821")
    r = anonimo.get(reverse("captura:lineas"), follow=True)
    assert r.redirect_chain[-1][0].startswith("/horaxhora/captura/LIN2/hora/")


def test_sin_sesion_la_captura_pide_usuario_y_pin(anonimo, db):
    r = anonimo.get(reverse("captura:lineas"), follow=True)
    html = r.content.decode()
    assert r.redirect_chain[-1][0].startswith(reverse("reportes:entrar"))
    assert 'name="usuario"' in html and 'name="pin"' in html


def test_pin_correcto_abre_hora_actual(client, lider):
    r = entrar(client, lider, "4821")
    assert r.status_code == 200 and "/hora/" in r.redirect_chain[-1][0]


def test_pin_incorrecto_no_entra(anonimo, lider):
    client = anonimo
    r = entrar(client, lider, "0000")
    assert r.status_code == 200
    assert "Usuario o PIN incorrecto" in r.content.decode()
    assert "_auth_user_id" not in client.session


def test_bloqueo_tras_5_pins_incorrectos(anonimo, lider):
    client = anonimo
    for _ in range(5):
        entrar(client, lider, "0000")
    r = entrar(client, lider, "4821")
    assert "Demasiados intentos" in r.content.decode()
    assert "_auth_user_id" not in client.session


def test_flujo_completo_guarda_y_cierra_sesion(client, lider, reg, defectos, categorias):
    entrar(client, lider, "4821")
    r = client.post(url_hora(reg), datos(defectos, categorias, **{f"defecto_{defectos['0° NG'].pk}": "2"}))
    assert r.status_code == 200 and "Guardado" in r.content.decode()
    reg.refresh_from_db()
    assert reg.real == 350 and reg.defectos.get(tipo=defectos["0° NG"]).cantidad == 2
    assert "_auth_user_id" not in client.session


def test_faltante_sin_justificar_pide_confirmacion_y_no_guarda(client, lider, reg, defectos, categorias):
    entrar(client, lider, "4821")
    r = client.post(url_hora(reg), datos(defectos, categorias, real="200"))
    assert "Faltan 150 piezas" in r.content.decode()
    assert RegistroHora.objects.get(pk=reg.pk).real is None
    r = client.post(url_hora(reg), datos(defectos, categorias, real="200", confirmar_faltante="1"))
    assert "Guardado" in r.content.decode()
    assert RegistroHora.objects.get(pk=reg.pk).real == 200


def test_error_de_validacion_no_guarda(client, lider, reg, defectos, categorias):
    entrar(client, lider, "4821")
    r = client.post(url_hora(reg), datos(defectos, categorias, **{f"paro_{categorias['Mantto'].pk}": "70"}))
    assert "no pueden pasar de los 60 minutos del bloque" in r.content.decode()
    assert RegistroHora.objects.get(pk=reg.pk).real is None
    assert "_auth_user_id" in client.session


def test_texto_no_numerico_es_error(client, lider, reg, defectos, categorias):
    entrar(client, lider, "4821")
    r = client.post(url_hora(reg), datos(defectos, categorias, real="abc"))
    assert "número" in r.content.decode()
    assert RegistroHora.objects.get(pk=reg.pk).real is None


def test_sesion_expirada_redirige_sin_guardar(client, lider, reg, defectos, categorias):
    entrar(client, lider, "4821")
    client.logout()
    r = client.post(url_hora(reg), datos(defectos, categorias), follow=True)
    assert 'name="pin"' in r.content.decode()  # pide usuario y PIN otra vez
    assert RegistroHora.objects.get(pk=reg.pk).real is None


def test_lider_no_abre_hora_de_otra_linea(client, lider_lin3, reg):
    entrar(client, lider_lin3, "1111", linea="LIN3")
    r = client.get(url_hora(reg, linea="LIN3"))
    assert r.status_code == 404


def test_encabezado_se_guarda_en_primera_captura(client, lider, reg, defectos, categorias, norte):
    entrar(client, lider, "4821")
    client.post(url_hora(reg), datos(defectos, categorias, supervisor="Paola Ríos",
                                     num_personas="5", modelo=str(norte.pk)))
    reg.hoja.refresh_from_db()
    assert (reg.hoja.supervisor, reg.hoja.num_personas, reg.hoja.modelo) == ("Paola Ríos", 5, norte)


def test_gerente_no_ve_captura_y_lider_no_ve_reportes(anonimo, lider, gerente):
    entrar(anonimo, gerente, "9090")
    assert anonimo.get(reverse("captura:lineas")).status_code == 403
    html = anonimo.get(reverse("reportes:tablero")).content.decode()
    assert "Auditoría" in html and ">Captura<" not in html
    anonimo.logout()
    entrar(anonimo, lider, "4821")
    for nombre in ("tablero", "produccion", "oee", "paros", "defectos", "comparativo", "auditoria"):
        assert anonimo.get(reverse(f"reportes:{nombre}")).status_code == 403, nombre
    html = anonimo.get(reverse("captura:lineas"), follow=True).content.decode()
    assert ">Captura<" in html and ">Tablero<" not in html and ">Auditoría<" not in html


def test_entrada_manda_a_cada_rol_a_su_pestana(anonimo, lider, gerente):
    r = entrar(anonimo, gerente, "9090")
    assert r.redirect_chain[-1][0] == reverse("reportes:tablero")
    anonimo.logout()
    r = entrar(anonimo, lider, "4821")
    assert "/horaxhora/captura/" in r.redirect_chain[-1][0]


def test_usuario_sin_rol_en_hora_x_hora_no_entra(anonimo, db):
    from conftest import _usuario
    u = _usuario("solo_des", "lider", "3333")
    u.quitar_rol("horaxhora")
    r = entrar(anonimo, u, "3333")
    assert "no tiene acceso a Hora x Hora" in r.content.decode()
    assert "_auth_user_id" not in anonimo.session


def test_lider_y_gerente_a_la_vez_ve_las_dos_cosas(anonimo, lider):
    lider.agregar_rol("horaxhora", "gerente")
    entrar(anonimo, lider, "4821")
    html = anonimo.get(reverse("reportes:tablero")).content.decode()
    assert ">Captura<" in html and ">Auditoría<" in html
    assert anonimo.get(reverse("captura:lineas"), follow=True).status_code == 200
    # No es sesión de PC compartida: guardar no lo saca
    assert not anonimo.session.get("captura")
