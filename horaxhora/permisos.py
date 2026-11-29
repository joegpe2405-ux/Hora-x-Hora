"""Qué puede ver cada rol de Hora x Hora: pestañas del menú y candado de las vistas (igual que Desensamble).

- Líder de línea: solo Captura (y la hoja de turno de sus líneas, para revisarla y confirmarla).
- Gerente de producción: todo lo demás (Tablero, reportes, Auditoría y las hojas de todas las líneas).
- Administrador de la plataforma: todo.
Una persona con los dos roles ve la suma de las pestañas.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from .roles import GERENTE, LIDER, MODULO, ROLES

ADMIN = "admin"

# Una sesión de captura se cierra sola tras 10 min sin uso (la PC de los líderes es compartida).
SESION_CAPTURA_SEG = 600

# (nombre de la URL, texto, roles que la ven). El administrador de la plataforma ve todas.
PESTANAS = [
    ("reportes:tablero", "Tablero", {GERENTE}),
    ("reportes:produccion", "Producción", {GERENTE}),
    ("reportes:oee", "OEE", {GERENTE}),
    ("reportes:paros", "Paros", {GERENTE}),
    ("reportes:defectos", "Defectos", {GERENTE}),
    ("reportes:comparativo", "Comparativo", {GERENTE}),
    ("reportes:auditoria", "Auditoría", {GERENTE}),
    ("captura:lineas", "Captura", {LIDER}),
]

# Pantalla de entrada. Con varios roles manda el primero de esta lista.
INICIO = {ADMIN: "reportes:tablero", GERENTE: "reportes:tablero", LIDER: "captura:lineas"}


def roles_de(usuario) -> set[str]:
    """Roles en Hora x Hora: {ADMIN} si es administrador de la plataforma; vacío si no tiene acceso."""
    if not usuario or not usuario.is_authenticated:
        return set()
    return {ADMIN} if usuario.es_admin else set(usuario.roles_en(MODULO))


def tiene(usuario, *permitidos) -> bool:
    """¿Tiene alguno de esos roles? El administrador siempre."""
    r = roles_de(usuario)
    return ADMIN in r or bool(r & set(permitidos))


def solo_captura(usuario) -> bool:
    """Líder de línea sin otro rol en Hora x Hora: su sesión es de captura (se cierra al guardar)."""
    return roles_de(usuario) == {LIDER}


def inicio_de(usuario) -> str | None:
    r = roles_de(usuario)
    return next((url for rol, url in INICIO.items() if rol in r), None)


def pestanas_de(usuario):
    r = roles_de(usuario)
    return [(url, texto) for url, texto, ven in PESTANAS if ADMIN in r or r & ven]


def puede_ver_linea(usuario, linea) -> bool:
    """Hojas de turno: el gerente y el administrador ven todas; el líder, solo las de sus líneas."""
    if tiene(usuario, GERENTE):
        return True
    return LIDER in roles_de(usuario) and usuario.lineas.filter(pk=linea.pk).exists()


def tiene_rol_en_linea(usuario, rol, linea) -> bool:
    return rol in roles_de(usuario) and usuario.lineas.filter(pk=linea.pk).exists()


def marcar_sesion_de_captura(request) -> None:
    """La sesión de un líder (solo captura) dura 10 min sin uso y se cierra al guardar una hora."""
    if solo_captura(request.user) and not request.session.get("captura"):
        request.session["captura"] = True
        from nucleo.models import ajustes
        request.session.set_expiry(ajustes().hxh_sesion_lider_min * 60)


def roles(*permitidos):
    """La vista solo abre para esos roles (y siempre para el administrador). Sin sesión pide usuario y PIN."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), login_url=reverse("reportes:entrar"))
            if permitidos and not tiene(request.user, *permitidos):
                raise PermissionDenied
            if not permitidos and not roles_de(request.user):
                raise PermissionDenied
            marcar_sesion_de_captura(request)
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


def nombre_de_roles(usuario) -> str:
    r = roles_de(usuario)
    return "Administrador" if ADMIN in r else " · ".join(e for k, e in ROLES if k in r)
