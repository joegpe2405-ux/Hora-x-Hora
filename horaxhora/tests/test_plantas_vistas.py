"""Captura, tablero y hoja según la planta del switch."""
from catalogo.plantas import COOKIE


def test_captura_con_planta_d_solo_muestra_sus_lineas(client, admin_user):
    client.force_login(admin_user)  # el administrador captura en todas las líneas
    client.cookies[COOKIE] = "P2"
    html = client.get("/horaxhora/captura/").content.decode()
    assert "LIN5" in html and "LIN2" not in html


def test_captura_con_todas_agrupa_por_planta(client, admin_user):
    client.force_login(admin_user)
    html = client.get("/horaxhora/captura/").content.decode()
    assert 'class="planta-titulo">Planta 1<' in html and 'class="planta-titulo">Planta 2<' in html
    assert html.index("LIN2") < html.index('class="planta-titulo">Planta 2<') < html.index("LIN5")


def test_tablero_con_planta_1_no_muestra_2(client, db):
    client.cookies[COOKIE] = "P1"
    html = client.get("/horaxhora/tablero/").content.decode()
    assert "LIN2" in html and "LIN5" not in html
    assert 'class="planta-titulo"' not in html  # con una sola planta no hace falta encabezado


def test_tablero_con_todas_agrupa_por_planta(client, db):
    html = client.get("/horaxhora/tablero/").content.decode()
    assert 'class="planta-titulo">Planta 1<' in html and 'class="planta-titulo">Planta 2<' in html


def test_hoja_muestra_su_planta_y_solo_sus_lineas(client, db):
    html = client.get("/horaxhora/hoja/LIN5/2026-11-03/1/").content.decode()
    assert 'class="chip chip-planta">Planta 2<' in html
    assert "/horaxhora/hoja/LIN5/" in html and "/horaxhora/hoja/LIN2/" not in html


def test_hoja_impresa_muestra_la_planta(client, db):
    html = client.get("/horaxhora/hoja/LIN5/2026-11-03/imprimir/").content.decode()
    assert "Planta 2" in html


def test_link_directo_funciona_aunque_el_switch_diga_otra_planta(client, admin_user):
    client.force_login(admin_user)
    client.cookies[COOKIE] = "P1"
    assert client.get("/horaxhora/captura/LIN5/", follow=True).status_code == 200
