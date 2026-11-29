"""Raw: disposición (scrap/recuperar) por componente. Componentes usados en folios ya no se pueden borrar."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("desensamble", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="foliocomponente",
            name="disposicion",
            field=models.CharField(
                blank=True,
                choices=[("SCRAP", "Scrap"), ("RECUPERAR", "Recuperar")],
                max_length=10,
                verbose_name="disposición",
            ),
        ),
        migrations.AlterField(
            model_name="foliocomponente",
            name="componente",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="desensamble.componente",
            ),
        ),
    ]
