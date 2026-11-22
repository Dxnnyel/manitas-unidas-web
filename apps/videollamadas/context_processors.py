def videollamadas(request):
    """Contador de solicitudes pendientes (equipo) y solicitud activa (emprendedor)."""
    u = getattr(request, "user", None)
    if not u or not u.is_authenticated or not request.path.startswith("/panel"):
        return {}
    from .models import SolicitudVideollamada as S
    if u.es_equipo:
        S.vencer_antiguas()
        return {"video_pendientes": S.objects.filter(estado=S.Estado.PENDIENTE).count()}
    return {"video_activa": S.objects.filter(emprendedor=u, estado__in=[S.Estado.PENDIENTE, S.Estado.ACEPTADA]).first()}
