from django import template

from horaxhora.permisos import GERENTE, nombre_de_roles, pestanas_de, tiene

register = template.Library()


@register.simple_tag(takes_context=True)
def hxh_menu(context) -> dict:
    """Pestañas de Hora x Hora según los roles de quien está en sesión."""
    request = context.get("request")
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated:
        return {"pestanas": [], "rol": "", "ve_plantas": False}
    return {"pestanas": pestanas_de(usuario), "rol": nombre_de_roles(usuario), "ve_plantas": tiene(usuario, GERENTE)}
