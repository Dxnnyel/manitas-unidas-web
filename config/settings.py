"""
Configuración de Django – Fundación Manitas Unidas.

Los valores sensibles se leen del archivo .env (copiar .env.example).
En desarrollo, si no hay DATABASE_URL, se usa SQLite para arrancar rápido.
En producción se usa PostgreSQL con DATABASE_URL=postgres://usuario:clave@host:5432/bd
"""
import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEBUG = os.getenv("DEBUG", "True").lower() == "true"
SECRET_KEY = os.getenv("SECRET_KEY", "dev-inseguro-cambiar-en-produccion")
if not DEBUG and (SECRET_KEY.startswith("dev-") or len(SECRET_KEY) < 40):
    raise ImproperlyConfigured("En producción define SECRET_KEY en .env (mínimo 40 caracteres). Genera una con: "
                               "python -c \"import secrets; print(secrets.token_urlsafe(50))\"")
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
# Render entrega el dominio del servicio (ej. fmu-plataforma.onrender.com): se autoriza solo
RENDER_HOST = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOST}")
CSRF_TRUSTED_ORIGINS += [f"https://{h}" for h in ALLOWED_HOSTS if "." in h and not h[0].isdigit() and f"https://{h}" not in CSRF_TRUSTED_ORIGINS]

INSTALLED_APPS = [
    "daphne",  # servidor ASGI: runserver queda con soporte de WebSockets
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Apps del proyecto
    "apps.core",
    "apps.cuentas",
    "apps.panel",
    "apps.emprendimientos",
    "apps.chat",
    "apps.videollamadas",
    "apps.talleres",
    "apps.finanzas",
    "channels",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # sirve CSS/JS/imágenes estáticas en producción
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SeguridadMiddleware",  # CSP, sesiones cortas para roles sensibles, dos pasos
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.fundacion",
                "apps.chat.context_processors.no_leidos",
                "apps.videollamadas.context_processors.videollamadas",
            ],
            "builtins": ["apps.core.templatetags.iconos"],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", BASE_DIR / "media"))
# Archivos privados (soportes contables): fuera de /media, solo se descargan con permiso
PRIVADO_ROOT = Path(os.getenv("PRIVADO_ROOT", BASE_DIR / "privado"))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
                    else "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
# Si no hay nginx delante (ej. Render/Railway), Django puede servir /media en producción
SERVIR_MEDIA = os.getenv("SERVIR_MEDIA", "False").lower() == "true"
FILE_UPLOAD_PERMISSIONS = 0o640
DATA_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Cuentas ---
AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "cuentas:login"
LOGIN_REDIRECT_URL = "panel:inicio"
LOGOUT_REDIRECT_URL = "core:inicio"
AUTH_PASSWORD_VALIDATORS[1]["OPTIONS"] = {"min_length": 8}

# --- Tiempo real (chat y notificaciones) ---
# En desarrollo se usa una capa en memoria: no hay que instalar nada.
# En producción (o con varios procesos) define REDIS_URL=redis://localhost:6379/0
REDIS_URL = os.getenv("REDIS_URL", "")
if REDIS_URL:
    # redis-py 8 corta las lecturas a los 5 s, lo mismo que espera Channels por mensajes: sin esto, las conexiones
    # en vivo (chat, avisos) se caen cada vez que hay 5 s de silencio.
    _REDIS_CANAL = {"address": REDIS_URL, "socket_timeout": 30, "socket_keepalive": True, "health_check_interval": 25}
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [_REDIS_CANAL]}}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
else:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Protección contra adivinar contraseñas: intentos fallidos permitidos antes de bloquear 15 minutos
LOGIN_MAX_INTENTOS = int(os.getenv("LOGIN_MAX_INTENTOS", "5"))
# Cuentas creadas desde el registro público: esperan aprobación de la dirección (ver cuentas.Usuario.aprobado)
REGISTRO_REQUIERE_APROBACION = os.getenv("REGISTRO_REQUIERE_APROBACION", "True").lower() == "true"
# Protección anti-robots y límites de envío (apps/core/antispam.py). Apagada al correr las pruebas generales;
# las pruebas de antispam la encienden con override_settings.
ANTISPAM_ACTIVO = os.getenv("ANTISPAM_ACTIVO", "False" if "test" in sys.argv else "True").lower() == "true"

# --- Videollamadas ---
# "jitsi" (sin llaves, por defecto) o "daily" (requiere DAILY_API_KEY). Ver apps/videollamadas/proveedores.py
VIDEO_PROVEEDOR = os.getenv("VIDEO_PROVEEDOR", "propio")  # "propio" (WebRTC dentro de la plataforma), "jitsi" o "daily"
# Servidores ICE para la videollamada propia. STUN es gratis y suficiente en la mayoría de redes; un TURN
# (opcional) ayuda cuando los dos están detrás de redes muy cerradas (algunas empresas o datos móviles).
ICE_SERVERS = [{"urls": ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]}]
if os.getenv("TURN_URLS"):
    ICE_SERVERS.append({"urls": [u.strip() for u in os.getenv("TURN_URLS").split(",") if u.strip()],
                        "username": os.getenv("TURN_USUARIO", ""), "credential": os.getenv("TURN_CLAVE", "")})
JITSI_DOMINIO = os.getenv("JITSI_DOMINIO", "meet.jit.si")
# meet.jit.si corta a los 5 min las llamadas incrustadas en otra página; abierta en su propia pestaña no tiene ese límite.
# "pestana" (por defecto con meet.jit.si) o "incrustado" (para JaaS o un Jitsi propio de la fundación).
JITSI_MODO = os.getenv("JITSI_MODO", "pestana" if JITSI_DOMINIO == "meet.jit.si" else "incrustado")
DAILY_API_KEY = os.getenv("DAILY_API_KEY", "")

# --- Correo ---
# En desarrollo los correos (ej. recuperar contraseña) se imprimen en la terminal.
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 20  # segundos: si Gmail no responde, no se queda colgado
# En Render gratis el SMTP está bloqueado: si hay BREVO_API_KEY, el correo sale por la API web de Brevo (HTTPS)
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
if BREVO_API_KEY:
    EMAIL_BACKEND = "apps.core.correo.BrevoBackend"
if EMAIL_BACKEND.endswith("smtp.EmailBackend") and not EMAIL_HOST_USER and not BREVO_API_KEY:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"  # sin credenciales: no rompe, solo registra
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "Fundación Manitas Unidas <no-responder@manitasunidas.org>")

# Datos públicos de la fundación (se muestran en la página)
FUNDACION = {
    "nombre": "Fundación Manitas Unidas",
    "siglas": "FMU",
    "correo": os.getenv("FUNDACION_CORREO", "f.manitasunidas@gmail.com"),
    "direccion": "Calle 9A #23-32, Barrio Chuchurubí",
    "ciudad": "Montería, Córdoba",
    "anio_fundacion": 2010,
    "facebook": os.getenv("FUNDACION_FACEBOOK", ""),
    "instagram": os.getenv("FUNDACION_INSTAGRAM", "https://www.instagram.com/eduk_artes/"),
    "whatsapp": os.getenv("FUNDACION_WHATSAPP", "573172791154"),  # solo dígitos
    # Tienda y reservas de servicios EdukArtes (Cercia): la plataforma enlaza allí para pagar y reservar
    "tienda": os.getenv("FUNDACION_TIENDA", "https://fundacion-manitas-unidas.cercia.co"),
}

# --- Seguridad en producción ---
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 2 semanas (emprendedores y mentores)
SESION_SENSIBLE_SEGUNDOS = int(os.getenv("SESION_SENSIBLE_SEGUNDOS", str(2 * 60 * 60)))  # Directora y Contador: 2 h sin uso

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "True").lower() == "true"
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    if EMAIL_BACKEND.endswith("console.EmailBackend"):
        import warnings
        warnings.warn("Producción sin correo real: configura EMAIL_BACKEND/EMAIL_HOST_USER en .env para enviar invitaciones.")

ADMINS = [("Soporte", c.strip()) for c in os.getenv("ADMINS", "").split(",") if c.strip()]
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {
        "consola": {"class": "logging.StreamHandler", "formatter": "simple"},
        "correo_admins": {"class": "django.utils.log.AdminEmailHandler", "level": "ERROR"},
    },
    "root": {"handlers": ["consola"], "level": os.getenv("LOG_LEVEL", "INFO" if DEBUG else "WARNING")},
    "loggers": {"django.request": {"handlers": ["consola", "correo_admins"], "level": "ERROR", "propagate": False}},
}
