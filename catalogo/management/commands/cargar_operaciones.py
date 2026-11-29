"""Deja las operaciones de cada línea iguales a la hoja OPERACIONES (por defecto catalogo/datos/operaciones.csv).

Uso: .venv\\Scripts\\python manage.py cargar_operaciones [--archivo "ruta\\operaciones.csv"] [--revisar]

La hoja trae una lista general (APLICA A = TODAS) y bloques de excepciones por línea; una línea con bloque usa
solo sus operaciones. Si la hoja tiene algo que no se entiende, no cambia nada.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogo import operaciones
from catalogo.models import Linea, Operacion


class Command(BaseCommand):
    help = "Carga las operaciones de cada línea exactamente como vienen en la hoja OPERACIONES."

    def add_arguments(self, parser):
        parser.add_argument("--archivo", default=str(operaciones.ARCHIVO),
                            help="La hoja OPERACIONES guardada como CSV UTF-8 (o el .xlsx si no está cifrado)")
        parser.add_argument("--revisar", action="store_true",
                            help="Solo compara la hoja con la plataforma; no cambia nada")

    def handle(self, *args, archivo, revisar, **opts):
        try:
            hoja = operaciones.leer(archivo)
            if revisar:
                dif = operaciones.diferencias(hoja, Linea, Operacion)
            else:
                with transaction.atomic():
                    resumen = operaciones.sincronizar(hoja, Linea, Operacion)
                    dif = operaciones.diferencias(hoja, Linea, Operacion)
                    if dif:  # no debería pasar; si pasa, no se guarda nada a medias
                        raise CommandError("Las operaciones no quedaron iguales a la hoja; no se guardó nada:\n  "
                                           + "\n  ".join(dif))
        except operaciones.ErrorOperaciones as e:
            raise CommandError("No se cargó nada. Corrige la hoja:\n  " + "\n  ".join(e.problemas))
        if hoja.repetidas:
            self.stdout.write(f"Renglones repetidos en la hoja (se tomaron una vez): {', '.join(hoja.repetidas)}")
        if revisar:
            if dif:
                self.stdout.write(self.style.WARNING("La plataforma NO coincide con la hoja:\n  " + "\n  ".join(dif)))
            else:
                total = Operacion.objects.filter(activa=True).count()
                self.stdout.write(self.style.SUCCESS(f"Coincide con la hoja: {total} operaciones activas."))
            return
        self.stdout.write(self.style.SUCCESS(f"Operaciones cargadas de {archivo}."))
        self.stdout.write(resumen.texto())
