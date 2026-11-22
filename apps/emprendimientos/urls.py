from django.urls import path

from . import views

app_name = "emprendimientos"

urlpatterns = [
    # Panel
    path("panel/emprendimiento/", views.mis_emprendimientos, name="mios"),
    path("panel/emprendimientos/", views.directorio, name="directorio"),
    path("panel/emprendimientos/exportar.csv", views.exportar_csv, name="exportar_csv"),
    path("panel/emprendimientos/informe.pdf", views.informe_pdf, name="informe_pdf"),
    path("panel/emprendimientos/nuevo/", views.crear, name="crear"),
    path("panel/emprendimientos/<int:pk>/", views.detalle, name="detalle"),
    path("panel/emprendimientos/<int:pk>/editar/", views.editar, name="editar"),
    path("panel/emprendimientos/<int:pk>/productos/nuevo/", views.producto_crear, name="producto_crear"),
    path("panel/productos/<int:pk>/", views.producto_editar, name="producto_editar"),
    path("panel/productos/<int:pk>/eliminar/", views.producto_eliminar, name="producto_eliminar"),
    # Público
    path("vitrina/", views.vitrina, name="vitrina"),
    path("vitrina/<slug:slug>/", views.vitrina_detalle, name="vitrina_detalle"),
]
