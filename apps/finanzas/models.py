import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone


class AlmacenPrivado(FileSystemStorage):
    """Carpeta PRIVADO_ROOT, fuera de /media: nunca se publica directamente."""

    @property
    def base_location(self):
        return settings.PRIVADO_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None


def almacen_privado():
    return AlmacenPrivado()


def ruta_soporte(instancia, archivo):
    # Los soportes NO se publican en /media: se guardan en una carpeta privada
    # y solo se descargan desde una vista que revisa permisos.
    ext = os.path.splitext(archivo)[1].lower()[:6]
    return f"soportes/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class Tercero(models.Model):
    class Tipo(models.TextChoices):
        PERSONA = "persona", "Persona natural"
        EMPRESA = "empresa", "Empresa"
        PUBLICA = "publica", "Entidad pública"
        ONG = "ong", "ONG / Cooperación"
        PROVEEDOR = "proveedor", "Proveedor"

    nombre = models.CharField("nombre o razón social", max_length=150)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.PERSONA)
    documento = models.CharField("NIT / cédula", max_length=20, blank=True)
    correo = models.EmailField(blank=True)
    telefono = models.CharField("teléfono", max_length=20, blank=True)
    notas = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "tercero"
        verbose_name_plural = "terceros (donantes, aliados y proveedores)"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Movimiento(models.Model):
    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        EGRESO = "egreso", "Egreso"

    class Categoria(models.TextChoices):
        # Ingresos
        DONACION = "donacion", "Donación"
        PATROCINIO = "patrocinio", "Patrocinio"
        CONVOCATORIA = "convocatoria", "Convocatoria / subvención"
        EVENTO = "evento", "Eventos y ventas"
        APORTE = "aporte", "Aportes de asociados"
        OTRO_INGRESO = "otro_ingreso", "Otro ingreso"
        # Egresos
        FORMACION = "formacion", "Talleres y formación"
        MATERIALES = "materiales", "Materiales e insumos"
        APOYO = "apoyo", "Apoyo directo a emprendedores"
        TRANSPORTE = "transporte", "Transporte y logística"
        SERVICIOS = "servicios", "Arriendo y servicios"
        HONORARIOS = "honorarios", "Honorarios"
        PUBLICIDAD = "publicidad", "Comunicaciones y publicidad"
        BANCARIOS = "bancarios", "Impuestos y gastos bancarios"
        OTRO_EGRESO = "otro_egreso", "Otro egreso"

    CATEGORIAS_INGRESO = ["donacion", "patrocinio", "convocatoria", "evento", "aporte", "otro_ingreso"]
    CATEGORIAS_EGRESO = ["formacion", "materiales", "apoyo", "transporte", "servicios", "honorarios", "publicidad", "bancarios", "otro_egreso"]

    class Metodo(models.TextChoices):
        TRANSFERENCIA = "transferencia", "Transferencia bancaria"
        EFECTIVO = "efectivo", "Efectivo"
        BILLETERA = "billetera", "Nequi / Daviplata"
        TARJETA = "tarjeta", "Tarjeta"
        ESPECIE = "especie", "En especie (valor estimado)"

    tipo = models.CharField(max_length=8, choices=Tipo.choices)
    numero = models.CharField("consecutivo", max_length=12, unique=True, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    categoria = models.CharField("categoría", max_length=14, choices=Categoria.choices)
    concepto = models.CharField(max_length=200)
    monto = models.DecimalField("valor (COP)", max_digits=14, decimal_places=0, validators=[MinValueValidator(1)])
    metodo = models.CharField("forma de pago", max_length=14, choices=Metodo.choices, default=Metodo.TRANSFERENCIA)
    tercero = models.ForeignKey(Tercero, null=True, blank=True, on_delete=models.PROTECT, related_name="movimientos",
                                verbose_name="donante / proveedor")
    proyecto = models.CharField("programa o proyecto", max_length=120, blank=True, help_text="Ej: Taller de precios dic. 2026")
    soporte = models.FileField("soporte (factura, recibo, comprobante)", upload_to=ruta_soporte, storage=almacen_privado, blank=True, null=True)
    notas = models.TextField(blank=True)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    creado = models.DateTimeField(auto_now_add=True)
    anulado = models.BooleanField(default=False)
    motivo_anulacion = models.CharField(max_length=200, blank=True)
    anulado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    anulado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "movimiento"
        verbose_name_plural = "movimientos"
        ordering = ["-fecha", "-creado"]
        indexes = [models.Index(fields=["tipo", "fecha"])]

    def __str__(self):
        return f"{self.numero} · {self.concepto} · ${self.monto:,.0f}"

    def save(self, *args, **kwargs):
        if not self.numero:
            prefijo = "ING" if self.tipo == self.Tipo.INGRESO else "EGR"
            with transaction.atomic():
                ultimo = (Movimiento.objects.select_for_update().filter(numero__startswith=prefijo)
                          .order_by("-numero").values_list("numero", flat=True).first())
                n = int(ultimo.split("-")[1]) + 1 if ultimo else 1
                self.numero = f"{prefijo}-{n:05d}"
                return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)

    @property
    def es_ingreso(self):
        return self.tipo == self.Tipo.INGRESO

    @property
    def es_donacion(self):
        return self.es_ingreso and self.categoria in ("donacion", "patrocinio")

    @property
    def nombre_soporte(self):
        return os.path.basename(self.soporte.name) if self.soporte else ""


def activos():
    return Movimiento.objects.filter(anulado=False)
