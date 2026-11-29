"""Registro de servicios (módulos) de la plataforma.

Cada servicio declara en su apps.py un atributo `modulo = Modulo(...)`. La plataforma lo encuentra solo:
aparece como tarjeta en el inicio, sus roles salen en Administración → Usuarios, y su menú en la barra.
Para agregar un servicio nuevo no hay que tocar el núcleo, solo INSTALLED_APPS y plataforma/urls.py.
"""
from dataclasses import dataclass, field

from django.apps import apps
from django.urls import reverse


@dataclass(frozen=True)
class Modulo:
    clave: str                      # identificador corto, igual al nombre de la app (ej. "horaxhora")
    nombre: str                     # como se ve en pantalla (ej. "Hora x Hora")
    descripcion: str                # una línea para la tarjeta del inicio
    url: str                        # nombre de la URL de entrada (ej. "reportes:tablero")
    icono: str = "•"                # letra o símbolo de la tarjeta
    roles: tuple = field(default_factory=tuple)  # ((clave, etiqueta), ...)
    publico: bool = False           # True = se puede ver sin iniciar sesión (ej. tableros de planta)
    varios_roles: bool = False      # True = una persona puede tener más de un rol en este servicio
    para_todos: bool = False        # True = cualquier persona con usuario y PIN lo abre, sin darle rol
    orden: int = 100

    @property
    def href(self) -> str:
        return reverse(self.url)

    def etiqueta_rol(self, rol: str) -> str:
        return dict(self.roles).get(rol, rol)


def todos() -> list[Modulo]:
    mods = [m for c in apps.get_app_configs() if (m := getattr(c, "modulo", None))]
    return sorted(mods, key=lambda m: (m.orden, m.nombre))


def obtener(clave: str) -> Modulo | None:
    return next((m for m in todos() if m.clave == clave), None)


def opciones_de_rol() -> list:
    """Para el selector de rol en Administración: agrupado por servicio."""
    return [(m.nombre, [(f"{m.clave}:{r}", f"{m.nombre}: {e}") for r, e in m.roles]) for m in todos() if m.roles]


def contratados() -> list[Modulo]:
    """Servicios que incluye la licencia de esta planta (todos durante la evaluación)."""
    from .licencia import estado
    est = estado()
    return [m for m in todos() if est.incluye(m.clave)]


def visibles_para(usuario) -> list[Modulo]:
    """Servicios que esa persona puede abrir: los públicos, más los que tiene asignados (todos si es admin).
    Solo los que incluye la licencia."""
    if usuario is None or not usuario.is_authenticated:
        return [m for m in contratados() if m.publico]
    if usuario.es_admin:
        return contratados()
    propios = set(usuario.accesos.values_list("modulo", flat=True))
    return [m for m in contratados() if m.publico or m.para_todos or m.clave in propios]


def modulo_de_request(request) -> Modulo | None:
    match = getattr(request, "resolver_match", None)
    if not match:
        return None
    app = match.func.__module__.split(".")[0]
    return obtener(app)
