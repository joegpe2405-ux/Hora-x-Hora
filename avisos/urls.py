from django.urls import path

from . import views

app_name = "avisos"

urlpatterns = [
    path("grafica/<str:firma>.png", views.grafica, name="grafica"),
]
