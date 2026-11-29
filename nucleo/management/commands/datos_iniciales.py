"""Deja lista una plataforma recién instalada: catálogos de cada servicio y el primer administrador.

Se puede correr las veces que haga falta: no duplica ni pisa lo que ya exista.
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand

from cuentas.models import Usuario

ADMIN_USUARIO, ADMIN_PIN = "admin", "123456"


class Command(BaseCommand):
    help = "Carga los catálogos iniciales y crea el usuario administrador si aún no hay usuarios."

    def handle(self, *args, **opts):
        call_command("datos_desensamble", stdout=self.stdout)
        if not Usuario.objects.exists():
            admin = Usuario(username=ADMIN_USUARIO, first_name="Administrador", is_superuser=True)
            admin.set_pin(ADMIN_PIN)
            admin.save()
            self.stdout.write(self.style.WARNING(
                f"Se creó el usuario '{ADMIN_USUARIO}' con PIN {ADMIN_PIN}. Cámbialo en Administración → Usuarios."))
