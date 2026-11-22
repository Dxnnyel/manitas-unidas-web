import secrets
from datetime import timedelta

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from apps.emprendimientos.models import reducir_imagen
from apps.core.templatetags.iconos import svg_icono

MIN_ANTES_CHECKIN = 30    # el registro de asistencia por QR abre 30 min antes
MIN_DESPUES_CHECKIN = 60  # y cierra 60 min después de terminar


def codigo_asistencia():
    return secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")[:8].upper()


class Taller(models.Model):
    class Tema(models.TextChoices):
        IDEA = "idea", "De la idea al negocio"
        FINANZAS = "finanzas", "Finanzas y formalización"
        LIDERAZGO = "liderazgo", "Liderazgo y desarrollo humano"
        MARKETING = "marketing", "Marketing y redes"
        SOSTENIBLE = "sostenible", "Emprendimiento sostenible"
        FERIAS = "ferias", "Ferias y redes de apoyo"
        OTRO = "otro", "Otro"

    ICONO = {"idea": "lightbulb", "finanzas": "wallet", "liderazgo": "heart-handshake", "marketing": "megaphone",
             "sostenible": "leaf", "ferias": "store", "otro": "book-open"}

    class Modalidad(models.TextChoices):
        PRESENCIAL = "presencial", "Presencial"
        VIRTUAL = "virtual", "Virtual"
        MIXTA = "mixta", "Presencial + virtual"

    titulo = models.CharField("título", max_length=120)
    slug = models.SlugField(max_length=140, unique=True, editable=False)
    tema = models.CharField(max_length=12, choices=Tema.choices)
    descripcion = models.TextField("¿de qué trata?", max_length=2000)
    aprenderas = models.TextField("¿qué aprenderán?", blank=True, help_text="Un punto por línea")
    modalidad = models.CharField(max_length=10, choices=Modalidad.choices, default=Modalidad.PRESENCIAL)
    lugar = models.CharField(max_length=150, blank=True, help_text="Dirección o salón (presencial)")
    enlace_virtual = models.URLField("enlace de conexión", blank=True, help_text="Meet, Zoom, Jitsi… solo lo ven los inscritos")
    inicio = models.DateTimeField("fecha y hora")
    duracion_min = models.PositiveIntegerField("duración (minutos)", default=120, validators=[MinValueValidator(15)])
    cupo = models.PositiveIntegerField(default=25, validators=[MinValueValidator(1)])
    facilitador = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="talleres_facilitados")
    portada = models.ImageField(upload_to="talleres/", blank=True, null=True)
    material = models.FileField("material del taller", upload_to="talleres/material/", blank=True, null=True, help_text="Presentación o guía (PDF)")
    publicado = models.BooleanField("publicar (visible para todos)", default=True)
    cancelado = models.BooleanField(default=False)
    codigo = models.CharField(max_length=10, default=codigo_asistencia, editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "taller"
        verbose_name_plural = "talleres"
        ordering = ["inicio"]

    def __str__(self):
        return f"{self.titulo} ({timezone.localtime(self.inicio):%d/%m/%Y})"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.titulo)[:110] or "taller"
            slug, n = base, 2
            while Taller.objects.filter(slug=slug).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        reducir_imagen(self.portada, 1600)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("talleres:publico_detalle", args=[self.slug])

    @property
    def icono(self):
        return svg_icono(self.ICONO.get(self.tema, "book-open"))

    @property
    def fin(self):
        return self.inicio + timedelta(minutes=self.duracion_min)

    @property
    def estado(self):
        if self.cancelado:
            return "cancelado"
        ahora = timezone.now()
        if ahora < self.inicio:
            return "proximo"
        if ahora <= self.fin:
            return "en_curso"
        return "finalizado"

    @property
    def estado_txt(self):
        return {"cancelado": "Cancelado", "proximo": "Próximo", "en_curso": "En curso ahora", "finalizado": "Finalizado"}[self.estado]

    @property
    def inscritos_count(self):
        return self.inscripciones.filter(estado=Inscripcion.Estado.INSCRITO).count()

    @property
    def cupos_libres(self):
        return max(0, self.cupo - self.inscritos_count)

    @property
    def checkin_abierto(self):
        ahora = timezone.now()
        return (not self.cancelado and self.inicio - timedelta(minutes=MIN_ANTES_CHECKIN) <= ahora
                <= self.fin + timedelta(minutes=MIN_DESPUES_CHECKIN))

    @property
    def lista_aprenderas(self):
        return [x.strip("•- ").strip() for x in self.aprenderas.splitlines() if x.strip()]

    @property
    def acepta_inscripciones(self):
        return self.publicado and not self.cancelado and timezone.now() < self.fin

    def puede_gestionar(self, usuario):
        return usuario.is_authenticated and (usuario.es_director or usuario.rol == "mentor" or usuario.pk == self.facilitador_id)


class Inscripcion(models.Model):
    class Estado(models.TextChoices):
        INSCRITO = "inscrito", "Inscrito(a)"
        ESPERA = "espera", "En lista de espera"
        CANCELADA = "cancelada", "Canceló"

    taller = models.ForeignKey(Taller, on_delete=models.CASCADE, related_name="inscripciones")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="inscripciones_taller")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.INSCRITO)
    creada = models.DateTimeField(default=timezone.now)
    asistio = models.BooleanField(default=False)
    hora_asistencia = models.DateTimeField(null=True, blank=True)
    registro_asistencia = models.CharField(max_length=10, blank=True, help_text="qr o manual")

    class Meta:
        verbose_name = "inscripción"
        verbose_name_plural = "inscripciones"
        unique_together = ("taller", "usuario")
        ordering = ["creada"]

    def __str__(self):
        return f"{self.usuario} → {self.taller.titulo} ({self.get_estado_display()})"
