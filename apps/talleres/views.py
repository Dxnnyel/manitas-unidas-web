import csv
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.cuentas.decorators import rol_requerido

from . import documentos, servicios
from .forms import TallerForm
from .models import Inscripcion, Taller

E = Inscripcion.Estado


def _con_conteos(qs):
    return qs.annotate(n_inscritos=Count("inscripciones", filter=Q(inscripciones__estado=E.INSCRITO)),
                       n_asistieron=Count("inscripciones", filter=Q(inscripciones__asistio=True)))


def _gestionable(request, slug):
    t = get_object_or_404(Taller, slug=slug)
    if not t.puede_gestionar(request.user):
        raise PermissionDenied
    return t


# ---------------- Panel ----------------

@login_required
def lista(request):
    u = request.user
    ahora = timezone.now()
    gestor = u.es_director or u.rol == "mentor"
    base = Taller.objects.select_related("facilitador")
    if not gestor:
        base = base.filter(publicado=True)
    proximos = _con_conteos(base.filter(inicio__gte=ahora - timedelta(hours=4), cancelado=False)).order_by("inicio")
    proximos = [t for t in proximos if t.estado != "finalizado"]
    mis = {i.taller_id: i for i in Inscripcion.objects.filter(usuario=u).exclude(estado=E.CANCELADA)}
    for t in proximos:
        t.mi_inscripcion = mis.get(t.pk)
    ctx = {"proximos": proximos, "gestor": gestor}
    if gestor:
        ctx["pasados"] = _con_conteos(base.filter(inicio__lt=ahora)).order_by("-inicio")[:12]
        ctx["pasados"] = [t for t in ctx["pasados"] if t.estado in ("finalizado", "cancelado")]
        total_ins = Inscripcion.objects.filter(taller__inicio__lt=ahora, estado=E.INSCRITO, taller__cancelado=False).count()
        total_asis = Inscripcion.objects.filter(asistio=True).count()
        ctx["stats"] = {
            "proximos": len(proximos),
            "inscritos": Inscripcion.objects.filter(taller__in=[t.pk for t in proximos], estado=E.INSCRITO).count(),
            "asistencia": round(total_asis * 100 / total_ins) if total_ins else None,
            "realizados": Taller.objects.filter(inicio__lt=ahora, cancelado=False).count(),
        }
    else:
        ctx["historial"] = (Inscripcion.objects.filter(usuario=u, taller__inicio__lt=ahora).exclude(estado=E.CANCELADA)
                            .select_related("taller").order_by("-taller__inicio"))
        ctx["historial"] = [i for i in ctx["historial"] if i.taller.estado in ("finalizado", "cancelado")]
        ctx["asistidos"] = sum(1 for i in ctx["historial"] if i.asistio)
    return render(request, "talleres/lista.html", ctx)


@login_required
def detalle(request, slug):
    t = get_object_or_404(Taller.objects.select_related("facilitador"), slug=slug)
    gestor = t.puede_gestionar(request.user)
    if not t.publicado and not gestor:
        raise Http404
    mi = Inscripcion.objects.filter(taller=t, usuario=request.user).exclude(estado=E.CANCELADA).first()
    ctx = {"t": t, "mi": mi, "gestor": gestor}
    if mi and mi.estado == E.ESPERA:
        ctx["posicion"] = t.inscripciones.filter(estado=E.ESPERA, creada__lt=mi.creada).count() + 1
    if gestor:
        ctx["inscritos"] = t.inscripciones.filter(estado=E.INSCRITO).select_related("usuario").prefetch_related("usuario__emprendimientos")
        ctx["espera"] = t.inscripciones.filter(estado=E.ESPERA).select_related("usuario")
        ctx["asistieron"] = t.inscripciones.filter(asistio=True).count()
    return render(request, "talleres/detalle.html", ctx)


@rol_requerido("director", "mentor")
def crear(request):
    form = TallerForm(request.POST or None, request.FILES or None, initial={"facilitador": request.user})
    if request.method == "POST" and form.is_valid():
        t = form.save(commit=False)
        t.creado_por = request.user
        t.save()
        if form.cleaned_data["anunciar"] and t.publicado:
            servicios.anunciar(t, request.user)
        messages.success(request, f"Taller «{t.titulo}» creado." + (" Lo anunciamos en la comunidad." if form.cleaned_data["anunciar"] and t.publicado else ""))
        return redirect("talleres:detalle", slug=t.slug)
    return render(request, "talleres/form.html", {"form": form})


@login_required
def editar(request, slug):
    t = _gestionable(request, slug)
    form = TallerForm(request.POST or None, request.FILES or None, instance=t)
    if request.method == "POST" and form.is_valid():
        form.save()
        if form.cleaned_data["anunciar"] and t.publicado:
            servicios.anunciar(t, request.user)
        messages.success(request, "Cambios guardados.")
        return redirect("talleres:detalle", slug=t.slug)
    return render(request, "talleres/form.html", {"form": form, "t": t})


@login_required
@require_POST
def cancelar_taller(request, slug):
    t = _gestionable(request, slug)
    t.cancelado = not t.cancelado
    t.save(update_fields=["cancelado"])
    from apps.core.auditoria import Accion, registrar
    registrar(request, Accion.TALLER_CANCELADO, t.titulo, "Cancelado" if t.cancelado else "Reactivado")
    if t.cancelado:
        for uid in t.inscripciones.exclude(estado=E.CANCELADA).values_list("usuario_id", flat=True):
            servicios._evento(servicios.grupo_usuario(uid), "taller_cancelado", servicios._datos(t))
    messages.info(request, "Taller cancelado. Avisamos a los inscritos." if t.cancelado else "El taller está activo de nuevo.")
    return redirect("talleres:detalle", slug=t.slug)


@login_required
@require_POST
def inscribir(request, slug):
    t = get_object_or_404(Taller, slug=slug)
    try:
        ins = servicios.inscribir(request.user, t.pk)
        if ins.estado == E.INSCRITO:
            messages.success(request, f"¡Listo! Quedaste inscrito(a) en «{t.titulo}».")
        else:
            messages.info(request, "El taller está lleno: quedaste en lista de espera. Si se libera un cupo te avisamos.")
    except servicios.ErrorTaller as e:
        messages.error(request, str(e))
    return redirect(request.POST.get("next") or reverse("talleres:detalle", args=[t.slug]))


@login_required
@require_POST
def cancelar_inscripcion(request, slug):
    t = get_object_or_404(Taller, slug=slug)
    try:
        servicios.cancelar(request.user, t.pk)
        messages.info(request, "Cancelaste tu inscripción. ¡Esperamos verte en otro taller!")
    except servicios.ErrorTaller as e:
        messages.error(request, str(e))
    return redirect(request.POST.get("next") or reverse("talleres:detalle", args=[t.slug]))


@login_required
@require_POST
def marcar_asistencia(request, pk):
    try:
        ins = servicios.marcar_asistencia(request.user, pk, request.POST.get("asistio") == "1")
    except servicios.ErrorTaller as e:
        return JsonResponse({"error": str(e)}, status=403)
    return JsonResponse({"asistio": ins.asistio, "total": ins.taller.inscripciones.filter(asistio=True).count()})


@login_required
def pantalla_qr(request, slug):
    t = _gestionable(request, slug)
    url = request.build_absolute_uri(reverse("talleres:checkin", args=[t.slug, t.codigo]))
    return render(request, "talleres/qr.html", {
        "t": t, "url": url, "qr": documentos.qr_svg(url),
        "asistieron": t.inscripciones.filter(asistio=True).select_related("usuario").order_by("-hora_asistencia"),
    })


@login_required
def checkin(request, slug, codigo):
    try:
        t, ins = servicios.registrar_asistencia_qr(request.user, slug, codigo)
        return render(request, "talleres/checkin.html", {"t": t, "ok": True, "ins": ins})
    except servicios.ErrorTaller as e:
        return render(request, "talleres/checkin.html", {"ok": False, "error": str(e)}, status=400)


@login_required
def constancia(request, slug):
    t = get_object_or_404(Taller, slug=slug)
    ins = get_object_or_404(Inscripcion, taller=t, usuario=request.user, asistio=True)
    if t.estado != "finalizado":
        messages.info(request, "La constancia estará disponible cuando termine el taller.")
        return redirect("talleres:detalle", slug=slug)
    resp = HttpResponse(documentos.constancia_pdf(ins), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="constancia_{t.slug}.pdf"'
    return resp


@login_required
def exportar(request, slug):
    t = _gestionable(request, slug)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="asistencia_{t.slug}.csv"'
    resp.write("﻿")
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Nombre", "Correo", "Teléfono", "Emprendimiento", "Estado", "Asistió", "Hora de llegada", "Registro"])
    for i in t.inscripciones.exclude(estado=E.CANCELADA).select_related("usuario").prefetch_related("usuario__emprendimientos"):
        emp = i.usuario.emprendimientos.first()
        w.writerow([i.usuario.get_full_name(), i.usuario.email, i.usuario.telefono, emp.nombre if emp else "",
                    i.get_estado_display(), "Sí" if i.asistio else "No",
                    timezone.localtime(i.hora_asistencia).strftime("%H:%M") if i.hora_asistencia else "", i.registro_asistencia])
    return resp


# ---------------- Público ----------------

def publico_lista(request):
    talleres = _con_conteos(Taller.objects.filter(publicado=True, cancelado=False, inicio__gte=timezone.now() - timedelta(hours=4))
                            .select_related("facilitador")).order_by("inicio")
    return render(request, "talleres/publico_lista.html", {"talleres": [t for t in talleres if t.estado != "finalizado"]})


def publico_detalle(request, slug):
    t = get_object_or_404(Taller.objects.select_related("facilitador"), slug=slug, publicado=True)
    if request.user.is_authenticated:
        return redirect("talleres:detalle", slug=slug)
    return render(request, "talleres/publico_detalle.html", {"t": t})
