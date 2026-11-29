"""Dónde se guardan los documentos. La carpeta de la red se pone en Administración → Carpeta de la red."""
from pathlib import Path

from django.conf import settings


def carpeta_red() -> Path | None:
    """La carpeta compartida de la red, o None si todavía no se ha puesto en Administración."""
    from .models import Ajustes

    ruta = Ajustes.cargar().carpeta_red.strip()
    return Path(ruta) if ruta else None


def carpeta_pendientes() -> Path:
    """Carpeta en esta PC donde esperan los documentos mientras la red no responde."""
    return Path(getattr(settings, "PLAT_DOCS_PENDIENTES", None) or settings.BASE_DIR / "documentos_pendientes")
