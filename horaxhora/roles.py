"""Roles de Hora x Hora. El administrador de la plataforma puede todo (capturar y confirmar).

Una persona puede tener los dos roles (por ejemplo un supervisor que captura y también revisa reportes).
"""
MODULO = "horaxhora"
LIDER, GERENTE = "lider", "gerente"
ROLES = ((LIDER, "Líder de línea"), (GERENTE, "Gerente de producción"))


def rol(usuario) -> str | None:
    """El primer rol de la persona en Hora x Hora (líder si tiene los dos)."""
    return usuario.rol_en(MODULO)


def tiene_rol(usuario, rol_buscado: str) -> bool:
    return rol_buscado in usuario.roles_en(MODULO)
