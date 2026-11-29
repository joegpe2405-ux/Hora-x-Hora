"""Captura, tablero y hoja según la planta del switch."""
from catalogo.plantas import COOKIE


def test_captura_con_planta_d_solo_muestra_sus_lineas(client, admin_user):
    client.force_login(admin_user)  # el administrador captura en todas las líneas
    client.cookies[COOKIE] = "D"
    html = client.get("/horaxhora/captura/").content.decode()
    assert "LIN5" in html and "LIN2" not in html


def test_captura_con_todas_agrupa_por_planta(client, admin_user):
    client.force_login(admin_user)
    html = client.get("/horaxhora/captura/").content.decode()
    assert 'class="planta-titulo">Planta G<' in html and 'class="planta-titulo">Planta D<' in html
    assert html.index("LIN2") < html.index('class="planta-titulo">Planta D<') < html.index("LIN5")


def test_tablero_con_planta_g_no_muestra_d(client, db):
    client.cookies[COOKIE] = "G"
    html = client.get("/horaxhora/tablero/").content.decode()
    assert "LIN2" in html and "LIN5" not in html
    assert 'class="planta-titulo"' not in html  # con una sola planta no hace falta encabezado


def test_tablero_con_todas_agrupa_por_planta(client, db):
    html = client.get("/horaxhora/tablero/").content.decode()
    assert 'class="planta-titulo">Planta G<' in html and 'class="planta-titulo">Planta D<' in html


def test_hoja_muestra_su_planta_y_solo_sus_lineas(client, db):
    html = client.get("/horaxhora/hoja/LIN5/2026-11-03/1/").content.decode()
    assert 'class="chip chip-planta">Planta D<' in html
    assert "/horaxhora/hoja/LIN5/" in html and "/horaxhora/hoja/LIN2/" not in html


def test_hoja_impresa_muestra_la_planta(client, db):
    html = client.get("/horaxhora/hoja/LIN5/2026-11-03/imprimir/").content.decode()
    assert "Planta D" in html


def test_link_directo_funciona_aunque_el_switch_diga_otra_planta(client, admin_user):
    client.force_login(admin_user)
    client.cookies[COOKIE] = "G"
    assert client.get("/horaxhora/captura/LIN5/", follow=True).status_code == 200
