"""Roles de Digitalizar Documentos. El administrador de la plataforma puede todo."""
MODULO = "documentos"
DIGITALIZAR = "digitalizar"
ROLES = ((DIGITALIZAR, "Digitaliza documentos"),)


def puede_digitalizar(usuario) -> bool:
    return usuario.is_authenticated and (usuario.es_admin or bool(usuario.roles_en(MODULO)))
