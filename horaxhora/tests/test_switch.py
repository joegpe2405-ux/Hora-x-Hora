"""Switch de planta: la elección se guarda en una cookie por dispositivo."""
from django.test import RequestFactory

from catalogo.plantas import COOKIE, planta_seleccionada


def test_cambiar_planta_pone_cookie_y_regresa(client, db):
    r = client.get("/planta/", {"p": "D", "next": "/horaxhora/reportes/oee/"})
    assert r.status_code == 302 and r["Location"] == "/horaxhora/reportes/oee/"
    assert r.cookies[COOKIE].value == "D"
    assert r.cookies[COOKIE]["max-age"] == 365 * 24 * 3600


def test_todas_borra_cookie(client, db):
    client.cookies[COOKIE] = "D"
    r = client.get("/planta/", {"p": "todas", "next": "/"})
    assert r.cookies[COOKIE].value == "" and r["Location"] == "/"


def test_next_externo_va_al_inicio(client, db):
    r = client.get("/planta/", {"p": "G", "next": "https://malo.example.com/"})
    assert r["Location"] == "/"


def test_cookie_invalida_es_todas(client, db):
    req = RequestFactory().get("/")
    req.COOKIES[COOKIE] = "Z"
    assert planta_seleccionada(req) is None
    client.cookies[COOKIE] = "Z"
    assert client.get("/horaxhora/tablero/").status_code == 200


def test_planta_inactiva_es_todas(db):
    from catalogo.models import Planta
    Planta.objects.filter(codigo="D").update(activa=False)
    req = RequestFactory().get("/")
    req.COOKIES[COOKIE] = "D"
    assert planta_seleccionada(req) is None


def test_switch_en_barra(client, db):
    html = client.get("/horaxhora/tablero/").content.decode()
    assert 'class="switch-planta"' in html and 'name="p"' in html
    assert ">Planta G<" in html and ">Planta D<" in html and ">Todas<" in html
    client.cookies[COOKIE] = "D"
    html = client.get("/horaxhora/tablero/").content.decode()
    assert '<option value="D" selected>Planta D</option>' in html
