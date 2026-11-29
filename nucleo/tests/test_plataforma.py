"""La plataforma: inicio de sesión, servicios visibles por rol, direcciones anteriores e importación."""
import sqlite3

import pytest
from django.core.management import call_command
from django.db import connection

from cuentas.models import Acceso, Usuario
from desensamble.models import Folio


def test_inicio_sin_sesion_muestra_los_servicios_y_pide_entrar(client, db):
    html = client.get("/").content.decode()
    assert "Hora x Hora" in html
    assert "/entrar/?next=/desensamble/" in html


def test_inicio_sin_rol_en_desensamble_no_lo_muestra(client, lider):
    client.force_login(lider)
    assert "/desensamble/" not in client.get("/").content.decode()


def test_inicio_con_rol_en_desensamble_muestra_el_servicio(client, lider):
    lider.dar_rol("desensamble", "consulta")
    client.force_login(lider)
    assert "/desensamble/" in client.get("/").content.decode()


def test_entrar_con_pin(client, lider):
    r = client.post("/entrar/", {"usuario": "laura", "pin": "4821"})
    assert r.status_code == 302 and r.url == "/"
    assert client.get("/").context["user"].username == "laura"


def test_entrar_con_pin_equivocado(client, lider):
    r = client.post("/entrar/", {"usuario": "laura", "pin": "0000"})
    assert r.status_code == 200
    assert not r.context["user"].is_authenticated


def test_entrar_con_contrasena_si_no_tiene_pin(client, db):
    u = Usuario.objects.create_user(username="jefe", password="secreta123", is_superuser=True)
    assert u.pin_hash == ""
    r = client.post("/entrar/", {"usuario": "jefe", "pin": "secreta123"})
    assert r.status_code == 302


def test_entrar_no_redirige_fuera(client, lider):
    r = client.post("/entrar/?next=https://otro.com/", {"usuario": "laura", "pin": "4821", "next": "https://otro.com/"})
    assert r.url == "/"


def test_sin_rol_en_desensamble_es_403(client, lider):
    client.force_login(lider)
    assert client.get("/desensamble/").status_code == 403


def test_admin_sin_permiso_es_403_y_sin_sesion_va_a_entrar(client, lider):
    assert client.get("/admin/").url.startswith("/admin/login/")
    assert client.get("/admin/login/").url.startswith("/entrar/")
    client.force_login(lider)
    assert client.get("/admin/", follow=True).status_code == 403


def test_admin_de_la_plataforma_entra_a_todo(client, admin_user):
    client.force_login(admin_user)
    assert client.get("/admin/").status_code == 200
    assert client.get("/desensamble/", follow=True).status_code == 200


@pytest.mark.parametrize("antes, ahora", [
    ("/captura/", "/horaxhora/captura/"),
    ("/hoja/5/", "/horaxhora/hoja/5/"),
    ("/reportes/oee/?linea=1", "/horaxhora/reportes/oee/?linea=1"),
])
def test_direcciones_anteriores_redirigen(client, db, antes, ahora):
    r = client.get(antes)
    assert r.status_code in (301, 302) and r.url == ahora


def test_un_rol_por_servicio(lider):
    lider.dar_rol("horaxhora", "gerente")
    assert Acceso.objects.filter(usuario=lider, modulo="horaxhora").count() == 1
    assert lider.rol_en("horaxhora") == "gerente"


# ---------------------------------------------------------------- importación
def _base_hxh(ruta):
    con = sqlite3.connect(ruta)
    con.executescript("""
        CREATE TABLE cuentas_usuario (id INTEGER PRIMARY KEY, password TEXT, last_login TEXT, is_superuser INT,
            username TEXT, first_name TEXT, last_name TEXT, email TEXT, is_staff INT, is_active INT,
            date_joined TEXT, pin_hash TEXT, rol TEXT);
        CREATE TABLE cuentas_usuario_lineas (id INTEGER PRIMARY KEY, usuario_id INT, linea_id INT);
        CREATE TABLE catalogo_planta (id INTEGER PRIMARY KEY, codigo TEXT, nombre TEXT, orden INT, activa INT);
        INSERT INTO cuentas_usuario VALUES (5, '', NULL, 0, 'ana', 'Ana', '', '', 0, 1, '2026-01-01 08:00:00', 'x', 'lider');
    """)
    tablas = ["catalogo_linea", "catalogo_modelo", "catalogo_modelo_lineas", "catalogo_tipodefecto",
              "catalogo_categoriaparo", "catalogo_plantillaturno", "catalogo_bloqueplantilla", "catalogo_objetivooee",
              "produccion_hojaturno", "produccion_registrohora", "produccion_defectohora", "produccion_parohora",
              "produccion_bitacora"]
    for t in tablas:
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)")
    con.commit()
    con.close()


def _base_des(ruta):
    con = sqlite3.connect(ruta)
    con.executescript("""
        CREATE TABLE cuentas_usuario (id INTEGER PRIMARY KEY, password TEXT, last_login TEXT, is_superuser INT,
            username TEXT, first_name TEXT, last_name TEXT, email TEXT, is_staff INT, is_active INT,
            date_joined TEXT, pin_hash TEXT, rol TEXT);
        INSERT INTO cuentas_usuario VALUES (1, '', NULL, 1, 'admin', 'Admin', '', '', 1, 1, '2026-01-01 08:00:00', 'y', 'admin');
        INSERT INTO cuentas_usuario VALUES (2, '', NULL, 0, 'ANA', 'Ana', '', '', 0, 1, '2026-01-01 08:00:00', '', 'ingeniero');
        CREATE TABLE catalogo_linea (id INTEGER PRIMARY KEY, nombre TEXT, activa INT);
        CREATE TABLE catalogo_modelo (id INTEGER PRIMARY KEY);
        CREATE TABLE catalogo_componente (id INTEGER PRIMARY KEY);
        CREATE TABLE catalogo_falla (id INTEGER PRIMARY KEY);
        CREATE TABLE folios_folio (id INTEGER PRIMARY KEY);
        CREATE TABLE folios_foliofalla (id INTEGER PRIMARY KEY);
        CREATE TABLE folios_foliocomponente (id INTEGER PRIMARY KEY);
    """)
    con.commit()
    con.close()


@pytest.mark.django_db(transaction=True)
def test_importar_junta_usuarios_por_nombre(tmp_path):
    call_command("datos_iniciales")
    _base_hxh(tmp_path / "hxh.sqlite3")
    _base_des(tmp_path / "des.sqlite3")
    call_command("importar_anteriores", horaxhora=str(tmp_path / "hxh.sqlite3"),
                 desensamble=str(tmp_path / "des.sqlite3"))
    ana = Usuario.objects.get(username="ana")
    assert ana.pk == 5  # mismo número interno que en Hora x Hora
    assert ana.rol_en("horaxhora") == "lider"
    assert ana.rol_en("desensamble") == "ingeniero"
    assert Usuario.objects.get(username="admin").is_superuser


def test_importar_se_niega_si_ya_hay_folios(db, tmp_path, monkeypatch):
    from django.core.management.base import CommandError
    monkeypatch.setattr(Folio.objects, "exists", lambda: True)
    _base_des(tmp_path / "des.sqlite3")
    with pytest.raises(CommandError):
        call_command("importar_anteriores", desensamble=str(tmp_path / "des.sqlite3"))


# ---------------------------------------------------------------- celular y lanzamiento
def test_pagina_para_abrir_en_celular(client, db, monkeypatch):
    monkeypatch.setenv("PLAT_PUERTO_ACTIVO", "80")
    from nucleo import red
    monkeypatch.setattr(red, "ip_local", lambda: "10.1.2.3")
    html = client.get("/conectar/").content.decode()
    assert "http://10.1.2.3/" in html
    assert "http://plataforma.local/" in html
    assert "<svg" in html  # código QR


def test_link_lleva_puerto_si_no_es_80(monkeypatch):
    from nucleo import red
    monkeypatch.setattr(red, "ip_local", lambda: "10.1.2.3")
    assert red.direcciones(8020)["ip"] == "http://10.1.2.3:8020/"


def test_preparar_lanzamiento_vacia_y_respalda(db, settings, tmp_path, lider, lin2):
    from desensamble.models import Modelo
    from horaxhora.models import HojaTurno
    settings.PLAT_RESPALDOS = str(tmp_path)
    prueba = Usuario.objects.create_user(username="auditor1")
    with connection.cursor() as cur:
        cur.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('desensamble_folio', 42)")
    modelos_antes = Modelo.objects.count()
    call_command("preparar_lanzamiento", horaxhora=True, usuarios_prueba=True)
    assert not Folio.objects.exists() and not HojaTurno.objects.exists()
    assert Modelo.objects.count() == modelos_antes  # catálogos se quedan
    lider.refresh_from_db()
    assert not Usuario.objects.filter(pk=prueba.pk).exists() and lider.is_active
    assert list(tmp_path.glob("antes-de-lanzar-*.sqlite3"))
    with connection.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM sqlite_sequence WHERE name='desensamble_folio'")
        assert cur.fetchone()[0] == 0  # el siguiente folio vuelve a ser 00001
