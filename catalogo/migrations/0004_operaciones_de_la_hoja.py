"""Operaciones de cada línea, copiadas de la hoja OPERACIONES (operaciones.csv que guardó calidad el 20/11/2026).

Lista general (APLICA A = TODAS) para las líneas sin excepciones, y las excepciones de cada línea tal cual.
Copia fija: si la hoja cambia después, se actualiza con `manage.py cargar_operaciones`.
"""
from django.db import migrations

GENERALES = [
    ('10', 'Ensamble', 'OP 10 - Ensamble', ''),
    ('20', 'Ensamble', 'OP 20 - Ensamble', ''),
    ('30', 'Ensamble', 'OP 30 - Ensamble', ''),
    ('40', 'Torque', 'OP 40 - Torque', ''),
    ('50', 'Torque', 'OP 50 - Torque', ''),
    ('60', '0°', 'OP 60 - Calibración 0°', ''),
    ('70', 'MOP', 'OP 70 - MOP', ''),
    ('80', 'Helio', 'OP 80 - Prueba de helio', ''),
    ('90', 'Prueba de fuga', 'OP 90 - Prueba de fuga', ''),
    ('100', 'Inspección', 'OP 100 - Inspección final', ''),
    ('110', 'Empaque', 'OP 110 - Empaque', ''),
]

EXCEPCIONES = {
    ('P1', 'LIN2'): [
        ('OP 2010', 'Ensamble', '', ''),
        ('OP 2025', 'Ensamble', '', ''),
        ('OP 2030', 'Ensamble', '', ''),
        ('OP 2040', 'Torque', '', ''),
        ('OP 2045', 'Torque', '', 'Depende del modelo, ya que, si tiene OP 2045 si corren los modelos EVX que son (Altavia Pro, Vela 1.5, Vela 2.0)'),
        ('OP 2050', '0°', '', ''),
        ('OP 2060', 'MOP', '', ''),
        ('OP 2080', 'Helio', '', ''),
        ('OP 2090', 'Confirmación', '', ''),
    ],
    ('P1', 'LIN3'): [
        ('OP 3010', 'Assembly', '', ''),
        ('OP 3020', 'Torque', '', ''),
        ('OP 3025', 'Torque', '', 'Solo aplica para UV62 EVX (o sea solo se usa esa operación para ese modelo)'),
        ('OP 3030', '0°', '', ''),
        ('OP 3040', 'MOP', '', ''),
        ('OP 3050', 'Helio', '', ''),
        ('OP 3060', 'Confirmación', '', ''),
    ],
    ('P1', 'LIN4'): [
        ('4010', 'Assembly', '', ''),
        ('4020', 'Torque', '', ''),
        ('4030', '0°', '', ''),
        ('4040', 'MOP', '', ''),
        ('4050', 'Helio', '', ''),
        ('4060', 'Confirmación', '', ''),
    ],
    ('P1', 'EMP1'): [
        ('1090', 'Stud Bolt', '', ''),
        ('1100', 'Etiquetado', '', ''),
        ('1110', 'Inspección', '', ''),
        ('1115', 'Package', '', ''),
    ],
    ('P1', 'EMP2'): [
        ('2110', 'Stud Bolt', '', ''),
        ('2120', 'Bolt check y Etiquetado', '', ''),
        ('2130-A', 'Inspección', '', ''),
        ('2130-B', 'Package', '', ''),
    ],
    ('P1', 'EMP3'): [
        ('3090', 'Stud Bolt', '', ''),
        ('3100', 'Bolt check y Etiquetado', '', ''),
        ('3110', 'Inspección', '', ''),
        ('3120', 'Package', '', ''),
    ],
}


def cargar(apps, schema_editor):
    from catalogo.operaciones import Hoja, sincronizar
    hoja = Hoja(generales=list(GENERALES), excepciones={k: list(v) for k, v in EXCEPCIONES.items()})
    sincronizar(hoja, apps.get_model("catalogo", "Linea"), apps.get_model("catalogo", "Operacion"))


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0003_operaciones_por_linea")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
