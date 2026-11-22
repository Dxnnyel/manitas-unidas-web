"""Reglas de negocio de las videollamadas y avisos en tiempo real."""
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from apps.chat.servicios import GRUPO_EQUIPO, grupo_usuario
from apps.cuentas.models import Usuario

from . import proveedores
from .models import SolicitudVideollamada as S


class ErrorVideo(Exception):
    pass


def _enviar(grupo, evento, datos):
    capa = get_channel_layer()
    if capa:
        async_to_sync(capa.group_send)(grupo, {"type": "fmu.evento", "evento": evento, "datos": datos})


def solicitar(emprendedor, motivo, descripcion=""):
    if not emprendedor.es_emprendedor:
        raise ErrorVideo("Solo los emprendedores pueden pedir videollamadas de ayuda.")
    S.vencer_antiguas()
    if S.objects.filter(emprendedor=emprendedor, estado__in=[S.Estado.PENDIENTE, S.Estado.ACEPTADA]).exists():
        raise ErrorVideo("Ya tienes una solicitud activa.")
    sol = S.objects.create(emprendedor=emprendedor, motivo=motivo, descripcion=descripcion)
    _enviar(GRUPO_EQUIPO, "video_nueva", sol.como_dict())
    return sol


def aceptar(mentor, solicitud_id):
    """Solo el primero que acepta se queda con la llamada (actualización atómica)."""
    if not mentor.es_equipo:
        raise ErrorVideo("Solo el equipo de la fundación puede atender videollamadas.")
    S.vencer_antiguas()
    with transaction.atomic():
        tomadas = S.objects.filter(pk=solicitud_id, estado=S.Estado.PENDIENTE).update(
            estado=S.Estado.ACEPTADA, atendida_por=mentor, aceptada_en=timezone.now())
        if not tomadas:
            sol = S.objects.filter(pk=solicitud_id).select_related("atendida_por").first()
            if sol and sol.estado == S.Estado.ACEPTADA:
                raise ErrorVideo(f"{sol.atendida_por} ya está atendiendo esta solicitud.")
            raise ErrorVideo("Esta solicitud ya no está disponible.")
        sol = S.objects.select_related("emprendedor", "atendida_por").get(pk=solicitud_id)
        try:
            sol.proveedor, sol.url_sala = proveedores.preparar_sala(sol)
        except proveedores.ErrorProveedor as e:
            transaction.set_rollback(True)
            raise ErrorVideo(str(e)) from e
        sol.save(update_fields=["proveedor", "url_sala"])
    # Mientras atiende, el mentor queda como no disponible
    Usuario.objects.filter(pk=mentor.pk).update(disponible=False)
    datos = sol.como_dict()
    _enviar(grupo_usuario(sol.emprendedor_id), "video_aceptada", datos)
    _enviar(GRUPO_EQUIPO, "video_actualizada", datos)
    return sol


def cancelar(emprendedor, solicitud_id):
    actualizadas = S.objects.filter(pk=solicitud_id, emprendedor=emprendedor, estado=S.Estado.PENDIENTE).update(estado=S.Estado.CANCELADA)
    if not actualizadas:
        raise ErrorVideo("La solicitud ya no se puede cancelar.")
    _enviar(GRUPO_EQUIPO, "video_actualizada", S.objects.get(pk=solicitud_id).como_dict())


def finalizar(usuario, solicitud_id, notas=None):
    sol = S.objects.filter(pk=solicitud_id).first()
    if not sol or not sol.puede_entrar(usuario):
        raise ErrorVideo("No puedes finalizar esta llamada.")
    if sol.estado != S.Estado.ACEPTADA:
        return sol
    sol.estado, sol.finalizada_en = S.Estado.FINALIZADA, timezone.now()
    campos = ["estado", "finalizada_en"]
    if notas is not None and usuario.es_equipo:
        sol.notas = notas
        campos.append("notas")
    sol.save(update_fields=campos)
    if sol.atendida_por_id:
        Usuario.objects.filter(pk=sol.atendida_por_id).update(disponible=True)
    datos = sol.como_dict()
    for uid in {sol.emprendedor_id, sol.atendida_por_id} - {None}:
        _enviar(grupo_usuario(uid), "video_finalizada", datos)
    _enviar(GRUPO_EQUIPO, "video_actualizada", datos)
    return sol


def pendientes():
    S.vencer_antiguas()
    return S.objects.filter(estado=S.Estado.PENDIENTE).select_related("emprendedor").order_by("creada")
