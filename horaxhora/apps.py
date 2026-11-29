from django.apps import AppConfig

from nucleo.modulos import Modulo

from .roles import ROLES


class HoraxHoraConfig(AppConfig):
    name = "horaxhora"
    verbose_name = "Hora x Hora"
    default_auto_field = "django.db.models.BigAutoField"
    modulo = Modulo(
        clave="horaxhora", nombre="Hora x Hora", icono="reloj",
        descripcion="Captura de producción por hora, hojas de turno, tablero y reportes de OEE, paros y defectos.",
        url="reportes:inicio", roles=ROLES, publico=False, orden=10,
        varios_roles=True,  # ej. un supervisor que captura como líder y también ve los reportes
    )
