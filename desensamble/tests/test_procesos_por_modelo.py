"""Para cada uno de los 25 modelos del Excel: el folio (completa y raw) lleva exactamente su BOM, y lo mismo
llega a Validación 2, a Desensamble, al detalle, al dashboard y al Excel exportado."""
import csv
import json
import re
from io import BytesIO, StringIO
from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse
from openpyxl import load_workbook

from catalogo.models import Linea, Operacion
from cuentas.models import Usuario
from desensamble import indicadores
from desensamble.models import Falla, Folio, Modelo

pytestmark = pytest.mark.django_db

EXCEL = Path(__file__).resolve().parents[1] / "datos" / "BOM_nuevo.csv"
with open(EXCEL, encoding="utf-8-sig", newline="") as _f:
    FILAS = [tuple(x) for x in list(csv.reader(_f))[1:]]
MODELOS = list(dict.fromkeys(m for m, _, _ in FILAS))


def _bom_excel(modelo):
    return [(c, p) for m, c, p in FILAS if m == modelo]


def _cliente(nombre, *roles):
    u = Usuario.objects.create_user(username=nombre, first_name=nombre.title())
    for r in roles:
        u.agregar_rol("desensamble", r)
    c = Client()
    c.force_login(u)
    return c, u


@pytest.fixture
def gente(db):
    from django.core.management import call_command
    call_command("datos_desensamble", stdout=StringIO())  # las fallas reales (y el BOM, que ya está igual)
    return {"aud": _cliente("auditor", "auditor"), "ing": _cliente("ingeniero", "ingeniero"),
            "des": _cliente("operador", "desensamble"), "con": _cliente("consulta", "consulta")}


def _estado(html):
    return json.loads(re.search(r'<script id="estado" type="application/json">(.*?)</script>', html, re.S).group(1))


def _post(modelo, tipo, cantidades, disp=None, fallas=None):
    """fallas = [(falla, piezas, veredicto, operación)]"""
    comps = list(modelo.componentes.filter(activo=True).order_by("orden", "id"))
    d = {"tipo": tipo, "linea": Linea.objects.get(codigo="LIN2").pk, "fecha": "2026-11-12", "turno": "NOCHE",
         "modelo": modelo.pk, "obs": "prueba", "comp": [c.pk for c in comps],
         "comp_cant": [str(cantidades(i)) for i in range(len(comps))]}
    if disp:
        for i, c in enumerate(comps):
            d[f"disp_{c.pk}"] = disp(i)
    if fallas:
        d["falla"] = [f.pk for f, _, _, _ in fallas]
        d["falla_cant"] = [str(n) for _, n, _, _ in fallas]
        d["falla_est"] = [e for _, _, e, _ in fallas]
        d["falla_op"] = [o.pk for _, _, _, o in fallas]
    return d


def _desensamblar(gente, folio, reparto):
    """reparto(i, cantidad) -> scrap"""
    c, _ = gente["des"]
    url = reverse("desensamble:desensamblar", args=[folio.pk])
    html = c.get(url).content.decode()
    datos = {}
    for i, fc in enumerate(folio.componentes.order_by("id")):
        assert f'name="scrap_{fc.pk}"' in html
        s = reparto(i, fc.cantidad)
        datos[f"scrap_{fc.pk}"], datos[f"rec_{fc.pk}"] = str(s), str(fc.cantidad - s)
    r = c.post(url, datos)
    assert r.status_code == 302, r.content.decode()[:3000]
    folio.refresh_from_db()
    assert folio.etapa == "FIN"


def _excel(gente, folio, hoja, columnas):
    c, _ = gente["con"]
    r = c.get(reverse("desensamble:exportar"))
    filas = list(load_workbook(BytesIO(r.content))[hoja].iter_rows(values_only=True))
    col = {enc: i for i, enc in enumerate(filas[0])}
    return [tuple(f[col[k]] for k in columnas) for f in filas[1:] if f[col["Folio"]] == folio.numero]


def _en_excel_exportado(gente, folio):
    filas = _excel(gente, folio, "Componentes", ("Componente", "No. de parte", "Cantidad",
                                                  "Disposición (raw)", "Scrap", "Recuperadas"))
    return [(f[0], f[1] or "", *f[2:]) for f in filas]


@pytest.mark.parametrize("nombre", MODELOS)
def test_valvula_completa_lleva_su_bom_en_todo_el_proceso(gente, nombre):
    modelo = Modelo.objects.get(nombre=nombre)
    bom = _bom_excel(nombre)
    f1, f2 = Falla.objects.filter(activa=True)[:2]
    op1, op2, op3 = (Operacion.objects.get(linea__codigo="LIN2", codigo=c) for c in ("OP 2045", "OP 2090", "OP 2010"))

    # Validación 1: el auditor pone 10 válvulas (6 a scrap, 4 a recuperar), cada falla con su operación;
    # cada componente lleva 10
    c, _ = gente["aud"]
    r = c.post(reverse("desensamble:nuevo"),
               _post(modelo, "COMPLETA", lambda i: 10, fallas=[(f1, 6, "SCRAP", op1), (f2, 4, "RECUPERAR", op2)]))
    assert r.status_code == 302, r.content.decode()[:3000]
    folio = Folio.objects.get(modelo=modelo, tipo="COMPLETA")
    assert [(x.falla, x.cantidad, x.operacion, x.estatus) for x in folio.fallas.order_by("id")] == \
        [(f1, 6, op1, "SCRAP"), (f2, 4, op2, "RECUPERAR")]
    assert [(x.nombre, x.no_parte) for x in folio.componentes.order_by("id")] == bom
    assert set(folio.componentes.values_list("operacion", flat=True)) == {None}  # en completa va en las fallas
    assert (folio.cantidad, folio.plan()) == (10, {"scrap": 6, "recuperar": 4})
    assert set(folio.componentes.values_list("disposicion", flat=True)) == {""}  # la disposición es solo de raw

    # Validación 2: Calidad ve exactamente lo capturado y lo envía corrigiendo el veredicto
    c, _ = gente["ing"]
    url = reverse("desensamble:validar", args=[folio.pk])
    estado = _estado(c.get(url).content.decode())
    assert [(x["falla"], x["cant"], x["op"], x["est"]) for x in estado["fallas"]] == \
        [(str(f1.pk), "6", str(op1.pk), "SCRAP"), (str(f2.pk), "4", str(op2.pk), "RECUPERAR")]
    assert len(estado["comps"]) == len(bom) and {v["cant"] for v in estado["comps"].values()} == {"10"}
    r = c.post(url, {**_post(modelo, "COMPLETA", lambda i: 10,
                             fallas=[(f1, 3, "SCRAP", op1), (f2, 7, "RECUPERAR", op3)]), "accion": "enviar"})
    assert r.status_code == 302, r.content.decode()[:3000]
    folio.refresh_from_db()
    assert folio.etapa == "DES" and folio.plan() == {"scrap": 3, "recuperar": 7}
    assert [x.operacion for x in folio.fallas.order_by("id")] == [op1, op3]  # Calidad corrigió la segunda
    assert [(x.nombre, x.no_parte) for x in folio.componentes.order_by("id")] == bom

    # Desensamble: cada componente cuadra scrap + recuperadas = 10
    _desensamblar(gente, folio, lambda i, n: i % 4)
    total_scrap = sum(i % 4 for i in range(len(bom)))
    assert folio.resultado() == {"scrap": total_scrap, "recuperadas": 10 * len(bom) - total_scrap,
                                 "componentes": 10 * len(bom)}

    # Detalle, dashboard y Excel
    c, _ = gente["con"]
    html = c.get(reverse("desensamble:detalle", args=[folio.pk])).content.decode()
    assert "<td>OP 2045 - Torque</td>" in html and "<td>OP 2010 - Ensamble</td>" in html
    assert _excel(gente, folio, "Fallas", ("Falla", "Piezas", "Operación", "Estatus")) == \
        [(f1.nombre, 3, "OP 2045 - Torque", "Scrap"), (f2.nombre, 7, "OP 2010 - Ensamble", "Recuperar")]
    for n, p in bom:
        assert f'<td class="mono">{p}</td>' in html
    k = indicadores.calcular(Folio.objects.all())
    assert (k["plan_scrap"], k["plan_recuperar"], k["scrap"]) == (3, 7, total_scrap)
    assert [(f[0], f[1]) for f in _en_excel_exportado(gente, folio)] == bom


@pytest.mark.parametrize("nombre", MODELOS)
def test_raw_lleva_su_bom_y_la_disposicion_de_cada_pieza(gente, nombre):
    modelo = Modelo.objects.get(nombre=nombre)
    bom = _bom_excel(nombre)
    # Piezas sueltas: solo algunos componentes (cada tercero), cada uno con su disposición
    cant = lambda i: 5 + i if i % 3 == 0 else 0
    disp = lambda i: "SCRAP" if i % 2 else "RECUPERAR"
    usados = [i for i in range(len(bom)) if cant(i)]
    # Y su plan de retrabajo, igual que en válvula completa: cada falla con operación, veredicto y piezas
    f1, f2 = Falla.objects.filter(activa=True)[:2]
    op1, op2 = (Operacion.objects.get(linea__codigo="LIN2", codigo=c) for c in ("OP 2045", "OP 2090"))
    fallas = [(f1, 2, "SCRAP", op1), (f2, 3, "RECUPERAR", op2)]

    c, _ = gente["aud"]
    r = c.post(reverse("desensamble:nuevo"), _post(modelo, "RAW", cant, disp, fallas))
    assert r.status_code == 302, r.content.decode()[:3000]
    folio = Folio.objects.get(modelo=modelo, tipo="RAW")
    # Las piezas no llevan operación (va en cada falla)
    assert [(x.nombre, x.no_parte, x.cantidad, x.operacion, x.disposicion) for x in folio.componentes.order_by("id")] == \
        [(*bom[i], cant(i), None, disp(i)) for i in usados]
    plan = {"scrap": sum(cant(i) for i in usados if disp(i) == "SCRAP"),
            "recuperar": sum(cant(i) for i in usados if disp(i) == "RECUPERAR")}
    assert folio.cantidad == sum(cant(i) for i in usados) and folio.plan() == plan  # el plan sale de las piezas
    assert [(x.falla, x.cantidad, x.operacion, x.estatus) for x in folio.fallas.order_by("id")] == \
        [(f1, 2, op1, "SCRAP"), (f2, 3, op2, "RECUPERAR")]
    assert folio.plan_fallas() == {"scrap": 2, "recuperar": 3}

    # Validación 2: llega la disposición elegida; Calidad la cambia en el primero y envía
    c, _ = gente["ing"]
    url = reverse("desensamble:validar", args=[folio.pk])
    estado = _estado(c.get(url).content.decode())
    assert sorted(v["disp"] for v in estado["comps"].values()) == sorted(disp(i) for i in usados)
    assert estado["fallas"] == [{"falla": str(f.pk), "cant": str(n), "op": str(o.pk), "est": e} for f, n, e, o in fallas]
    disp2 = lambda i: "SCRAP" if i == 0 else disp(i)
    r = c.post(url, {**_post(modelo, "RAW", cant, disp2, fallas), "accion": "enviar"})
    assert r.status_code == 302, r.content.decode()[:3000]
    folio.refresh_from_db()
    assert [x.disposicion for x in folio.componentes.order_by("id")] == [disp2(i) for i in usados]

    # Desensamble ve la disposición de Calidad junto a cada componente y captura el resultado real
    c, _ = gente["des"]
    html = c.get(reverse("desensamble:desensamblar", args=[folio.pk])).content.decode()
    assert "Disposición de Calidad" in html and html.count('class="chip chip-scrap"') + \
        html.count('class="chip chip-recuperar"') == len(usados) + len(fallas)  # piezas + veredicto de cada falla
    assert "Plan de retrabajo (fallas)" in html and f"<td>{f1}</td>" in html and f"<td>{op2}</td>" in html
    _desensamblar(gente, folio, lambda i, n: n if folio.componentes.order_by("id")[i].disposicion == "SCRAP" else 0)
    plan2 = folio.plan()
    assert folio.resultado()["scrap"] == plan2["scrap"] and folio.resultado()["recuperadas"] == plan2["recuperar"]

    filas = _en_excel_exportado(gente, folio)
    assert [f[:4] for f in filas] == \
        [(*bom[i], cant(i), "Scrap" if disp2(i) == "SCRAP" else "Recuperar") for i in usados]
    assert _excel(gente, folio, "Fallas", ("Tipo", "Falla", "Operación", "Estatus", "Piezas")) == \
        [("Raw (piezas sueltas)", f1.nombre, str(op1), "Scrap", 2), ("Raw (piezas sueltas)", f2.nombre, str(op2), "Recuperar", 3)]
    k = indicadores.calcular(Folio.objects.all())
    # El plan no cuenta dos veces: en raw sale de las piezas; las fallas sí cuentan en las más frecuentes
    assert (k["plan_scrap"], k["plan_recuperar"]) == (plan2["scrap"], plan2["recuperar"])
    assert {(p["nombre"], p["scrap"], p["recuperar"]) for p in k["pareto"]} == {(f1.nombre, 2, 0), (f2.nombre, 0, 3)}
    dia = k["dias"][0]
    assert (dia["scrap"], dia["recuperar"], dia["sin_plan"]) == (plan2["scrap"], plan2["recuperar"], 0)
