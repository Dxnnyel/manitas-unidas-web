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
