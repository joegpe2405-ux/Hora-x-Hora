from django.db import migrations

TIPOS = ["Hora por Hora", "Liberaciones"]


def crear(apps, schema_editor):
    TipoDocumento = apps.get_model("documentos", "TipoDocumento")
    for orden, nombre in enumerate(TIPOS, start=1):
        TipoDocumento.objects.get_or_create(nombre=nombre, defaults={"orden": orden * 10})


class Migration(migrations.Migration):
    dependencies = [("documentos", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
