from django.urls import path

from . import views_auditoria, views_entrar
from . import views_reportes as views

app_name = "reportes"

urlpatterns = [
    path("", views_entrar.inicio, name="inicio"),
    path("entrar/", views_entrar.entrar, name="entrar"),
    path("tablero/", views.tablero, name="tablero"),
    path("reportes/produccion/", views.produccion, name="produccion"),
    path("reportes/oee/", views.oee, name="oee"),
    path("reportes/paros/", views.paros, name="paros"),
    path("reportes/defectos/", views.defectos, name="defectos"),
    path("reportes/comparativo/", views.comparativo, name="comparativo"),
    path("auditoria/", views_auditoria.auditoria, name="auditoria"),
]
