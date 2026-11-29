from django.urls import path

from . import views_hoja

app_name = "hoja"

urlpatterns = [
    path("<str:codigo>/<str:fecha>/<int:turno>/", views_hoja.detalle, name="detalle"),
    path("<str:codigo>/<str:fecha>/imprimir/", views_hoja.imprimir, name="imprimir"),
    path("confirmar/<int:hoja_id>/", views_hoja.confirmar, name="confirmar"),
]
