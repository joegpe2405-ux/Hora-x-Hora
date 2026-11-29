"""Qué puede ver cada rol de Desensamble: pestañas del menú y candado de las vistas.

Una persona puede tener más de un rol en Desensamble (por ejemplo Auditor e Ingeniero de Calidad):
ve la suma de las pantallas de sus roles.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .roles import ADMIN, AUDITOR, CONSULTA, DESENSAMBLE, INGENIERO, MODULO, ROLES  # noqa: F401

# (nombre de la URL, texto, roles que la ven). El administrador de la plataforma ve todas.
PESTANAS = [
    ("desensamble:nuevo", "Nuevo folio", {AUDITOR}),
    ("desensamble:auditoria", "Consultar folios", {AUDITOR}),  # solo lectura: abrir folios pasados y activos
    ("desensamble:por_validar", "Por validar", {INGENIERO}),
    ("desensamble:por_desensamblar", "Por desensamblar", {DESENSAMBLE}),
    ("desensamble:tablero", "Tablero", {INGENIERO, DESENSAMBLE, CONSULTA}),
    ("desensamble:lista", "Folios", {INGENIERO, DESENSAMBLE, CONSULTA}),
    ("desensamble:dashboard", "Dashboard", {INGENIERO, CONSULTA}),
]

# Pantalla de entrada. Con varios roles manda el primero de esta lista (lo que más urge atender).
INICIO = {ADMIN: "desensamble:tablero", INGENIERO: "desensamble:por_validar",
          DESENSAMBLE: "desensamble:por_desensamblar", AUDITOR: "desensamble:nuevo",
          CONSULTA: "desensamble:tablero"}


def roles_de(usuario) -> set[str]:
    """Roles en Desensamble: {ADMIN} si es administrador de la plataforma; vacío si no tiene acceso."""
    if not usuario.is_authenticated:
        return set()
    return {ADMIN} if usuario.es_admin else set(usuario.roles_en(MODULO))


def tiene(usuario, *permitidos) -> bool:
    """¿Tiene alguno de esos roles? El administrador siempre."""
    r = roles_de(usuario)
    return ADMIN in r or bool(r & set(permitidos))


def inicio_de(usuario) -> str | None:
    r = roles_de(usuario)
    return next((url for rol, url in INICIO.items() if rol in r), None)


def pestanas_de(usuario):
    r = roles_de(usuario)
    return [(url, texto) for url, texto, ven in PESTANAS if ADMIN in r or r & ven]


def roles(*permitidos):
    """La vista solo abre para esos roles (y siempre para el administrador)."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not tiene(request.user, *permitidos):
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


def contexto(request) -> dict:
    """Menú de Desensamble (solo en sus pantallas)."""
    usuario = getattr(request, "user", None)
    match = getattr(request, "resolver_match", None)
    if not usuario or not usuario.is_authenticated or not match or match.namespace != MODULO:
        return {}
    r = roles_de(usuario)
    nombre = "Administrador" if ADMIN in r else " · ".join(e for k, e in ROLES if k in r)
    return {"des_pestanas": pestanas_de(usuario), "des_roles": r, "des_rol_nombre": nombre,
            "des_puede_buscar": bool(r)}  # el auditor también busca: abre el folio en Consultar folios
