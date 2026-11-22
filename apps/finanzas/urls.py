from django.urls import path

from . import views

app_name = "finanzas"

urlpatterns = [
    path("", views.tablero, name="tablero"),
    path("movimientos/", views.movimientos, name="movimientos"),
    path("nuevo/<str:tipo>/", views.crear, name="crear"),
    path("movimiento/<int:pk>/", views.detalle, name="detalle"),
    path("movimiento/<int:pk>/editar/", views.editar, name="editar"),
    path("movimiento/<int:pk>/anular/", views.anular, name="anular"),
    path("movimiento/<int:pk>/soporte/", views.soporte, name="soporte"),
    path("movimiento/<int:pk>/constancia/", views.constancia, name="constancia"),
    path("terceros/", views.terceros, name="terceros"),
    path("terceros/nuevo/", views.tercero_form, name="tercero_nuevo"),
    path("terceros/<int:pk>/", views.tercero, name="tercero"),
    path("terceros/<int:pk>/editar/", views.tercero_form, name="tercero_editar"),
    path("reporte.<str:formato>", views.reporte, name="reporte"),
]
