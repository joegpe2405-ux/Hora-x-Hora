"""Filtro de Operación en Folios y Dashboard (calidad, 24/11): folios con al menos una falla en esa operación. En el
Dashboard la gráfica de fallas cuenta solo las fallas de esa operación."""
import pytest
from django.urls import reverse

from catalogo.models import Linea
from desensamble.models import Folio
from desensamble.tests.test_operacion_folio import _completa, _fallas, gente  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def folios(gente):  # noqa: F811
    ca, _ = gente["aud"]
    emp2, lin3 = Linea.objects.get(codigo="EMP2"), Linea.objects.get(codigo="LIN3")
    b, stud = emp2.operaciones.get(codigo="2130-B"), emp2.operaciones.get(codigo="2110")
    otra = lin3.operaciones.filter(activa=True).order_by("orden").first()
    ca.post(reverse("desensamble:nuevo"), _completa(emp2, [b, stud]))   # una falla en cada operación
    ca.post(reverse("desensamble:nuevo"), _completa(emp2, [stud]))
    ca.post(reverse("desensamble:nuevo"), _completa(lin3, [otra]))
    assert Folio.objects.count() == 3
    return {"b": b, "stud": stud, "otra": otra}



def test_folios_por_operacion(gente, folios):  # noqa: F811
    cc, _ = gente["con"]
    url = reverse("desensamble:lista")
    todos = Folio.objects.order_by("pk")
    html = cc.get(url, {"operacion": folios["stud"].pk}).content.decode()
    assert 'name="operacion"' in html and f'value="{folios["stud"].pk}" selected' in html
    assert '<span class="contador">2</span>' in html
    html = cc.get(url, {"operacion": folios["b"].pk}).content.decode()
    assert '<span class="contador">1</span>' in html
    html = cc.get(url, {"operacion": folios["otra"].pk}).content.decode()
    assert '<span class="contador">1</span>' in html
    assert '<span class="contador">3</span>' in cc.get(url, {"operacion": ""}).content.decode()
    assert '<span class="contador">3</span>' in cc.get(url, {"operacion": "abc"}).content.decode()  # no truena
    assert todos.count() == 3


def test_las_operaciones_salen_agrupadas_por_linea(gente, folios):  # noqa: F811
    cc, _ = gente["con"]
    html = cc.get(reverse("desensamble:lista")).content.decode()
    assert '<optgroup label="EMP2"' in html and '<optgroup label="LIN3"' in html
    assert "2130-B - Package" in html


def test_dashboard_por_operacion_cuenta_solo_sus_fallas(gente, folios):  # noqa: F811
    ci, _ = gente["ing"]
    url = reverse("desensamble:dashboard")
    k = ci.get(url, {"desde": "2026-11-01", "hasta": "2026-11-30", "operacion": folios["b"].pk}).context["k"]
    assert k["total"] == 1
    mal_torque, fuga = _fallas()
    # El folio trae Mal torque (2130-B) y Fuga interna (2110): con 2130-B solo cuenta Mal torque
    assert [f["nombre"] for f in k["pareto"]] == [mal_torque.nombre]
    k = ci.get(url, {"desde": "2026-11-01", "hasta": "2026-11-30"}).context["k"]
    assert k["total"] == 3


def test_excel_respeta_el_filtro_de_operacion(gente, folios):  # noqa: F811
    from io import BytesIO

    from openpyxl import load_workbook
    cc, _ = gente["con"]
    libro = load_workbook(BytesIO(cc.get(reverse("desensamble:exportar"), {"operacion": folios["stud"].pk}).content))
    hoja = libro.worksheets[0]
    assert hoja.max_row - 1 == 2
