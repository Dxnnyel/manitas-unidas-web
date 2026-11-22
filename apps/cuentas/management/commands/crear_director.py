"""Crea la cuenta de la dirección a partir de variables de entorno (útil en Render, sin consola).

Variables: DIRECTOR_EMAIL, DIRECTOR_PASSWORD y opcionalmente DIRECTOR_NOMBRE / DIRECTOR_APELLIDO.
Si la cuenta ya existe no hace nada (no cambia la contraseña), así que es seguro ejecutarlo en cada despliegue.
"""
import os

from django.core.management.base import BaseCommand

from apps.cuentas.models import Usuario


class Command(BaseCommand):
    help = "Crea la cuenta de Director(a) desde variables de entorno si aún no existe."

    def handle(self, *args, **opts):
        email = os.getenv("DIRECTOR_EMAIL", "").strip().lower()
        clave = os.getenv("DIRECTOR_PASSWORD", "")
        if not email or not clave:
            self.stdout.write("DIRECTOR_EMAIL / DIRECTOR_PASSWORD no definidos: no se crea ninguna cuenta.")
            return
        if Usuario.objects.filter(email=email).exists():
            self.stdout.write(f"La cuenta {email} ya existe.")
            return
        if len(clave) < 10:
            self.stderr.write("DIRECTOR_PASSWORD debe tener al menos 10 caracteres. No se creó la cuenta.")
            return
        Usuario.objects.create_superuser(
            email=email, password=clave,
            first_name=os.getenv("DIRECTOR_NOMBRE", "Dirección"), last_name=os.getenv("DIRECTOR_APELLIDO", "FMU"),
        )
        self.stdout.write(self.style.SUCCESS(f"Cuenta de Director(a) creada: {email}. Cambia la contraseña al entrar."))
