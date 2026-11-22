"""Reglas de inscripción, lista de espera y asistencia."""
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from apps.chat.servicios import GRUPO_COMUNIDAD, GRUPO_EQUIPO, grupo_usuario

from .models import Inscripcion, Taller

E = Inscripcion.Estado


class ErrorTaller(Exception):
    pass


def _evento(grupo, evento, datos):
    capa = get_channel_layer()
    if capa:
        async_to_sync(capa.group_send)(grupo, {"type": "fmu.evento", "evento": evento, "datos": datos})


def _datos(taller):
    return {"id": taller.pk, "titulo": taller.titulo, "emoji": taller.emoji, "url": f"/panel/talleres/{taller.slug}/",
            "fecha": timezone.localtime(taller.inicio).strftime("%d/%m %I:%M %p").lower()}


def inscribir(usuario, taller_id):
    """Inscribe si hay cupo; si no, queda en lista de espera. Devuelve la inscripción."""
    with transaction.atomic():
        taller = Taller.objects.select_for_update().get(pk=taller_id)
        if not taller.acepta_inscripciones:
            raise ErrorTaller("Este taller ya no recibe inscripciones.")
        ins = Inscripcion.objects.filter(taller=taller, usuario=usuario).first()
        if ins and ins.estado in (E.INSCRITO, E.ESPERA):
            raise ErrorTaller("Ya estás inscrito(a) en este taller.")
        estado = E.INSCRITO if taller.cupos_libres > 0 else E.ESPERA
        if ins:
            ins.estado, ins.creada = estado, timezone.now()
            ins.save(update_fields=["estado", "creada"])
        else:
            ins = Inscripcion.objects.create(taller=taller, usuario=usuario, estado=estado)
    return ins


def cancelar(usuario, taller_id):
    with transaction.atomic():
        taller = Taller.objects.select_for_update().get(pk=taller_id)
        ins = Inscripcion.objects.filter(taller=taller, usuario=usuario, estado__in=[E.INSCRITO, E.ESPERA]).first()
        if not ins:
            raise ErrorTaller("No tienes una inscripción activa en este taller.")
        liberaba_cupo = ins.estado == E.INSCRITO
        ins.estado = E.CANCELADA
        ins.save(update_fields=["estado"])
        promovido = None
        if liberaba_cupo and taller.estado != "finalizado":
            promovido = taller.inscripciones.filter(estado=E.ESPERA).order_by("creada").first()
            if promovido:
                promovido.estado = E.INSCRITO
                promovido.save(update_fields=["estado"])
    if promovido:
        _evento(grupo_usuario(promovido.usuario_id), "taller_cupo", _datos(taller))
    return promovido


def registrar_asistencia_qr(usuario, slug, codigo):
    taller = Taller.objects.filter(slug=slug).first()
    if not taller or taller.codigo != (codigo or "").upper():
        raise ErrorTaller("El código de asistencia no es válido.")
    if not taller.checkin_abierto:
        raise ErrorTaller("El registro de asistencia de este taller no está abierto en este momento.")
    ins = Inscripcion.objects.filter(taller=taller, usuario=usuario).first()
    if not ins or ins.estado == E.CANCELADA:
        # Si llegó sin inscribirse y hay cupo, se le inscribe en el momento
        if taller.cupos_libres <= 0:
            raise ErrorTaller("No estabas inscrito(a) y el taller no tiene cupos.")
        ins, _ = Inscripcion.objects.update_or_create(taller=taller, usuario=usuario, defaults={"estado": E.INSCRITO})
    elif ins.estado == E.ESPERA:
        ins.estado = E.INSCRITO
    if not ins.asistio:
        ins.asistio, ins.hora_asistencia, ins.registro_asistencia = True, timezone.now(), "qr"
    ins.save()
    _evento(GRUPO_EQUIPO, "taller_asistencia", {"taller": taller.pk, "inscripcion": ins.pk, "usuario": str(usuario),
                                                "hora": timezone.localtime(ins.hora_asistencia).strftime("%I:%M %p").lstrip("0").lower()})
    return taller, ins


def marcar_asistencia(gestor, inscripcion_id, asistio):
    ins = Inscripcion.objects.select_related("taller").filter(pk=inscripcion_id).first()
    if not ins or not ins.taller.puede_gestionar(gestor):
        raise ErrorTaller("No puedes modificar esta asistencia.")
    ins.asistio = bool(asistio)
    ins.hora_asistencia = timezone.now() if ins.asistio else None
    ins.registro_asistencia = "manual" if ins.asistio else ""
    ins.save(update_fields=["asistio", "hora_asistencia", "registro_asistencia"])
    return ins


def anunciar(taller, autor):
    """Avisa a toda la comunidad: aviso emergente + mensaje en la sala Comunidad."""
    from apps.chat.models import Conversacion, Mensaje
    from apps.chat.servicios import difundir
    conv = Conversacion.comunidad()
    f = timezone.localtime(taller.inicio)
    hora = f.strftime("%I:%M %p").lstrip("0").lower()
    texto = (f"📣 Nuevo taller: «{taller.titulo}» {taller.emoji}\n"
             f"🗓️ {f:%d/%m/%Y}, {hora} · {taller.get_modalidad_display()}\n"
             f"¡Inscríbete en la sección Talleres! Cupos: {taller.cupo}")
    msj = Mensaje.objects.create(conversacion=conv, autor=autor, texto=texto)
    difundir(conv, {"type": "chat.mensaje", "mensaje": msj.como_dict(), "titulo": conv.nombre})
    _evento(GRUPO_COMUNIDAD, "taller_nuevo", _datos(taller))
