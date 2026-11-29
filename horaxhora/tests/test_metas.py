from datetime import time
from decimal import Decimal

import pytest

from horaxhora.metas import meta_bloque, objetivo_oee, plantilla_para
from catalogo.models import Linea
from horaxhora.models import CategoriaParo, ObjetivoOEE, PlantillaTurno


@pytest.mark.parametrize("minutos,esperado", [(60, 350), (45, 263), (30, 175)])
def test_meta_bloque(minutos, esperado):
    assert meta_bloque(350, minutos) == esperado


def test_lineas_iniciales(db):
    assert list(Linea.objects.filter(planta__codigo="P1").order_by("codigo").values_list("codigo", flat=True)) == [
        "EMP1", "EMP2", "EMP3", "LIN2", "LIN3", "LIN4",
    ]


def test_categorias_iniciales(db):
    assert list(CategoriaParo.objects.order_by("orden").values_list("nombre", flat=True)) == [
        "Mantto", "Procesos", "Calidad", "Producción", "IT", "Operaciones",
    ]


def test_defectos_iniciales_por_linea(db):
    for linea in Linea.objects.all():
        assert list(linea.tipos_defecto.order_by("orden").values_list("nombre", flat=True)) == [
            "0° NG", "MOP NG", "Helium test NG",
        ]


@pytest.mark.parametrize("numero", [1, 2])
def test_plantillas_suman_3677(db, numero):
    lin2 = Linea.objects.get(codigo="LIN2")
    p = plantilla_para(lin2, numero)
    assert p.bloques.count() == 12
    assert sum(meta_bloque(350, b.minutos) for b in p.bloques.all()) == 3677


def test_plantilla_especifica_de_linea_tiene_prioridad(db):
    lin2 = Linea.objects.get(codigo="LIN2")
    propia = PlantillaTurno.objects.create(linea=lin2, numero=1, nombre="T1 LIN2")
    propia.bloques.create(orden=1, hora_inicio=time(6), hora_fin=time(7), minutos=60)  # vacía no cuenta
    assert plantilla_para(lin2, 1) == propia
    assert plantilla_para(Linea.objects.get(codigo="LIN3"), 1).linea is None


def test_objetivo_oee_por_defecto(db):
    assert objetivo_oee(Linea.objects.get(codigo="LIN2"), 2026, 11) == Decimal("68")


def test_objetivo_oee_por_linea_y_mes_anterior(db):
    lin2 = Linea.objects.get(codigo="LIN2")
    ObjetivoOEE.objects.create(anio=2026, mes=10, linea=None, porcentaje=Decimal("70"))
    assert objetivo_oee(lin2, 2026, 11) == Decimal("70")
    ObjetivoOEE.objects.create(anio=2026, mes=11, linea=lin2, porcentaje=Decimal("72"))
    assert objetivo_oee(lin2, 2026, 11) == Decimal("72")
    assert objetivo_oee(Linea.objects.get(codigo="LIN3"), 2026, 11) == Decimal("70")
