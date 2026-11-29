"""Deja el BOM de Desensamble igual al Excel (por defecto desensamble/datos/BOM_nuevo.csv).

Uso: .venv\\Scripts\\python manage.py cargar_bom [--excel "ruta\\al\\archivo.xlsx o .csv"] [--revisar]

Columnas: Modelo | Componente | No. de parte. Cada fila es un componente, en el orden del Excel.
Si el Excel tiene un error (fila incompleta, número de parte guardado como número...) no cambia nada.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from desensamble import bom
from desensamble.models import Componente, FolioComponente, Modelo


class Command(BaseCommand):
    help = "Carga el BOM (modelos y componentes de Desensamble) exactamente como viene en el Excel."

    def add_arguments(self, parser):
        parser.add_argument("--excel", default=str(bom.EXCEL), help="Archivo .xlsx (o .csv guardado desde Excel) con el BOM")
        parser.add_argument("--revisar", action="store_true",
                            help="Solo compara el Excel con la plataforma; no cambia nada")

    def handle(self, *args, excel, revisar, **opts):
        try:
            filas = bom.leer_excel(excel)
        except bom.ErrorBOM as e:
            raise CommandError("No se cargó nada. Corrige el Excel:\n  " + "\n  ".join(e.problemas))
        modelos = len({f[0] for f in filas})
        if revisar:
            dif = bom.diferencias(filas, Modelo, Componente)
            if dif:
                self.stdout.write(self.style.WARNING("La plataforma NO coincide con el Excel:\n  " + "\n  ".join(dif)))
            else:
                self.stdout.write(self.style.SUCCESS(f"Coincide con el Excel: {modelos} modelos, {len(filas)} componentes."))
            return
        with transaction.atomic():
            resumen = bom.sincronizar(filas, Modelo, Componente, FolioComponente)
            dif = bom.diferencias(filas, Modelo, Componente)
            if dif:  # no debería pasar; si pasa, no se guarda nada a medias
                raise CommandError("El BOM no quedó igual al Excel; no se guardó nada:\n  " + "\n  ".join(dif))
        self.stdout.write(self.style.SUCCESS(f"BOM cargado de {excel}: {modelos} modelos, {len(filas)} componentes."))
        self.stdout.write(resumen.texto())
