from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.urls import include, path
from django.views.generic import RedirectView

from catalogo.plantas import cambiar_planta
from nucleo import views as nucleo

admin.site.site_header = "Administración de la plataforma"
admin.site.site_title = "Administración"
admin.site.index_title = "Usuarios, catálogos y servicios"
admin.site.site_url = "/"
_login_admin = admin.site.login


@login_required  # un solo inicio de sesión: usuario + PIN
def _entrar_admin(request, extra_context=None):
    if not request.user.is_staff:
        raise PermissionDenied  # sesión abierta pero sin permiso de administrador
    return _login_admin(request, extra_context)


admin.site.login = _entrar_admin


def _antes(destino):
    """Las direcciones de Hora x Hora antes de la plataforma siguen funcionando (marcadores en las PCs)."""
    return RedirectView.as_view(url=destino + "%(resto)s", query_string=True, permanent=False)


urlpatterns = [
    path("", nucleo.inicio, name="inicio"),
    path("entrar/", nucleo.entrar, name="entrar"),
    path("salir/", nucleo.salir, name="salir"),
    path("conectar/", nucleo.conectar, name="conectar"),
    path("planta/", cambiar_planta, name="cambiar_planta"),
    path("licencia/", nucleo.ver_licencia, name="licencia"),
    path("admin/", admin.site.urls),
    # Servicios
    path("horaxhora/", include("horaxhora.urls")),
    path("desensamble/", include("desensamble.urls")),
    path("documentos/", include("documentos.urls")),
    path("avisos/", include("avisos.urls")),  # imágenes de los reportes de DingTalk
    # Direcciones viejas de Hora x Hora
    path("captura/<path:resto>", _antes("/horaxhora/captura/")),
    path("captura/", RedirectView.as_view(url="/horaxhora/captura/")),
    path("hoja/<path:resto>", _antes("/horaxhora/hoja/")),
    path("reportes/<path:resto>", _antes("/horaxhora/reportes/")),
]
