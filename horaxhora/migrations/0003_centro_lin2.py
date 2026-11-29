"""Centro de trabajo de LIN2 = CT1002 (confirmado por el usuario el 2026-11-20).

Se pone en la línea si está vacía, y en sus hojas que no tengan centro (si alguien ya escribió uno, se respeta).
"""
from django.db import migrations

CENTROS = {"LIN2": "CT1002"}


def poner_centros(apps, schema_editor):
    Linea = apps.get_model("catalogo", "Linea")
    HojaTurno = apps.get_model("horaxhora", "HojaTurno")
    for codigo, centro in CENTROS.items():
        linea = Linea.objects.filter(codigo=codigo).first()
        if linea is None:
            continue
        if not linea.centro_trabajo:
            linea.centro_trabajo = centro
            linea.save(update_fields=["centro_trabajo"])
        HojaTurno.objects.filter(linea=linea, centro_trabajo="").update(centro_trabajo=linea.centro_trabajo)


class Migration(migrations.Migration):
    dependencies = [
        ("catalogo", "0002_datos_iniciales"),
        ("horaxhora", "0002_datos_iniciales"),
    ]
    operations = [migrations.RunPython(poner_centros, migrations.RunPython.noop)]
