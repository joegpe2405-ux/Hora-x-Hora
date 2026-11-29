from django.urls import path

from . import views

app_name = "documentos"

urlpatterns = [
    path("", views.digitalizar, name="digitalizar"),
    path("<int:pk>/pdf/", views.ver, name="ver"),
]
