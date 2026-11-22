from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.cuentas.decorators import rol_requerido
from apps.cuentas.models import Usuario

from . import servicios
from .models import Conversacion, Mensaje, Participacion, conversaciones_de

POR_PAGINA = 40


def _conv_o_403(request, pk):
    conv = get_object_or_404(Conversacion, pk=pk)
    if not conv.es_participante(request.user):
        raise PermissionDenied
    return conv


def _lista(usuario):
    convs = list(conversaciones_de(usuario))
    ultimos = {}
    for c in convs:
        ultimos[c.pk] = c.mensajes.select_related("autor").order_by("-creado").first()
    for c in convs:
        c.titulo = c.titulo_para(usuario)
        c.ultimo = ultimos[c.pk]
        c.otro_usuario = c.otro(usuario) if c.tipo == Conversacion.Tipo.DIRECTA else None
    return convs


@login_required
def inicio(request):
    convs = conversaciones_de(request.user)
    primera = convs.first() or Conversacion.comunidad()
    # ?lista=1: en el celular se abre primero la lista de conversaciones (en el computador se ven las dos)
    return redirect(f"{reverse('chat:conversacion', args=[primera.pk])}?lista=1")


@login_required
def conversacion(request, pk):
    conv = _conv_o_403(request, pk)
    Participacion.objects.get_or_create(conversacion=conv, usuario=request.user)
    servicios.marcar_leido(request.user, conv.pk)
    ultimos = list(conv.mensajes.select_related("autor").order_by("-creado")[:POR_PAGINA])[::-1]
    conversaciones = _lista(request.user)
    return render(request, "chat/chat.html", {
        "ver_lista": bool(request.GET.get("lista")),
        "otros_no_leidos": sum(c.no_leidos for c in conversaciones if c.pk != conv.pk),
        "conv": conv,
        "titulo": conv.titulo_para(request.user),
        "otro": conv.otro(request.user) if conv.tipo == Conversacion.Tipo.DIRECTA else None,
        "miembros": conv.participaciones.count() if conv.tipo != Conversacion.Tipo.DIRECTA else 2,
        "conversaciones": conversaciones,
        "mensajes_json": [m.como_dict() for m in ultimos],
        "hay_mas": conv.mensajes.count() > POR_PAGINA,
        "puede_moderar": conv.puede_moderar(request.user),
    })


@login_required
def lista_parcial(request):
    return render(request, "chat/_lista.html", {"conversaciones": _lista(request.user), "activa": int(request.GET.get("activa") or 0)})


@login_required
def mensajes(request, pk):
    """JSON: mensajes anteriores (?antes=id) o nuevos (?despues=id, usado si el WebSocket no está disponible)."""
    conv = _conv_o_403(request, pk)
    qs = conv.mensajes.select_related("autor")
    if request.GET.get("antes"):
        lote = list(qs.filter(pk__lt=request.GET["antes"]).order_by("-creado")[:POR_PAGINA])[::-1]
        hay_mas = qs.filter(pk__lt=lote[0].pk).exists() if lote else False
    else:
        lote = list(qs.filter(pk__gt=request.GET.get("despues") or 0).order_by("creado")[:100])
        hay_mas = False
        if lote:
            servicios.marcar_leido(request.user, conv.pk)
    return JsonResponse({"mensajes": [m.como_dict() for m in lote], "hay_mas": hay_mas})


@login_required
@require_POST
def enviar(request, pk):
    """Envío por HTTP (respaldo cuando no hay WebSocket)."""
    try:
        msj = servicios.enviar_mensaje(request.user, pk, request.POST.get("texto"))
    except servicios.ErrorChat as e:
        if request.headers.get("x-requested-with") == "fetch":
            return JsonResponse({"error": str(e)}, status=400)
        messages.error(request, str(e))
        return redirect("chat:conversacion", pk=pk)
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"mensaje": msj.como_dict()})
    return redirect("chat:conversacion", pk=pk)


@login_required
@require_POST
def eliminar(request, pk):
    try:
        msj = servicios.eliminar_mensaje(request.user, pk)
    except servicios.ErrorChat as e:
        return JsonResponse({"error": str(e)}, status=403)
    return JsonResponse({"mensaje": msj.como_dict()})


@login_required
def con_usuario(request, usuario_id):
    otro = get_object_or_404(Usuario, pk=usuario_id, is_active=True)
    if otro == request.user:
        return redirect("chat:inicio")
    conv, nueva = Conversacion.directa_entre(request.user, otro)
    if nueva:
        servicios.avisar_nueva_conversacion(conv)
    return redirect("chat:conversacion", pk=conv.pk)


@login_required
def personas(request):
    """JSON para el buscador de «Nuevo mensaje»."""
    q = request.GET.get("q", "").strip()
    qs = Usuario.objects.filter(is_active=True).exclude(pk=request.user.pk).prefetch_related("emprendimientos")
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(emprendimientos__nombre__icontains=q)).distinct()
    datos = []
    for u in qs.order_by("-disponible", "first_name")[:20]:
        emp = next(iter(u.emprendimientos.all()), None)
        datos.append({"id": u.pk, "nombre": str(u), "iniciales": u.iniciales, "foto": u.foto.url if u.foto else "",
                      "rol": u.get_rol_display(), "es_equipo": u.es_equipo, "disponible": u.disponible and u.es_equipo,
                      "emprendimiento": emp.nombre if emp else ""})
    return JsonResponse({"personas": datos})


class GrupoForm(forms.Form):
    nombre = forms.CharField(max_length=80, widget=forms.TextInput(attrs={"placeholder": "Ej: Taller de finanzas — diciembre"}))
    descripcion = forms.CharField(label="Descripción", max_length=200, required=False)
    participantes = forms.ModelMultipleChoiceField(queryset=Usuario.objects.filter(is_active=True), widget=forms.CheckboxSelectMultiple)


@rol_requerido("director", "mentor")
def grupo_crear(request):
    form = GrupoForm(request.POST or None)
    form.fields["participantes"].queryset = Usuario.objects.filter(is_active=True).exclude(pk=request.user.pk).order_by("rol", "first_name")
    if request.method == "POST" and form.is_valid():
        conv = Conversacion.objects.create(tipo=Conversacion.Tipo.GRUPO, nombre=form.cleaned_data["nombre"],
                                           descripcion=form.cleaned_data["descripcion"], creada_por=request.user)
        miembros = set(form.cleaned_data["participantes"]) | {request.user}
        Participacion.objects.bulk_create([Participacion(conversacion=conv, usuario=u) for u in miembros])
        Mensaje.objects.create(conversacion=conv, autor=request.user, texto=f"Creé este grupo: «{conv.nombre}». ¡Bienvenidos!")
        servicios.avisar_nueva_conversacion(conv)
        messages.success(request, "Grupo creado.")
        return redirect("chat:conversacion", pk=conv.pk)
    return render(request, "chat/grupo_form.html", {"form": form})
