"""Guardar el PDF: primero en esta PC (rápido y seguro) y luego pasarlo a la carpeta de la red.

Si la red no responde, el PDF se queda en `documentos_pendientes` de esta PC y se vuelve a intentar
solo: con cada documento nuevo, al abrir Digitalizar, al guardar la carpeta en Administración o con la
acción «Pasar a la red ahora». Nunca se borra la copia de la PC hasta que la de la red quedó completa.
"""
import logging
import os
import re
import threading
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections, connections

from .ajustes import carpeta_pendientes, carpeta_red

log = logging.getLogger(__name__)

MESES = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre",
         "Octubre", "Noviembre", "Diciembre"]
_PROHIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_candado = threading.Lock()


def limpiar(nombre: str) -> str:
    """Nombre válido para una carpeta o archivo de Windows."""
    limpio = _PROHIBIDOS.sub("-", nombre).strip().rstrip(". ")
    return limpio or "Sin nombre"


def ruta_relativa(tipo, fecha, linea, turno) -> Path:
    """Tipo\\Año\\Mes\\LÍNEA AAAA-MM-DD Turno N.pdf"""
    return (Path(limpiar(tipo.nombre)) / f"{fecha:%Y}" / f"{fecha:%m} {MESES[fecha.month]}"
            / f"{limpiar(linea.codigo)} {fecha:%Y-%m-%d} Turno {turno}.pdf")


def escribir_nuevo(destino: Path, datos: bytes) -> Path:
    """Escribe sin pisar nada: si ya existe ese nombre usa «… (2).pdf», «… (3).pdf»…"""
    destino.parent.mkdir(parents=True, exist_ok=True)
    for n in range(1, 1000):
        ruta = destino if n == 1 else destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
        try:
            archivo = open(ruta, "xb")
        except FileExistsError:
            continue
        try:
            with archivo:
                archivo.write(datos)
                archivo.flush()
                os.fsync(archivo.fileno())
        except BaseException:
            ruta.unlink(missing_ok=True)
            raise
        return ruta
    raise FileExistsError(f"Demasiados archivos con el nombre {destino.name}")


def guardar_en_pc(documento, pdf: bytes) -> None:
    """Guarda el PDF en la carpeta de pendientes de esta PC y lo anota en el documento."""
    rel = ruta_relativa(documento.tipo, documento.fecha, documento.linea, documento.turno)
    ruta = escribir_nuevo(carpeta_pendientes() / rel, pdf)
    documento.archivo = str(ruta)
    documento.tamano = len(pdf)
    documento.en_red = False


def pasar_a_la_red() -> tuple[int, str]:
    """Pasa a la red los documentos que esperan en esta PC. Regresa (cuántos pasaron, error o "")."""
    from .models import Documento

    with _candado:
        destino = carpeta_red()
        if destino is None:
            return 0, "No hay carpeta de la red puesta en Administración."
        if not destino.is_dir():
            return 0, f"No se encontró la carpeta {destino} (¿la red o el servidor están apagados?)."
        pasados = 0
        for doc in Documento.objects.filter(en_red=False).select_related("tipo", "linea"):
            local = Path(doc.archivo)
            try:
                datos = local.read_bytes()
            except FileNotFoundError:
                log.error("El documento %s ya no está en esta PC (%s)", doc.pk, local)
                continue
            try:
                final = escribir_nuevo(destino / ruta_relativa(doc.tipo, doc.fecha, doc.linea, doc.turno), datos)
                if final.stat().st_size != len(datos):
                    final.unlink(missing_ok=True)
                    raise OSError("la copia en la red quedó incompleta")
            except OSError as e:
                log.warning("No se pudo pasar a la red el documento %s: %s", doc.pk, e)
                return pasados, f"No se pudo escribir en {destino}: {e}"
            Documento.objects.filter(pk=doc.pk).update(archivo=str(final), en_red=True)
            local.unlink(missing_ok=True)
            pasados += 1
        return pasados, ""


def _en_hilo():
    close_old_connections()
    try:
        pasar_a_la_red()
    except Exception:  # noqa: BLE001 - un hilo suelto no debe tumbar nada; queda en el log
        log.exception("Error al pasar documentos a la red")
    finally:
        connections.close_all()


def pasar_a_la_red_en_segundo_plano(esperar: float = 0) -> bool:
    """Lo intenta sin hacer esperar a la persona más de `esperar` segundos. True = ya terminó.

    Una carpeta de red apagada puede tardar en contestar; mientras, la persona ya regresó al inicio y el
    hilo sigue solo.
    """
    if not getattr(settings, "DOCS_SEGUNDO_PLANO", True):  # pruebas: todo en el mismo hilo
        pasar_a_la_red()
        return True
    hilo = threading.Thread(target=_en_hilo, name="documentos-a-la-red", daemon=True)
    hilo.start()
    hilo.join(esperar)
    return not hilo.is_alive()
