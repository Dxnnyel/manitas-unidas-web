from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core import auditoria
from apps.cuentas.decorators import rol_requerido

from . import reportes
from .forms import FiltroForm, MovimientoForm, TerceroForm
from .models import Movimiento, Tercero, activos

FINANZAS = ("director", "contador")


def _periodo(request):
    """Lee ?periodo=mes|anio|todo (o desde/hasta) y devuelve (desde, hasta, título)."""
    hoy = timezone.localdate()
    p = request.GET.get("periodo", "anio")
    if p == "mes":
        return date(hoy.year, hoy.month, 1), hoy, f"{reportes.MESES[hoy.month - 1]} de {hoy.year}"
    if p == "todo":
        return None, None, "todo el historial"
    return date(hoy.year, 1, 1), hoy, f"año {hoy.year}"


@rol_requerido(*FINANZAS)
def tablero(request):
    hoy = timezone.localdate()
    base = activos()
    mes = base.filter(fecha__year=hoy.year, fecha__month=hoy.month)
    anio = base.filter(fecha__year=hoy.year)
    serie, ejes = reportes.serie_mensual(base)
    cat_ing, total_ing = reportes.por_categoria(anio, "ingreso")
    cat_egr, total_egr = reportes.por_categoria(anio, "egreso")
    return render(request, "finanzas/tablero.html", {
        "mes": reportes.totales(mes), "anio": reportes.totales(anio), "historico": reportes.totales(base),
        "serie": serie, "ejes": ejes, "cat_ing": cat_ing, "cat_egr": cat_egr, "total_ing": total_ing, "total_egr": total_egr,
        "top": reportes.top_terceros(anio), "ultimos": base.select_related("tercero")[:8],
        "nombre_mes": reportes.MESES[hoy.month - 1], "anio_actual": hoy.year,
        "donaciones_anio": anio.filter(categoria__in=["donacion", "patrocinio"]).aggregate(n=Count("id"))["n"],
    })


@rol_requerido(*FINANZAS)
def movimientos(request):
    filtro = FiltroForm(request.GET or None)
    qs = filtro.filtrar(Movimiento.objects.select_related("tercero", "registrado_por"))
    tot = reportes.totales(qs.filter(anulado=False))
    pagina = Paginator(qs, 25).get_page(request.GET.get("p"))
    params = request.GET.copy()
    params.pop("p", None)
    return render(request, "finanzas/movimientos.html", {"filtro": filtro, "pagina": pagina, "tot": tot, "query": params.urlencode()})


@rol_requerido(*FINANZAS)
def crear(request, tipo):
    if tipo not in ("ingreso", "egreso"):
        raise Http404
    form = MovimientoForm(request.POST or None, request.FILES or None, tipo=tipo,
                          initial={"tercero": request.GET.get("tercero"), "fecha": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        m = form.save(commit=False)
        m.registrado_por = request.user
        m.save()
        auditoria.registrar(request, auditoria.Accion.MOVIMIENTO_CREADO, m.numero, f"{m.get_categoria_display()} · {reportes.pesos(m.monto)} · {m.concepto}")
        messages.success(request, f"{m.get_tipo_display()} {m.numero} registrado por {reportes.pesos(m.monto)}.")
        if "otro" in request.POST:
            return redirect("finanzas:crear", tipo=tipo)
        return redirect("finanzas:detalle", pk=m.pk)
    return render(request, "finanzas/form_movimiento.html", {"form": form, "tipo": tipo})


@rol_requerido(*FINANZAS)
def detalle(request, pk):
    m = get_object_or_404(Movimiento.objects.select_related("tercero", "registrado_por", "anulado_por"), pk=pk)
    return render(request, "finanzas/detalle.html", {"m": m})


@rol_requerido(*FINANZAS)
def editar(request, pk):
    m = get_object_or_404(Movimiento, pk=pk)
    if m.anulado:
        messages.error(request, "Un movimiento anulado no se puede editar.")
        return redirect("finanzas:detalle", pk=pk)
    form = MovimientoForm(request.POST or None, request.FILES or None, instance=m, tipo=m.tipo)
    antes = f"{reportes.pesos(m.monto)} · {m.get_categoria_display()} · {m.fecha:%Y-%m-%d} · {m.concepto}"
    if request.method == "POST" and form.is_valid():
        form.save()
        despues = f"{reportes.pesos(m.monto)} · {m.get_categoria_display()} · {m.fecha:%Y-%m-%d} · {m.concepto}"
        if antes != despues:
            auditoria.registrar(request, auditoria.Accion.MOVIMIENTO_EDITADO, m.numero, f"Antes: {antes}\nDespués: {despues}")
        messages.success(request, "Movimiento actualizado.")
        return redirect("finanzas:detalle", pk=pk)
    return render(request, "finanzas/form_movimiento.html", {"form": form, "tipo": m.tipo, "m": m})


@rol_requerido(*FINANZAS)
@require_POST
def anular(request, pk):
    m = get_object_or_404(Movimiento, pk=pk, anulado=False)
    motivo = request.POST.get("motivo", "").strip()
    if len(motivo) < 5:
        messages.error(request, "Escribe el motivo de la anulación.")
        return redirect("finanzas:detalle", pk=pk)
    m.anulado, m.motivo_anulacion, m.anulado_por, m.anulado_en = True, motivo[:200], request.user, timezone.now()
    m.save(update_fields=["anulado", "motivo_anulacion", "anulado_por", "anulado_en"])
    auditoria.registrar(request, auditoria.Accion.MOVIMIENTO_ANULADO, m.numero, f"{reportes.pesos(m.monto)} · motivo: {m.motivo_anulacion}")
    messages.info(request, f"{m.numero} quedó anulado. No se borra: queda en el historial.")
    return redirect("finanzas:detalle", pk=pk)


@rol_requerido(*FINANZAS)
def soporte(request, pk):
    """Descarga privada del soporte: solo dirección y contabilidad."""
    m = get_object_or_404(Movimiento, pk=pk)
    if not m.soporte:
        raise Http404
    return FileResponse(m.soporte.open("rb"), as_attachment=False, filename=f"{m.numero}_{m.nombre_soporte}")


@rol_requerido(*FINANZAS)
def constancia(request, pk):
    m = get_object_or_404(Movimiento, pk=pk, anulado=False, tipo="ingreso")
    if not m.es_donacion:
        raise Http404
    resp = HttpResponse(reportes.pdf_constancia_donacion(m), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="constancia_{m.numero}.pdf"'
    return resp


# ---------- Terceros ----------

@rol_requerido(*FINANZAS)
def terceros(request):
    q = request.GET.get("q", "").strip()
    qs = Tercero.objects.annotate(
        n=Count("movimientos", filter=Q(movimientos__anulado=False)),
        aportado=Sum("movimientos__monto", filter=Q(movimientos__tipo="ingreso", movimientos__anulado=False)),
        pagado=Sum("movimientos__monto", filter=Q(movimientos__tipo="egreso", movimientos__anulado=False)))
    if q:
        qs = qs.filter(nombre__icontains=q)
    return render(request, "finanzas/terceros.html", {"terceros": qs, "q": q})


@rol_requerido(*FINANZAS)
def tercero_form(request, pk=None):
    t = get_object_or_404(Tercero, pk=pk) if pk else None
    form = TerceroForm(request.POST or None, instance=t)
    if request.method == "POST" and form.is_valid():
        t = form.save()
        messages.success(request, "Datos guardados.")
        return redirect("finanzas:tercero", pk=t.pk)
    return render(request, "finanzas/tercero_form.html", {"form": form, "t": t})


@rol_requerido(*FINANZAS)
def tercero(request, pk):
    t = get_object_or_404(Tercero, pk=pk)
    movs = t.movimientos.select_related("registrado_por")
    return render(request, "finanzas/tercero.html", {"t": t, "movs": movs, "tot": reportes.totales(movs.filter(anulado=False))})


# ---------- Reportes ----------

@rol_requerido(*FINANZAS)
def reporte(request, formato):
    desde, hasta, titulo = _periodo(request)
    qs = activos()
    if desde:
        qs = qs.filter(fecha__gte=desde, fecha__lte=hasta)
    nombre = f"informe_financiero_{timezone.localdate():%Y%m%d}"
    if formato == "xlsx":
        resp = HttpResponse(reportes.excel(qs, titulo), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="{nombre}.xlsx"'
        return resp
    if formato == "pdf":
        resp = HttpResponse(reportes.pdf_informe(qs, titulo), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{nombre}.pdf"'
        return resp
    raise Http404
