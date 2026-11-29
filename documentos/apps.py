from django.apps import AppConfig

from nucleo.modulos import Modulo

from .roles import ROLES


class DocumentosConfig(AppConfig):
    name = "documentos"
    verbose_name = "Digitalizar Documentos"
    default_auto_field = "django.db.models.BigAutoField"
    modulo = Modulo(
        clave="documentos", nombre="Digitalizar Documentos", icono="camara",
        descripcion="Toma foto a una hoja con el celular, contesta qué documento es y se guarda como PDF "
                    "en la carpeta compartida de la red.",
        url="documentos:digitalizar", roles=ROLES, orden=30,
        # Solo quien tiene el rol «Digitaliza documentos» (Administración → Usuarios) y el administrador
    )
