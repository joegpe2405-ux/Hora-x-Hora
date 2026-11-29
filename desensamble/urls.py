from django.urls import path

from . import views

app_name = "desensamble"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("nuevo/<int:pk>/listo/", views.creado, name="creado"),
    path("validar/", views.por_validar, name="por_validar"),
    path("validar/<int:pk>/", views.validar, name="validar"),
    path("desensamble/", views.por_desensamblar, name="por_desensamblar"),
    path("desensamble/<int:pk>/", views.desensamblar, name="desensamblar"),
    path("tablero/", views.tablero, name="tablero"),
    path("folios/", views.lista, name="lista"),
    path("folios/excel/", views.exportar, name="exportar"),
    path("folios/buscar/", views.buscar, name="buscar"),
    path("folios/<int:pk>/", views.detalle, name="detalle"),
    path("folios/<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("consultar/", views.auditoria, name="auditoria"),
    path("consultar/<int:pk>/", views.auditoria_detalle, name="auditoria_detalle"),
    path("dashboard/", views.dashboard, name="dashboard"),
]
