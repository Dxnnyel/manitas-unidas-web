from django.contrib import admin

from .models import Conversacion, Mensaje, Participacion


class ParticipacionInline(admin.TabularInline):
    model = Participacion
    extra = 0
    raw_id_fields = ("usuario",)


@admin.register(Conversacion)
class ConversacionAdmin(admin.ModelAdmin):
    list_display = ("__str__", "tipo", "ultimo_mensaje", "creada")
    list_filter = ("tipo",)
    inlines = [ParticipacionInline]


@admin.register(Mensaje)
class MensajeAdmin(admin.ModelAdmin):
    list_display = ("autor", "conversacion", "texto", "creado", "eliminado")
    list_filter = ("eliminado", "conversacion__tipo")
    search_fields = ("texto", "autor__email", "autor__first_name")
    raw_id_fields = ("autor", "conversacion", "eliminado_por")
