"""Entrada a Hora x Hora con usuario + PIN."""
from django.test import Client


def test_pin_de_captura_no_abre_teclado_del_celular(db):
    """La pantalla tiene su propio PAD: el campo del PIN no debe abrir el teclado del celular encima."""
    html = Client().get("/horaxhora/entrar/").content.decode()
    assert 'inputmode="none"' in html and 'class="teclado"' in html


def test_ya_no_se_pide_crear_pin(db, lider):
    """Como en Hora x Hora: el PIN lo pone el administrador y se entra directo con él (1234 incluido)."""
    lider.set_pin("1234")
    lider.save()
    c = Client()
    r = c.post("/horaxhora/entrar/", {"usuario": "laura", "pin": "1234"}, follow=True)
    assert r.status_code == 200 and "/hora/" in r.redirect_chain[-1][0]
    assert c.get("/mi-pin/").status_code == 404
