from django.contrib import admin

from .models import Movimiento, Tercero


@admin.register(Tercero)
class TerceroAdmin(admin.ModelAdmin):
    list_display = ("nombre", "tipo", "documento", "correo", "telefono")
    list_filter = ("tipo",)
    search_fields = ("nombre", "documento", "correo")


@admin.register(Movimiento)
class MovimientoAdmin(admin.ModelAdmin):
    list_display = ("numero", "fecha", "tipo", "categoria", "concepto", "monto", "tercero", "anulado")
    list_filter = ("tipo", "categoria", "anulado", "metodo")
    search_fields = ("numero", "concepto", "tercero__nombre")
    readonly_fields = ("numero", "registrado_por", "creado", "anulado_por", "anulado_en")
    date_hierarchy = "fecha"

    def has_delete_permission(self, request, obj=None):
        return False  # los movimientos se anulan, no se borran
