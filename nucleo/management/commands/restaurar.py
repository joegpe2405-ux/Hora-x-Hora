"""Regresa la base de la plataforma a un respaldo. Lo usa «5 RESTAURAR UN RESPALDO.bat».

    manage.py restaurar                    # muestra los respaldos, preguntas cuál y pide escribir SI
    manage.py restaurar --archivo RUTA     # uno en particular (también pide escribir SI)

Antes de restaurar guarda la base actual en antes-de-restaurar\\, así que también se puede deshacer.
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from nucleo import respaldos

MOSTRAR = 25


class Command(BaseCommand):
    help = "Regresa la base a un respaldo (guarda antes la base actual). La plataforma debe estar cerrada."

    def add_arguments(self, parser):
        parser.add_argument("--archivo", help="Respaldo a restaurar (si no, se escoge de la lista)")
        parser.add_argument("--si", action="store_true", help="No preguntar (para pruebas)")

    def handle(self, *args, archivo=None, si=False, **opts):
        base = respaldos.base_actual()
        carpeta = respaldos.carpeta_local()
        if respaldos.plataforma_abierta(base):
            raise CommandError("La plataforma está abierta. Cierra primero su ventana negra (o Ctrl+C) y vuelve "
                               "a abrir este archivo.")
        if archivo:
            elegido = Path(archivo)
            if not elegido.exists():
                raise CommandError(f"No existe {elegido}")
        else:
            elegido = self._escoger(carpeta)
        self.stdout.write(f"\nVas a regresar la base a: {elegido}\n   ({respaldos.resumen(elegido)})")
        self.stdout.write("Lo que se haya capturado después de ese respaldo ya no se verá (queda guardado aparte).")
        if not si and input("Escribe SI para continuar: ").strip().upper() != "SI":
            raise CommandError("No se cambió nada.")
        try:
            previo = respaldos.restaurar(elegido, base, carpeta)
        except respaldos.BaseDaniada as e:
            raise CommandError(str(e)) from e
        self.stdout.write(self.style.SUCCESS("\nListo: la base quedó como en ese respaldo."))
        self.stdout.write(f"La base de antes se guardó en {previo} (para deshacer, restaura ese archivo).")
        self.stdout.write("Ahora abre «2 ABRIR PLATAFORMA.bat».")

    def _escoger(self, carpeta: Path) -> Path:
        lista = respaldos.disponibles(carpeta)[:MOSTRAR]
        if not lista:
            raise CommandError(f"No hay respaldos en {carpeta}")
        self.stdout.write(f"Respaldos en {carpeta} (del más nuevo al más viejo):\n")
        for i, r in enumerate(lista, start=1):
            self.stdout.write(f"  {i:>2}. {r.nombre}   {respaldos.resumen(r.archivo)}")
        respuesta = input("\nNúmero del respaldo (Enter para salir): ").strip()
        if not respuesta.isdigit() or not 1 <= int(respuesta) <= len(lista):
            raise CommandError("No se cambió nada.")
        return lista[int(respuesta) - 1].archivo
