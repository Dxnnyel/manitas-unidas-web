from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.cuentas.models import Usuario

from . import proveedores, servicios
from .forms import CalificacionForm, SolicitudForm
from .models import SolicitudVideollamada as S


def _es_fetch(request):
    return request.headers.get("x-requested-with") == "fetch"


@login_required
def inicio(request):
    u = request.user
    S.vencer_antiguas()
    if u.es_equipo:
        hace30 = timezone.now() - timedelta(days=30)
        stats = S.objects.filter(creada__gte=hace30).aggregate(
            total=Count("id", filter=Q(estado=S.Estado.FINALIZADA)),
            mias=Count("id", filter=Q(estado=S.Estado.FINALIZADA, atendida_por=u)),
            sin_atender=Count("id", filter=Q(estado=S.Estado.EXPIRADA)),
            promedio=Avg("calificacion"),
        )
        return render(request, "videollamadas/bandeja.html", {
            "pendientes": servicios.pendientes(),
            "en_curso": S.objects.filter(estado=S.Estado.ACEPTADA).select_related("emprendedor", "atendida_por"),
            "historial": S.objects.exclude(estado__in=[S.Estado.PENDIENTE, S.Estado.ACEPTADA]).select_related("emprendedor", "atendida_por")[:15],
            "stats": stats,
            "disponibles": Usuario.objects.filter(is_active=True, disponible=True).exclude(rol="emprendedor"),
        })

    activa = S.objects.filter(emprendedor=u, estado__in=[S.Estado.PENDIENTE, S.Estado.ACEPTADA]).first()
    por_calificar = S.objects.filter(emprendedor=u, estado=S.Estado.FINALIZADA, calificacion__isnull=True).first()
    return render(request, "videollamadas/emprendedor.html", {
        "form": SolicitudForm(),
        "activa": activa,
        "por_calificar": por_calificar,
        "historial": S.objects.filter(emprendedor=u).exclude(pk=getattr(activa, "pk", None)).select_related("atendida_por")[:10],
        "disponibles": Usuario.objects.filter(is_active=True, disponible=True).exclude(rol="emprendedor"),
    })


@login_required
@require_POST
def solicitar(request):
    form = SolicitudForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Elige sobre qué necesitas ayuda.")
        return redirect("videollamadas:inicio")
    try:
        servicios.solicitar(request.user, form.cleaned_data["motivo"], form.cleaned_data["descripcion"])
    except servicios.ErrorVideo as e:
        messages.error(request, str(e))
    return redirect("videollamadas:inicio")


@login_required
@require_POST
def cancelar(request, pk):
    try:
        servicios.cancelar(request.user, pk)
        messages.info(request, "Cancelaste la solicitud.")
    except servicios.ErrorVideo as e:
        messages.error(request, str(e))
    return redirect("videollamadas:inicio")


@login_required
@require_POST
def aceptar(request, pk):
    try:
        sol = servicios.aceptar(request.user, pk)
    except servicios.ErrorVideo as e:
        if _es_fetch(request):
            return JsonResponse({"error": str(e)}, status=409)
        messages.error(request, str(e))
        return redirect("videollamadas:inicio")
    destino = redirect("videollamadas:sala", pk=sol.pk).url
    if _es_fetch(request):
        return JsonResponse({"url": destino})
    return redirect(destino)


@login_required
def sala(request, pk):
    sol = get_object_or_404(S.objects.select_related("emprendedor", "atendida_por"), pk=pk)
    if not sol.puede_entrar(request.user):
        raise PermissionDenied
    if sol.estado == S.Estado.PENDIENTE:
        return redirect("videollamadas:inicio")
    datos = None
    error = None
    if sol.estado == S.Estado.ACEPTADA:
        try:
            datos = proveedores.datos_para_unirse(sol, request.user)
        except proveedores.ErrorProveedor as e:
            error = str(e)
    emp = sol.emprendedor.emprendimientos.first()
    anteriores = S.objects.filter(emprendedor=sol.emprendedor, estado=S.Estado.FINALIZADA).exclude(pk=sol.pk)[:5]
    return render(request, "videollamadas/sala.html", {
        "sol": sol, "datos": datos, "error": error, "emp": emp,
        "anteriores": anteriores if request.user.es_equipo else [],
        "es_equipo": request.user.es_equipo,
    })


@login_required
@require_POST
def finalizar(request, pk):
    try:
        servicios.finalizar(request.user, pk, request.POST.get("notas"))
    except servicios.ErrorVideo as e:
        messages.error(request, str(e))
        return redirect("videollamadas:inicio")
    if _es_fetch(request):
        return JsonResponse({"ok": True})
    messages.success(request, "La llamada terminó." + (" Quedaste disponible de nuevo." if request.user.es_equipo else ""))
    return redirect("videollamadas:inicio")


@login_required
@require_POST
def guardar_notas(request, pk):
    sol = get_object_or_404(S, pk=pk)
    if not (request.user.es_equipo and sol.puede_entrar(request.user)):
        raise PermissionDenied
    sol.notas = request.POST.get("notas", "")[:5000]
    sol.save(update_fields=["notas"])
    return JsonResponse({"ok": True})


@login_required
@require_POST
def calificar(request, pk):
    sol = get_object_or_404(S, pk=pk, emprendedor=request.user, estado=S.Estado.FINALIZADA)
    form = CalificacionForm(request.POST)
    if form.is_valid():
        sol.calificacion = form.cleaned_data["calificacion"]
        sol.comentario = form.cleaned_data["comentario"]
        sol.save(update_fields=["calificacion", "comentario"])
        messages.success(request, "¡Gracias por tu opinión! Nos ayuda a mejorar. 💛")
    return redirect("videollamadas:inicio")


@login_required
def estado(request, pk):
    """JSON de respaldo para la sala de espera si el WebSocket no está disponible."""
    sol = get_object_or_404(S, pk=pk)
    if not sol.puede_entrar(request.user):
        raise PermissionDenied
    S.vencer_antiguas()
    sol.refresh_from_db()
    return JsonResponse(sol.como_dict())
