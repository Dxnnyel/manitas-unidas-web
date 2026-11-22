from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("lista/", views.lista_parcial, name="lista"),
    path("personas/", views.personas, name="personas"),
    path("grupo/nuevo/", views.grupo_crear, name="grupo_crear"),
    path("con/<int:usuario_id>/", views.con_usuario, name="con_usuario"),
    path("mensaje/<int:pk>/eliminar/", views.eliminar, name="eliminar"),
    path("<int:pk>/", views.conversacion, name="conversacion"),
    path("<int:pk>/mensajes/", views.mensajes, name="mensajes"),
    path("<int:pk>/enviar/", views.enviar, name="enviar"),
]
