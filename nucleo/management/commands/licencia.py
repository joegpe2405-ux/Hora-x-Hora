"""Ver o activar la licencia desde la consola (lo mismo que la página Licencia).

    manage.py licencia                     # muestra el estado
    manage.py licencia --activar LIC.lic   # activa la licencia de ese archivo
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from nucleo import licencia


class Command(BaseCommand):
    help = "Muestra el estado de la licencia o activa una nueva."

    def add_arguments(self, parser):
        parser.add_argument("--activar", type=Path, metavar="ARCHIVO", help="archivo .lic que mandó el titular")

    def handle(self, *args, activar=None, **opciones):
        if activar:
            try:
                datos = licencia.activar(activar.read_text(encoding="utf-8-sig"), "consola")
            except OSError as e:
                raise CommandError(f"No se pudo leer {activar}: {e}") from e
            except licencia.LicenciaInvalida as e:
                raise CommandError(str(e)) from e
            self.stdout.write(self.style.SUCCESS(f"Licencia {datos['id']} activada para {datos['cliente']}."))
        est = licencia.estado()
        self.stdout.write(f"{est.titulo}. {est.mensaje}")
        if est.error:
            self.stdout.write(self.style.WARNING(f"La licencia guardada no se aceptó: {est.error}"))
