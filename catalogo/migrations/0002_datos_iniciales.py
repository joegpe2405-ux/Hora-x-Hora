"""Plantas y líneas con que arranca la plataforma (las mismas que tenía Hora x Hora)."""
from decimal import Decimal

from django.db import migrations

PLANTAS = [("P1", "Planta 1", 1), ("P2", "Planta 2", 2)]
LINEAS = {"P1": ["LIN2", "LIN3", "LIN4", "EMP1", "EMP2", "EMP3"], "P2": ["LIN5"]}
# Metas y centro de trabajo de las hojas físicas de LIN3 y LIN4
METAS = {
    "LIN3": {"meta_hora": 270, "meta_45": 202, "meta_30": 135, "ritmo_att_seg": Decimal("13.38"),
             "centro_trabajo": "CT1003"},
    "LIN4": {"meta_hora": 257, "meta_45": 193, "meta_30": 129, "ritmo_att_seg": Decimal("14"),
             "centro_trabajo": "CT1004"},
}


def cargar(apps, schema_editor):
    Planta = apps.get_model("catalogo", "Planta")
    Linea = apps.get_model("catalogo", "Linea")
    for codigo, nombre, orden in PLANTAS:
        planta, _ = Planta.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre, "orden": orden})
        for linea in LINEAS[codigo]:
            Linea.objects.get_or_create(codigo=linea, defaults={"nombre": linea, "planta": planta,
                                                                **METAS.get(linea, {})})


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
