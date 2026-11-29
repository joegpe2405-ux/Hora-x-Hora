from datetime import date, datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from nucleo import respaldos
from nucleo.respaldos import ANTES_DE_ACTUALIZAR, MENSUALES, POR_HORA, BaseDaniada

# Código de salida cuando la base está dañada: "2 ABRIR PLATAFORMA.bat" se detiene y avisa
SALIDA_BASE_DANIADA = 3


def _actualizacion_pendiente() -> bool:
    try:
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        ejecutor = MigrationExecutor(connection)
        return bool(ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes()))
    except Exception:  # noqa: BLE001 - ante la duda, se guarda la copia
        return True


class Command(BaseCommand):
    help = ("Copia consistente y revisada de la base SQLite a la carpeta de respaldos: una por día (30 días), "
            "una por mes (2 años) y, con --hora, una por hora (48 horas). Si hay carpeta de la red en Ajustes, "
            "también la copia allá.")

    def add_arguments(self, parser):
        parser.add_argument("--origen", help="Archivo SQLite a respaldar (por defecto, la base del sistema)")
        parser.add_argument("--hora", action="store_true",
                            help="Solo el respaldo de esta hora (lo saca la plataforma sola mientras está abierta)")
        parser.add_argument("--antes-de-actualizar", action="store_true",
                            help="Si hay una actualización por aplicar, guarda además una copia que no se reemplaza")

    def handle(self, *args, origen=None, hora=False, antes_de_actualizar=False, **opts):
        origen = Path(origen or respaldos.base_actual())
        if not origen.exists():
            raise CommandError(f"No existe la base {origen}")
        carpeta = respaldos.carpeta_local()
        carpeta.mkdir(parents=True, exist_ok=True)
        hoy, ahora = date.today(), datetime.now()
        hechos = []
        try:
            if hora:
                hechos.append(respaldos.copiar(origen, carpeta / POR_HORA / f"plataforma-{ahora:%Y%m%d-%H}.sqlite3"))
            else:
                diario = respaldos.copiar(origen, carpeta / f"plataforma-{hoy:%Y%m%d}.sqlite3")
                hechos.append(diario)
                # El primer respaldo de cada mes se queda también como mensual (2 años)
                del_mes = carpeta / MENSUALES / f"plataforma-{hoy:%Y%m}.sqlite3"
                if not respaldos.existe(del_mes):
                    hechos.append(respaldos.duplicar(diario, del_mes))
                if antes_de_actualizar and _actualizacion_pendiente():
                    hechos.append(respaldos.duplicar(
                        diario, carpeta / ANTES_DE_ACTUALIZAR / f"plataforma-{ahora:%Y%m%d-%H%M%S}.sqlite3"))
        except BaseDaniada as e:
            # No se borra ningún respaldo viejo: pueden ser los únicos buenos
            raise CommandError(
                f"¡OJO! {e}\nLa base de la plataforma puede estar dañada. No captures más; usa "
                f"«5 RESTAURAR UN RESPALDO.bat» o pide ayuda.", returncode=SALIDA_BASE_DANIADA) from e

        if not hora:
            try:
                respaldos.comprimir_viejos(carpeta)  # los de antes del .zip (una vez; luego ya no hay)
            except OSError as e:
                self.stderr.write(f"No se pudieron comprimir los respaldos de antes: {e}")
        avisos = [a for a in (respaldos.a_la_red(f, carpeta) for f in hechos) if a]
        if not hora and not avisos and respaldos.carpeta_red():
            avisos = respaldos.sincronizar_red()[1]  # lo que allá falte (p. ej. los recién comprimidos)
        borrados = respaldos.podar(carpeta, hoy, ahora)
        respaldos.podar_red(hoy, ahora)
        red = " y en la carpeta de la red" if respaldos.carpeta_red() and not avisos else ""
        self.stdout.write(f"Respaldo revisado: {', '.join(f.name for f in hechos)}{red} "
                          f"({borrados} respaldos viejos borrados)")
        for aviso in avisos:
            self.stderr.write(aviso)
