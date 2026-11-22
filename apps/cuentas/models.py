from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UsuarioManager(BaseUserManager):
    """Manager para usuarios que inician sesión con su correo."""

    use_in_migrations = True

    def _crear(self, email, password, **extra):
        if not email:
            raise ValueError("El correo es obligatorio")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)  # Django guarda la contraseña cifrada (PBKDF2)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._crear(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("rol", Usuario.Rol.DIRECTOR)
        return self._crear(email, password, **extra)


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        DIRECTOR = "director", "Director(a)"
        MENTOR = "mentor", "Mentor(a)"
        CONTADOR = "contador", "Contador(a)"
        EMPRENDEDOR = "emprendedor", "Emprendedor(a)"

    username = None
    email = models.EmailField("correo electrónico", unique=True)
    first_name = models.CharField("nombres", max_length=80)
    last_name = models.CharField("apellidos", max_length=80)
    telefono = models.CharField("teléfono / WhatsApp", max_length=20, blank=True)
    rol = models.CharField(max_length=12, choices=Rol.choices, default=Rol.EMPRENDEDOR)
    foto = models.ImageField(upload_to="fotos/", blank=True, null=True)
    biografia = models.TextField("sobre mí", blank=True, max_length=500)
    disponible = models.BooleanField(
        "disponible para videollamadas", default=False,
        help_text="Solo aplica al equipo de la fundación.",
    )
    aprobado = models.BooleanField(
        "cuenta aprobada", default=True,
        help_text="Las cuentas creadas desde el registro público esperan la aprobación de la dirección "
                  "antes de escribir en la comunidad y aparecer en la vitrina.",
    )
    dos_pasos_activo = models.BooleanField("verificación en dos pasos", default=False)
    dos_pasos_secreto = models.CharField(max_length=64, blank=True, editable=False)
    acepta_datos = models.BooleanField("autorizó tratamiento de datos", default=False)
    fecha_autorizacion = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    objects = UsuarioManager()

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.get_full_name() or self.email

    # --- Ayudas para permisos ---
    @property
    def es_director(self):
        return self.rol == self.Rol.DIRECTOR or self.is_superuser

    @property
    def es_equipo(self):
        """Personal de la fundación (no emprendedor)."""
        return self.rol != self.Rol.EMPRENDEDOR or self.is_superuser

    @property
    def es_emprendedor(self):
        return self.rol == self.Rol.EMPRENDEDOR and not self.is_superuser

    @property
    def iniciales(self):
        return ((self.first_name[:1] + self.last_name[:1]) or self.email[:2]).upper()
