
import cuentas.models
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0004_operaciones_de_la_hoja"),
        ("cuentas", "0004_varios_roles_por_servicio"),
        ("desensamble", "0005_operacion_por_renglon"),
    ]

    operations = [
        migrations.CreateModel(
            name="LineaDesensamble",
            fields=[],
            options={
                "verbose_name": "línea (operaciones)",
                "verbose_name_plural": "líneas (operaciones)",
                "proxy": True,
                "indexes": [],
                "constraints": [],
            },
            bases=("catalogo.linea",),
        ),
        migrations.CreateModel(
            name="UsuarioDesensamble",
            fields=[],
            options={
                "verbose_name": "usuario de Desensamble",
                "verbose_name_plural": "usuarios de Desensamble",
                "proxy": True,
                "indexes": [],
                "constraints": [],
            },
            bases=("cuentas.usuario",),
            managers=[
                ("objects", cuentas.models.UsuarioManager()),
            ],
        ),
    ]
