"""En Desensamble una persona puede tener más de un rol (ej. Auditor e Ingeniero de Calidad)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cuentas", "0003_quitar_pin_temporal"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="acceso",
            options={
                "ordering": ["modulo", "id"],
                "verbose_name": "acceso a servicio",
                "verbose_name_plural": "accesos a servicios",
            },
        ),
        migrations.RemoveConstraint(
            model_name="acceso",
            name="un_rol_por_servicio",
        ),
        migrations.AddConstraint(
            model_name="acceso",
            constraint=models.UniqueConstraint(
                fields=("usuario", "modulo", "rol"), name="rol_sin_repetir"
            ),
        ),
    ]
