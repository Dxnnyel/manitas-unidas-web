"""Verificación en dos pasos con códigos de 6 dígitos (TOTP, RFC 6238).

Funciona con Google Authenticator, Microsoft Authenticator, Authy, etc. Sin librerías externas.
Protecciones: ventana de ±30 s, un código no se puede usar dos veces, máximo 5 intentos fallidos en 15 min.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.core.cache import cache

PASO = 30
DIGITOS = 6
EMISOR = "Manitas Unidas"


def generar_secreto():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _codigo(secreto, contador):
    clave = base64.b32decode(secreto + "=" * (-len(secreto) % 8))
    h = hmac.new(clave, struct.pack(">Q", contador), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    n = (struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** DIGITOS)
    return f"{n:0{DIGITOS}d}"


def codigo_actual(secreto, ahora=None):
    return _codigo(secreto, int((ahora or time.time()) // PASO))


def uri(usuario, secreto):
    etiqueta = quote(f"{EMISOR}:{usuario.email}")
    return f"otpauth://totp/{etiqueta}?secret={secreto}&issuer={quote(EMISOR)}&digits={DIGITOS}&period={PASO}"


class Bloqueado(Exception):
    pass


def verificar(usuario_id, secreto, codigo):
    """True si el código es válido. Lanza Bloqueado tras 5 fallos en 15 minutos."""
    k_fallos = f"2fa:fallos:{usuario_id}"
    if cache.get(k_fallos, 0) >= 5:
        raise Bloqueado
    codigo = "".join(c for c in str(codigo) if c.isdigit())
    if len(codigo) == DIGITOS and secreto:
        actual = int(time.time() // PASO)
        for c in (actual - 1, actual, actual + 1):
            if hmac.compare_digest(_codigo(secreto, c), codigo):
                k_usado = f"2fa:usado:{usuario_id}"
                if cache.get(k_usado, -1) >= c:   # ese código (o uno posterior) ya se usó
                    break
                cache.set(k_usado, c, PASO * 4)
                cache.delete(k_fallos)
                return True
    cache.add(k_fallos, 0, 15 * 60)
    try:
        cache.incr(k_fallos)
    except ValueError:
        cache.set(k_fallos, 1, 15 * 60)
    return False
