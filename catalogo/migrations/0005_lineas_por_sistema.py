
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0004_operaciones_de_la_hoja"),
    ]

    operations = [
        migrations.AddField(
            model_name="linea",
            name="en_desensamble",
            field=models.BooleanField(
                default=True,
                help_text="Lista de líneas al levantar un folio. Los folios que ya la usan se conservan.",
                verbose_name="sale en Desensamble",
            ),
        ),
        migrations.AddField(
            model_name="linea",
            name="en_horaxhora",
            field=models.BooleanField(
                default=True,
                help_text="Captura, tablero, reportes y hojas de turno. Las hojas que ya tiene se conservan.",
                verbose_name="sale en Hora x Hora",
            ),
        ),
        migrations.AlterField(
            model_name="linea",
            name="activa",
            field=models.BooleanField(
                default=True,
                help_text="Desmárcala y la línea deja de salir en todos los sistemas.",
            ),
        ),
    ]
