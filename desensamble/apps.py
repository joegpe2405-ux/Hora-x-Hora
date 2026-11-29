from django.apps import AppConfig

from nucleo.modulos import Modulo

from .roles import ROLES


class DesensambleConfig(AppConfig):
    name = "desensamble"
    verbose_name = "Desensamble"
    default_auto_field = "django.db.models.BigAutoField"
    modulo = Modulo(
        clave="desensamble", nombre="Desensamble", icono="llave",
        descripcion="Folios de lotes con falla: validación del auditor y de Calidad, captura de scrap y "
                    "recuperadas, tablero y dashboard.",
        url="desensamble:inicio", roles=ROLES, publico=False, orden=20,
        varios_roles=True,  # ej. un Ingeniero de Calidad que también levanta folios como Auditor
    )
