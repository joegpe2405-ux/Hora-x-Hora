"""Switch de planta: la elección se guarda en una cookie por dispositivo."""
from django.test import RequestFactory

from catalogo.plantas import COOKIE, planta_seleccionada


def test_cambiar_planta_pone_cookie_y_regresa(client, db):
    r = client.get("/planta/", {"p": "P2", "next": "/horaxhora/reportes/oee/"})
    assert r.status_code == 302 and r["Location"] == "/horaxhora/reportes/oee/"
    assert r.cookies[COOKIE].value == "P2"
    assert r.cookies[COOKIE]["max-age"] == 365 * 24 * 3600


def test_todas_borra_cookie(client, db):
    client.cookies[COOKIE] = "P2"
    r = client.get("/planta/", {"p": "todas", "next": "/"})
    assert r.cookies[COOKIE].value == "" and r["Location"] == "/"


def test_next_externo_va_al_inicio(client, db):
    r = client.get("/planta/", {"p": "P1", "next": "https://malo.example.com/"})
    assert r["Location"] == "/"


def test_cookie_invalida_es_todas(client, db):
    req = RequestFactory().get("/")
    req.COOKIES[COOKIE] = "Z"
    assert planta_seleccionada(req) is None
    client.cookies[COOKIE] = "Z"
    assert client.get("/horaxhora/tablero/").status_code == 200


def test_planta_inactiva_es_todas(db):
    from catalogo.models import Planta
    Planta.objects.filter(codigo="P2").update(activa=False)
    req = RequestFactory().get("/")
    req.COOKIES[COOKIE] = "P2"
    assert planta_seleccionada(req) is None


def test_switch_en_barra(client, db):
    html = client.get("/horaxhora/tablero/").content.decode()
    assert 'class="switch-planta"' in html and 'name="p"' in html
    assert ">Planta 1<" in html and ">Planta 2<" in html and ">Todas<" in html
    client.cookies[COOKIE] = "P2"
    html = client.get("/horaxhora/tablero/").content.decode()
    assert '<option value="P2" selected>Planta 2</option>' in html
