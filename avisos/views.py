"""La gráfica de un reporte como imagen con link, para que DingTalk la muestre dentro del mensaje.

No pide sesión (DingTalk no la tiene), pero el link va firmado con la clave secreta de la plataforma: solo sirve
para esa gráfica de ese día y vence en 7 días, así que no se pueden adivinar otras.
"""
from datetime import datetime

from django.core import signing
from django.http import Http404, HttpResponse
from django.utils import timezone

from . import grafica as graficas

SAL = "avisos.grafica"
VIGENCIA = 7 * 24 * 3600


def firmar(reporte: str, desde: datetime, hasta: datetime) -> str:
    return signing.dumps([reporte, int(desde.timestamp()), int(hasta.timestamp())], salt=SAL, compress=True)


def grafica(request, firma):
    try:
        reporte, desde, hasta = signing.loads(firma, salt=SAL, max_age=VIGENCIA)
        funcion = graficas.FUNCIONES[reporte]
    except (signing.BadSignature, KeyError, ValueError, TypeError):
        raise Http404 from None
    tz = timezone.get_current_timezone()
    png = funcion(datetime.fromtimestamp(desde, tz), datetime.fromtimestamp(hasta, tz))
    if not png:
        raise Http404
    respuesta = HttpResponse(png, content_type="image/png")
    respuesta["Cache-Control"] = "public, max-age=3600"
    return respuesta
