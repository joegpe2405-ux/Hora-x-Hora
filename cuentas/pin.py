"""Verificación de PIN con bloqueo ante intentos repetidos (por usuario y por equipo)."""
from django.core.cache import cache

from .models import Usuario

INTENTOS_CORTO, BLOQUEO_CORTO = 5, 60          # 5 fallos → 1 minuto
INTENTOS_LARGO, BLOQUEO_LARGO = 15, 60 * 60    # 15 fallos en 1 hora → 1 hora
INTENTOS_IP, BLOQUEO_IP = 30, 60 * 60          # 30 fallos desde un equipo → 1 hora
# Con el equipo bloqueado, cada usuario aún tiene estos intentos (en la hora). Así, en la PC compartida
# de los líderes, los errores de uno no dejan fuera a todos; y quien prueba PIN al azar sigue frenado.
INTENTOS_CON_IP_BLOQUEADA = 3

DEMASIADOS = "Demasiados intentos. Espera un momento y vuelve a intentar."
INCORRECTO = "PIN incorrecto."
INCORRECTO_ENTRAR = "Usuario o PIN incorrecto."


def _ip(request) -> str:
    return request.META.get("REMOTE_ADDR", "")


def _claves(clave_usuario, request):
    from nucleo.models import ajustes  # se cambia en Administración → General: ajustes
    a = ajustes()
    return {
        "corto": (f"pin-c-{clave_usuario}", a.pin_intentos, a.pin_bloqueo_min * 60),
        "largo": (f"pin-l-{clave_usuario}", INTENTOS_LARGO, BLOQUEO_LARGO),
        "ip": (f"pin-ip-{_ip(request)}", INTENTOS_IP, BLOQUEO_IP),
    }


def _bloqueado(claves) -> bool:
    if any(cache.get(k, 0) >= limite for k, limite, _ in (claves["corto"], claves["largo"])):
        return True
    ip, limite_ip, _ = claves["ip"]
    return cache.get(ip, 0) >= limite_ip and cache.get(claves["largo"][0], 0) >= INTENTOS_CON_IP_BLOQUEADA


def _fallo(claves) -> None:
    for k, _, segundos in claves.values():
        cache.set(k, cache.get(k, 0) + 1, segundos)


def _acierto(claves) -> None:
    cache.delete_many([claves["corto"][0], claves["largo"][0]])


def verificar_pin_con_bloqueo(usuario: Usuario, pin: str, request) -> str | None:
    """Devuelve None si el PIN es correcto; si no, el mensaje de error a mostrar."""
    claves = _claves(usuario.pk, request)
    if _bloqueado(claves):
        return DEMASIADOS
    if usuario.verificar_pin(pin):
        _acierto(claves)
        return None
    _fallo(claves)
    return INCORRECTO


def autenticar(nombre: str, pin: str, request):
    """Entrada a la plataforma con usuario + PIN. Devuelve (usuario, None) o (None, mensaje de error).

    Quien todavía no tiene PIN (p. ej. un administrador creado con contraseña) puede entrar con su
    contraseña; en cuanto tenga PIN, solo el PIN sirve.
    """
    nombre = (nombre or "").strip()
    usuario = Usuario.objects.filter(username__iexact=nombre, is_active=True).first()
    claves = _claves(usuario.pk if usuario else f"n-{nombre.lower()}", request)
    if _bloqueado(claves):
        return None, DEMASIADOS
    pin = pin or ""
    if usuario and (usuario.verificar_pin(pin) if usuario.pin_hash else usuario.check_password(pin)):
        _acierto(claves)
        return usuario, None
    _fallo(claves)
    return None, INCORRECTO_ENTRAR
