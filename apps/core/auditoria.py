"""Registro de auditoría: auditoria.registrar(request, Accion.X, objeto, detalle)."""
import ipaddress
import logging

from .antispam import ip_de
from .models import RegistroAuditoria

Accion = RegistroAuditoria.Accion
log = logging.getLogger(__name__)


def registrar(request, accion, objeto="", detalle="", actor=None):
    actor = actor or (request.user if request is not None and request.user.is_authenticated else None)
    ip = None
    if request is not None:
        try:
            ip = str(ipaddress.ip_address(ip_de(request)))
        except ValueError:
            ip = None
    try:
        RegistroAuditoria.objects.create(
            actor=actor, actor_nombre=(str(actor) if actor else "Sistema")[:160], accion=accion,
            objeto=str(objeto)[:200], detalle=detalle, ip=ip,
        )
    except Exception:  # noqa: BLE001 – la auditoría nunca debe tumbar la acción principal
        log.exception("No se pudo guardar el registro de auditoría (%s)", accion)
