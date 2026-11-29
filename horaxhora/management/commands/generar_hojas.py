from datetime import date

from django.core.management.base import BaseCommand
from django.utils import timezone

from horaxhora.generacion import generar_hojas_del_dia


class Command(BaseCommand):
    help = "Genera las hojas de ambos turnos para todas las líneas activas."

    def add_arguments(self, parser):
        parser.add_argument("--fecha", type=date.fromisoformat, help="AAAA-MM-DD (por defecto, hoy)")

    def handle(self, *args, fecha=None, **opts):
        fecha = fecha or timezone.localdate()
        n = generar_hojas_del_dia(fecha)
        self.stdout.write(f"{n} hojas creadas para {fecha:%d/%m/%Y}.")
