"""Carga datos de demostración: líderes con PIN y el turno 2 del 3-Nov-2026 de la hoja física de LIN2.

Solo para probar el sistema. NO usar en el servidor de producción.
"""
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from catalogo.models import Linea
from horaxhora.models import CategoriaParo, Modelo
from cuentas.models import Usuario
from horaxhora import roles
from horaxhora.captura import guardar_registro
from horaxhora.generacion import obtener_o_generar_hoja
from nucleo.proteccion import solo_en_base_de_prueba

# usuario, nombre, rol, PIN de demostración, líneas
USUARIOS = [
    ("laura", "Laura Méndez", roles.LIDER, "1234", ["LIN2", "LIN3", "LIN4"]),
    ("paola", "Paola Ríos", roles.LIDER, "2345", ["LIN2", "EMP1", "EMP2", "EMP3"]),
    ("hugo", "Hugo Salas", roles.GERENTE, "9999", []),
]


class Command(BaseCommand):
    help = "Carga usuarios y una hoja de ejemplo (solo demostración)."

    def handle(self, *args, **opts):
        solo_en_base_de_prueba("cargar_demo")
        if Usuario.objects.filter(username="laura").exists():
            raise CommandError("Los datos de demostración ya están cargados.")
        usuarios = {}
        for username, nombre, rol, pin, lineas in USUARIOS:
            nom, ape = nombre.split(" ", 1)
            u = Usuario.objects.create_user(username=username, first_name=nom, last_name=ape)
            u.set_pin(pin)
            u.save()
            u.lineas.set(Linea.objects.filter(codigo__in=lineas))
            u.dar_rol(roles.MODULO, rol)
            usuarios[username] = u

        lin2 = Linea.objects.get(codigo="LIN2")
        norte, _ = Modelo.objects.get_or_create(nombre="Norte CCC")
        norte.lineas.add(*Linea.objects.all())
        hoja = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 2)
        hoja.modelo, hoja.supervisor = norte, "Paola Ríos"
        hoja.save()
        hoja.registros.update(modelo=norte)
        mop = lin2.tipos_defecto.get(nombre="MOP NG").pk
        cat = {c.nombre: c.pk for c in CategoriaParo.objects.all()}
        datos = {
            1: (0, 0, {"Producción": 45}, "Falta de energía eléctrica"),
            2: (0, 0, {"Producción": 60}, "Falta de energía eléctrica"),
            3: (0, 0, {"Producción": 45}, "Falta de energía eléctrica"),
            4: (0, 0, {"Producción": 60}, "Falta de energía eléctrica"),
            5: (0, 0, {"Producción": 30}, "Falta de energía eléctrica"),
            6: (0, 0, {"Producción": 60}, "Falta de energía eléctrica"),
            7: (0, 0, {"Producción": 60}, "Se restablece línea; liberaciones"),
            8: (200, 3, {"Mantto": 25}, "Inicio 1:10 am"),
            9: (350, 2, {}, "OK"),
            10: (180, 3, {"Mantto": 30}, "Paro por banco en helio"),
            11: (263, 3, {}, "OK"),
            12: (287, 1, {}, "OK"),
        }
        for orden, (real, ng, paros, problema) in datos.items():
            guardar_registro(
                hoja.registros.get(orden=orden), usuarios["laura"], real=real, defectos={mop: ng},
                paros={cat[k]: v for k, v in paros.items()}, problema=problema,
            )
        self.stdout.write(self.style.SUCCESS(
            "Demo cargada. PINs de prueba: Laura 1234, Paola 2345, Hugo (gerente) 9999."
        ))
