"""Lógica compartida del chat: la usan tanto el WebSocket como las vistas HTTP."""
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

from .models import Conversacion, Mensaje, Participacion

MAX_LARGO = 2000
MAX_MENSAJES_10S = 8  # protección básica contra spam
MAX_MENSAJES_MINUTO = 30


class ErrorChat(Exception):
    pass


def grupo_usuario(usuario_id):
    return f"usuario_{usuario_id}"


GRUPO_COMUNIDAD = "comunidad"
GRUPO_EQUIPO = "equipo"


def _destinos(conv):
    """Grupos de Channels que deben recibir los eventos de una conversación."""
    if conv.tipo == Conversacion.Tipo.COMUNIDAD:
        return [GRUPO_COMUNIDAD]
    return [grupo_usuario(uid) for uid in conv.participaciones.values_list("usuario_id", flat=True)]


def difundir(conv, evento):
    capa = get_channel_layer()
    if capa is None:
        return
    for g in _destinos(conv):
        async_to_sync(capa.group_send)(g, evento)


def enviar_mensaje(usuario, conversacion_id, texto):
    texto = (texto or "").strip()
    if not texto:
        raise ErrorChat("El mensaje está vacío.")
    if len(texto) > MAX_LARGO:
        raise ErrorChat(f"El mensaje es muy largo (máximo {MAX_LARGO} caracteres).")
    conv = Conversacion.objects.filter(pk=conversacion_id).first()
    if not conv or not conv.es_participante(usuario):
        raise ErrorChat("No perteneces a esta conversación.")
    recientes = Mensaje.objects.filter(autor=usuario, creado__gte=timezone.now() - timedelta(seconds=10)).count()
    if recientes >= MAX_MENSAJES_10S:
        raise ErrorChat("Estás enviando mensajes muy rápido. Espera unos segundos.")
    if Mensaje.objects.filter(autor=usuario, creado__gte=timezone.now() - timedelta(minutes=1)).count() >= MAX_MENSAJES_MINUTO:
        raise ErrorChat("Enviaste muchos mensajes en el último minuto. Espera un momento.")
    if not usuario.aprobado and not (conv.tipo == Conversacion.Tipo.DIRECTA and conv.otro(usuario) and conv.otro(usuario).es_equipo):
        raise ErrorChat("Tu cuenta está en revisión: por ahora solo puedes escribirle al equipo de la fundación.")

    if conv.tipo == Conversacion.Tipo.COMUNIDAD:
        Participacion.objects.get_or_create(conversacion=conv, usuario=usuario)
    msj = Mensaje.objects.create(conversacion=conv, autor=usuario, texto=texto)
    Participacion.objects.filter(conversacion=conv, usuario=usuario).update(ultimo_leido=msj.creado)
    difundir(conv, {"type": "chat.mensaje", "mensaje": msj.como_dict(), "titulo": conv.titulo_para(usuario) if conv.tipo != "directa" else ""})
    return msj


def eliminar_mensaje(usuario, mensaje_id):
    msj = Mensaje.objects.select_related("conversacion").filter(pk=mensaje_id).first()
    if not msj or msj.eliminado:
        raise ErrorChat("El mensaje no existe.")
    conv = msj.conversacion
    if not (msj.autor_id == usuario.id or conv.puede_moderar(usuario)):
        raise ErrorChat("No puedes eliminar este mensaje.")
    msj.eliminado, msj.eliminado_por = True, usuario
    msj.save(update_fields=["eliminado", "eliminado_por"])
    if msj.autor_id != usuario.id:  # moderación: queda en la auditoría con el texto original
        from apps.core.auditoria import Accion, registrar
        registrar(None, Accion.MENSAJE_RETIRADO, f"{msj.autor} en «{conv.titulo_para(usuario)}»", msj.texto[:500], actor=usuario)
    difundir(conv, {"type": "chat.eliminado", "mensaje": msj.como_dict()})
    return msj


def marcar_leido(usuario, conversacion_id):
    Participacion.objects.filter(conversacion_id=conversacion_id, usuario=usuario).update(ultimo_leido=timezone.now())


def avisar_escribiendo(usuario, conversacion_id):
    conv = Conversacion.objects.filter(pk=conversacion_id).first()
    if conv and conv.es_participante(usuario):
        difundir(conv, {"type": "chat.escribiendo", "conversacion": conv.pk, "usuario_id": usuario.pk, "nombre": usuario.first_name})


def avisar_nueva_conversacion(conv):
    difundir(conv, {"type": "chat.nueva", "conversacion": conv.pk})
