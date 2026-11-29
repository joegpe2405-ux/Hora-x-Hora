from django.urls import include, path

urlpatterns = [
    path("captura/", include("horaxhora.urls_captura")),
    path("hoja/", include("horaxhora.urls_hoja")),
    path("", include("horaxhora.urls_reportes")),
]
