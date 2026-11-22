from django.conf import settings
from django.db import models


class Preinscripcion(models.Model):
    """Persona interesada que llena el formulario de la página pública."""

    class Etapa(models.TextChoices):
        IDEA = "idea", "Tengo una idea"
        INICIO = "inicio", "Ya empecé a vender"
        CRECER = "crecer", "Quiero hacer crecer mi negocio"

    class Estado(models.TextChoices):
        NUEVA = "nueva", "Nueva"
        CONTACTADA = "contactada", "Contactada"
        INSCRITA = "inscrita", "Inscrita"
        DESCARTADA = "descartada", "Descartada"

    nombre = models.CharField("nombre completo", max_length=120)
    telefono = models.CharField("teléfono / WhatsApp", max_length=20)
    correo = models.EmailField("correo electrónico", blank=True)
    etapa = models.CharField("etapa del emprendimiento", max_length=10, choices=Etapa.choices)
    tipo_negocio = models.CharField("¿de qué es tu emprendimiento?", max_length=120, blank=True)
    mensaje = models.TextField("cuéntanos algo más", blank=True)
    acepta_datos = models.BooleanField("autoriza tratamiento de datos (Ley 1581 de 2012)")
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.NUEVA)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "preinscripción"
        verbose_name_plural = "preinscripciones"
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.nombre} ({self.get_etapa_display()})"


class RegistroAuditoria(models.Model):
    """Quién hizo qué y cuándo, en las acciones sensibles (cuentas, roles, finanzas, moderación).

    Solo se agregan filas: la plataforma no ofrece editar ni borrar este registro.
    """

    class Accion(models.TextChoices):
        CUENTA_CREADA = "cuenta_creada", "Cuenta creada"
        CUENTA_EDITADA = "cuenta_editada", "Cuenta editada"
        CUENTA_APROBADA = "cuenta_aprobada", "Cuenta aprobada"
        ROL_CAMBIADO = "rol_cambiado", "Rol cambiado"
        CUENTA_DESACTIVADA = "cuenta_desactivada", "Cuenta desactivada"
        CUENTA_REACTIVADA = "cuenta_reactivada", "Cuenta reactivada"
        INVITACION_REENVIADA = "invitacion_reenviada", "Invitación reenviada"
        PREINSCRIPCION = "preinscripcion", "Preinscripción actualizada"
        MOVIMIENTO_CREADO = "movimiento_creado", "Movimiento registrado"
        MOVIMIENTO_EDITADO = "movimiento_editado", "Movimiento editado"
        MOVIMIENTO_ANULADO = "movimiento_anulado", "Movimiento anulado"
        MENSAJE_RETIRADO = "mensaje_retirado", "Mensaje retirado (moderación)"
        TALLER_CANCELADO = "taller_cancelado", "Taller cancelado o reactivado"
        BLOQUEO_INGRESO = "bloqueo_ingreso", "Ingreso bloqueado por intentos fallidos"
        DOS_PASOS = "dos_pasos", "Verificación en dos pasos"

    creado = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_nombre = models.CharField(max_length=160, blank=True)  # se conserva aunque la cuenta se borre
    accion = models.CharField(max_length=24, choices=Accion.choices, db_index=True)
    objeto = models.CharField("sobre qué", max_length=200, blank=True)
    detalle = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registro de auditoría"

    def __str__(self):
        return f"{self.creado:%Y-%m-%d %H:%M} · {self.actor_nombre} · {self.get_accion_display()}"
