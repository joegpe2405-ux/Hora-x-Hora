"""Captura de datos: lo que venga en el formulario (vacío, letras, negativos, números enormes, ids de otro
modelo...) se rechaza con un mensaje claro. Nunca un error 500, nunca un folio a medias o con datos perdidos."""
import json
import re

import pytest
from django.urls import reverse

from catalogo.models import Linea, Operacion
from cuentas.models import Usuario
from desensamble import servicios
from desensamble.models import Componente, Falla, Folio, FolioComponente, Modelo

pytestmark = pytest.mark.django_db

RAROS = ["", "abc", "-1", "1.5", "1,000", "²", "１２", "99999999999999999999999", "100000", " ", "0x10", "1e3",
         "NaN", "<script>"]


@pytest.fixture
def cat(db):
    falla = Falla.objects.create(nombre="Fuga interna")
    modelo = Modelo.objects.get(nombre="GEO")
    comps = list(modelo.componentes.filter(activo=True))
    gente = {}
    for nombre, rol in (("ana", "auditor"), ("lucia", "ingeniero"), ("diego", "desensamble"), ("paty", "consulta")):
        u = Usuario.objects.create_user(username=nombre, first_name=nombre.title())
        u.dar_rol("desensamble", rol)
        gente[nombre] = u
    return {"falla": falla, "modelo": modelo, "comps": comps, "linea": Linea.objects.get(codigo="LIN2"),
            "operacion": Operacion.objects.get(linea__codigo="LIN2", codigo="OP 2010"), **gente}


def _post(cat, **cambios):
    c1, c2 = cat["comps"][:2]
    d = {"tipo": "COMPLETA", "linea": cat["linea"].pk, "falla_op": [cat["operacion"].pk], "fecha": "2026-11-12",
         "turno": "DIA", "modelo": cat["modelo"].pk, "obs": "", "falla": [cat["falla"].pk], "falla_cant": ["5"],
         "falla_est": ["SCRAP"], "comp": [c1.pk, c2.pk], "comp_cant": ["5", "5"]}
    d.update(cambios)
    return d


def _entrar(client, u):
    client.force_login(u)
    return client


def _nuevo(client, cat, **cambios):
    _entrar(client, cat["ana"])
    return client.post(reverse("desensamble:nuevo"), _post(cat, **cambios))


@pytest.mark.parametrize("campo", ["linea", "falla_op", "modelo", "tipo", "turno", "fecha"])
@pytest.mark.parametrize("valor", RAROS)
def test_campos_de_la_hoja_con_valores_raros(client, cat, campo, valor):
    r = _nuevo(client, cat, **{campo: valor})
    assert r.status_code == 200
    assert "Revisa lo siguiente" in r.content.decode()
    assert not Folio.objects.exists()


@pytest.mark.parametrize("valor", RAROS)
def test_cantidades_de_componente_raras(client, cat, valor):
    r = _nuevo(client, cat, comp_cant=[valor, valor])
    assert r.status_code == 200
    assert not Folio.objects.exists()
    html = r.content.decode()
    assert "número entero" in html or "al menos un componente" in html


@pytest.mark.parametrize("valor", RAROS)
def test_cantidades_de_falla_raras(client, cat, valor):
    r = _nuevo(client, cat, falla_cant=[valor])
    assert r.status_code == 200 and not Folio.objects.exists()


@pytest.mark.parametrize("valor", RAROS + ["999999"])
def test_ids_de_falla_y_componente_raros(client, cat, valor):
    r = _nuevo(client, cat, falla=[valor], comp=[valor, valor])
    assert r.status_code == 200 and not Folio.objects.exists()


def test_listas_desparejas_no_truenan(client, cat):
    c1, c2 = cat["comps"][:2]
    r = _nuevo(client, cat, falla=[cat["falla"].pk, cat["falla"].pk], falla_cant=["3"], falla_est=[],
               comp=[c1.pk, c2.pk], comp_cant=["4"])
    assert r.status_code == 200 and not Folio.objects.exists()


def test_cantidad_maxima(client, cat):
    assert _nuevo(client, cat, falla_cant=["99999"], comp_cant=["99999", "1"]).status_code == 302
    r = _nuevo(client, cat, falla_cant=["100000"])
    assert r.status_code == 200 and "entre 1 y 99,999" in r.content.decode()


def test_componente_de_otro_modelo_o_inactivo_no_entra(client, cat):
    ajeno = Componente.objects.filter(activo=True).exclude(modelo=cat["modelo"]).first()
    viejo = Componente.objects.create(modelo=cat["modelo"], nombre="Pieza vieja", no_parte="X", activo=False)
    c1 = cat["comps"][0]
    r = _nuevo(client, cat, comp=[c1.pk, ajeno.pk, viejo.pk], comp_cant=["5", "5", "5"])
    assert r.status_code == 302
    assert list(Folio.objects.get().componentes.values_list("nombre", flat=True)) == [c1.nombre]


def test_componente_repetido_en_el_post_cuenta_una_vez(client, cat):
    c1 = cat["comps"][0]
    assert _nuevo(client, cat, tipo="RAW", comp=[c1.pk, c1.pk], comp_cant=["5", "7"],
                  **{f"disp_{c1.pk}": "SCRAP"}).status_code == 302
    assert list(Folio.objects.get().componentes.values_list("cantidad", flat=True)) == [5]


def test_fecha_futura_no(client, cat):
    r = _nuevo(client, cat, fecha="2999-01-01")
    assert "no puede ser futura" in r.content.decode() and not Folio.objects.exists()


# ---------------------------------------------------------------- raw: disposición
def test_raw_sin_disposicion_no_se_crea_y_avisa_cual_falta(client, cat):
    c1, c2 = cat["comps"][:2]
    r = _nuevo(client, cat, tipo="RAW", comp_cant=["3", "0"], **{f"disp_{c1.pk}": ""})
    html = r.content.decode()
    assert r.status_code == 200 and not Folio.objects.exists()
    assert f"{c1.nombre} ({c1.no_parte}): elige la disposición" in html
    assert c2.nombre + " (" + c2.no_parte + "): elige" not in html  # el que va en 0 no la pide


@pytest.mark.parametrize("valor", ["scrap", "OTRA", "1", "<b>"])
def test_raw_disposicion_invalida(client, cat, valor):
    c1 = cat["comps"][0]
    r = _nuevo(client, cat, tipo="RAW", comp_cant=["3", ""], **{f"disp_{c1.pk}": valor})
    assert r.status_code == 200 and not Folio.objects.exists()


def test_raw_lleva_fallas_igual_que_completa_y_completa_ignora_disposicion(client, cat):
    """Raw también lleva su plan de retrabajo (fallas); su cantidad total y su plan salen de las piezas."""
    c1, c2 = cat["comps"][:2]
    assert _nuevo(client, cat, tipo="RAW", **{f"disp_{c1.pk}": "SCRAP", f"disp_{c2.pk}": "RECUPERAR"}).status_code == 302
    raw = Folio.objects.get()
    assert [(f.falla, f.cantidad, f.operacion, f.estatus) for f in raw.fallas.all()] == \
        [(cat["falla"], 5, cat["operacion"], "SCRAP")]
    assert raw.cantidad == 10 and raw.plan() == {"scrap": 5, "recuperar": 5}
    assert raw.plan_fallas() == {"scrap": 5, "recuperar": 0}
    assert _nuevo(client, cat, **{f"disp_{c1.pk}": "SCRAP"}).status_code == 302
    completa = Folio.objects.exclude(pk=raw.pk).get()
    assert set(completa.componentes.values_list("disposicion", flat=True)) == {""}
    assert completa.plan() == {"scrap": 5, "recuperar": 0}


def test_error_conserva_lo_capturado_incluida_la_disposicion(client, cat):
    c1, c2 = cat["comps"][:2]
    r = _nuevo(client, cat, tipo="RAW", turno="", comp_cant=["3", "4"],
               **{f"disp_{c1.pk}": "SCRAP", f"disp_{c2.pk}": "RECUPERAR"})
    estado = json.loads(re.search(r'<script id="estado" type="application/json">(.*?)</script>',
                                  r.content.decode(), re.S).group(1))
    assert estado["tipo"] == "RAW" and estado["comps"][str(c1.pk)] == {"cant": "3", "disp": "SCRAP"}
    assert estado["comps"][str(c2.pk)] == {"cant": "4", "disp": "RECUPERAR"}


def test_cambiar_de_raw_a_completa_en_validacion_2(client, cat):
    c1, c2 = cat["comps"][:2]
    _nuevo(client, cat, tipo="RAW", **{f"disp_{c1.pk}": "SCRAP", f"disp_{c2.pk}": "SCRAP"})
    folio = Folio.objects.get()
    _entrar(client, cat["lucia"])
    r = client.post(reverse("desensamble:validar", args=[folio.pk]), {**_post(cat), "accion": "enviar"})
    assert r.status_code == 302
    folio.refresh_from_db()
    assert folio.tipo == "COMPLETA" and folio.plan() == {"scrap": 5, "recuperar": 0}
    assert set(folio.componentes.values_list("disposicion", flat=True)) == {""}


# ---------------------------------------------------------------- Validación 2 con catálogo que cambió
def test_validacion_2_conserva_lo_que_salio_del_bom(client, cat):
    """Si el BOM cambia mientras el folio espera, Calidad sigue viendo y guardando lo capturado."""
    c1, c2 = cat["comps"][:2]
    _nuevo(client, cat)
    folio = Folio.objects.get()
    Componente.objects.filter(pk=c2.pk).update(activo=False)
    Modelo.objects.filter(pk=cat["modelo"].pk).update(activo=False)
    Linea.objects.filter(pk=cat["linea"].pk).update(activa=False)
    Falla.objects.filter(pk=cat["falla"].pk).update(activa=False)

    _entrar(client, cat["lucia"])
    url = reverse("desensamble:validar", args=[folio.pk])
    html = client.get(url).content.decode()
    datos = json.loads(re.search(r'<script id="datos" type="application/json">(.*?)</script>', html, re.S).group(1))
    ids = [c["id"] for c in datos["componentes"][str(cat["modelo"].pk)]]
    assert c2.pk in ids and next(c for c in datos["componentes"][str(cat["modelo"].pk)] if c["id"] == c2.pk)["baja"]
    assert f'value="{cat["modelo"].pk}"' in html and f'value="{cat["linea"].pk}"' in html
    assert cat["falla"].pk in [f["id"] for f in datos["fallas"]]

    r = client.post(url, {**_post(cat), "accion": "enviar"})
    assert r.status_code == 302, r.content.decode()[:3000]
    folio.refresh_from_db()
    assert folio.etapa == "DES"
    assert list(folio.componentes.values_list("componente_id", flat=True)) == [c1.pk, c2.pk]

    # En un folio nuevo, lo desactivado ya no se puede usar
    _entrar(client, cat["ana"])
    r = client.post(reverse("desensamble:nuevo"), _post(cat))
    assert r.status_code == 200 and "Elige el modelo" in r.content.decode()


def test_folio_con_renglon_sin_catalogo_no_pierde_datos(client, cat):
    _nuevo(client, cat)
    folio = Folio.objects.get()
    FolioComponente.objects.create(folio=folio, componente=None, nombre="Agregado a mano", cantidad=2)
    _entrar(client, cat["lucia"])
    r = client.post(reverse("desensamble:validar", args=[folio.pk]), {**_post(cat), "accion": "enviar"})
    assert r.status_code == 200 and "corrígelo desde Administración" in r.content.decode()
    assert folio.componentes.count() == 3 and Folio.objects.get().etapa == "V2"


def test_componente_usado_en_folio_no_se_puede_borrar(client, cat):
    from django.db.models import ProtectedError
    _nuevo(client, cat)
    with pytest.raises(ProtectedError):
        cat["comps"][0].delete()


# ---------------------------------------------------------------- Desensamble
@pytest.fixture
def en_desensamble(client, cat):
    _nuevo(client, cat)
    folio = Folio.objects.get()
    datos, errores = servicios.leer_formulario(_qd(_post(cat)), folio)
    assert not errores
    servicios.corregir_folio(folio.pk, datos, cat["lucia"], enviar=True)
    _entrar(client, cat["diego"])
    return folio


@pytest.mark.parametrize("valor", RAROS)
def test_desensamble_con_valores_raros(client, cat, en_desensamble, valor):
    folio = en_desensamble
    c1, c2 = folio.componentes.all()
    r = client.post(reverse("desensamble:desensamblar", args=[folio.pk]),
                    {f"scrap_{c1.pk}": valor, f"rec_{c1.pk}": "5", f"scrap_{c2.pk}": "0", f"rec_{c2.pk}": valor})
    assert r.status_code == 200 and Folio.objects.get().etapa == "DES"
    assert 'class="caja-error"' in r.content.decode()


def test_desensamble_dos_veces_no_trona(client, cat, en_desensamble):
    folio = en_desensamble
    c1, c2 = folio.componentes.all()
    datos = {f"scrap_{c1.pk}": "1", f"rec_{c1.pk}": "4", f"scrap_{c2.pk}": "0", f"rec_{c2.pk}": "5"}
    url = reverse("desensamble:desensamblar", args=[folio.pk])
    assert client.post(url, datos).status_code == 302
    r = client.post(url, datos)  # doble clic / pestaña vieja
    assert r.status_code == 302 and r.url == reverse("desensamble:detalle", args=[folio.pk])
    assert Folio.objects.get().resultado() == {"scrap": 1, "recuperadas": 9, "componentes": 10}


def test_cancelar_sin_motivo_avisa(client, cat):
    _nuevo(client, cat)
    folio = Folio.objects.get()
    _entrar(client, cat["lucia"])
    r = client.post(reverse("desensamble:cancelar", args=[folio.pk]), {"motivo": "  "}, follow=True)
    assert r.status_code == 200 and "Escribe el motivo" in r.content.decode()
    assert Folio.objects.get().etapa == "V2"


# ---------------------------------------------------------------- consultas con parámetros raros
@pytest.mark.parametrize("valor", RAROS)
def test_filtros_y_buscador_con_valores_raros(client, cat, valor):
    _nuevo(client, cat)
    _entrar(client, cat["paty"])
    for nombre in ("desensamble:lista", "desensamble:dashboard", "desensamble:exportar"):
        r = client.get(reverse(nombre), {"linea": valor, "modelo": valor, "etapa": valor, "desde": valor,
                                         "hasta": valor, "p": valor})
        assert r.status_code == 200, nombre
    r = client.get(reverse("desensamble:buscar"), {"q": valor})
    assert r.status_code == 302


@pytest.mark.parametrize("nombre", ["detalle", "validar", "desensamblar", "creado"])
def test_folio_que_no_existe_da_404(client, cat, nombre):
    _entrar(client, Usuario.objects.create_user(username="jefe", is_superuser=True))
    assert client.get(reverse(f"desensamble:{nombre}", args=[99999999999999999999])).status_code == 404


def test_buscar_con_ceros_a_la_izquierda(client, cat):
    _nuevo(client, cat)
    folio = Folio.objects.get()
    _entrar(client, cat["paty"])
    r = client.get(reverse("desensamble:buscar"), {"q": f"Folio 000000000000000000{folio.pk}"})
    assert r.url == reverse("desensamble:detalle", args=[folio.pk])


# ---------------------------------------------------------------- Administración
def test_admin_de_modelos_y_folios_sin_error_500(client, cat):
    _nuevo(client, cat, tipo="RAW", **{f"disp_{cat['comps'][0].pk}": "SCRAP", f"disp_{cat['comps'][1].pk}": "SCRAP"})
    folio = Folio.objects.get()
    jefe = Usuario.objects.create_user(username="jefe", is_superuser=True)
    _entrar(client, jefe)
    for url in ("/admin/desensamble/modelo/", f"/admin/desensamble/modelo/{cat['modelo'].pk}/change/",
                "/admin/desensamble/folio/", f"/admin/desensamble/folio/{folio.pk}/change/",
                f"/admin/desensamble/modelo/{cat['modelo'].pk}/delete/", "/admin/desensamble/falla/"):
        assert client.get(url).status_code == 200, url
    # Borrar desde el modelo un componente que ya usa un folio: avisa en vez de tronar
    html = client.get(f"/admin/desensamble/modelo/{cat['modelo'].pk}/change/").content.decode()
    usado = cat["comps"][0]
    datos = _formulario_admin(html)
    i = next(k.split("-")[1] for k, v in datos.items() if k.endswith("-id") and v == str(usado.pk))
    datos[f"componentes-{i}-DELETE"] = "on"
    r = client.post(f"/admin/desensamble/modelo/{cat['modelo'].pk}/change/", datos)
    assert r.status_code == 200 and Componente.objects.filter(pk=usado.pk).exists()
    # Borrar el modelo con folios: Django muestra que está protegido
    r = client.post(f"/admin/desensamble/modelo/{cat['modelo'].pk}/delete/", {"post": "yes"})
    assert r.status_code == 200 and Modelo.objects.filter(pk=cat["modelo"].pk).exists()


def _formulario_admin(html):
    """Lee los <input>/<select> del formulario del admin como los mandaría el navegador."""
    datos = {}
    for m in re.finditer(r'<input([^>]*)>', html):
        a = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1)))
        if "name" not in a or a.get("type") in ("submit", "button", "file"):
            continue
        if a.get("type") == "checkbox":
            if "checked" in m.group(1):
                datos[a["name"]] = "on"
            continue
        datos[a["name"]] = a.get("value", "")
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', html, re.S):
        sel = re.search(r'<option value="([^"]*)"[^>]*selected', m.group(2))
        datos[m.group(1)] = sel.group(1) if sel else ""
    for m in re.finditer(r'<textarea[^>]*name="([^"]+)"[^>]*>(.*?)</textarea>', html, re.S):
        datos[m.group(1)] = m.group(2).strip()
    return datos


def _qd(post):
    from django.http import QueryDict
    q = QueryDict(mutable=True)
    for k, v in post.items():
        q.setlist(k, v if isinstance(v, list) else [v])
    return q
