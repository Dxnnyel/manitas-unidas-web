"""Protección contra robots y abuso en formularios públicos, sin captcha.

- Trampa invisible: un campo que las personas no ven (oculto con CSS) y los robots suelen llenar.
- Tiempo mínimo: un formulario enviado en menos de 3 segundos desde que se mostró no lo llenó una persona.
- Límite por IP: N envíos por ventana de tiempo (usa la caché: Redis en producción).

Uso en plantillas: {% trampa_antispam %} dentro del <form>.  En vistas: es_robot(request) y limite_superado(...).
"""
import time

from django.conf import settings
from django.core import signing
from django.core.cache import cache

CAMPO_TRAMPA = "sitio_web"
CAMPO_TIEMPO = "fmu_t"
SEGUNDOS_MINIMOS = 3
_SAL = "fmu.antispam"


def ficha_tiempo():
    return signing.dumps(int(time.time()), salt=_SAL)


def es_robot(request):
    """True si el envío tiene pinta de robot. No se le dice al robot: la vista finge éxito."""
    if not settings.ANTISPAM_ACTIVO:
        return False
    if request.POST.get(CAMPO_TRAMPA):
        return True
    try:
        mostrado = signing.loads(request.POST.get(CAMPO_TIEMPO, ""), salt=_SAL, max_age=60 * 60 * 6)
    except signing.BadSignature:
        return True  # sin ficha o alterada (incluye la vencida)
    return time.time() - mostrado < SEGUNDOS_MINIMOS


def ip_de(request):
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (reenviada.split(",")[0].strip() if reenviada else request.META.get("REMOTE_ADDR", "")) or "?"


def limite_superado(clave, maximo, segundos):
    """Cuenta un intento para `clave` y dice si ya pasó de `maximo` en la ventana de `segundos`."""
    if not settings.ANTISPAM_ACTIVO:
        return False
    k = f"limite:{clave}"
    cache.add(k, 0, segundos)
    try:
        n = cache.incr(k)
    except ValueError:  # la clave venció justo entre add e incr
        cache.set(k, 1, segundos)
        n = 1
    return n > maximo
