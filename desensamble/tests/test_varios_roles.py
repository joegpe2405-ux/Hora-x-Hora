"""Una persona puede tener dos (o más) roles en Desensamble: ve y hace lo de cada uno."""
import pytest
from django.urls import reverse

from catalogo.models import Linea, Operacion
from cuentas.models import Usuario
from desensamble.models import Componente, Falla, Folio, Modelo

pytestmark = pytest.mark.django_db


def _persona(client, nombre, *roles):
    u = Usuario.objects.create_user(username=nombre, first_name=nombre.title())
    for r in roles:
        u.agregar_rol("desensamble", r)
    client.force_login(u)
    return u


def _post(**cambios):
    modelo = Modelo.objects.get(nombre="KX20")
    c = Componente.objects.filter(modelo=modelo, activo=True).first()
    d = {"tipo": "COMPLETA", "linea": Linea.objects.get(codigo="LIN2").pk, "fecha": "2026-11-12", "turno": "DIA",
         "falla_op": [Operacion.objects.get(linea__codigo="LIN2", codigo="OP 2010").pk],
         "modelo": modelo.pk, "falla": [Falla.objects.get_or_create(nombre="Mal torque")[0].pk], "falla_cant": ["4"],
         "falla_est": ["RECUPERAR"], "comp": [c.pk], "comp_cant": ["4"]}
    d.update(cambios)
    return d


TODAS = ["desensamble:nuevo", "desensamble:por_validar", "desensamble:por_desensamblar", "desensamble:tablero",
         "desensamble:lista", "desensamble:dashboard"]


@pytest.mark.parametrize("roles,abre,inicio", [
    (("auditor", "ingeniero"), ["desensamble:nuevo", "desensamble:por_validar", "desensamble:tablero",
                                "desensamble:lista", "desensamble:dashboard"], "desensamble:por_validar"),
    (("auditor", "desensamble"), ["desensamble:nuevo", "desensamble:por_desensamblar", "desensamble:tablero",
                                  "desensamble:lista"], "desensamble:por_desensamblar"),
    (("auditor", "consulta"), ["desensamble:nuevo", "desensamble:tablero", "desensamble:lista",
                               "desensamble:dashboard"], "desensamble:nuevo"),
    (("ingeniero", "desensamble"), ["desensamble:por_validar", "desensamble:por_desensamblar",
                                    "desensamble:tablero", "desensamble:lista", "desensamble:dashboard"],
     "desensamble:por_validar"),
])
def test_ve_la_suma_de_sus_roles(client, roles, abre, inicio):
    _persona(client, "mixto", *roles)
    for nombre in TODAS:
        esperado = 200 if nombre in abre else 403
        assert client.get(reverse(nombre)).status_code == esperado, nombre
    menu = client.get(reverse(abre[0])).content.decode()
    for nombre in TODAS:
        assert (f'href="{reverse(nombre)}"' in menu) == (nombre in abre), nombre
    assert client.get(reverse("desensamble:inicio")).url == reverse(inicio)


def test_ingeniero_que_tambien_es_auditor_crea_y_valida(client):
    u = _persona(client, "ingrid", "auditor", "ingeniero")
    r = client.post(reverse("desensamble:nuevo"), _post())
    folio = Folio.objects.get()
    assert r.url == reverse("desensamble:creado", args=[folio.pk]) and folio.creado_por == u
    r = client.post(reverse("desensamble:validar", args=[folio.pk]), {**_post(), "accion": "enviar"})
    folio.refresh_from_db()
    assert r.status_code == 302 and (folio.etapa, folio.validado_por) == ("DES", u)
    html = client.get(reverse("desensamble:detalle", args=[folio.pk])).content.decode()
    assert "Ingrid" in html and "Auditor · Ingeniero de Calidad" in html


def test_buscar_lleva_a_lo_que_puede_hacer(client):
    otro = _persona(client, "otro", "auditor")
    client.post(reverse("desensamble:nuevo"), _post())
    folio = Folio.objects.get()
    _persona(client, "mixto", "auditor", "desensamble")
    assert client.get(reverse("desensamble:buscar"), {"q": folio.pk}).url == reverse("desensamble:detalle", args=[folio.pk])
    Folio.objects.filter(pk=folio.pk).update(etapa="DES")
    assert client.get(reverse("desensamble:buscar"), {"q": folio.pk}).url == \
        reverse("desensamble:desensamblar", args=[folio.pk])
    # su rol de Desensamble le deja ver la etiqueta de un folio que no creó
    assert client.get(reverse("desensamble:creado", args=[folio.pk])).status_code == 200
    assert otro.pk != Usuario.objects.get(username="mixto").pk


def test_solo_auditor_sigue_sin_ver_folios_de_otros(client):
    _persona(client, "otro", "auditor")
    client.post(reverse("desensamble:nuevo"), _post())
    folio = Folio.objects.get()
    _persona(client, "ana", "auditor")
    assert client.get(reverse("desensamble:creado", args=[folio.pk])).status_code == 403
    assert client.get(reverse("desensamble:detalle", args=[folio.pk])).status_code == 403


def test_tarjeta_del_inicio_muestra_sus_roles(client):
    _persona(client, "mixto", "ingeniero", "auditor")
    html = client.get("/").content.decode()
    assert "Auditor · Ingeniero de Calidad" in html
