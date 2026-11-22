from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from PIL import Image, ImageOps
from apps.core.templatetags.iconos import svg_icono


def reducir_imagen(campo, max_lado=1200):
    """Redimensiona y comprime una imagen subida para que no pese demasiado."""
    if not campo or getattr(campo, "_committed", True):
        return
    img = Image.open(campo)
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((max_lado, max_lado))
    buffer = BytesIO()
    img.save(buffer, "JPEG", quality=82, optimize=True)
    nombre = campo.name.rsplit(".", 1)[0].rsplit("/", 1)[-1] + ".jpg"
    campo.save(nombre, ContentFile(buffer.getvalue()), save=False)


class Emprendimiento(models.Model):
    class Categoria(models.TextChoices):
        GASTRONOMIA = "gastronomia", "Gastronomía"
        CONFECCION = "confeccion", "Confección y moda"
        BELLEZA = "belleza", "Belleza y cuidado"
        ARTESANIAS = "artesanias", "Artesanías"
        AGRO = "agro", "Agro y productos del campo"
        SERVICIOS = "servicios", "Servicios"
        TECNOLOGIA = "tecnologia", "Tecnología"
        OTRO = "otro", "Otro"

    ICONO = {"gastronomia": "utensils", "confeccion": "shirt", "belleza": "scissors", "artesanias": "palette",
             "agro": "sprout", "servicios": "wrench", "tecnologia": "laptop", "otro": "store"}

    class Etapa(models.TextChoices):
        IDEA = "idea", "Idea"
        INICIO = "inicio", "Empezando a vender"
        CRECIMIENTO = "crecimiento", "En crecimiento"
        FORMALIZADO = "formalizado", "Formalizado"

    dueno = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="emprendimientos", verbose_name="emprendedor(a)")
    nombre = models.CharField("nombre del emprendimiento", max_length=100)
    slug = models.SlugField(max_length=120, unique=True, editable=False)
    categoria = models.CharField("categoría", max_length=12, choices=Categoria.choices)
    etapa = models.CharField(max_length=12, choices=Etapa.choices, default=Etapa.INICIO)
    eslogan = models.CharField("frase corta", max_length=120, blank=True, help_text="Ej: «Sabor de la abuela en cada bocado»")
    descripcion = models.TextField("¿Qué hace tu emprendimiento?", max_length=1500)
    logo = models.ImageField(upload_to="emprendimientos/logos/", blank=True, null=True)
    portada = models.ImageField("foto de portada", upload_to="emprendimientos/portadas/", blank=True, null=True)
    barrio = models.CharField("barrio o vereda", max_length=80, blank=True)
    municipio = models.CharField(max_length=80, default="Montería")
    whatsapp = models.CharField("WhatsApp del negocio", max_length=20, blank=True)
    instagram = models.CharField("Instagram", max_length=60, blank=True, help_text="Solo el usuario, sin @")
    facebook = models.URLField("enlace de Facebook", blank=True)
    publicado = models.BooleanField("mostrar en la vitrina pública", default=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "emprendimiento"
        verbose_name_plural = "emprendimientos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.nombre)[:100] or "emprendimiento"
            slug, n = base, 2
            while Emprendimiento.objects.filter(slug=slug).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        reducir_imagen(self.logo, 500)
        reducir_imagen(self.portada, 1600)
        if self.whatsapp:
            self.whatsapp = "".join(c for c in self.whatsapp if c.isdigit())
        self.instagram = self.instagram.lstrip("@").strip()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("emprendimientos:vitrina_detalle", args=[self.slug])

    @property
    def icono(self):
        return svg_icono(self.ICONO.get(self.categoria, "store"))

    @property
    def whatsapp_internacional(self):
        """Número listo para wa.me (agrega 57 si es un celular colombiano de 10 dígitos)."""
        n = self.whatsapp
        return f"57{n}" if len(n) == 10 and n.startswith("3") else n

    def puede_editar(self, usuario):
        return usuario.is_authenticated and (
            usuario == self.dueno or usuario.is_superuser or usuario.rol in ("director", "mentor")
        )


class Producto(models.Model):
    emprendimiento = models.ForeignKey(Emprendimiento, on_delete=models.CASCADE, related_name="productos")
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField("descripción", blank=True, max_length=600)
    precio = models.DecimalField("precio (COP)", max_digits=12, decimal_places=0, validators=[MinValueValidator(0)])
    imagen = models.ImageField(upload_to="productos/", blank=True, null=True)
    disponible = models.BooleanField(default=True)
    destacado = models.BooleanField("producto estrella", default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["-destacado", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.emprendimiento})"

    def save(self, *args, **kwargs):
        reducir_imagen(self.imagen, 1000)
        super().save(*args, **kwargs)
