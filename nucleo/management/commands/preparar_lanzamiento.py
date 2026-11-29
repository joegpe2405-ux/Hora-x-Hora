"""Deja la plataforma lista para usarse en planta: quita los datos de prueba.

Siempre hace un respaldo antes (respaldos\\antes-de-lanzar-AAAAMMDD-HHMM.sqlite3), así que se puede regresar.

    manage.py preparar_lanzamiento                     # vacía los folios de Desensamble (empiezan en 00001)
    manage.py preparar_lanzamiento --usuarios-prueba   # además borra los usuarios de prueba
    manage.py preparar_lanzamiento --horaxhora         # además borra las hojas y capturas de Hora x Hora
"""
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from cuentas.models import Usuario
from nucleo.proteccion import es_base_de_prueba

USUARIOS_PRUEBA = ("auditor1", "auditor2", "calidad1", "desensamble1", "consulta1", "lider.d.simulacion")
TABLAS_DES = ("desensamble_foliocomponente", "desensamble_foliofalla", "desensamble_folio")
TABLAS_HXH = ("horaxhora_defectohora", "horaxhora_parohora", "horaxhora_registrohora", "horaxhora_bitacora",
              "horaxhora_hojaturno")


class Command(BaseCommand):
    help = "Quita los datos de prueba antes de lanzar la plataforma (con respaldo previo)."

    def add_arguments(self, parser):
        parser.add_argument("--usuarios-prueba", action="store_true",
                            help="Borra los usuarios de prueba (" + ", ".join(USUARIOS_PRUEBA) + ")")
        parser.add_argument("--horaxhora", action="store_true", help="Borra también hojas y capturas de Hora x Hora")
        parser.add_argument("--borrar-datos-reales", action="store_true",
                            help="Obligatorio en la base real: la plataforma ya está en uso y esto borra sus folios")

    def handle(self, *args, usuarios_prueba=False, horaxhora=False, borrar_datos_reales=False, **opts):
        if not borrar_datos_reales and not es_base_de_prueba():
            raise CommandError("La plataforma ya está en uso: esto BORRA los folios reales. No se cambió nada. "
                               "Si de verdad es lo que quieres, agrega --borrar-datos-reales.")
        respaldo = self._respaldar()
        self.stdout.write(f"Respaldo previo: {respaldo}")
        tablas = TABLAS_DES + (TABLAS_HXH if horaxhora else ())
        with transaction.atomic(), connection.cursor() as cur:
            for t in tablas:
                cur.execute(f"SELECT COUNT(*) FROM {t}")
                n = cur.fetchone()[0]
                cur.execute(f"DELETE FROM {t}")
                self.stdout.write(f"  {t}: {n} borrados")
            # Los números (folio 00001, etc.) vuelven a empezar
            marcas = ", ".join(["%s"] * len(tablas))
            cur.execute(f"DELETE FROM sqlite_sequence WHERE name IN ({marcas})", list(tablas))
            if usuarios_prueba:
                # Ya sin hojas ni folios, los usuarios de prueba se pueden borrar de verdad
                prueba = Usuario.objects.filter(username__in=USUARIOS_PRUEBA)
                nombres = ", ".join(prueba.values_list("username", flat=True)) or "ninguno"
                prueba.delete()
                self.stdout.write(f"  usuarios de prueba borrados: {nombres}")
        self.stdout.write(self.style.SUCCESS("Listo para lanzar."))

    def _respaldar(self) -> Path:
        carpeta = Path(settings.PLAT_RESPALDOS)
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / f"antes-de-lanzar-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
        with sqlite3.connect(settings.DATABASES["default"]["NAME"]) as src, sqlite3.connect(destino) as dst:
            src.backup(dst)
        return destino
