from django.contrib import admin

from .models import SolicitudVideollamada


@admin.register(SolicitudVideollamada)
class SolicitudAdmin(admin.ModelAdmin):
    list_display = ("emprendedor", "motivo", "estado", "atendida_por", "creada", "calificacion")
    list_filter = ("estado", "motivo", "calificacion")
    search_fields = ("emprendedor__first_name", "emprendedor__email", "descripcion")
    readonly_fields = ("sala", "url_sala", "proveedor", "creada", "aceptada_en", "finalizada_en")
