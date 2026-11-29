"""Desensamble: carga las fallas y el BOM (modelos y componentes) de datos/BOM_nuevo.csv.

Se puede correr las veces que haga falta: las fallas no se duplican y el BOM queda igual al Excel.
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from desensamble.models import Falla

FALLAS = [
    "Golpe en puerto", "Golpe en cuerpo/válvula", "Mal torque", "Falta de pieza de presión",
    "Mal remache", "Fuga (0°)", "Base barrida", "Base de ajuste atascada", "Rebaba dentro de válvula",
    "Base hundida", "Fuga interna", "Mal torque de tornillo (stud bolt)", "Contaminación válvula",
    "Recubrimiento dañado", "Fuera de dimensión", "Rebaba en PE", "Válvula oxidada", "Sin o-ring",
    "O-ring desalineado", "Mal funcionamiento del coil", "Presión baja", "Falta de procesos 0°",
    "Núcleo desalineado", "Falta de procesos", "Pieza caída a piso", "Pruebas y ajustes de Ingeniería",
    "Red Rabbit / Master Samples",
]


class Command(BaseCommand):
    help = "Carga los catálogos iniciales de Desensamble (fallas y BOM)."

    def handle(self, *args, **opts):
        for i, nombre in enumerate(FALLAS, start=1):
            Falla.objects.get_or_create(nombre=nombre, defaults={"orden": i})
        self.stdout.write(f"Desensamble: {Falla.objects.count()} fallas.")
        try:
            call_command("cargar_bom", stdout=self.stdout)
        except CommandError as e:
            # El BOM ya lo cargó la migración; si el Excel no se puede leer, no se detiene la instalación
            self.stdout.write(self.style.WARNING(f"BOM: no se actualizó desde el Excel. {e}"))
