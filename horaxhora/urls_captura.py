from django.urls import path

from . import views_captura

app_name = "captura"

urlpatterns = [
    path("", views_captura.lineas, name="lineas"),
    path("salir/", views_captura.salir, name="salir"),
    path("<str:codigo>/", views_captura.linea, name="linea"),
    path("<str:codigo>/hora/<int:registro_id>/", views_captura.hora, name="hora"),
]
