from django.contrib import admin

from .models import Preinscripcion


@admin.register(Preinscripcion)
class PreinscripcionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "telefono", "etapa", "tipo_negocio", "estado", "creado")
    list_filter = ("estado", "etapa", "creado")
    search_fields = ("nombre", "telefono", "correo", "tipo_negocio")
    list_editable = ("estado",)
    readonly_fields = ("creado", "acepta_datos")
