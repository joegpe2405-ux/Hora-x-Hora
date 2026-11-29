"""Pestaña «Consultar folios» del auditor: ve folios activos y pasados con sus fallas y piezas, solo para ver.
Nada se puede cambiar desde ahí, y el candado está en el servidor (no solo en los botones)."""
import pytest
from django.urls import reverse

from catalogo.models import Linea, Operacion
from cuentas.models import Usuario
from desensamble import servicios
from desensamble.models import Componente, Falla, Folio, Modelo

pytestmark = pytest.mark.django_db


def _persona(nombre, *roles):
    u = Usuario.objects.create_user(username=nombre, first_name=nombre.title())
    for r in roles:
        u.agregar_rol("desensamble", r)
    return u


def _folio(autor, **cambios):
    modelo = Modelo.objects.get(nombre="KX20")
    c = Componente.objects.filter(modelo=modelo, activo=True).first()
    post = {"tipo": "COMPLETA", "linea": Linea.objects.get(codigo="LIN2").pk, "fecha": "2026-11-12", "turno": "DIA",
            "falla_op": [Operacion.objects.get(linea__codigo="LIN2", codigo="OP 2010").pk],
            "modelo": modelo.pk, "falla": [Falla.objects.get_or_create(nombre="Mal torque")[0].pk],
            "falla_cant": ["4"], "falla_est": ["RECUPERAR"], "comp": [c.pk], "comp_cant": ["4"]}
    post.update(cambios)
    from django.http import QueryDict
    q = QueryDict(mutable=True)
    for k, v in post.items():
        q.setlist(k, v if isinstance(v, list) else [str(v)])
    datos, errores = servicios.leer_formulario(q)
    assert not errores, errores
    return servicios.crear_folio(datos, autor)


@pytest.fixture
def auditor(client):
    u = _persona("aurora", "auditor")
    client.force_login(u)
    return u


def test_la_pestana_solo_les_sale_a_los_auditores(client):
    url = reverse("desensamble:auditoria")
    for roles, la_ve in [(("auditor",), True), (("ingeniero",), False), (("desensamble",), False),
                         (("consulta",), False), (("auditor", "ingeniero"), True)]:
        u = _persona("p_" + "_".join(roles), *roles)
        client.force_login(u)
        inicio = client.get(reverse("desensamble:inicio"), follow=True).content.decode()
        assert (f'href="{url}"' in inicio) == la_ve, roles
        assert client.get(url).status_code == (200 if la_ve else 403), roles


def test_ve_folios_activos_y_pasados_de_todos(client, auditor):
    otro = _persona("otro", "auditor")
    activo = _folio(auditor)
    cerrado = _folio(otro)
    Folio.objects.filter(pk=cerrado.pk).update(etapa=Folio.Etapa.FINAL)
    html = client.get(reverse("desensamble:auditoria")).content.decode()
    assert reverse("desensamble:auditoria_detalle", args=[activo.pk]) in html
    assert reverse("desensamble:auditoria_detalle", args=[cerrado.pk]) in html
    # filtros: por número, por etapa y solo los suyos
    html = client.get(reverse("desensamble:auditoria"), {"q": cerrado.numero}).content.decode()
    assert cerrado.numero in html and f">{activo.numero}<" not in html
    html = client.get(reverse("desensamble:auditoria"), {"etapa": "V2"}).content.decode()
    assert f">{activo.numero}<" in html and f">{cerrado.numero}<" not in html
    html = client.get(reverse("desensamble:auditoria"), {"mios": "1"}).content.decode()
    assert f">{activo.numero}<" in html and f">{cerrado.numero}<" not in html
    html = client.get(reverse("desensamble:auditoria"), {"q": "abc"}).content.decode()
    assert "No hay folios" in html
    assert client.get(reverse("desensamble:auditoria"), {"q": "9" * 40}).status_code == 200


def test_abre_el_folio_con_fallas_y_piezas_sin_botones_de_cambio(client, auditor):
    folio = _folio(_persona("otro", "auditor"))
    html = client.get(reverse("desensamble:auditoria_detalle", args=[folio.pk])).content.decode()
    assert "Solo lectura" in html
    assert f'href="{reverse("desensamble:auditoria")}" class="activo"' in html   # la pestaña sigue marcada
    assert "Mal torque" in html and "OP 2010" in html                      # fallas con su operación
    assert folio.componentes.first().nombre in html                       # piezas
    for prohibido in ("desensamble:validar", "desensamble:cancelar", "desensamble:desensamblar"):
        assert reverse(prohibido, args=[folio.pk]) not in html
    assert "Cancelar folio" not in html


def test_el_servidor_no_deja_cambiar_nada(client, auditor):
    folio = _folio(auditor)
    # La pestaña de consulta solo acepta ver (GET)
    for url in (reverse("desensamble:auditoria"), reverse("desensamble:auditoria_detalle", args=[folio.pk])):
        assert client.post(url, {"motivo": "x", "accion": "enviar"}).status_code == 405
    # Y las pantallas que sí cambian un folio siguen cerradas para el auditor
    assert client.post(reverse("desensamble:cancelar", args=[folio.pk]), {"motivo": "x"}).status_code == 403
    assert client.post(reverse("desensamble:validar", args=[folio.pk]), {"accion": "enviar"}).status_code == 403
    Folio.objects.filter(pk=folio.pk).update(etapa=Folio.Etapa.DESENSAMBLE)
    assert client.post(reverse("desensamble:desensamblar", args=[folio.pk]), {}).status_code == 403
    assert client.get(reverse("desensamble:detalle", args=[folio.pk])).status_code == 403
    folio.refresh_from_db()
    assert folio.etapa == Folio.Etapa.DESENSAMBLE and not folio.cancelado_por_id


def test_el_buscador_de_arriba_lo_abre_en_consultar(client, auditor):
    folio = _folio(auditor)
    r = client.get(reverse("desensamble:buscar"), {"q": folio.numero})
    assert r.url == reverse("desensamble:auditoria_detalle", args=[folio.pk])
    html = client.get(reverse("desensamble:nuevo")).content.decode()
    assert 'action="' + reverse("desensamble:buscar") in html


def test_quien_tambien_es_ingeniero_sigue_validando_desde_el_buscador(client):
    u = _persona("ingrid", "auditor", "ingeniero")
    client.force_login(u)
    folio = _folio(u)
    assert client.get(reverse("desensamble:buscar"), {"q": folio.numero}).url == \
        reverse("desensamble:validar", args=[folio.pk])
