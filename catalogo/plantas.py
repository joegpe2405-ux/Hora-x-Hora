"""Switch de planta: cada dispositivo recuerda qué planta ve (cookie). Sin cookie = todas las plantas.

El switch solo filtra lo que se ve; no da ni quita permisos (los links directos siguen funcionando).
"""
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Linea, Planta

COOKIE = "planta"
UN_ANIO = 365 * 24 * 3600


def planta_seleccionada(request) -> Planta | None:
    """La planta elegida en este dispositivo, o None = Todas (también si el código ya no existe o está inactiva)."""
    codigo = request.COOKIES.get(COOKIE)
    if not codigo:
        return None
    return Planta.objects.filter(codigo=codigo, activa=True).first()


def lineas_visibles(request):
    """Líneas activas de la planta elegida (todas si es "Todas"), ordenadas por planta y código."""
    lineas = Linea.objects.filter(activa=True, en_horaxhora=True, planta__activa=True).select_related("planta")
    planta = planta_seleccionada(request)
    return lineas.filter(planta=planta) if planta else lineas


def contexto(request) -> dict:
    """Context processor: plantas del switch y la seleccionada."""
    return {"plantas": Planta.objects.filter(activa=True), "planta_actual": planta_seleccionada(request)}


def cambiar_planta(request):
    """GET ?p=<código|todas>&next=<ruta>: guarda la elección y regresa a la misma pantalla."""
    destino = request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        destino = "/"
    respuesta = redirect(destino)
    planta = Planta.objects.filter(codigo=request.GET.get("p", ""), activa=True).first()
    if planta:
        respuesta.set_cookie(COOKIE, planta.codigo, max_age=UN_ANIO, samesite="Lax")
    else:
        respuesta.delete_cookie(COOKIE, samesite="Lax")
    return respuesta
