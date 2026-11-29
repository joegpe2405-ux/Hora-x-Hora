from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("nucleo", "0002_respaldos_por_hora_y_red"),
    ]

    operations = [
        migrations.CreateModel(
            name="Licencia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("texto", models.TextField(blank=True, verbose_name="licencia")),
                ("evaluacion_desde", models.DateField(verbose_name="inicio de la evaluación")),
                ("activada", models.DateTimeField(blank=True, null=True, verbose_name="activada")),
                ("activada_por", models.CharField(blank=True, max_length=150, verbose_name="activada por")),
            ],
            options={"verbose_name": "licencia", "verbose_name_plural": "licencia"},
        ),
    ]
