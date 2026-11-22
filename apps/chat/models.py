from django.conf import settings
from django.db import models
from django.db.models import Count, Max, Q
from django.utils import timezone


class Conversacion(models.Model):
    class Tipo(models.TextChoices):
        COMUNIDAD = "comunidad", "Comunidad"   # sala general: todos los usuarios activos
        DIRECTA = "directa", "Mensaje directo"  # entre dos personas
        GRUPO = "grupo", "Grupo"                # creado por el equipo (ej. un taller)

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    nombre = models.CharField(max_length=80, blank=True)
    descripcion = models.CharField(max_length=200, blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    participantes = models.ManyToManyField(settings.AUTH_USER_MODEL, through="Participacion", related_name="conversaciones")
    creada = models.DateTimeField(auto_now_add=True)
    ultimo_mensaje = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "conversación"
        verbose_name_plural = "conversaciones"
        ordering = ["-ultimo_mensaje", "-creada"]

    def __str__(self):
        if self.tipo == self.Tipo.DIRECTA:
            return " ↔ ".join(str(u) for u in self.participantes.all()[:2])
        return self.nombre

    # --- utilidades ---
    @classmethod
    def comunidad(cls):
        """Sala general. Se crea la primera vez que se necesita."""
        conv, _ = cls.objects.get_or_create(
            tipo=cls.Tipo.COMUNIDAD,
            defaults={"nombre": "Comunidad Manitas Unidas", "descripcion": "Sala de todos los emprendedores y el equipo de la fundación"},
        )
        return conv

    @classmethod
    def directa_entre(cls, a, b):
        """Devuelve (y si no existe crea) la conversación directa entre dos usuarios."""
        conv = (cls.objects.filter(tipo=cls.Tipo.DIRECTA).annotate(n=Count("participaciones", distinct=True))
                .filter(n=2, participaciones__usuario=a).filter(participaciones__usuario=b).first())
        if conv:
            return conv, False
        conv = cls.objects.create(tipo=cls.Tipo.DIRECTA, creada_por=a)
        Participacion.objects.bulk_create([Participacion(conversacion=conv, usuario=a), Participacion(conversacion=conv, usuario=b)])
        return conv, True

    def es_participante(self, usuario):
        if not usuario.is_authenticated or not usuario.is_active:
            return False
        if self.tipo == self.Tipo.COMUNIDAD:
            return True
        return self.participaciones.filter(usuario=usuario).exists()

    def otro(self, usuario):
        """En una conversación directa, la otra persona."""
        return self.participantes.exclude(pk=usuario.pk).first()

    def titulo_para(self, usuario):
        if self.tipo == self.Tipo.DIRECTA:
            o = self.otro(usuario)
            return str(o) if o else "Conversación"
        return self.nombre

    def puede_moderar(self, usuario):
        return usuario.is_authenticated and usuario.es_equipo


class Participacion(models.Model):
    conversacion = models.ForeignKey(Conversacion, on_delete=models.CASCADE, related_name="participaciones")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="participaciones_chat")
    ultimo_leido = models.DateTimeField(default=timezone.now)
    silenciada = models.BooleanField(default=False)
    unido = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("conversacion", "usuario")


class Mensaje(models.Model):
    conversacion = models.ForeignKey(Conversacion, on_delete=models.CASCADE, related_name="mensajes")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mensajes_chat")
    texto = models.TextField(max_length=2000)
    creado = models.DateTimeField(default=timezone.now, db_index=True)
    eliminado = models.BooleanField(default=False)
    eliminado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["creado"]
        indexes = [models.Index(fields=["conversacion", "creado"])]

    def __str__(self):
        return f"{self.autor}: {self.texto[:40]}"

    def save(self, *args, **kwargs):
        nuevo = self.pk is None
        super().save(*args, **kwargs)
        if nuevo:
            Conversacion.objects.filter(pk=self.conversacion_id).update(ultimo_mensaje=self.creado)

    def como_dict(self):
        """Datos que viajan al navegador (el texto se pinta como texto plano, nunca como HTML)."""
        a = self.autor
        moderado = self.eliminado and self.eliminado_por_id and self.eliminado_por_id != self.autor_id
        return {
            "id": self.pk,
            "conversacion": self.conversacion_id,
            "autor_id": a.pk,
            "autor": a.get_full_name() or a.email,
            "iniciales": a.iniciales,
            "foto": a.foto.url if a.foto else "",
            "rol": a.get_rol_display(),
            "es_equipo": a.es_equipo,
            "texto": "" if self.eliminado else self.texto,
            "eliminado": self.eliminado,
            "moderado": bool(moderado),
            "creado": self.creado.isoformat(),
            "hora": timezone.localtime(self.creado).strftime("%I:%M %p").lstrip("0").lower(),
            "dia": timezone.localtime(self.creado).date().isoformat(),
        }


def conversaciones_de(usuario):
    """Conversaciones visibles para un usuario, con su conteo de no leídos."""
    comunidad = Conversacion.comunidad()
    Participacion.objects.get_or_create(conversacion=comunidad, usuario=usuario)
    return (Conversacion.objects.filter(participaciones__usuario=usuario)
            .annotate(no_leidos=Count("mensajes", filter=Q(
                mensajes__creado__gt=models.F("participaciones__ultimo_leido"),
                mensajes__eliminado=False) & ~Q(mensajes__autor=usuario), distinct=True),
                ult=Max("mensajes__creado"))
            .prefetch_related("participantes")
            .order_by(models.F("ult").desc(nulls_last=True), "-creada"))


def total_no_leidos(usuario):
    return sum(c.no_leidos for c in conversaciones_de(usuario))
