from django.conf import settings

from . import licencia, modulos
from .models import ajustes
from .version import carpeta, version


def plataforma(request) -> dict:
    usuario = getattr(request, "user", None)
    return {
        "plataforma_nombre": ajustes().nombre,
        "plat_version": version(),
        "plat_carpeta": carpeta(),
        "modulos_menu": modulos.visibles_para(usuario),
        "modulo_actual": modulos.modulo_de_request(request),
        "licencia": licencia.estado(),
    }
