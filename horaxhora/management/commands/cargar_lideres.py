"""Da de alta (o actualiza) a los usuarios con PIN (líderes, gerentes) desde un archivo CSV.

Columnas: usuario, nombre, apellido, turno, rol, lineas, pin
- rol (opcional): lider (si va vacío), gerente o admin (admin = administrador de la plataforma).
- lineas: TODAS, o los códigos separados por espacio (ej. "LIN2 LIN3").
  Vacío = TODAS para un líder; ninguna para gerente o admin (confirman cualquier línea).
- turno: solo informativo.
- Acepta separador ',' o ';' (Excel en español guarda con ';').
Si una fila tiene error no se guarda nada.
"""
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from horaxhora.importar import leer_csv, lineas_de
from cuentas.models import Usuario
from horaxhora import roles


class Command(BaseCommand):
    help = "Carga usuarios con PIN desde un CSV (usuario, nombre, apellido, turno, rol, lineas, pin)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del CSV, ej. scripts\\lideres.csv")

    def handle(self, *args, archivo, **opts):
        filas = leer_csv(archivo, {"usuario", "nombre", "apellido", "lineas", "pin"})
        with transaction.atomic():
            for n, fila in filas:
                if not fila["usuario"]:
                    continue
                rol = (fila.get("rol") or roles.LIDER).lower()
                if rol not in (roles.LIDER, roles.GERENTE, "admin"):
                    raise CommandError(f"Fila {n}: rol '{rol}' no válido (usa lider, gerente o admin).")
                lineas = [] if rol != roles.LIDER and not fila["lineas"] else lineas_de(fila["lineas"], n)
                if not re.fullmatch(r"\d{4,6}", fila["pin"]):
                    raise CommandError(f"Fila {n}: el PIN debe tener de 4 a 6 dígitos.")
                u, nuevo = Usuario.objects.get_or_create(username=fila["usuario"].lower())
                u.first_name, u.last_name = fila["nombre"], fila["apellido"]
                u.is_active = True
                if rol == "admin":
                    u.is_superuser = True  # admin = administrador de la plataforma
                if nuevo:
                    u.set_unusable_password()
                u.set_pin(fila["pin"])
                u.save()
                u.lineas.set(lineas)
                if rol == "admin":
                    u.quitar_rol(roles.MODULO)
                else:
                    u.dar_rol(roles.MODULO, rol)
                etiqueta = "Administrador" if rol == "admin" else dict(roles.ROLES)[rol]
                codigos = ", ".join(l.codigo for l in lineas) or "sin líneas"
                self.stdout.write(f"{'Alta' if nuevo else 'Actualizado'}: {u}, {etiqueta} ({codigos})")
