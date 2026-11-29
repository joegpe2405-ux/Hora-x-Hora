from django.apps import AppConfig


class AvisosConfig(AppConfig):
    """Mensajes automáticos a grupos de chat (por ahora DingTalk): reportes cada hora de los sistemas."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "avisos"
    verbose_name = "General: avisos a DingTalk"
