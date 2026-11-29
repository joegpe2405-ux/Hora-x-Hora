import pytest
from django.core.cache import cache
from django.urls import reverse

from catalogo.models import Linea, Operacion
from cuentas.models import Usuario
from desensamble import indicadores, servicios
from desensamble.models import Componente, Falla, Folio, Modelo

pytestmark = pytest.mark.django_db


def _usuario(nombre, rol, pin="1234"):
    u = Usuario(username=nombre, first_name=nombre, is_superuser=(rol == "admin"))
    u.set_pin(pin)
    u.save()
    if rol != "admin":
        u.dar_rol("desensamble", rol)
    return u


@pytest.fixture
def cat():
    cache.clear()
    modelo = Modelo.objects.get(nombre="AX12")  # el del BOM real (Excel)
    c1, c2 = Componente.objects.filter(modelo=modelo, activo=True).order_by("orden")[:2]
    return {
        "linea": Linea.objects.get(codigo="LIN2"), "modelo": modelo, "c1": c1, "c2": c2,
        "operacion": Operacion.objects.get(linea__codigo="LIN2", codigo="OP 2010"),
        "f1": Falla.objects.create(nombre="Mal torque"), "f2": Falla.objects.create(nombre="Fuga interna"),
        "auditor": _usuario("ana", "auditor"), "ing": _usuario("lucia", "ingeniero"),
        "des": _usuario("diego", "desensamble"), "consulta": _usuario("paty", "consulta"),
        "admin": _usuario("jefe", "admin"),
    }


def _post(cat, **cambios):
    datos = {"tipo": "COMPLETA", "linea": cat["linea"].pk, "falla_op": [cat["operacion"].pk] * 2,
             "fecha": "2026-11-12", "turno": "DIA",
             "modelo": cat["modelo"].pk, "obs": "",
             "falla": [cat["f1"].pk, cat["f2"].pk], "falla_cant": ["25", "15"], "falla_est": ["SCRAP", "RECUPERAR"],
             "comp": [cat["c1"].pk, cat["c2"].pk], "comp_cant": ["40", "40"]}
    datos.update(cambios)
    return datos


def _entrar(client, nombre, pin="1234"):
    return client.post(reverse("entrar"), {"usuario": nombre, "pin": pin})


def test_flujo_completo_de_un_folio(client, cat):
    # Validación 1: el auditor crea el folio
    _entrar(client, "ana")
    r = client.post(reverse("desensamble:nuevo"), _post(cat))
    folio = Folio.objects.get()
    assert r.url == reverse("desensamble:creado", args=[folio.pk])
    assert (folio.etapa, folio.cantidad, folio.creado_por) == ("V2", 40, cat["auditor"])
    assert folio.plan() == {"scrap": 25, "recuperar": 15}
    assert [p["estado"] for p in folio.pasos()] == ["hecho", "actual", "pendiente", "pendiente"]

    # Validación 2: Calidad corrige el veredicto y lo envía
    client.post(reverse("salir"))
    _entrar(client, "lucia")
    client.post(reverse("desensamble:validar", args=[folio.pk]),
                {**_post(cat, falla_cant=["10", "30"]), "accion": "enviar"})
    folio.refresh_from_db()
    assert (folio.etapa, folio.validado_por) == ("DES", cat["ing"])
    assert folio.plan() == {"scrap": 10, "recuperar": 30}

    # Desensamble: no cierra si no cuadra; cierra cuando scrap + recuperadas = cantidad
    client.post(reverse("salir"))
    _entrar(client, "diego")
    c1, c2 = folio.componentes.all()
    url = reverse("desensamble:desensamblar", args=[folio.pk])
    r = client.post(url, {f"scrap_{c1.pk}": "10", f"rec_{c1.pk}": "30", f"scrap_{c2.pk}": "5", f"rec_{c2.pk}": "30"})
    assert "faltan 5" in r.content.decode()
    assert Folio.objects.get().etapa == "DES"
    client.post(url, {f"scrap_{c1.pk}": "10", f"rec_{c1.pk}": "30", f"scrap_{c2.pk}": "5", f"rec_{c2.pk}": "35"})
    folio.refresh_from_db()
    assert (folio.etapa, folio.cerrado_por) == ("FIN", cat["des"])
    assert folio.resultado() == {"scrap": 15, "recuperadas": 65, "componentes": 80}
    assert all(p["estado"] == "hecho" for p in folio.pasos())

    k = indicadores.calcular(Folio.objects.all())
    assert (k["finales"], k["scrap"], k["recuperadas"], k["pct_recuperacion"]) == (1, 15, 65, 81.2)


def test_raw_lleva_fallas_y_suma_las_piezas(cat):
    post = _post(cat, tipo="RAW", comp_cant=["12", "8"],
                 **{f"disp_{cat['c1'].pk}": "SCRAP", f"disp_{cat['c2'].pk}": "RECUPERAR"})
    from django.http import QueryDict
    q = QueryDict(mutable=True)
    for k, v in post.items():
        q.setlist(k, v if isinstance(v, list) else [v])
    datos, errores = servicios.leer_formulario(q)
    assert errores == []
    assert datos["cantidad"] == 20  # en raw la cantidad total es la suma de las piezas, no de las fallas
    assert [(f["falla"], f["cantidad"], f["estatus"]) for f in datos["fallas"]] == \
        [(cat["f1"], 25, "SCRAP"), (cat["f2"], 15, "RECUPERAR")]
    assert [c["disposicion"] for c in datos["componentes"]] == ["SCRAP", "RECUPERAR"]


def test_formulario_incompleto_no_crea_folio(client, cat):
    _entrar(client, "ana")
    r = client.post(reverse("desensamble:nuevo"), _post(cat, falla_est=["SCRAP", ""]))
    assert "elige Scrap o Recuperar" in r.content.decode()
    assert not Folio.objects.exists()


@pytest.mark.parametrize("usuario,permitidas,negadas", [
    ("ana", ["desensamble:nuevo"], ["desensamble:por_validar", "desensamble:por_desensamblar", "desensamble:tablero", "desensamble:lista", "desensamble:dashboard"]),
    ("lucia", ["desensamble:por_validar", "desensamble:tablero", "desensamble:lista", "desensamble:dashboard"], ["desensamble:nuevo", "desensamble:por_desensamblar"]),
    ("diego", ["desensamble:por_desensamblar", "desensamble:tablero", "desensamble:lista"], ["desensamble:nuevo", "desensamble:por_validar", "desensamble:dashboard"]),
    ("paty", ["desensamble:tablero", "desensamble:lista", "desensamble:dashboard"], ["desensamble:nuevo", "desensamble:por_validar", "desensamble:por_desensamblar"]),
    ("jefe", ["desensamble:nuevo", "desensamble:por_validar", "desensamble:por_desensamblar", "desensamble:tablero", "desensamble:lista", "desensamble:dashboard"], []),
])
def test_cada_rol_solo_abre_sus_pantallas(client, cat, usuario, permitidas, negadas):
    _entrar(client, usuario)
    for nombre in permitidas:
        assert client.get(reverse(nombre)).status_code == 200, nombre
    for nombre in negadas:
        assert client.get(reverse(nombre)).status_code == 403, nombre
    menu = client.get(reverse(permitidas[0])).content.decode()
    for nombre in negadas:
        assert f'href="{reverse(nombre)}"' not in menu


def test_el_auditor_no_ve_folios_de_otros(client, cat):
    datos, _ = servicios.leer_formulario(_querydict(_post(cat)))
    folio = servicios.crear_folio(datos, cat["admin"])
    _entrar(client, "ana")
    assert client.get(reverse("desensamble:creado", args=[folio.pk])).status_code == 403
    assert client.get(reverse("desensamble:detalle", args=[folio.pk])).status_code == 403


def test_desensamble_no_abre_un_folio_sin_validar(client, cat):
    datos, _ = servicios.leer_formulario(_querydict(_post(cat)))
    folio = servicios.crear_folio(datos, cat["auditor"])
    _entrar(client, "diego")
    assert client.get(reverse("desensamble:desensamblar", args=[folio.pk])).status_code == 302
    with pytest.raises(servicios.ErrorDeProceso):
        servicios.cerrar_folio(folio.pk, {}, "", cat["des"])


def test_cancelar_y_exportar(client, cat):
    datos, _ = servicios.leer_formulario(_querydict(_post(cat)))
    folio = servicios.crear_folio(datos, cat["auditor"])
    _entrar(client, "lucia")
    client.post(reverse("desensamble:cancelar", args=[folio.pk]), {"motivo": "Capturado dos veces"})
    folio.refresh_from_db()
    assert folio.etapa == "CAN"
    assert [p["estado"] for p in folio.pasos()] == ["hecho", "cancelado", "pendiente", "pendiente"]
    assert indicadores.calcular(Folio.objects.all())["total"] == 0
    r = client.get(reverse("desensamble:exportar"))
    assert r.status_code == 200 and r.content[:2] == b"PK"


def test_pin_incorrecto_y_bloqueo(client, cat):
    for _ in range(5):
        r = _entrar(client, "ana", "0000")
        assert "incorrecto" in r.content.decode()
    r = _entrar(client, "ana", "1234")  # ya bloqueado aunque el PIN sea correcto
    assert "Demasiados intentos" in r.content.decode()


def test_admin_entra_al_panel_con_su_pin(client, cat):
    _entrar(client, "jefe")
    assert client.get("/admin/").status_code == 200
    client.post(reverse("salir"))
    _entrar(client, "lucia")
    assert client.get("/admin/").status_code == 302


@pytest.mark.parametrize("usuario,pantalla", [("diego", "desensamble:por_desensamblar"), ("lucia", "desensamble:por_validar"),
                                              ("paty", "desensamble:tablero")])
def test_bandejas_y_tablero_se_actualizan_solos(client, cat, usuario, pantalla):
    datos, _ = servicios.leer_formulario(_querydict(_post(cat)))
    folio = servicios.crear_folio(datos, cat["auditor"])
    servicios.corregir_folio(folio.pk, datos, cat["ing"], enviar=(pantalla != "desensamble:por_validar"))
    _entrar(client, usuario)
    html = client.get(reverse(pantalla)).content.decode()
    assert 'data-auto="15"' in html and "vivo.js" in html
    assert f'data-folio="{folio.pk}' in html


def test_formularios_no_se_recargan_solos(client, cat):
    _entrar(client, "ana")
    assert "vivo.js" not in client.get(reverse("desensamble:nuevo")).content.decode()


def _querydict(post):
    from django.http import QueryDict
    q = QueryDict(mutable=True)
    for k, v in post.items():
        q.setlist(k, v if isinstance(v, list) else [v])
    return q
