"""Versión del programa que se muestra al pie de cada página, para saber cuál está abierta.

- En una carpeta armada con scripts\\empaquetar.ps1: se lee VERSION.txt (fecha en que se armó + commit).
- En la carpeta del proyecto (con git): el commit actual, leído de .git sin ejecutar git.
Además se muestra la carpeta desde donde corre el sistema.
"""
from functools import lru_cache
from pathlib import Path

from django.conf import settings


def _commit_git(raiz: Path) -> str | None:
    git = raiz / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            ref = head[5:]
            archivo = git / ref
            if archivo.exists():
                return archivo.read_text(encoding="utf-8").strip()[:7]
            for linea in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
                if linea.endswith(" " + ref):
                    return linea[:7]
            return None
        return head[:7]
    except OSError:
        return None


@lru_cache(maxsize=1)
def version() -> str:
    raiz = Path(settings.BASE_DIR)
    try:
        texto = (raiz / "VERSION.txt").read_text(encoding="utf-8-sig").strip().splitlines()
        if texto and texto[0].strip():
            return texto[0].strip()
    except OSError:
        pass
    commit = _commit_git(raiz)
    return f"en desarrollo · {commit}" if commit else "en desarrollo"


def carpeta() -> str:
    return str(settings.BASE_DIR)
