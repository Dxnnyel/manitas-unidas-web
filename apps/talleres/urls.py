from django.urls import path

from . import views

app_name = "talleres"

urlpatterns = [
    # Panel
    path("panel/talleres/", views.lista, name="lista"),
    path("panel/talleres/nuevo/", views.crear, name="crear"),
    path("panel/talleres/asistencia/<int:pk>/", views.marcar_asistencia, name="marcar_asistencia"),
    path("panel/talleres/<slug:slug>/", views.detalle, name="detalle"),
    path("panel/talleres/<slug:slug>/editar/", views.editar, name="editar"),
    path("panel/talleres/<slug:slug>/cancelar-taller/", views.cancelar_taller, name="cancelar_taller"),
    path("panel/talleres/<slug:slug>/inscribirme/", views.inscribir, name="inscribir"),
    path("panel/talleres/<slug:slug>/cancelar/", views.cancelar_inscripcion, name="cancelar_inscripcion"),
    path("panel/talleres/<slug:slug>/qr/", views.pantalla_qr, name="qr"),
    path("panel/talleres/<slug:slug>/asistencia/<str:codigo>/", views.checkin, name="checkin"),
    path("panel/talleres/<slug:slug>/constancia/", views.constancia, name="constancia"),
    path("panel/talleres/<slug:slug>/exportar.csv", views.exportar, name="exportar"),
    # Público
    path("talleres/", views.publico_lista, name="publico_lista"),
    path("talleres/<slug:slug>/", views.publico_detalle, name="publico_detalle"),
]
