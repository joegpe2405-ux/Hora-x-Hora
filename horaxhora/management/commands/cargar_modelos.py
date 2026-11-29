"""Da de alta (o actualiza) los modelos y las líneas donde corren, desde un archivo CSV.

Columnas: nombre, lineas
- lineas: TODAS, o los códigos separados por espacio (ej. "LIN2 LIN3").
- Acepta separador ',' o ';' (Excel en español guarda con ';').
Los modelos del archivo quedan activos. Si una fila tiene error no se guarda nada.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from horaxhora.importar import leer_csv, lineas_de
from horaxhora.models import Modelo


class Command(BaseCommand):
    help = "Carga los modelos desde un CSV (nombre, lineas)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del CSV, ej. scripts\\modelos.csv")

    def handle(self, *args, archivo, **opts):
        filas = leer_csv(archivo, {"nombre", "lineas"})
        with transaction.atomic():
            for n, fila in filas:
                if not fila["nombre"]:
                    continue
                lineas = lineas_de(fila["lineas"], n)
                m, nuevo = Modelo.objects.get_or_create(nombre=fila["nombre"])
                if not m.activo:
                    m.activo = True
                    m.save()
                m.lineas.set(lineas)
                codigos = ", ".join(l.codigo for l in lineas)
                self.stdout.write(f"{'Alta' if nuevo else 'Actualizado'}: {m} ({codigos})")
