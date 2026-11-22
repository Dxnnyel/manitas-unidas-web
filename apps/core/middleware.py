"""Cabeceras de seguridad, sesiones cortas para roles sensibles y verificación en dos pasos."""
from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

ROLES_SENSIBLES = {"director", "contador"}


def _politica_contenido():
    """Content-Security-Policy: el navegador solo carga scripts y recursos de los orígenes permitidos."""
    script = ["'self'"]
    frame = ["'self'"]
    if getattr(settings, "VIDEO_PROVEEDOR", "") == "jitsi":
        dominio = getattr(settings, "JITSI_DOMINIO", "meet.jit.si")
        script.append(f"https://{dominio}")
        frame.append(f"https://{dominio}")
    elif getattr(settings, "VIDEO_PROVEEDOR", "") == "daily":
        frame.append("https://*.daily.co")
    return "; ".join([
        "default-src 'self'",
        "script-src " + " ".join(script),
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",  # estilos en línea: riesgo bajo, los usa la UI
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob:",
        "media-src 'self' blob:",
        "connect-src 'self' ws: wss:",
        "frame-src " + " ".join(frame),
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
    ])


class SeguridadMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = _politica_contenido()

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            # Directora y Contador manejan dinero y datos personales: la sesión se cierra tras 2 h sin uso
            if user.rol in ROLES_SENSIBLES or user.is_superuser:
                request.session.set_expiry(settings.SESION_SENSIBLE_SEGUNDOS)
            # Verificación en dos pasos pendiente: solo se permite la pantalla del código y salir
            if request.session.get("dos_pasos_pendiente"):
                libres = {reverse("cuentas:dos_pasos_verificar"), reverse("cuentas:logout")}
                if request.path not in libres and not request.path.startswith((settings.STATIC_URL, "/salud/")):
                    return redirect("cuentas:dos_pasos_verificar")

        respuesta = self.get_response(request)
        respuesta.headers.setdefault("Content-Security-Policy", self.csp)
        respuesta.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), display-capture=(self), geolocation=()")
        respuesta.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return respuesta
