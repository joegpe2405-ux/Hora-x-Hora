"""Los enlaces al diseño (CSS) y al logo llevan la versión del archivo: al actualizar el sistema,
los navegadores descargan el diseño nuevo solos, sin Ctrl + F5."""
import os

from django.contrib.staticfiles import finders
from django.test import Client

from cuentas.models import Usuario


def _version(ruta):
    return int(os.path.getmtime(finders.find(ruta)))


def test_paginas_enlazan_css_y_logo_con_version(client, admin_user):
    client.force_login(admin_user)
    css, logo = _version("css/app.css"), _version("img/logo.jpg")
    for url in ("/", "/horaxhora/entrar/", "/horaxhora/tablero/", "/horaxhora/captura/", "/horaxhora/reportes/oee/", "/horaxhora/hoja/LIN2/2026-11-03/1/", "/horaxhora/hoja/LIN2/2026-11-03/imprimir/"):
        html = (Client() if url.endswith("/entrar/") else client).get(url).content.decode()
        assert f"img/logo.jpg?v={logo}" in html, url
        if "imprimir" not in url:
            assert f"css/app.css?v={css}" in html, url


def test_panel_de_administracion_usa_logo_con_version(client, db):
    client.force_login(Usuario.objects.create_superuser("admin", password="prueba-local-123"))
    assert f"img/logo.jpg?v={_version('img/logo.jpg')}" in client.get("/admin/").content.decode()


def test_si_cambia_el_archivo_cambia_la_version(client, db):
    archivo = finders.find("css/app.css")
    original = os.stat(archivo)
    try:
        os.utime(archivo, (original.st_atime, original.st_mtime + 120))
        assert f"css/app.css?v={int(original.st_mtime) + 120}" in client.get("/").content.decode()
    finally:
        os.utime(archivo, (original.st_atime, original.st_mtime))
