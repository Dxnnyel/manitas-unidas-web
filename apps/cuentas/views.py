from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import PerfilForm, RegistroEmprendedorForm


def registro(request):
    if request.user.is_authenticated:
        return redirect("panel:inicio")
    form = RegistroEmprendedorForm(request.POST or None)
    if request.method == "POST":
        from apps.core import antispam
        if antispam.es_robot(request):
            form.add_error(None, "No pudimos procesar el formulario. Revísalo y vuelve a intentarlo.")
        elif antispam.limite_superado(f"registro:{antispam.ip_de(request)}", 5, 3600):
            form.add_error(None, "Se crearon varias cuentas desde esta conexión. Intenta de nuevo en una hora.")
    if request.method == "POST" and not form.non_field_errors() and form.is_valid():
        usuario = form.save()
        login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        if usuario.aprobado:
            messages.success(request, f"¡Bienvenido(a), {usuario.first_name}! Tu cuenta quedó creada.")
        else:
            messages.success(request, f"¡Bienvenido(a), {usuario.first_name}! Tu cuenta quedó creada y la fundación la revisará pronto.")
        return redirect("panel:inicio")
    return render(request, "cuentas/registro.html", {"form": form})


@login_required
def perfil(request):
    form = PerfilForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Tus datos se guardaron.")
        return redirect("cuentas:perfil")
    return render(request, "cuentas/perfil.html", {"form": form})


@login_required
@require_POST
def cambiar_disponibilidad(request):
    """El equipo marca si está libre para atender videollamadas."""
    u = request.user
    if not u.es_equipo:
        return redirect("panel:inicio")
    u.disponible = not u.disponible
    u.save(update_fields=["disponible"])
    messages.info(request, "Ahora estás disponible para videollamadas." if u.disponible else "Quedaste como no disponible.")
    return redirect(request.POST.get("next") or "panel:inicio")


# ---------- Ingreso con protección contra intentos repetidos ----------
from django.conf import settings as _settings  # noqa: E402
from django.contrib.auth.views import LoginView  # noqa: E402
from django.core.cache import cache  # noqa: E402

BLOQUEO_SEG = 15 * 60


def _ip(request):
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (reenviada.split(",")[0].strip() if reenviada else request.META.get("REMOTE_ADDR", "")) or "?"


class IngresoSeguroView(LoginView):
    """Bloquea 15 minutos después de varios intentos fallidos (por correo + IP, y por IP)."""

    def _claves(self):
        correo = (self.request.POST.get("username") or "").strip().lower()
        ip = _ip(self.request)
        return f"login:fallos:{ip}:{correo}", f"login:fallos:ip:{ip}"

    def _bloqueado(self):
        k_correo, k_ip = self._claves()
        maximo = _settings.LOGIN_MAX_INTENTOS
        return cache.get(k_correo, 0) >= maximo or cache.get(k_ip, 0) >= maximo * 4

    def post(self, request, *args, **kwargs):
        if self._bloqueado():
            form = self.get_form()
            form.is_bound = True
            form._errors = {"__all__": form.error_class(["Demasiados intentos fallidos. Por seguridad espera 15 minutos o recupera tu contraseña."])}
            if not cache.get(f"auditado:{self._claves()[0]}"):
                from apps.core import auditoria
                auditoria.registrar(self.request, auditoria.Accion.BLOQUEO_INGRESO, (request.POST.get("username") or "")[:120], "5 intentos fallidos: bloqueo de 15 minutos")
                cache.set(f"auditado:{self._claves()[0]}", 1, BLOQUEO_SEG)
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        for k in self._claves():
            cache.add(k, 0, BLOQUEO_SEG)
            try:
                cache.incr(k)
            except ValueError:
                cache.set(k, 1, BLOQUEO_SEG)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._claves()[0])
        respuesta = super().form_valid(form)
        if self.request.user.dos_pasos_activo:
            # Contraseña correcta; falta el código de 6 dígitos. La sesión queda limitada hasta verificarlo.
            self.request.session["dos_pasos_pendiente"] = True
            self.request.session["dos_pasos_destino"] = self.get_success_url()
            return redirect("cuentas:dos_pasos_verificar")
        return respuesta


from django.contrib.auth.views import PasswordResetConfirmView  # noqa: E402


class NuevaContrasenaView(PasswordResetConfirmView):
    """Al crear una contraseña nueva desde el correo, se quita el bloqueo por intentos fallidos."""

    def form_valid(self, form):
        ip = _ip(self.request)
        cache.delete_many([f"login:fallos:{ip}:{self.user.email.lower()}", f"login:fallos:ip:{ip}"])
        return super().form_valid(form)


from django.contrib.auth.views import PasswordResetView  # noqa: E402


class RecuperarView(PasswordResetView):
    """«¿Olvidaste tu contraseña?» con freno contra abuso: 5 pedidos por hora por conexión y trampa anti-robots."""

    def form_valid(self, form):
        from apps.core import antispam
        if antispam.es_robot(self.request) or antispam.limite_superado(f"recuperar:{antispam.ip_de(self.request)}", 5, 3600):
            return redirect(self.get_success_url())  # misma respuesta que si se enviara: no revela nada
        return super().form_valid(form)


# ---------- Verificación en dos pasos ----------
from django.utils.safestring import mark_safe  # noqa: E402

from . import dos_pasos  # noqa: E402


@login_required
def dos_pasos_configurar(request):
    """Activar o desactivar la verificación en dos pasos (disponible para el equipo)."""
    from apps.core import auditoria
    from apps.talleres.documentos import qr_svg
    u = request.user
    if not u.es_equipo:
        return redirect("cuentas:perfil")
    error = None
    if request.method == "POST":
        accion = request.POST.get("accion")
        codigo = request.POST.get("codigo", "")
        secreto = request.session.get("dos_pasos_nuevo") if accion == "activar" else u.dos_pasos_secreto
        try:
            valido = bool(secreto) and dos_pasos.verificar(u.pk, secreto, codigo)
        except dos_pasos.Bloqueado:
            valido, error = False, "Demasiados códigos incorrectos. Espera 15 minutos."
        if valido and accion == "activar":
            u.dos_pasos_secreto, u.dos_pasos_activo = secreto, True
            u.save(update_fields=["dos_pasos_secreto", "dos_pasos_activo"])
            request.session.pop("dos_pasos_nuevo", None)
            auditoria.registrar(request, auditoria.Accion.DOS_PASOS, u, "Activada")
            messages.success(request, "Listo: desde ahora, al ingresar te pediremos el código de tu aplicación.")
            return redirect("cuentas:perfil")
        if valido and accion == "desactivar":
            u.dos_pasos_secreto, u.dos_pasos_activo = "", False
            u.save(update_fields=["dos_pasos_secreto", "dos_pasos_activo"])
            auditoria.registrar(request, auditoria.Accion.DOS_PASOS, u, "Desactivada")
            messages.info(request, "Desactivaste la verificación en dos pasos.")
            return redirect("cuentas:perfil")
        error = error or "El código no es correcto o ya se usó. Escribe el que muestra la aplicación ahora."
    contexto = {"activo": u.dos_pasos_activo, "error": error}
    if not u.dos_pasos_activo:
        secreto = request.session.get("dos_pasos_nuevo") or dos_pasos.generar_secreto()
        request.session["dos_pasos_nuevo"] = secreto
        contexto.update(qr=mark_safe(qr_svg(dos_pasos.uri(u, secreto))),
                        secreto=" ".join(secreto[i:i + 4] for i in range(0, len(secreto), 4)))
    return render(request, "cuentas/dos_pasos.html", contexto)


@login_required
def dos_pasos_verificar(request):
    if not request.session.get("dos_pasos_pendiente"):
        return redirect("panel:inicio")
    error = None
    if request.method == "POST":
        try:
            if dos_pasos.verificar(request.user.pk, request.user.dos_pasos_secreto, request.POST.get("codigo", "")):
                destino = request.session.pop("dos_pasos_destino", None) or "panel:inicio"
                request.session.pop("dos_pasos_pendiente", None)
                request.session.cycle_key()
                return redirect(destino)
            error = "El código no es correcto. Revisa que la hora de tu celular esté bien y escribe el código actual."
        except dos_pasos.Bloqueado:
            error = "Demasiados códigos incorrectos. Espera 15 minutos o pide ayuda a la dirección."
    return render(request, "cuentas/dos_pasos_verificar.html", {"error": error})
