from pathlib import Path

from django.core.management.base import BaseCommand

from horaxhora.archivo import archivar


class Command(BaseCommand):
    help = ("Guarda una copia (HTML) de cada hoja de Hora x Hora de días terminados en el archivo de auditoría. "
            "Solo escribe las que faltan o que cambiaron; nunca borra.")

    def add_arguments(self, parser):
        parser.add_argument("--carpeta", help="Carpeta destino (por omisión PLAT_ARCHIVO_HXH)")
        parser.add_argument("--todas", action="store_true", help="Vuelve a escribir todas las hojas")

    def handle(self, *args, carpeta=None, todas=False, **opts):
        r = archivar(Path(carpeta) if carpeta else None, todas=todas)
        self.stdout.write(f"Archivo de auditoría: {r['carpeta']} ({r['nuevas']} hojas nuevas, "
                          f"{r['actualizadas']} actualizadas)")
