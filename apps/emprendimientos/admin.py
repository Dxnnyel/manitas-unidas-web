from django.contrib import admin

from .models import Emprendimiento, Producto


class ProductoInline(admin.TabularInline):
    model = Producto
    extra = 0
    fields = ("nombre", "precio", "disponible", "destacado")


@admin.register(Emprendimiento)
class EmprendimientoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "dueno", "categoria", "etapa", "publicado", "creado")
    list_filter = ("categoria", "etapa", "publicado")
    search_fields = ("nombre", "dueno__first_name", "dueno__last_name", "dueno__email")
    inlines = [ProductoInline]


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "emprendimiento", "precio", "disponible", "destacado")
    list_filter = ("disponible", "destacado", "emprendimiento__categoria")
    search_fields = ("nombre", "emprendimiento__nombre")
