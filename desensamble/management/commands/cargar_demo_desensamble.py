"""Desensamble — datos de prueba: un usuario por rol (PIN 1234) y folios repartidos en todas las etapas.

Solo para probar la plataforma. No lo corras en la base real de la planta.
"""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from catalogo.models import Linea
from cuentas.models import Usuario
from desensamble import servicios
from desensamble.models import Falla, Folio, Modelo
from desensamble.permisos import MODULO
from nucleo.proteccion import solo_en_base_de_prueba

USUARIOS = [
    ("auditor1", "Ana", "Auditora", "auditor"), ("auditor2", "Luis", "Auditor", "auditor"),
    ("calidad1", "Carla", "Calidad", "ingeniero"), ("desensamble1", "Diego", "Desensamble", "desensamble"),
    ("consulta1", "Paty", "Producción", "consulta"),
]


class Command(BaseCommand):
    help = "Crea usuarios y folios de prueba."

    def add_arguments(self, parser):
        parser.add_argument("--folios", type=int, default=40)

    def handle(self, *args, folios, **opts):
        solo_en_base_de_prueba("cargar_demo_desensamble")
        rnd = random.Random(7)
        u = {}
        for usuario, nombre, apellido, rol in USUARIOS:
            obj, creado = Usuario.objects.get_or_create(
                username=usuario, defaults={"first_name": nombre, "last_name": apellido})
            if creado:
                obj.set_pin("1234")
                obj.save()
                obj.dar_rol(MODULO, rol)
            u[usuario] = obj
        lineas, fallas = list(Linea.objects.all()), list(Falla.objects.all())
        modelos = [m for m in Modelo.objects.all() if m.componentes.exists()]
        ahora = timezone.now()

        for n in range(folios):
            # los últimos 10 son de hoy, para que haya folios esperando en cada etapa
            edad = (timedelta(hours=rnd.uniform(0.5, 9)) if n >= folios - 10
                    else timedelta(days=rnd.randint(1, 25), hours=rnd.randint(1, 20)))
            modelo, raw = rnd.choice(modelos), rnd.random() < 0.2
            comps = list(modelo.componentes.all())
            if raw:
                d_fallas = []
                d_comps = [{"componente": c, "cantidad": rnd.randint(5, 60)} for c in rnd.sample(comps, 3)]
                cantidad = sum(c["cantidad"] for c in d_comps)
            else:
                d_fallas = [{"falla": f, "cantidad": rnd.randint(2, 25),
                             "estatus": rnd.choice(["SCRAP", "RECUPERAR", "RECUPERAR"])}
                            for f in rnd.sample(fallas, rnd.randint(1, 4))]
                cantidad = sum(f["cantidad"] for f in d_fallas)
                d_comps = [{"componente": c, "cantidad": cantidad} for c in comps]
            datos = {"tipo": "RAW" if raw else "COMPLETA", "linea": rnd.choice(lineas),
                     "fecha": (ahora - edad).date(), "turno": rnd.choice(["DIA", "NOCHE"]), "modelo": modelo,
                     "cantidad": cantidad, "fallas": d_fallas, "componentes": d_comps, "obs": ""}
            folio = servicios.crear_folio(datos, u[rnd.choice(["auditor1", "auditor2"])])
            creado = ahora - edad
            Folio.objects.filter(pk=folio.pk).update(creado_en=creado)

            # Los más viejos ya terminaron; los recientes se quedan a medio camino
            avance = 3 if edad.days >= 1 else rnd.choice([1, 1, 2, 2, 3])
            if avance >= 2:
                servicios.corregir_folio(folio.pk, datos, u["calidad1"], enviar=True)
                validado = creado + timedelta(hours=rnd.uniform(0.2, 6) if edad.days else edad.total_seconds() / 7200)
                Folio.objects.filter(pk=folio.pk).update(validado_en=min(validado, ahora))
            if avance >= 3:
                capturas = {}
                for c in folio.componentes.all():
                    scrap = round(c.cantidad * rnd.uniform(0.1, 0.6))
                    capturas[c.pk] = (scrap, c.cantidad - scrap)
                servicios.cerrar_folio(folio.pk, capturas, "", u["desensamble1"])
                cerrado = creado + timedelta(hours=rnd.uniform(7, 30))
                Folio.objects.filter(pk=folio.pk).update(cerrado_en=min(cerrado, ahora))
        self.stdout.write(f"Listo: {folios} folios de prueba. Usuarios de prueba (PIN 1234): "
                          + ", ".join(x[0] for x in USUARIOS))
