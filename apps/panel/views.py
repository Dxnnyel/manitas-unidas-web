import logging
import threading

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.http import require_POST

from apps.core import auditoria
from apps.core.auditoria import Accion
from apps.core.models import Preinscripcion, RegistroAuditoria
from apps.cuentas.decorators import rol_requerido
from apps.cuentas.forms import MiembroForm
from apps.cuentas.models import Usuario
from apps.emprendimientos.models import Emprendimiento, Producto

R = Usuario.Rol


def _equipo_disponible():
    return Usuario.objects.filter(is_active=True, disponible=True).exclude(rol=R.EMPRENDEDOR)


def _progreso_perfil(u):
    pasos = [
        ("Nombre y apellido", bool(u.first_name and u.last_name)),
        ("Teléfono / WhatsApp", bool(u.telefono)),
        ("Foto de perfil", bool(u.foto)),
        ("Sobre mí", bool(u.biografia)),
        ("Registrar tu emprendimiento", u.emprendimientos.exists()),
    ]
    hechos = sum(1 for _, ok in pasos if ok)
    return {"pasos": pasos, "porcentaje": int(hechos * 100 / len(pasos))}


@login_required
def inicio(request):
    u = request.user
    ctx = {"equipo_disponible": _equipo_disponible()[:6]}

    if u.es_director or u.rol == R.MENTOR:
        ctx["preinscripciones_nuevas"] = Preinscripcion.objects.filter(estado=Preinscripcion.Estado.NUEVA)
        ctx["ultimas_preinscripciones"] = Preinscripcion.objects.all()[:5]
    if u.es_director:
        ctx["por_aprobar"] = Usuario.objects.filter(aprobado=False, is_active=True).count()
        ctx["stats"] = [
            {"valor": Usuario.objects.filter(rol=R.EMPRENDEDOR, is_active=True).count(), "texto": "Emprendedores activos", "color": "naranja", "icono": "perfil"},
            {"valor": ctx["preinscripciones_nuevas"].count(), "texto": "Preinscripciones nuevas", "color": "verde", "icono": "calendario"},
            {"valor": Emprendimiento.objects.count(), "texto": f"Emprendimientos · {Producto.objects.count()} productos", "color": "naranja", "icono": "semilla"},
            {"valor": _equipo_disponible().count(), "texto": "Disponibles ahora", "color": "verde", "icono": "video"},
        ]
    if u.es_director or u.rol == R.CONTADOR:
        from django.utils import timezone
        from apps.finanzas.models import activos
        from apps.finanzas.reportes import totales
        hoy = timezone.localdate()
        ctx["fin_mes"] = totales(activos().filter(fecha__year=hoy.year, fecha__month=hoy.month))
    if u.es_emprendedor:
        ctx["progreso"] = _progreso_perfil(u)
        ctx["mi_emprendimiento"] = u.emprendimientos.annotate(n=Count("productos")).first()
        from django.utils import timezone
        from apps.talleres.models import Taller
        ctx["proximo_taller"] = Taller.objects.filter(publicado=True, cancelado=False, inicio__gte=timezone.now()).first()

    return render(request, "panel/inicio.html", ctx)


# ---------- Equipo y usuarios (solo director) ----------

@rol_requerido(R.DIRECTOR)
def equipo(request):
    qs = Usuario.objects.all()
    rol = request.GET.get("rol", "")
    por_aprobar = request.GET.get("estado") == "por_aprobar"
    if por_aprobar:
        qs = qs.filter(aprobado=False, is_active=True)
    q = request.GET.get("q", "").strip()
    if rol:
        qs = qs.filter(rol=rol)
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q) | Q(telefono__icontains=q))
    pagina = Paginator(qs, 15).get_page(request.GET.get("p"))
    conteo = {r: Usuario.objects.filter(rol=r).count() for r, _ in R.choices}
    pendientes = Usuario.objects.filter(aprobado=False, is_active=True).count()
    return render(request, "panel/equipo.html", {"pagina": pagina, "rol": rol, "q": q, "roles": R.choices, "conteo": conteo,
                                                 "por_aprobar": por_aprobar, "pendientes": pendientes})


def _enviar_enlace_contrasena(request, usuario):
    """Envía un enlace para crear la contraseña.

    No se usa PasswordResetForm porque ignora a las cuentas nuevas sin contraseña.
    """
    contexto = {
        "user": usuario,
        "uid": urlsafe_base64_encode(force_bytes(usuario.pk)),
        "token": default_token_generator.make_token(usuario),
        "protocol": "https" if request.is_secure() else "http",
        "domain": get_current_site(request).domain,
    }
    asunto = render_to_string("cuentas/correo_recuperar_asunto.txt", contexto).strip()
    cuerpo = render_to_string("cuentas/correo_recuperar.txt", contexto)
    if settings.EMAIL_BACKEND.endswith(("smtp.EmailBackend", "BrevoBackend")):
        # Gmail tarda unos segundos: se envía en segundo plano para que la página responda al instante
        threading.Thread(target=_enviar_seguro, args=(asunto, cuerpo, usuario.email), daemon=True).start()
    else:
        send_mail(asunto, cuerpo, None, [usuario.email])


def _enviar_seguro(asunto, cuerpo, destino):
    try:
        send_mail(asunto, cuerpo, None, [destino])
    except Exception:  # noqa: BLE001 – se registra y se avisa a ADMINS por el log
        logging.getLogger("django.request").exception("No se pudo enviar el correo a %s", destino)


@rol_requerido(R.DIRECTOR)
def miembro_crear(request):
    inicial = {}
    pre = None
    if request.GET.get("desde"):
        pre = get_object_or_404(Preinscripcion, pk=request.GET["desde"])
        partes = pre.nombre.split()
        inicial = {"first_name": " ".join(partes[:1]), "last_name": " ".join(partes[1:]),
                   "email": pre.correo, "telefono": pre.telefono, "rol": R.EMPRENDEDOR}
    form = MiembroForm(request.POST or None, initial={"is_active": True, **inicial})
    if request.method == "POST" and form.is_valid():
        usuario = form.save(commit=False)
        usuario.set_unusable_password()  # la persona crea su propia contraseña desde el correo
        if pre and pre.acepta_datos:
            usuario.acepta_datos, usuario.fecha_autorizacion = True, pre.creado
        usuario.save()
        if pre:
            pre.estado = Preinscripcion.Estado.INSCRITA
            pre.save(update_fields=["estado"])
        _enviar_enlace_contrasena(request, usuario)
        auditoria.registrar(request, Accion.CUENTA_CREADA, usuario, f"{usuario.email} · rol {usuario.get_rol_display()}")
        messages.success(request, f"Cuenta creada. Enviamos a {usuario.email} un enlace para que cree su contraseña.")
        return redirect("panel:equipo")
    return render(request, "panel/miembro_form.html", {"form": form, "titulo": "Nueva cuenta", "pre": pre})


@rol_requerido(R.DIRECTOR)
def miembro_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    antes = {"rol": usuario.get_rol_display(), "activo": usuario.is_active, "correo": usuario.email}
    form = MiembroForm(request.POST or None, instance=usuario)
    if request.method == "POST" and form.is_valid():
        if usuario == request.user and (not form.cleaned_data["is_active"] or form.cleaned_data["rol"] != R.DIRECTOR):
            form.add_error(None, "No puedes desactivar tu propia cuenta ni quitarte el rol de director.")
        else:
            form.save()
            _auditar_cambios(request, usuario, antes)
            messages.success(request, "Cambios guardados.")
            return redirect("panel:equipo")
    return render(request, "panel/miembro_form.html", {"form": form, "titulo": f"Editar · {usuario}", "usuario": usuario})


@rol_requerido(R.DIRECTOR)
@require_POST
def miembro_reenviar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    _enviar_enlace_contrasena(request, usuario)
    auditoria.registrar(request, Accion.INVITACION_REENVIADA, usuario, usuario.email)
    messages.success(request, f"Enviamos a {usuario.email} un enlace para crear su contraseña.")
    return redirect("panel:miembro_editar", pk=pk)


# ---------- Preinscripciones (director y mentores) ----------

@rol_requerido(R.DIRECTOR, R.MENTOR)
def preinscripciones(request):
    estado = request.GET.get("estado", "")
    qs = Preinscripcion.objects.all()
    if estado:
        qs = qs.filter(estado=estado)
    pagina = Paginator(qs, 15).get_page(request.GET.get("p"))
    conteo = {e: Preinscripcion.objects.filter(estado=e).count() for e, _ in Preinscripcion.Estado.choices}
    return render(request, "panel/preinscripciones.html", {
        "pagina": pagina, "estado": estado, "estados": Preinscripcion.Estado.choices, "conteo": conteo,
    })


@rol_requerido(R.DIRECTOR, R.MENTOR)
@require_POST
def preinscripcion_estado(request, pk):
    pre = get_object_or_404(Preinscripcion, pk=pk)
    nuevo = request.POST.get("estado")
    if nuevo in Preinscripcion.Estado.values:
        anterior = pre.get_estado_display()
        pre.estado = nuevo
        pre.save(update_fields=["estado"])
        auditoria.registrar(request, Accion.PREINSCRIPCION, pre.nombre, f"{anterior} → {pre.get_estado_display()}")
        messages.success(request, f"{pre.nombre}: ahora está como «{pre.get_estado_display()}».")
    return redirect(request.POST.get("next") or "panel:preinscripciones")


@login_required
def proximamente(request, modulo):
    nombres = {"chat": "Chat de la comunidad", "videollamadas": "Videollamadas", "talleres": "Talleres y asistencia",
               "emprendimiento": "Mi emprendimiento", "finanzas": "Finanzas y donaciones"}
    return render(request, "panel/proximamente.html", {"modulo": nombres.get(modulo, "Este módulo")})


# ---------- Indicadores de impacto ----------

@rol_requerido(R.DIRECTOR, R.MENTOR)
def impacto(request):
    from . import impacto as calc
    return render(request, "panel/impacto.html", {"d": calc.calcular()})


@rol_requerido(R.DIRECTOR, R.MENTOR)
def impacto_pdf(request):
    from django.http import HttpResponse
    from . import impacto as calc
    resp = HttpResponse(calc.pdf(calc.calcular()), content_type="application/pdf")
    resp["Content-Disposition"] = 'inline; filename="informe_de_impacto.pdf"'
    return resp


def _auditar_cambios(request, usuario, antes):
    if antes["rol"] != usuario.get_rol_display():
        auditoria.registrar(request, Accion.ROL_CAMBIADO, usuario, f"{antes['rol']} → {usuario.get_rol_display()}")
    if antes["activo"] and not usuario.is_active:
        auditoria.registrar(request, Accion.CUENTA_DESACTIVADA, usuario, usuario.email)
    elif not antes["activo"] and usuario.is_active:
        auditoria.registrar(request, Accion.CUENTA_REACTIVADA, usuario, usuario.email)
    if antes["correo"] != usuario.email:
        auditoria.registrar(request, Accion.CUENTA_EDITADA, usuario, f"correo {antes['correo']} → {usuario.email}")


@rol_requerido(R.DIRECTOR)
@require_POST
def miembro_aprobar(request, pk):
    """Aprueba una cuenta creada desde el registro público."""
    usuario = get_object_or_404(Usuario, pk=pk)
    if not usuario.aprobado:
        usuario.aprobado = True
        usuario.save(update_fields=["aprobado"])
        auditoria.registrar(request, Accion.CUENTA_APROBADA, usuario, usuario.email)
        messages.success(request, f"{usuario.first_name} ya puede escribir en la comunidad y publicar en la vitrina.")
    return redirect(request.POST.get("volver") or "panel:equipo")


@rol_requerido(R.DIRECTOR)
def auditoria_lista(request):
    qs = RegistroAuditoria.objects.select_related("actor")
    accion = request.GET.get("accion", "")
    q = request.GET.get("q", "").strip()
    if accion:
        qs = qs.filter(accion=accion)
    if q:
        qs = qs.filter(Q(actor_nombre__icontains=q) | Q(objeto__icontains=q) | Q(detalle__icontains=q))
    pagina = Paginator(qs, 30).get_page(request.GET.get("p"))
    return render(request, "panel/auditoria.html", {"pagina": pagina, "accion": accion, "q": q,
                                                    "acciones": RegistroAuditoria.Accion.choices})


@rol_requerido(R.DIRECTOR)
@require_POST
def miembro_quitar_dos_pasos(request, pk):
    """Para quien perdió el celular: la dirección le quita la verificación en dos pasos."""
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario.dos_pasos_activo:
        usuario.dos_pasos_activo, usuario.dos_pasos_secreto = False, ""
        usuario.save(update_fields=["dos_pasos_activo", "dos_pasos_secreto"])
        auditoria.registrar(request, Accion.DOS_PASOS, usuario, "Desactivada por la dirección")
        messages.info(request, f"Se desactivó la verificación en dos pasos de {usuario.first_name}.")
    return redirect("panel:miembro_editar", pk=pk)
