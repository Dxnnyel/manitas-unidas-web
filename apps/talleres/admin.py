from django.contrib import admin

from .models import Inscripcion, Taller


class InscripcionInline(admin.TabularInline):
    model = Inscripcion
    extra = 0
    raw_id_fields = ("usuario",)
    fields = ("usuario", "estado", "asistio", "hora_asistencia", "registro_asistencia")


@admin.register(Taller)
class TallerAdmin(admin.ModelAdmin):
    list_display = ("titulo", "inicio", "modalidad", "cupo", "facilitador", "publicado", "cancelado")
    list_filter = ("tema", "modalidad", "publicado", "cancelado")
    search_fields = ("titulo", "descripcion")
    inlines = [InscripcionInline]


@admin.register(Inscripcion)
class InscripcionAdmin(admin.ModelAdmin):
    list_display = ("usuario", "taller", "estado", "asistio", "creada")
    list_filter = ("estado", "asistio")
    raw_id_fields = ("usuario", "taller")
