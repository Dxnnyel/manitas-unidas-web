"""Proveedores de videollamada.

VIDEO_PROVEEDOR en .env:
  - "jitsi" (por defecto): usa un servidor Jitsi Meet. Sin llaves. Ideal para empezar.
        JITSI_DOMINIO=meet.jit.si  (o el de JaaS / un Jitsi propio de la fundación)
  - "daily": usa Daily.co (10.000 minutos gratis al mes). Requiere DAILY_API_KEY.
        Crea salas privadas que se vencen solas y tokens por persona.
"""
import json
import time
import urllib.request

from django.conf import settings


class ErrorProveedor(Exception):
    pass


def proveedor_actual():
    return getattr(settings, "VIDEO_PROVEEDOR", "jitsi")


def preparar_sala(solicitud):
    """Crea (si hace falta) la sala en el proveedor y devuelve (proveedor, url)."""
    prov = proveedor_actual()
    if prov == "daily":
        return prov, _daily_crear_sala(solicitud.sala)
    dominio = getattr(settings, "JITSI_DOMINIO", "meet.jit.si")
    return "jitsi", f"https://{dominio}/{solicitud.sala}"


def datos_para_unirse(solicitud, usuario):
    """Lo que necesita el navegador para entrar a la sala."""
    nombre = usuario.get_full_name() or usuario.email
    if solicitud.proveedor == "daily":
        token = _daily_token(solicitud.sala, nombre, es_dueno=usuario.pk == solicitud.atendida_por_id)
        return {"proveedor": "daily", "url": f"{solicitud.url_sala}?t={token}", "nombre": nombre}
    return {"proveedor": "jitsi", "dominio": getattr(settings, "JITSI_DOMINIO", "meet.jit.si"),
            "sala": solicitud.sala, "url": solicitud.url_sala, "nombre": nombre}


# ---------------- Daily.co ----------------
def _daily(metodo, ruta, datos):
    clave = getattr(settings, "DAILY_API_KEY", "")
    if not clave:
        raise ErrorProveedor("Falta DAILY_API_KEY en el archivo .env")
    req = urllib.request.Request(
        f"https://api.daily.co/v1/{ruta}", method=metodo, data=json.dumps(datos).encode(),
        headers={"Authorization": f"Bearer {clave}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())
    except Exception as e:  # noqa: BLE001
        raise ErrorProveedor(f"No se pudo crear la sala de video: {e}") from e


def _daily_crear_sala(nombre):
    vence = int(time.time()) + 3 * 3600
    sala = _daily("POST", "rooms", {"name": nombre, "privacy": "private",
                                    "properties": {"exp": vence, "lang": "es", "enable_chat": True, "enable_screenshare": True}})
    return sala["url"]


def _daily_token(sala, nombre, es_dueno=False):
    vence = int(time.time()) + 3 * 3600
    return _daily("POST", "meeting-tokens", {"properties": {"room_name": sala, "user_name": nombre, "exp": vence, "is_owner": es_dueno}})["token"]
