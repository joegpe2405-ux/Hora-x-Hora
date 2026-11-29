from decimal import Decimal

from horaxhora.metas import objetivo_oee, plantilla_para
from catalogo.models import Linea, Planta
from horaxhora.models import ObjetivoOEE, PlantillaTurno


def test_migracion_crea_g_y_d(db):
    assert list(Planta.objects.values_list("codigo", flat=True)) == ["P1", "P2"]
    originales = ["LIN2", "LIN3", "LIN4", "EMP1", "EMP2", "EMP3"]
    assert set(Linea.objects.filter(codigo__in=originales).values_list("planta__codigo", flat=True)) == {"P1"}
    lin5 = Linea.objects.get(codigo="LIN5")
    assert lin5.planta.codigo == "P2" and lin5.meta_hora == 350
    assert list(lin5.tipos_defecto.values_list("nombre", flat=True)) == ["0° NG", "MOP NG", "Helium test NG"]


def test_d_tiene_plantillas_generales_copiadas(db):
    for numero in (1, 2):
        g = PlantillaTurno.objects.get(planta__codigo="P1", linea__isnull=True, numero=numero)
        d = PlantillaTurno.objects.get(planta__codigo="P2", linea__isnull=True, numero=numero)
        assert d.bloques.count() == 12
        assert list(d.bloques.values_list("minutos", flat=True)) == list(g.bloques.values_list("minutos", flat=True))


def test_plantilla_para_usa_la_de_su_planta(db, lin2):
    lin5 = Linea.objects.get(codigo="LIN5")
    general_d = PlantillaTurno.objects.get(planta__codigo="P2", linea__isnull=True, numero=1)
    bloque = general_d.bloques.get(orden=1)
    bloque.minutos = 40
    bloque.save()
    assert plantilla_para(lin5, 1) == general_d
    assert plantilla_para(lin2, 1).planta.codigo == "P1"
    assert plantilla_para(lin2, 1).bloques.get(orden=1).minutos == 45


def test_planta_nueva_sin_plantilla_usa_la_primera(db):
    x = Planta.objects.create(codigo="X", nombre="Planta X", orden=9)
    x1 = Linea.objects.create(codigo="X1", planta=x)
    assert plantilla_para(x1, 1).planta.codigo == "P1"


def test_objetivo_por_planta(db, lin2):
    d = Planta.objects.get(codigo="P2")
    lin5 = Linea.objects.get(codigo="LIN5")
    d2 = Linea.objects.create(codigo="D2", planta=d)
    ObjetivoOEE.objects.create(anio=2026, mes=11, porcentaje=70)
    ObjetivoOEE.objects.create(anio=2026, mes=11, planta=d, porcentaje=75)
    ObjetivoOEE.objects.create(anio=2026, mes=11, linea=lin5, porcentaje=80)
    assert objetivo_oee(lin5, 2026, 11) == Decimal("80")
    assert objetivo_oee(d2, 2026, 11) == Decimal("75")
    assert objetivo_oee(lin2, 2026, 11) == Decimal("70")
    assert objetivo_oee(None, 2026, 11, planta=d) == Decimal("75")
    assert objetivo_oee(None, 2026, 11) == Decimal("70")
