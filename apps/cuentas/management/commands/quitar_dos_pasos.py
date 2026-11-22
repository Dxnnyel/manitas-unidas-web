"""Quita la verificación en dos pasos de una cuenta (si la directora perdió su celular).

Uso (en la consola del servidor): python manage.py quitar_dos_pasos correo@ejemplo.com
"""
from django.core.management.base import BaseCommand, CommandError

from apps.core.auditoria import Accion, registrar
from apps.cuentas.models import Usuario


class Command(BaseCommand):
    help = "Desactiva la verificación en dos pasos de una cuenta."

    def add_arguments(self, parser):
        parser.add_argument("correo")

    def handle(self, *args, correo, **opciones):
        u = Usuario.objects.filter(email__iexact=correo).first()
        if not u:
            raise CommandError(f"No existe una cuenta con el correo {correo}.")
        u.dos_pasos_activo, u.dos_pasos_secreto = False, ""
        u.save(update_fields=["dos_pasos_activo", "dos_pasos_secreto"])
        registrar(None, Accion.DOS_PASOS, u, "Desactivada desde la consola del servidor")
        self.stdout.write(self.style.SUCCESS(f"Verificación en dos pasos desactivada para {u.email}."))
