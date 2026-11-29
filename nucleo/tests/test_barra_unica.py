"""El menú lateral y la barra de arriba son los mismos en todas las secciones: mismos botones en el mismo
orden; solo cambia cuál está resaltado y el título de la sección. El selector de planta va en la segunda barra
de Hora x Hora."""
import re

import pytest

SECCIONES = ["/", "/horaxhora/tablero/", "/horaxhora/captura/", "/desensamble/", "/documentos/"]


def _barra(html: str) -> str:
    barra = re.search(r'<aside class="lateral">.*?</header>', html, re.S).group(0)
    barra = re.sub(r'<span class="titulo-barra">.*?</span>', "", barra)  # el título de la sección
    barra = re.sub(r"<small>.*?</small>", "", barra)            # el rol de cada servicio
    barra = re.sub(r'name="csrfmiddlewaretoken" value="[^"]*"', "", barra)
    barra = barra.replace('class="activo"', 'class=""')           # el resaltado de la sección activa
    return barra


@pytest.fixture
def cliente_admin(client, admin_user):
    client.force_login(admin_user)
    return client


def test_misma_barra_en_todas_las_secciones(cliente_admin):
    barras = {}
    for url in SECCIONES:
        r = cliente_admin.get(url, follow=True)
        assert r.status_code == 200, url
        barras[url] = _barra(r.content.decode())
    assert len(set(barras.values())) == 1, "la barra superior cambia entre secciones"
    assert "switch-planta" not in barras["/horaxhora/tablero/"]


def test_titulo_de_la_seccion_en_la_barra(cliente_admin):
    for url, titulo in (("/", "Inicio"), ("/desensamble/", "Desensamble"), ("/horaxhora/tablero/", "Hora x Hora")):
        html = cliente_admin.get(url, follow=True).content.decode()
        assert f'<span class="titulo-barra">{titulo}</span>' in html, url


def test_resalta_solo_la_seccion_activa(cliente_admin):
    html = cliente_admin.get("/desensamble/", follow=True).content.decode()
    barra = re.search(r'<nav class="servicios".*?</nav>', html, re.S).group(0)
    assert barra.count('class="activo"') == 1
    assert re.search(r'class="activo">[^<]*<span[^>]*>[^<]*</span> Desensamble', barra)


def test_planta_en_la_segunda_barra_de_hxh(cliente_admin):
    html = cliente_admin.get("/horaxhora/tablero/").content.decode()
    subbar = re.search(r'<nav class="subbar".*?</nav>', html, re.S).group(0)
    assert 'class="switch-planta"' in subbar
