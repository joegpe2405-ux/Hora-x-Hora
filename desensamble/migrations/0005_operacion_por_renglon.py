"""La operación pasa del folio a cada renglón: cada falla (válvula completa) y cada pieza (raw) lleva la suya.

Los folios que ya tenían operación no pierden el dato: esa operación se copia a cada uno de sus renglones
(fallas en válvula completa, piezas en raw), porque el auditor la capturó para todo el folio. Calidad la puede
corregir renglón por renglón. Los folios que no tenían operación se quedan sin ella.
"""
import django.db.models.deletion
from django.db import migrations, models


def pasar_a_renglones(apps, schema_editor):
    Folio = apps.get_model("desensamble", "Folio")
    for folio in Folio.objects.exclude(operacion=None):
        renglones = folio.componentes if folio.tipo == "RAW" else folio.fallas
        renglones.filter(operacion=None).update(operacion_id=folio.operacion_id)


def regresar_al_folio(apps, schema_editor):
    """Solo si todos los renglones del folio tienen la misma operación (si no, no se puede sin escoger una)."""
    Folio = apps.get_model("desensamble", "Folio")
    for folio in Folio.objects.all():
        renglones = folio.componentes if folio.tipo == "RAW" else folio.fallas
        ops = set(renglones.values_list("operacion_id", flat=True))
        if len(ops) == 1 and None not in ops:
            folio.operacion_id = ops.pop()
            folio.save(update_fields=["operacion"])


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0004_operaciones_de_la_hoja"),
        ("desensamble", "0004_operacion_del_folio"),
    ]

    operations = [
        migrations.AddField(
            model_name="foliocomponente",
            name="operacion",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    to="catalogo.operacion", verbose_name="operación"),
        ),
        migrations.AddField(
            model_name="foliofalla",
            name="operacion",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    to="catalogo.operacion", verbose_name="operación"),
        ),
        migrations.RunPython(pasar_a_renglones, regresar_al_folio),
        migrations.RemoveField(model_name="folio", name="operacion"),
    ]
