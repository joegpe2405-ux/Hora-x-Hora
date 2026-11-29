"""Filtros de las pantallas de Desensamble."""
import re

from django import template
from django.utils.timesince import timesince

register = template.Library()


@register.filter
def espera(desde) -> str:
    """Tiempo transcurrido: «2 días, 17 horas». (Según la versión de Django, en español puede salir «2 días,17 horas».)"""
    if not desde:
        return ""
    return re.sub(r",\s*", ", ", timesince(desde))
