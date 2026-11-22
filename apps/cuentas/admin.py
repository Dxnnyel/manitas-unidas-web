from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    ordering = ("first_name",)
    list_display = ("email", "first_name", "last_name", "rol", "disponible", "is_active")
    list_filter = ("rol", "is_active", "disponible")
    search_fields = ("email", "first_name", "last_name", "telefono")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Datos personales", {"fields": ("first_name", "last_name", "telefono", "foto", "biografia")}),
        ("Rol en la fundación", {"fields": ("rol", "disponible")}),
        ("Tratamiento de datos", {"fields": ("acepta_datos", "fecha_autorizacion")}),
        ("Permisos", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "first_name", "last_name", "rol", "password1", "password2")}),
    )
