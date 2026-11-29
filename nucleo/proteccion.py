"""Candados para que los comandos de prueba nunca toquen la base real de la planta."""
from pathlib import Path

from django.core.management.base import CommandError
from django.db import connection


def es_base_de_prueba() -> bool:
    """La base demo (db_demo.sqlite3) o la que crean las pruebas automáticas. Cualquier otra es la real."""
    nombre = str(connection.settings_dict["NAME"])
    archivo = Path(nombre).name.lower()
    return "memory" in nombre or archivo.startswith("test") or "demo" in archivo


def solo_en_base_de_prueba(comando: str) -> None:
    if not es_base_de_prueba():
        raise CommandError(
            f"«{comando}» mete datos ficticios y solo corre en la base demo (db_demo.sqlite3). Esta es la base "
            f"real ({connection.settings_dict['NAME']}): no se cambió nada.")
