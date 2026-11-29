"""Aplica la licencia en cada petición: servicios no incluidos y modo solo consulta."""
from django.http import JsonResponse
from django.shortcuts import render

from . import licencia, modulos

# Siempre se pueden usar, aunque la licencia esté vencida: entrar, salir, activar la licencia, etc.
LIBRES = ("/entrar/", "/salir/", "/licencia/", "/conectar/", "/planta/", "/static/")
# Direcciones viejas de Hora x Hora (plataforma/urls.py)
ALIAS = {"captura": "horaxhora", "hoja": "horaxhora", "reportes": "horaxhora"}
SEGUROS = ("GET", "HEAD", "OPTIONS")


def _modulo_de_ruta(ruta: str) -> str:
    primero = ruta.strip("/").split("/", 1)[0]
    return ALIAS.get(primero, primero)


def _bloqueo(request, est, titulo: str, mensaje: str):
    if request.headers.get("X-Requested-With"):  # guardados desde JavaScript (p. ej. Digitalizar)
        return JsonResponse({"ok": False, "errores": [mensaje]}, status=423)
    return render(request, "nucleo/licencia_bloqueo.html",
                  {"titulo": titulo, "mensaje": mensaje, "est": est}, status=423)


class ControlDeLicencia:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(LIBRES):
            return self.get_response(request)
        est = licencia.estado()
        clave = _modulo_de_ruta(request.path)
        mod = modulos.obtener(clave)
        if mod and not est.incluye(mod.clave):
            return _bloqueo(request, est, f"{mod.nombre} no está incluido en la licencia",
                            f"La licencia de esta planta no incluye {mod.nombre}. Para agregarlo, contacta a "
                            f"{licencia.TITULAR} ({licencia.CONTACTO}).")
        if request.method not in SEGUROS and not est.puede_capturar:
            return _bloqueo(request, est, est.titulo, est.mensaje)
        return self.get_response(request)
