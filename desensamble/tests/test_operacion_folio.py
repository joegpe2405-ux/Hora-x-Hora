"""Operación por renglón: cada falla (en válvula completa y en raw) lleva su operación. Las piezas de raw ya no la
llevan (calidad, 23/11: «quita toda la columna de operación solo en raw»). Es obligatoria, solo se vale una de la línea
del folio, y llega igual a Validación 2, Desensamble, detalle y Excel. Los folios de antes conservan lo que tenían."""
import importlib
import json
import re
from io import BytesIO

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from catalogo.models import Linea, Operacion
from cuentas.models import Usuario
from desensamble.models import Componente, Falla, Folio, FolioComponente, FolioFalla, Modelo

pytestmark = pytest.mark.django_db
LINEAS = ["LIN2", "LIN3", "LIN4", "EMP1", "EMP2", "EMP3", "LIN5"]


def _cliente(nombre, *roles):
    u = Usuario.objects.create_user(username=nombre, first_name=nombre.title())
    for r in roles:
        u.agregar_rol("desensamble", r)
    c = Client()
    c.force_login(u)
    return c, u


@pytest.fixture
def gente(db):
    for n in ("Mal torque", "Fuga interna"):
        Falla.objects.get_or_create(nombre=n)
    return {"aud": _cliente("ana", "auditor"), "ing": _cliente("lucia", "ingeniero"),
            "des": _cliente("diego", "desensamble"), "con": _cliente("paty", "consulta")}


def _fallas():
    return Falla.objects.get(nombre="Mal torque"), Falla.objects.get(nombre="Fuga interna")


def _completa(linea, ops, **cambios):
    """Válvula completa con una falla por operación (3 piezas cada una)."""
    modelo = Modelo.objects.get(nombre="UV62")
    c = Componente.objects.filter(modelo=modelo, activo=True).order_by("orden").first()
    f1, f2 = _fallas()
    d = {"tipo": "COMPLETA", "linea": linea.pk, "fecha": "2026-11-12", "turno": "DIA", "modelo": modelo.pk,
         "obs": "", "falla": [(f1, f2)[i % 2].pk for i in range(len(ops))], "falla_cant": ["3"] * len(ops),
         "falla_op": [o.pk if o else "" for o in ops], "falla_est": ["SCRAP"] * len(ops),
         "comp": [c.pk], "comp_cant": [str(3 * len(ops))]}
    d.update(cambios)
    return d


def _raw(linea, piezas=1, **cambios):
    """Raw con `piezas` componentes: el i lleva i+1 piezas, a recuperar (sin operación: va en las fallas). Lleva su
    plan de retrabajo: una falla (1 pieza a scrap) con la primera operación de la línea."""
    modelo = Modelo.objects.get(nombre="UV62")
    comps = list(Componente.objects.filter(modelo=modelo, activo=True).order_by("orden"))[:piezas]
    op_falla = linea.operaciones.filter(activa=True).order_by("orden", "id").first()
    d = {"tipo": "RAW", "linea": linea.pk, "fecha": "2026-11-12", "turno": "DIA", "modelo": modelo.pk, "obs": "",
         "falla": [_fallas()[0].pk], "falla_cant": ["1"], "falla_op": [op_falla.pk], "falla_est": ["SCRAP"],
         "comp": [c.pk for c in comps], "comp_cant": [str(i + 1) for i in range(len(comps))]}
    for c in comps:
        d[f"disp_{c.pk}"] = "RECUPERAR"
    d.update(cambios)
    return d, comps


def _datos(html):
    return json.loads(re.search(r'<script id="datos" type="application/json">(.*?)</script>', html, re.S).group(1))


def _estado(html):
    return json.loads(re.search(r'<script id="estado" type="application/json">(.*?)</script>', html, re.S).group(1))


def _errores(r):
    return re.findall(r"<li>(.*?)</li>", r.content.decode().split("Revisa lo siguiente")[-1].split("</ul>")[0])


def test_el_formulario_trae_las_operaciones_de_cada_linea_y_ya_no_arriba(gente):
    c, _ = gente["aud"]
    html = c.get(reverse("desensamble:nuevo")).content.decode()
    assert 'name="operacion"' not in html  # ya no va arriba: va en cada renglón
    assert "<th>Operación</th>" in html
    datos = _datos(html)
    for linea in Linea.objects.filter(activa=True):
        esperado = [{"id": o.pk, "nombre": str(o), "nota": o.comentario, "baja": False}
                    for o in linea.operaciones.filter(activa=True).order_by("orden", "id")]
        assert esperado and datos["operaciones"][str(linea.pk)] == esperado, linea.codigo


@pytest.mark.parametrize("codigo", LINEAS)
def test_cada_falla_lleva_su_operacion_de_la_linea(gente, codigo):
    c, _ = gente["aud"]
    linea = Linea.objects.get(codigo=codigo)
    ops = list(linea.operaciones.filter(activa=True).order_by("orden"))
    r = c.post(reverse("desensamble:nuevo"), _completa(linea, ops))  # una falla por cada operación de la línea
    assert r.status_code == 302, _errores(r)
    folio = Folio.objects.get()
    assert [(f.cantidad, f.operacion) for f in folio.fallas.order_by("id")] == [(3, o) for o in ops]
    assert folio.cantidad == 3 * len(ops)
    # Una operación de otra línea en cualquier renglón: no se genera
    ajena = Operacion.objects.exclude(linea=linea).first()
    r = c.post(reverse("desensamble:nuevo"), _completa(linea, [ops[0], ajena]))
    assert r.status_code == 200 and _errores(r) == [f"Falla 2: elige la operación (de la línea {codigo})."]
    assert Folio.objects.count() == 1


@pytest.mark.parametrize("codigo", LINEAS)
def test_raw_la_operacion_va_en_cada_falla_y_no_en_las_piezas(gente, codigo):
    c, _ = gente["aud"]
    linea = Linea.objects.get(codigo=codigo)
    ops = (list(linea.operaciones.filter(activa=True).order_by("orden")) * 2)[:2]
    f1, f2 = _fallas()
    datos, comps = _raw(linea, 3, falla=[f1.pk, f2.pk], falla_cant=["2", "1"], falla_op=[o.pk for o in ops],
                        falla_est=["SCRAP", "RECUPERAR"])
    datos[f"op_{comps[0].pk}"] = ops[0].pk  # una página vieja que todavía la mande: se ignora
    r = c.post(reverse("desensamble:nuevo"), datos)
    assert r.status_code == 302, _errores(r)
    folio = Folio.objects.get()
    assert [(x.componente, x.cantidad, x.operacion, x.disposicion) for x in folio.componentes.order_by("id")] == \
        [(comp, i + 1, None, "RECUPERAR") for i, comp in enumerate(comps)]
    assert [f.operacion for f in folio.fallas.order_by("id")] == ops
    # Una operación de otra línea en una falla: no se genera
    ajena = Operacion.objects.exclude(linea=linea).first()
    datos["falla_op"] = [ops[0].pk, ajena.pk]
    r = c.post(reverse("desensamble:nuevo"), datos)
    assert r.status_code == 200 and _errores(r) == [f"Falla 2: elige la operación (de la línea {codigo})."]
    assert Folio.objects.count() == 1


def test_sin_operacion_en_un_renglon_no_se_genera_y_se_conserva_lo_escrito(gente):
    c, _ = gente["aud"]
    lin3 = Linea.objects.get(codigo="LIN3")
    op = lin3.operaciones.get(codigo="OP 3025")
    r = c.post(reverse("desensamble:nuevo"), _completa(lin3, [op, None]))
    assert _errores(r) == ["Falla 2: elige la operación (de la línea LIN3)."]
    assert [(x["op"], x["cant"]) for x in _estado(r.content.decode())["fallas"]] == [(str(op.pk), "3"), ("", "3")]
    datos, comps = _raw(lin3, 2, falla_op=[""])
    r = c.post(reverse("desensamble:nuevo"), datos)
    assert _errores(r) == ["Falla 1: elige la operación (de la línea LIN3)."]
    assert _estado(r.content.decode())["comps"][str(comps[1].pk)] == {"cant": "2", "disp": "RECUPERAR"}
    assert not Folio.objects.exists()


def test_las_piezas_raw_no_piden_operacion(gente):
    c, _ = gente["aud"]
    lin4 = Linea.objects.get(codigo="LIN4")
    datos, comps = _raw(lin4, 2)
    datos["comp_cant"] = ["2", "0"]
    r = c.post(reverse("desensamble:nuevo"), datos)
    assert r.status_code == 302, _errores(r)
    assert [(x.cantidad, x.operacion) for x in Folio.objects.get().componentes.all()] == [(2, None)]


@pytest.mark.parametrize("valor", ["", "abc", "-1", "1.5", "99999999999999999999999", "<script>", " "])
def test_operacion_con_valores_raros(gente, valor):
    c, _ = gente["aud"]
    lin2 = Linea.objects.get(codigo="LIN2")
    d = _completa(lin2, [lin2.operaciones.first()])
    d["falla_op"] = [valor]
    r = c.post(reverse("desensamble:nuevo"), d)
    assert r.status_code == 200 and "Falla 1: elige la operación (de la línea LIN2)." in _errores(r)
    datos, comps = _raw(lin2, 1, falla_op=[valor])
    r = c.post(reverse("desensamble:nuevo"), datos)
    assert r.status_code == 200 and "Falla 1: elige la operación (de la línea LIN2)." in _errores(r)
    assert not Folio.objects.exists()


def test_faltan_columnas_de_operacion_no_truena(gente):
    """Una página vieja (sin la columna) o renglones de más: se pide la operación, nunca error 500."""
    c, _ = gente["aud"]
    lin2 = Linea.objects.get(codigo="LIN2")
    d = _completa(lin2, [lin2.operaciones.first()] * 2)
    d.pop("falla_op")
    r = c.post(reverse("desensamble:nuevo"), d)
    assert r.status_code == 200 and len(_errores(r)) == 2
    d["falla_op"] = [lin2.operaciones.first().pk]  # menos operaciones que fallas
    r = c.post(reverse("desensamble:nuevo"), d)
    assert _errores(r) == ["Falla 2: elige la operación (de la línea LIN2)."]


def test_operacion_desactivada_no_sale_en_folios_nuevos(gente):
    c, _ = gente["aud"]
    lin4 = Linea.objects.get(codigo="LIN4")
    op = lin4.operaciones.get(codigo="4030")
    op.activa = False
    op.save()
    datos = _datos(c.get(reverse("desensamble:nuevo")).content.decode())
    assert op.pk not in [o["id"] for o in datos["operaciones"][str(lin4.pk)]]
    r = c.post(reverse("desensamble:nuevo"), _completa(lin4, [op]))
    assert r.status_code == 200 and not Folio.objects.exists()


def test_validacion_2_corrige_operaciones_y_conserva_las_desactivadas(gente):
    ca, _ = gente["aud"]
    ci, _ = gente["ing"]
    lin3 = Linea.objects.get(codigo="LIN3")
    o1, o2, o3 = (lin3.operaciones.get(codigo=c) for c in ("OP 3025", "OP 3010", "OP 3050"))
    ca.post(reverse("desensamble:nuevo"), _completa(lin3, [o1, o2]))
    folio = Folio.objects.get()
    # Después de capturarlo, OP 3025 sale de la hoja: Calidad la sigue viendo en ese folio
    Operacion.objects.filter(pk=o1.pk).update(activa=False)
    url = reverse("desensamble:validar", args=[folio.pk])
    html = ci.get(url).content.decode()
    assert [x["op"] for x in _estado(html)["fallas"]] == [str(o1.pk), str(o2.pk)]
    assert {"id": o1.pk, "nombre": "OP 3025 - Torque", "nota": o1.comentario, "baja": True} in \
        _datos(html)["operaciones"][str(lin3.pk)]
    r = ci.post(url, {**_completa(lin3, [o1, o3]), "accion": "enviar"})
    assert r.status_code == 302, _errores(r)
    folio.refresh_from_db()
    assert folio.etapa == "DES" and [f.operacion for f in folio.fallas.order_by("id")] == [o1, o3]
    # Ya quitada de todos los renglones, la desactivada no se puede volver a poner
    ci.post(url, {**_completa(lin3, [o2, o3]), "accion": "guardar"})
    r = ci.post(url, {**_completa(lin3, [o1, o3]), "accion": "guardar"})
    assert r.status_code == 200 and "Falla 1: elige la operación (de la línea LIN3)." in _errores(r)


def test_cambiar_la_linea_pide_operaciones_de_la_nueva_linea(gente):
    ca, _ = gente["aud"]
    ci, _ = gente["ing"]
    lin2, emp2 = Linea.objects.get(codigo="LIN2"), Linea.objects.get(codigo="EMP2")
    op = lin2.operaciones.get(codigo="OP 2010")
    ca.post(reverse("desensamble:nuevo"), _completa(lin2, [op]))
    folio = Folio.objects.get()
    url = reverse("desensamble:validar", args=[folio.pk])
    r = ci.post(url, {**_completa(emp2, [op]), "accion": "enviar"})  # línea nueva, operación vieja
    assert _errores(r) == ["Falla 1: elige la operación (de la línea EMP2)."]
    folio.refresh_from_db()
    assert (folio.linea, folio.etapa) == (lin2, "V2")
    nueva = emp2.operaciones.get(codigo="2130-A")
    r = ci.post(url, {**_completa(emp2, [nueva]), "accion": "enviar"})
    assert r.status_code == 302
    folio.refresh_from_db()
    assert (folio.linea, folio.fallas.get().operacion, folio.etapa) == (emp2, nueva, "DES")


def _excel(cliente, hoja, columnas):
    filas = list(load_workbook(BytesIO(cliente.get(reverse("desensamble:exportar")).content))[hoja]
                 .iter_rows(values_only=True))
    col = {enc: i for i, enc in enumerate(filas[0])}
    return [tuple(f[col[k]] for k in columnas) for f in filas[1:]]


def test_completa_la_operacion_de_cada_falla_llega_a_todas_las_etapas(gente):
    ca, _ = gente["aud"]
    emp2 = Linea.objects.get(codigo="EMP2")
    o1, o2 = emp2.operaciones.get(codigo="2130-B"), emp2.operaciones.get(codigo="2110")
    ca.post(reverse("desensamble:nuevo"), _completa(emp2, [o1, o2]))
    folio = Folio.objects.get()
    ci, _ = gente["ing"]
    html = ci.get(reverse("desensamble:validar", args=[folio.pk])).content.decode()
    assert "<th>Operación</th>" in html
    ci.post(reverse("desensamble:validar", args=[folio.pk]), {**_completa(emp2, [o1, o2]), "accion": "enviar"})
    cd, _ = gente["des"]
    html = cd.get(reverse("desensamble:desensamblar", args=[folio.pk])).content.decode()
    assert "<td>2130-B - Package</td>" in html and "<td>2110 - Stud Bolt</td>" in html
    fc = folio.componentes.get()
    r = cd.post(reverse("desensamble:desensamblar", args=[folio.pk]), {f"scrap_{fc.pk}": "6", f"rec_{fc.pk}": "0"})
    assert r.status_code == 302
    cc, _ = gente["con"]
    html = cc.get(reverse("desensamble:detalle", args=[folio.pk])).content.decode()
    assert "<td>2130-B - Package</td>" in html and "<td>2110 - Stud Bolt</td>" in html
    f1, f2 = _fallas()
    assert _excel(cc, "Fallas", ("Falla", "Piezas", "Operación", "Estatus")) == \
        [(f1.nombre, 3, "2130-B - Package", "Scrap"), (f2.nombre, 3, "2110 - Stud Bolt", "Scrap")]
    libro = load_workbook(BytesIO(cc.get(reverse("desensamble:exportar")).content))
    assert not any("Operación" in str(c.value) for c in libro["Componentes"][1])  # va en las fallas


def test_raw_la_operacion_que_ya_traia_una_pieza_se_conserva_al_corregir(gente):
    """Raw capturados mientras las piezas llevaban operación (23/11): si Calidad los corrige no se pierde,
    mientras el folio siga en la misma línea (de otra línea ya no aplicaría)."""
    ca, _ = gente["aud"]
    lin5, emp2 = Linea.objects.get(codigo="LIN5"), Linea.objects.get(codigo="EMP2")
    datos, comps = _raw(lin5, 2)
    assert ca.post(reverse("desensamble:nuevo"), datos).status_code == 302
    folio = Folio.objects.get()
    op = lin5.operaciones.order_by("orden").first()
    folio.componentes.update(operacion=op)  # como quedaron capturadas antes de quitar la columna
    ci, _ = gente["ing"]
    url = reverse("desensamble:validar", args=[folio.pk])
    r = ci.post(url, {**datos, "accion": "guardar"})
    assert r.status_code == 302, _errores(r)
    assert [x.operacion for x in folio.componentes.order_by("id")] == [op, op]
    otra = emp2.operaciones.order_by("orden").first()
    r = ci.post(url, {**datos, "linea": emp2.pk, "falla_op": [otra.pk], "accion": "guardar"})
    assert r.status_code == 302, _errores(r)
    assert [x.operacion for x in folio.componentes.order_by("id")] == [None, None]


def test_folio_de_antes_sin_operacion_sigue_funcionando(gente):
    """Un raw de antes no traía fallas ni operación: no se muestra un plan de retrabajo vacío, Desensamble lo
    cierra, y si Calidad lo corrige tiene que agregar al menos una falla (con su operación)."""
    _, ana = gente["aud"]
    emp1 = Linea.objects.get(codigo="EMP1")
    modelo = Modelo.objects.get(nombre="UV62")
    comp = Componente.objects.filter(modelo=modelo, activo=True).first()
    folio = Folio.objects.create(tipo="RAW", linea=emp1, fecha=timezone.localdate(), turno="DIA", modelo=modelo,
                                 cantidad=2, creado_por=ana, etapa="DES")
    fc = folio.componentes.create(componente=comp, nombre=comp.nombre, no_parte=comp.no_parte, cantidad=2,
                                  disposicion="SCRAP")
    cc, _ = gente["con"]
    html = cc.get(reverse("desensamble:detalle", args=[folio.pk])).content.decode()
    assert "Plan de retrabajo" not in html
    ci, _ = gente["ing"]
    url = reverse("desensamble:validar", args=[folio.pk])
    assert _estado(ci.get(url).content.decode())["comps"][str(comp.pk)] == {"cant": "2", "disp": "SCRAP"}
    datos = {"tipo": "RAW", "linea": emp1.pk, "fecha": folio.fecha.isoformat(), "turno": "DIA",
             "modelo": modelo.pk, "comp": [comp.pk], "comp_cant": ["2"], f"disp_{comp.pk}": "SCRAP",
             "accion": "guardar"}
    r = ci.post(url, datos)
    assert _errores(r) == ["Agrega al menos una falla con su cantidad."]
    cd, _ = gente["des"]
    r = cd.post(reverse("desensamble:desensamblar", args=[folio.pk]), {f"scrap_{fc.pk}": "2", f"rec_{fc.pk}": "0"})
    assert r.status_code == 302
    folio.refresh_from_db()
    assert folio.etapa == "FIN"


def test_migracion_pasa_la_operacion_del_folio_a_sus_renglones(gente):
    """Los folios capturados con la operación arriba (20/11) no pierden el dato: va a cada renglón."""
    from django.apps import apps as reales
    mig = importlib.import_module("desensamble.migrations.0005_operacion_por_renglon")
    u = Usuario.objects.create_user(username="beto")
    lin3, emp2 = Linea.objects.get(codigo="LIN3"), Linea.objects.get(codigo="EMP2")
    op3, op2 = lin3.operaciones.get(codigo="OP 3010"), emp2.operaciones.get(codigo="2120")
    modelo = Modelo.objects.get(nombre="EVX")
    f1, f2 = _fallas()
    completa = Folio.objects.create(tipo="COMPLETA", linea=lin3, fecha=timezone.localdate(), turno="DIA",
                                    modelo=modelo, cantidad=12, creado_por=u)
    completa.fallas.create(falla=f1, cantidad=8, estatus="SCRAP")
    completa.fallas.create(falla=f2, cantidad=4, estatus="RECUPERAR")
    completa.componentes.create(nombre="Power element", cantidad=12)
    raw = Folio.objects.create(tipo="RAW", linea=emp2, fecha=timezone.localdate(), turno="DIA", modelo=modelo,
                               cantidad=5, creado_por=u)
    raw.componentes.create(nombre="Valve body", cantidad=5, disposicion="SCRAP")
    viejo = Folio.objects.create(tipo="COMPLETA", linea=emp2, fecha=timezone.localdate(), turno="DIA",
                                 modelo=modelo, cantidad=1, creado_por=u)
    viejo.fallas.create(falla=f1, cantidad=1, estatus="SCRAP")

    # El Folio de antes tenía la operación arriba; aquí se simula con un diccionario sobre las tablas reales
    operaciones_del_folio = {completa.pk: op3.pk, raw.pk: op2.pk, viejo.pk: None}

    class FolioConOp:
        class objects:
            @staticmethod
            def exclude(operacion=None):
                for f in Folio.objects.filter(pk__in=[k for k, v in operaciones_del_folio.items() if v]):
                    f.operacion_id = operaciones_del_folio[f.pk]
                    yield f

    class Apps:
        @staticmethod
        def get_model(app, nombre):
            return FolioConOp if nombre == "Folio" else reales.get_model(app, nombre)

    mig.pasar_a_renglones(Apps, None)
    assert [x.operacion for x in completa.fallas.order_by("id")] == [op3, op3]
    assert set(completa.componentes.values_list("operacion", flat=True)) == {None}  # en completa no
    assert raw.componentes.get().operacion == op2
    assert viejo.fallas.get().operacion is None  # no tenía: no se inventa


def test_admin_no_deja_poner_en_un_renglon_una_operacion_de_otra_linea(gente):
    jefe = Usuario.objects.create_superuser("jefe", password="x")
    c = Client()
    c.force_login(jefe)
    ca, _ = gente["aud"]
    lin2 = Linea.objects.get(codigo="LIN2")
    op = lin2.operaciones.get(codigo="OP 2010")
    ca.post(reverse("desensamble:nuevo"), _completa(lin2, [op]))
    folio = Folio.objects.get()
    falla = folio.fallas.get()
    url = f"/admin/desensamble/folio/{folio.pk}/change/"
    r = c.get(url)
    html = r.content.decode()
    assert r.status_code == 200
    assert "LIN2 · OP 2010 - Ensamble" in html and "LIN4 · 4010 - Assembly" in html
    ajena = Operacion.objects.get(linea__codigo="LIN4", codigo="4010")
    comps = list(folio.componentes.all())
    datos = {"tipo": folio.tipo, "linea": folio.linea_id, "fecha": folio.fecha.isoformat(),
             "turno": folio.turno, "modelo": folio.modelo_id, "cantidad": folio.cantidad, "etapa": folio.etapa,
             "creado_por": folio.creado_por_id,
             "fallas-TOTAL_FORMS": "1", "fallas-INITIAL_FORMS": "1", "fallas-0-id": falla.pk,
             "fallas-0-folio": folio.pk, "fallas-0-falla": falla.falla_id, "fallas-0-cantidad": falla.cantidad,
             "fallas-0-operacion": ajena.pk, "fallas-0-estatus": falla.estatus,
             "componentes-TOTAL_FORMS": str(len(comps)), "componentes-INITIAL_FORMS": str(len(comps))}
    for i, x in enumerate(comps):
        datos.update({f"componentes-{i}-id": x.pk, f"componentes-{i}-folio": folio.pk,
                      f"componentes-{i}-nombre": x.nombre, f"componentes-{i}-no_parte": x.no_parte,
                      f"componentes-{i}-cantidad": x.cantidad})
    r = c.post(url, datos)
    assert r.status_code == 200 and "no es de la línea LIN2" in r.content.decode()
    falla.refresh_from_db()
    assert falla.operacion == op


def _encabezados(html, contiene):
    """Encabezados de la primera tabla cuyo encabezado incluye `contiene`, en orden."""
    for thead in re.findall(r"<thead>(.*?)</thead>", html, re.S):
        ths = [re.sub(r"<[^>]+>|\{%.*?%\}", "", t).strip() for t in re.findall(r"<th[^>]*>(.*?)</th>", thead, re.S)]
        if contiene in ths:
            return ths
    raise AssertionError(f"no hay tabla con «{contiene}»")


def test_la_cantidad_va_al_final_falla_operacion_veredicto_piezas(gente):
    """Pedido de calidad: FALLA | OPERACIÓN | VEREDICTO | PIEZAS (y en raw la cantidad también al final), igual en
    todas las etapas y en el Excel."""
    ca, _ = gente["aud"]
    html = ca.get(reverse("desensamble:nuevo")).content.decode()
    assert _encabezados(html, "Falla") == ["Falla", "Operación", "Veredicto", "Piezas", ""]
    assert _encabezados(html, "Componente") == ["Componente", "No. de parte", "Disposición", "Cantidad"]

    emp2 = Linea.objects.get(codigo="EMP2")
    op = emp2.operaciones.get(codigo="2110")
    ca.post(reverse("desensamble:nuevo"), _completa(emp2, [op]))
    datos, _ = _raw(emp2, 1)
    ca.post(reverse("desensamble:nuevo"), datos)
    completa, raw = Folio.objects.get(tipo="COMPLETA"), Folio.objects.get(tipo="RAW")
    ci, _ = gente["ing"]
    html = ci.get(reverse("desensamble:validar", args=[completa.pk])).content.decode()
    assert _encabezados(html, "Falla") == ["Falla", "Operación", "Veredicto", "Piezas", ""]  # Validación 2
    for f in (completa, raw):
        ci.post(reverse("desensamble:validar", args=[f.pk]),
                {**(_completa(emp2, [op]) if f == completa else datos), "accion": "enviar"})
    cd, _ = gente["des"]
    html = cd.get(reverse("desensamble:desensamblar", args=[raw.pk])).content.decode()
    assert _encabezados(html, "Componente") == ["Componente", "No. de parte", "Disposición de Calidad",
                                                "Cantidad", "Scrap", "Recuperadas", "Cuenta"]
    html = cd.get(reverse("desensamble:desensamblar", args=[completa.pk])).content.decode()
    assert _encabezados(html, "Componente") == ["Componente", "No. de parte", "Cantidad", "Scrap", "Recuperadas",
                                                "Cuenta"]
    assert _encabezados(html, "Estatus") == ["Falla", "Operación", "Estatus", "Piezas"]  # plan de retrabajo
    cc, _ = gente["con"]
    html = cc.get(reverse("desensamble:detalle", args=[raw.pk])).content.decode()
    assert _encabezados(html, "Componente") == ["Componente", "No. de parte", "Disposición", "Cantidad"]
    libro = load_workbook(BytesIO(cc.get(reverse("desensamble:exportar")).content))
    assert [c.value for c in libro["Fallas"][1]][-4:] == ["Falla", "Operación", "Estatus", "Piezas"]
    assert [c.value for c in libro["Componentes"][1]][-6:] == ["Componente", "No. de parte", "Disposición (raw)",
                                                                "Cantidad", "Scrap", "Recuperadas"]


# --- Plan de retrabajo (fallas) también en raw: mismas celdas, mismo orden, mismas reglas ---

def test_raw_sin_fallas_no_se_genera(gente):
    ca, _ = gente["aud"]
    emp2 = Linea.objects.get(codigo="EMP2")
    datos, _ = _raw(emp2, 1, falla=[], falla_cant=[], falla_op=[], falla_est=[])
    r = ca.post(reverse("desensamble:nuevo"), datos)
    assert _errores(r) == ["Agrega al menos una falla con su cantidad."] and not Folio.objects.exists()


@pytest.mark.parametrize("cambio,error", [
    ({"falla_op": [""]}, "Falla 1: elige la operación (de la línea EMP2)."),
    ({"falla_op": ["otra línea"]}, "Falla 1: elige la operación (de la línea EMP2)."),
    ({"falla_est": [""]}, "Falla 1: elige Scrap o Recuperar."),
    ({"falla_cant": ["0"]}, "Falla 1: escribe una cantidad mayor que cero."),
    ({"falla_cant": ["abc"]}, "Falla 1: la cantidad debe ser un número entero entre 1 y 99,999."),
    ({"falla": [""], "falla_cant": ["2"]}, "Falla 1: elige la descripción."),
])
def test_raw_cada_falla_pide_lo_mismo_que_en_completa(gente, cambio, error):
    ca, _ = gente["aud"]
    emp2 = Linea.objects.get(codigo="EMP2")
    if cambio.get("falla_op") == ["otra línea"]:
        cambio = {"falla_op": [Linea.objects.get(codigo="LIN2").operaciones.first().pk]}
    datos, _ = _raw(emp2, 1, **cambio)
    r = ca.post(reverse("desensamble:nuevo"), datos)
    assert _errores(r) == [error] and not Folio.objects.exists()
    # lo escrito se conserva para corregirlo
    assert _estado(r.content.decode())["fallas"][0]["cant"] == datos["falla_cant"][0]


def test_raw_las_fallas_llegan_a_todas_las_etapas_sin_contar_doble(gente):
    from desensamble import indicadores
    ca, _ = gente["aud"]
    emp2 = Linea.objects.get(codigo="EMP2")
    o1, o2 = emp2.operaciones.get(codigo="2130-A"), emp2.operaciones.get(codigo="2110")
    f1, f2 = _fallas()
    datos, comps = _raw(emp2, 2, falla=[f1.pk, f2.pk], falla_cant=["2", "1"], falla_op=[o1.pk, o2.pk],
                        falla_est=["SCRAP", "RECUPERAR"])
    assert ca.post(reverse("desensamble:nuevo"), datos).status_code == 302
    folio = Folio.objects.get()
    assert [(f.falla, f.operacion, f.estatus, f.cantidad) for f in folio.fallas.order_by("id")] == \
        [(f1, o1, "SCRAP", 2), (f2, o2, "RECUPERAR", 1)]
    assert folio.cantidad == 3  # 1 + 2 piezas sueltas: la cantidad total sigue siendo la de las piezas

    # Validación 2: Calidad las ve y corrige el veredicto de la segunda
    ci, _ = gente["ing"]
    url = reverse("desensamble:validar", args=[folio.pk])
    html = ci.get(url).content.decode()
    assert _encabezados(html, "Falla") == ["Falla", "Operación", "Veredicto", "Piezas", ""]
    assert [(x["falla"], x["op"], x["est"], x["cant"]) for x in _estado(html)["fallas"]] == \
        [(str(f1.pk), str(o1.pk), "SCRAP", "2"), (str(f2.pk), str(o2.pk), "RECUPERAR", "1")]
    datos["falla_est"] = ["SCRAP", "SCRAP"]
    assert ci.post(url, {**datos, "accion": "enviar"}).status_code == 302
    assert list(folio.fallas.values_list("estatus", flat=True)) == ["SCRAP", "SCRAP"]

    # Desensamble y el detalle muestran el plan de retrabajo con el mismo orden
    cd, _ = gente["des"]
    html = cd.get(reverse("desensamble:desensamblar", args=[folio.pk])).content.decode()
    assert "Plan de retrabajo (fallas)" in html and "— 3 a scrap · 0 a recuperar" in html
    assert _encabezados(html, "Estatus") == ["Falla", "Operación", "Estatus", "Piezas"]
    assert f"<td>{o1}</td>" in html
    cc, _ = gente["con"]
    assert "Plan de retrabajo (fallas)" in cc.get(reverse("desensamble:detalle", args=[folio.pk])).content.decode()
    assert _excel(cc, "Fallas", ("Tipo", "Falla", "Operación", "Estatus", "Piezas")) == \
        [("Raw (piezas sueltas)", f1.nombre, str(o1), "Scrap", 2), ("Raw (piezas sueltas)", f2.nombre, str(o2), "Scrap", 1)]

    # Dashboard: el plan del raw sale de sus piezas (3 a recuperar), no se le suman las fallas
    k = indicadores.calcular(Folio.objects.all())
    assert (k["plan_scrap"], k["plan_recuperar"]) == (0, 3)
    assert {(p["nombre"], p["scrap"]) for p in k["pareto"]} == {(f1.nombre, 2), (f2.nombre, 1)}
