"""Envío de correo por la API web de Brevo (HTTPS, puerto 443).

Render en plan gratis bloquea los puertos SMTP (25, 465, 587), así que Gmail por SMTP no funciona ahí.
La API de Brevo va por HTTPS, que no está bloqueado. Plan gratis: 300 correos al día.
Se activa solo si existe la variable BREVO_API_KEY.
"""
import json
import logging
import urllib.error
import urllib.request
from email.utils import getaddresses, parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

log = logging.getLogger(__name__)
URL = "https://api.brevo.com/v3/smtp/email"


def _personas(direcciones):
    return [{"email": e, **({"name": n} if n else {})} for n, e in getaddresses(direcciones) if e]


class BrevoBackend(BaseEmailBackend):
    def send_messages(self, mensajes):
        enviados = 0
        for m in mensajes:
            nombre, correo = parseaddr(m.from_email or settings.DEFAULT_FROM_EMAIL)
            datos = {
                "sender": {"email": correo, **({"name": nombre} if nombre else {})},
                "to": _personas(m.to),
                "subject": m.subject,
                "textContent": m.body or " ",
            }
            if m.cc:
                datos["cc"] = _personas(m.cc)
            if m.bcc:
                datos["bcc"] = _personas(m.bcc)
            if m.reply_to:
                datos["replyTo"] = _personas(m.reply_to)[0]
            for contenido, tipo in getattr(m, "alternatives", []) or []:
                if tipo == "text/html":
                    datos["htmlContent"] = contenido
            peticion = urllib.request.Request(
                URL, data=json.dumps(datos).encode(), method="POST",
                headers={"api-key": settings.BREVO_API_KEY, "content-type": "application/json", "accept": "application/json"},
            )
            try:
                with urllib.request.urlopen(peticion, timeout=settings.EMAIL_TIMEOUT) as r:
                    if 200 <= r.status < 300:
                        enviados += 1
            except urllib.error.HTTPError as e:
                detalle = e.read().decode(errors="replace")[:300]
                log.error("Brevo rechazó el correo a %s: %s %s", m.to, e.code, detalle)
                if not self.fail_silently:
                    raise
            except (urllib.error.URLError, TimeoutError) as e:
                log.error("No se pudo conectar con Brevo: %s", e)
                if not self.fail_silently:
                    raise
        return enviados
