"""El logo de la empresa aparece en todas las pantallas: encabezado, marca de agua, captura, impresión y panel."""
import pytest

from cuentas.models import Usuario

LOGO = "img/logo.jpg"


@pytest.mark.parametrize("url", ["/", "/horaxhora/tablero/", "/horaxhora/reportes/oee/", "/horaxhora/hoja/LIN2/2026-11-03/1/"])
def test_logo_en_encabezado_y_marca_de_agua(client, db, url):
    html = client.get(url).content.decode()
    assert 'class="logo"' in html and 'class="marca-agua"' in html
    assert f'rel="icon"' in html and LOGO in html


def test_logo_en_la_entrada_de_hora_x_hora(anonimo):
    html = anonimo.get("/horaxhora/entrar/").content.decode()
    assert 'class="logo-captura"' in html and 'class="marca-agua"' in html


def test_logo_al_inicio_de_captura(client, admin_user):
    client.force_login(admin_user)
    assert 'class="logo-captura"' in client.get("/horaxhora/captura/").content.decode()


def test_logo_en_hoja_impresa(client, db):
    html = client.get("/horaxhora/hoja/LIN2/2026-11-03/imprimir/").content.decode()
    assert 'class="logo-impresion"' in html and LOGO in html


def test_logo_en_panel_de_administracion(client, db):
    client.force_login(Usuario.objects.create_superuser("admin", password="prueba-local-123"))
    html = client.get("/admin/").content.decode()
    assert LOGO in html and "Administración de la plataforma" in html
