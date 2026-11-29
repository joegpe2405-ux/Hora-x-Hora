"""{% estatico 'css/app.css' %} -> /static/css/app.css?v=<fecha del archivo>

Igual que {% static %}, pero el enlace cambia cuando cambia el archivo. Así, después de actualizar
el sistema, cada navegador (PC o celular) descarga el diseño y el logo nuevos solo, sin Ctrl + F5.
"""
import os
from functools import lru_cache

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@lru_cache(maxsize=64)
def _ubicar(ruta: str) -> str | None:
    return finders.find(ruta)


@register.simple_tag
def estatico(ruta: str) -> str:
    url = static(ruta)
    archivo = _ubicar(ruta)
    try:
        return f"{url}?v={int(os.path.getmtime(archivo))}" if archivo else url
    except OSError:
        return url
