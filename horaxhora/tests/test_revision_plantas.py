"""Correcciones de la revisión final de multi-planta."""
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from horaxhora.metas import objetivo_oee, plantilla_para
from catalogo.models import Linea, Planta
from horaxhora.models import ObjetivoOEE, PlantillaTurno


# --- 1. Objetivos de OEE duplicados -------------------------------------------------------------

def test_objetivo_de_linea_duplicado_se_rechaza(db, lin2):
    ObjetivoOEE.objects.create(anio=2026, mes=11, linea=lin2, porcentaje=70)
    repetido = ObjetivoOEE(anio=2026, mes=11, linea=lin2, porcentaje=75)
    with pytest.raises(ValidationError):
        repetido.full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        repetido.save()


def test_objetivo_de_empresa_duplicado_se_rechaza(db):
    ObjetivoOEE.objects.create(anio=2026, mes=11, porcentaje=60)
    with pytest.raises(ValidationError):
        ObjetivoOEE(anio=2026, mes=11, porcentaje=65).full_clean()


def test_objetivo_de_planta_duplicado_se_rechaza(db):
    d = Planta.objects.get(codigo="P2")
    ObjetivoOEE.objects.create(anio=2026, mes=11, planta=d, porcentaje=75)
    with pytest.raises(ValidationError):
        ObjetivoOEE(anio=2026, mes=11, planta=d, porcentaje=80).full_clean()


def test_objetivo_de_linea_toma_la_planta_de_la_linea(db):
    """Planta 1 + línea LIN5 (que es de la Planta 2): se corrige a la Planta 2 al guardar."""
    lin5 = Linea.objects.get(codigo="LIN5")
    o = ObjetivoOEE.objects.create(anio=2026, mes=11, planta=Planta.objects.get(codigo="P1"), linea=lin5,
                                   porcentaje=99)
    assert o.planta.codigo == "P2"
    assert objetivo_oee(lin5, 2026, 11) == 99


# --- 3. Plantilla general sin bloques (planta nueva) --------------------------------------------

def test_plantilla_sin_bloques_no_tumba_el_tablero(client, db):
    x = Planta.objects.create(codigo="X", nombre="Planta X", orden=9)
    x1 = Linea.objects.create(codigo="X1", planta=x)
    for n in (1, 2):
        PlantillaTurno.objects.create(planta=x, linea=None, numero=n, nombre=f"Turno {n}")  # aún sin bloques
    assert plantilla_para(x1, 1).bloques.count() == 12  # usa la de la primera planta mientras tanto
    assert client.get("/horaxhora/tablero/").status_code == 200


# --- 2. Regresar la migración a mano ------------------------------------------------------------
