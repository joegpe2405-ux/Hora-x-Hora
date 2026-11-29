"""Los scripts de Desensamble llevan la versión del archivo (?v=fecha). Si no, un celular que ya abrió la
plataforma sigue usando el script viejo con la página nueva (salía «[object Object]» en las cantidades)."""
import os

import pytest
from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse

from cuentas.models import Usuario

pytestmark = pytest.mark.django_db


def _version(ruta):
    return int(os.path.getmtime(finders.find(ruta)))


@pytest.mark.parametrize("url,script", [
    ("desensamble:nuevo", "desensamble/formulario.js"),
    ("desensamble:por_validar", "desensamble/vivo.js"),
    ("desensamble:tablero", "desensamble/vivo.js"),
])
def test_scripts_y_estilos_de_desensamble_con_version(url, script):
    u = Usuario.objects.create_user(username="mix")
    for rol in ("auditor", "ingeniero"):
        u.agregar_rol("desensamble", rol)
    c = Client()
    c.force_login(u)
    html = c.get(reverse(url)).content.decode()
    assert f"{script}?v={_version(script)}" in html
    css = "desensamble/desensamble.css"
    assert f"{css}?v={_version(css)}" in html
    assert f'src="/static/{script}"' not in html  # sin versión, el celular se queda con el viejo
