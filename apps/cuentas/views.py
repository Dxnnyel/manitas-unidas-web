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
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"¡Bienvenido(a), {usuario.first_name}! Tu cuenta quedó creada.")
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
        return super().form_valid(form)


from django.contrib.auth.views import PasswordResetConfirmView  # noqa: E402


class NuevaContrasenaView(PasswordResetConfirmView):
    """Al crear una contraseña nueva desde el correo, se quita el bloqueo por intentos fallidos."""

    def form_valid(self, form):
        ip = _ip(self.request)
        cache.delete_many([f"login:fallos:{ip}:{self.user.email.lower()}", f"login:fallos:ip:{ip}"])
        return super().form_valid(form)
