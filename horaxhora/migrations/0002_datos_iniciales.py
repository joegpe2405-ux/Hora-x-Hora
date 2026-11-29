"""Catálogos con que arranca Hora x Hora: defectos por línea, categorías de paro y horarios de turno."""
from datetime import time

from django.db import migrations

CATEGORIAS = ["Mantto", "Procesos", "Calidad", "Producción", "IT", "Operaciones"]
DEFECTOS = ["0° NG", "MOP NG", "Helium test NG"]

# (inicio, fin, minutos efectivos) tal como en la hoja física
TURNO_1 = [
    ((6, 15), (7, 0), 45), ((7, 0), (8, 0), 60), ((8, 15), (9, 0), 45), ((9, 0), (10, 0), 60),
    ((10, 30), (11, 0), 30), ((11, 0), (12, 0), 60), ((12, 0), (13, 0), 60), ((13, 0), (14, 0), 60),
    ((14, 0), (15, 0), 60), ((15, 0), (16, 0), 60), ((16, 15), (17, 0), 45), ((17, 0), (17, 45), 45),
]
TURNO_2 = [
    ((18, 15), (19, 0), 45), ((19, 0), (20, 0), 60), ((20, 15), (21, 0), 45), ((21, 0), (22, 0), 60),
    ((22, 30), (23, 0), 30), ((23, 0), (0, 0), 60), ((0, 0), (1, 0), 60), ((1, 0), (2, 0), 60),
    ((2, 0), (3, 0), 60), ((3, 0), (4, 0), 60), ((4, 15), (5, 0), 45), ((5, 0), (5, 45), 45),
]


def cargar(apps, schema_editor):
    Planta = apps.get_model("catalogo", "Planta")
    Linea = apps.get_model("catalogo", "Linea")
    TipoDefecto = apps.get_model("horaxhora", "TipoDefecto")
    CategoriaParo = apps.get_model("horaxhora", "CategoriaParo")
    PlantillaTurno = apps.get_model("horaxhora", "PlantillaTurno")
    BloquePlantilla = apps.get_model("horaxhora", "BloquePlantilla")

    for linea in Linea.objects.all():
        for i, nombre in enumerate(DEFECTOS, start=1):
            TipoDefecto.objects.get_or_create(linea=linea, nombre=nombre, defaults={"orden": i})
    for i, nombre in enumerate(CATEGORIAS, start=1):
        CategoriaParo.objects.get_or_create(nombre=nombre, defaults={"orden": i})
    # Horario general de cada planta (se ajusta en Administración)
    for planta in Planta.objects.all():
        for numero, bloques in ((1, TURNO_1), (2, TURNO_2)):
            if PlantillaTurno.objects.filter(planta=planta, linea__isnull=True, numero=numero).exists():
                continue
            plantilla = PlantillaTurno.objects.create(planta=planta, linea=None, numero=numero, nombre=f"Turno {numero}")
            for orden, (ini, fin, minutos) in enumerate(bloques, start=1):
                BloquePlantilla.objects.create(
                    plantilla=plantilla, orden=orden, hora_inicio=time(*ini), hora_fin=time(*fin), minutos=minutos,
                )


class Migration(migrations.Migration):
    dependencies = [("horaxhora", "0001_initial"), ("catalogo", "0002_datos_iniciales")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
