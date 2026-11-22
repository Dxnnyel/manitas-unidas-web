import csv
from apps.core.templatetags.iconos import svg_icono
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.cuentas.decorators import rol_requerido
from apps.cuentas.models import Usuario

from .forms import EmprendimientoForm, ProductoForm
from .informes import generar_pdf
from .models import Emprendimiento, Producto

EQUIPO = ("director", "mentor", "contador")


def _puede_ver(usuario, emp):
    return emp.dueno_id == usuario.id or usuario.es_equipo


def _obtener_editable(request, pk):
    emp = get_object_or_404(Emprendimiento, pk=pk)
    if not emp.puede_editar(request.user):
        raise PermissionDenied
    return emp


# ---------- Emprendedor ----------

@login_required
def mis_emprendimientos(request):
    """Entrada del menú «Mi emprendimiento»."""
    if request.user.es_equipo:
        return redirect("emprendimientos:directorio")
    mios = request.user.emprendimientos.annotate(n=Count("productos"))
    if not mios:
        return redirect("emprendimientos:crear")
    if len(mios) == 1:
        return redirect("emprendimientos:detalle", pk=mios[0].pk)
    return render(request, "emprendimientos/mis_emprendimientos.html", {"emprendimientos": mios})


@login_required
def crear(request):
    u = request.user
    if not (u.es_emprendedor or u.es_director or u.rol == "mentor"):
        raise PermissionDenied
    emprendedores = Usuario.objects.filter(rol="emprendedor", is_active=True) if u.es_equipo else None
    form = EmprendimientoForm(request.POST or None, request.FILES or None)
    error_dueno = None
    if request.method == "POST":
        dueno = u
        if emprendedores is not None:
            dueno = emprendedores.filter(pk=request.POST.get("dueno")).first()
            if not dueno:
                error_dueno = "Elige a qué emprendedor(a) pertenece."
        if form.is_valid() and not error_dueno:
            emp = form.save(commit=False)
            emp.dueno = dueno
            emp.save()
            messages.success(request, f"¡«{emp.nombre}» quedó registrado! Ahora agrega tus productos.")
            return redirect("emprendimientos:detalle", pk=emp.pk)
    return render(request, "emprendimientos/form_emprendimiento.html", {
        "form": form, "emprendedores": emprendedores, "error_dueno": error_dueno,
        "dueno_sel": request.POST.get("dueno") or request.GET.get("dueno", ""),
    })


@login_required
def detalle(request, pk):
    emp = get_object_or_404(Emprendimiento.objects.select_related("dueno"), pk=pk)
    if not _puede_ver(request.user, emp):
        raise PermissionDenied
    productos = emp.productos.all()
    resumen = productos.aggregate(promedio=Avg("precio"), total=Count("id"))
    return render(request, "emprendimientos/detalle.html", {
        "emp": emp, "productos": productos, "resumen": resumen, "puede_editar": emp.puede_editar(request.user),
    })


@login_required
def editar(request, pk):
    emp = _obtener_editable(request, pk)
    form = EmprendimientoForm(request.POST or None, request.FILES or None, instance=emp)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Cambios guardados.")
        return redirect("emprendimientos:detalle", pk=emp.pk)
    return render(request, "emprendimientos/form_emprendimiento.html", {"form": form, "emp": emp})


@login_required
def producto_crear(request, pk):
    emp = _obtener_editable(request, pk)
    form = ProductoForm(request.POST or None, request.FILES or None, initial={"disponible": True})
    if request.method == "POST" and form.is_valid():
        prod = form.save(commit=False)
        prod.emprendimiento = emp
        prod.save()
        messages.success(request, f"Agregaste «{prod.nombre}».")
        if "otro" in request.POST:
            return redirect("emprendimientos:producto_crear", pk=emp.pk)
        return redirect("emprendimientos:detalle", pk=emp.pk)
    return render(request, "emprendimientos/form_producto.html", {"form": form, "emp": emp})


@login_required
def producto_editar(request, pk):
    prod = get_object_or_404(Producto.objects.select_related("emprendimiento"), pk=pk)
    emp = _obtener_editable(request, prod.emprendimiento_id)
    form = ProductoForm(request.POST or None, request.FILES or None, instance=prod)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Producto actualizado.")
        return redirect("emprendimientos:detalle", pk=emp.pk)
    return render(request, "emprendimientos/form_producto.html", {"form": form, "emp": emp, "producto": prod})


@login_required
@require_POST
def producto_eliminar(request, pk):
    prod = get_object_or_404(Producto, pk=pk)
    emp = _obtener_editable(request, prod.emprendimiento_id)
    nombre = prod.nombre
    prod.delete()
    messages.success(request, f"Eliminaste «{nombre}».")
    return redirect("emprendimientos:detalle", pk=emp.pk)


# ---------- Equipo de la fundación ----------

def _filtrar(request, qs):
    f = {"q": request.GET.get("q", "").strip(), "categoria": request.GET.get("categoria", ""), "etapa": request.GET.get("etapa", "")}
    if f["q"]:
        qs = qs.filter(Q(nombre__icontains=f["q"]) | Q(dueno__first_name__icontains=f["q"]) |
                       Q(dueno__last_name__icontains=f["q"]) | Q(productos__nombre__icontains=f["q"])).distinct()
    if f["categoria"]:
        qs = qs.filter(categoria=f["categoria"])
    if f["etapa"]:
        qs = qs.filter(etapa=f["etapa"])
    return qs, f


@rol_requerido(*EQUIPO)
def directorio(request):
    qs = Emprendimiento.objects.select_related("dueno").annotate(n=Count("productos"), promedio=Avg("productos__precio"))
    qs, f = _filtrar(request, qs)
    pagina = Paginator(qs.order_by("nombre"), 12).get_page(request.GET.get("p"))
    totales = {
        "emprendimientos": Emprendimiento.objects.count(),
        "productos": Producto.objects.count(),
        "promedio": Producto.objects.aggregate(p=Avg("precio"))["p"],
    }
    return render(request, "emprendimientos/directorio.html", {
        "pagina": pagina, "f": f, "totales": totales, "categorias": Emprendimiento.Categoria.choices,
        "etapas": Emprendimiento.Etapa.choices, "query": request.GET.urlencode(),
    })


@rol_requerido(*EQUIPO)
def exportar_csv(request):
    qs, _ = _filtrar(request, Emprendimiento.objects.select_related("dueno").annotate(n=Count("productos"), promedio=Avg("productos__precio")))
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="emprendimientos_{date.today():%Y%m%d}.csv"'
    resp.write("﻿")  # para que Excel muestre bien las tildes
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Emprendimiento", "Categoría", "Etapa", "Emprendedor(a)", "Correo", "Teléfono", "WhatsApp negocio",
                "Barrio", "Municipio", "N.º productos", "Precio promedio", "Publicado", "Registrado"])
    for e in qs:
        w.writerow([e.nombre, e.get_categoria_display(), e.get_etapa_display(), e.dueno.get_full_name(), e.dueno.email,
                    e.dueno.telefono, e.whatsapp, e.barrio, e.municipio, e.n, round(e.promedio or 0),
                    "Sí" if e.publicado else "No", f"{e.creado:%Y-%m-%d}"])
    return resp


@rol_requerido(*EQUIPO)
def informe_pdf(request):
    qs, f = _filtrar(request, Emprendimiento.objects.select_related("dueno"))
    pdf = generar_pdf(qs, f)
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="informe_emprendimientos_{date.today():%Y%m%d}.pdf"'
    return resp


# ---------- Vitrina pública ----------

def vitrina(request):
    qs = Emprendimiento.objects.filter(publicado=True, dueno__is_active=True, dueno__aprobado=True).annotate(n=Count("productos"))
    categoria = request.GET.get("categoria", "")
    q = request.GET.get("q", "").strip()
    if categoria:
        qs = qs.filter(categoria=categoria)
    if q:
        qs = qs.filter(Q(nombre__icontains=q) | Q(descripcion__icontains=q) | Q(productos__nombre__icontains=q)).distinct()
    pagina = Paginator(qs.order_by("nombre"), 12).get_page(request.GET.get("p"))
    usadas = set(Emprendimiento.objects.filter(publicado=True, dueno__aprobado=True).values_list("categoria", flat=True))
    categorias = [(v, n, svg_icono(Emprendimiento.ICONO[v])) for v, n in Emprendimiento.Categoria.choices if v in usadas]
    return render(request, "emprendimientos/vitrina.html", {"pagina": pagina, "categoria": categoria, "q": q, "categorias": categorias})


def vitrina_detalle(request, slug):
    emp = get_object_or_404(Emprendimiento.objects.select_related("dueno"), slug=slug)
    if not (emp.publicado and emp.dueno.aprobado and emp.dueno.is_active) and not emp.puede_editar(request.user):
        raise PermissionDenied
    productos = emp.productos.filter(disponible=True)
    otros = Emprendimiento.objects.filter(publicado=True, dueno__aprobado=True, categoria=emp.categoria).exclude(pk=emp.pk)[:3]
    return render(request, "emprendimientos/vitrina_detalle.html", {"emp": emp, "productos": productos, "otros": otros})
