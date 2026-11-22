from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("equipo/", views.equipo, name="equipo"),
    path("equipo/nuevo/", views.miembro_crear, name="miembro_crear"),
    path("equipo/<int:pk>/", views.miembro_editar, name="miembro_editar"),
    path("equipo/<int:pk>/reenviar/", views.miembro_reenviar, name="miembro_reenviar"),
    path("equipo/<int:pk>/aprobar/", views.miembro_aprobar, name="miembro_aprobar"),
    path("equipo/<int:pk>/quitar-dos-pasos/", views.miembro_quitar_dos_pasos, name="miembro_quitar_dos_pasos"),
    path("auditoria/", views.auditoria_lista, name="auditoria"),
    path("preinscripciones/", views.preinscripciones, name="preinscripciones"),
    path("preinscripciones/<int:pk>/estado/", views.preinscripcion_estado, name="preinscripcion_estado"),
    path("impacto/", views.impacto, name="impacto"),
    path("impacto/informe.pdf", views.impacto_pdf, name="impacto_pdf"),
    path("pronto/<slug:modulo>/", views.proximamente, name="proximamente"),
]
