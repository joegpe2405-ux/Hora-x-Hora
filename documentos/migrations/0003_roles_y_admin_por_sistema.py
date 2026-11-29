
import cuentas.models
from django.db import migrations


def dar_rol_a_quien_ya_entraba(apps, schema_editor):
    """Hasta hoy cualquier persona con usuario y PIN podía digitalizar. Para no dejar fuera a nadie de golpe,
    todos los usuarios activos de ese momento quedan con el rol «Digitaliza documentos»; desde aquí el
    administrador se lo quita a quien no lo necesite, y a los nuevos se les da solo si lo necesitan."""
    Usuario = apps.get_model("cuentas", "Usuario")
    Acceso = apps.get_model("cuentas", "Acceso")
    for u in Usuario.objects.filter(is_active=True, is_superuser=False):
        Acceso.objects.get_or_create(usuario=u, modulo="documentos", rol="digitalizar")


def quitar_rol(apps, schema_editor):
    apps.get_model("cuentas", "Acceso").objects.filter(modulo="documentos").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("cuentas", "0004_varios_roles_por_servicio"),
        ("documentos", "0002_tipos_iniciales"),
    ]

    operations = [
        migrations.CreateModel(
            name="UsuarioDocumentos",
            fields=[],
            options={
                "verbose_name": "usuario de Digitalizar Documentos",
                "verbose_name_plural": "usuarios de Digitalizar Documentos",
                "proxy": True,
                "indexes": [],
                "constraints": [],
            },
            bases=("cuentas.usuario",),
            managers=[
                ("objects", cuentas.models.UsuarioManager()),
            ],
        ),
        migrations.RunPython(dar_rol_a_quien_ya_entraba, quitar_rol),
    ]
