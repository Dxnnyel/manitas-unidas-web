from django.urls import path

from . import views

app_name = "videollamadas"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("solicitar/", views.solicitar, name="solicitar"),
    path("<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("<int:pk>/aceptar/", views.aceptar, name="aceptar"),
    path("<int:pk>/sala/", views.sala, name="sala"),
    path("<int:pk>/finalizar/", views.finalizar, name="finalizar"),
    path("<int:pk>/notas/", views.guardar_notas, name="notas"),
    path("<int:pk>/calificar/", views.calificar, name="calificar"),
    path("<int:pk>/estado/", views.estado, name="estado"),
]
