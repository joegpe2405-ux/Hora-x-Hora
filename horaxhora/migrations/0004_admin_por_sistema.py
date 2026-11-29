
import cuentas.models
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0004_operaciones_de_la_hoja"),
        ("cuentas", "0004_varios_roles_por_servicio"),
        ("horaxhora", "0003_centro_lin2"),
    ]

    operations = [
        migrations.CreateModel(
            name="LineaHxH",
            fields=[],
            options={
                "verbose_name": "línea (metas y defectos)",
                "verbose_name_plural": "líneas (metas y defectos)",
                "proxy": True,
                "indexes": [],
                "constraints": [],
            },
            bases=("catalogo.linea",),
        ),
        migrations.CreateModel(
            name="UsuarioHxH",
            fields=[],
            options={
                "verbose_name": "usuario de Hora x Hora",
                "verbose_name_plural": "usuarios de Hora x Hora",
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
