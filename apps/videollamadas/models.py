import secrets
from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from apps.core.templatetags.iconos import svg_icono

MINUTOS_EXPIRA = 30  # una solicitud sin atender se vence a los 30 minutos


def nombre_sala():
    # Nombre difícil de adivinar para que nadie entre a una sala ajena
    return "fmu-" + secrets.token_urlsafe(12).replace("_", "").replace("-", "").lower()


class SolicitudVideollamada(models.Model):
    class Motivo(models.TextChoices):
        FINANZAS = "finanzas", "Finanzas y precios"
        VENTAS = "ventas", "Ventas y clientes"
        MARKETING = "marketing", "Redes sociales y marketing"
        FORMALIZACION = "formalizacion", "Formalización y trámites"
        PRODUCTO = "producto", "Mi producto o servicio"
        TECNOLOGIA = "tecnologia", "Uso de la plataforma"
        PERSONAL = "personal", "Necesito hablar con alguien"
        OTRO = "otro", "Otro tema"

    ICONO = {"finanzas": "wallet", "ventas": "shopping-cart", "marketing": "megaphone", "formalizacion": "file-text",
             "producto": "package", "tecnologia": "laptop", "personal": "heart-handshake", "otro": "message-circle"}

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Esperando a un mentor"
        ACEPTADA = "aceptada", "En llamada"
        FINALIZADA = "finalizada", "Finalizada"
        CANCELADA = "cancelada", "Cancelada"
        EXPIRADA = "expirada", "Nadie pudo atender"

    emprendedor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="solicitudes_video")
    motivo = models.CharField("¿sobre qué necesitas ayuda?", max_length=15, choices=Motivo.choices)
    descripcion = models.TextField("cuéntanos un poco más", max_length=600, blank=True)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    atendida_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="videollamadas_atendidas")
    sala = models.CharField(max_length=60, default=nombre_sala, unique=True, editable=False)
    proveedor = models.CharField(max_length=10, blank=True)
    url_sala = models.URLField(blank=True)
    creada = models.DateTimeField(default=timezone.now, db_index=True)
    aceptada_en = models.DateTimeField(null=True, blank=True)
    finalizada_en = models.DateTimeField(null=True, blank=True)
    notas = models.TextField("notas del mentor (privadas)", blank=True)
    calificacion = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    comentario = models.CharField("comentario", max_length=300, blank=True)

    class Meta:
        verbose_name = "solicitud de videollamada"
        verbose_name_plural = "solicitudes de videollamada"
        ordering = ["-creada"]

    def __str__(self):
        return f"{self.emprendedor} · {self.get_motivo_display()} ({self.get_estado_display()})"

    @property
    def icono(self):
        return svg_icono(self.ICONO.get(self.motivo, "message-circle"))

    @property
    def activa(self):
        return self.estado in (self.Estado.PENDIENTE, self.Estado.ACEPTADA)

    @property
    def duracion_min(self):
        if self.aceptada_en and self.finalizada_en:
            return max(1, round((self.finalizada_en - self.aceptada_en).total_seconds() / 60))
        return None

    def puede_entrar(self, usuario):
        return usuario.is_authenticated and (
            usuario.pk in (self.emprendedor_id, self.atendida_por_id) or usuario.es_director
        )

    def como_dict(self):
        e = self.emprendedor
        emp = e.emprendimientos.first()
        return {
            "id": self.pk, "estado": self.estado, "estado_txt": self.get_estado_display(),
            "motivo": self.get_motivo_display(), "icono": str(self.icono), "descripcion": self.descripcion,
            "emprendedor": e.get_full_name() or e.email, "iniciales": e.iniciales, "foto": e.foto.url if e.foto else "",
            "emprendimiento": emp.nombre if emp else "",
            "atendida_por": str(self.atendida_por) if self.atendida_por else "",
            "creada": self.creada.isoformat(),
        }

    @classmethod
    def vencer_antiguas(cls):
        """Marca como expiradas las solicitudes pendientes que nadie atendió a tiempo."""
        limite = timezone.now() - timedelta(minutes=MINUTOS_EXPIRA)
        return cls.objects.filter(estado=cls.Estado.PENDIENTE, creada__lt=limite).update(estado=cls.Estado.EXPIRADA)
