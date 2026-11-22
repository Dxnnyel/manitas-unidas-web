from django.conf import settings
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.emprendimientos.models import Emprendimiento
from apps.talleres.models import Taller

from . import antispam
from .forms import PreinscripcionForm

PROGRAMAS = [
    {"icono": "semilla", "color": "verde", "titulo": "De la idea al negocio",
     "texto": "Aterriza tu idea: a quién le vendes, cuánto cobrar y cómo dar tus primeros pasos con seguridad."},
    {"icono": "moneda", "color": "naranja", "titulo": "Finanzas y formalización",
     "texto": "Aprende a llevar tus cuentas, separar gastos y dar el paso a formalizar tu emprendimiento sin miedo."},
    {"icono": "corazon", "color": "verde", "titulo": "Liderazgo y desarrollo humano",
     "texto": "Autoestima, propósito y liderazgo. Porque un negocio fuerte empieza por una persona fuerte."},
    {"icono": "megafono", "color": "naranja", "titulo": "Marketing y redes",
     "texto": "Haz que te encuentren: fotos de producto, WhatsApp Business, Instagram y Facebook para vender más."},
    {"icono": "hoja", "color": "verde", "titulo": "Emprendimiento sostenible",
     "texto": "Negocios que cuidan el entorno: aprovechamiento de recursos, productos verdes y comunidad."},
    {"icono": "tienda", "color": "naranja", "titulo": "Ferias y redes de apoyo",
     "texto": "Muestra tu producto en ferias locales y conéctate con otros emprendedores y aliados."},
]

RUTA = [
    {"n": "01", "titulo": "Inscríbete", "texto": "Llena el formulario en 2 minutos. Te contactamos por WhatsApp."},
    {"n": "02", "titulo": "Conversemos", "texto": "Conocemos tu historia y tu emprendimiento para saber cómo ayudarte."},
    {"n": "03", "titulo": "Capacítate", "texto": "Talleres presenciales y virtuales, a tu ritmo, con acompañamiento."},
    {"n": "04", "titulo": "Crece en comunidad", "texto": "Chatea con otros emprendedores, pide ayuda por videollamada y vende más."},
]

# Servicios del Gimnasio de Salud Mental EdukArtes. Se reservan y pagan en la tienda de la fundación (Cercia).
SERVICIOS_EDUKARTES = [
    {"icono": "users", "titulo": "Talleres experienciales", "duracion": "4 horas", "precio": "300.000",
     "texto": "Arte, reflexión y lúdica adaptados a tu grupo, con herramientas prácticas para la vida diaria.",
     "ruta": "/servicios/talleres-experenciales"},
    {"icono": "building-2", "titulo": "EdukArtes Corporativo", "duracion": "1 hora · hasta 20 personas", "precio": "200.000",
     "texto": "Bienestar para empresas: menos estrés y burnout, equipos más conectados.",
     "ruta": "/servicios/edukartes-corporativo-bienestar-para-empresas"},
    {"icono": "graduation-cap", "titulo": "EdukArtes Escolar", "duracion": "1 hora", "precio": "200.000",
     "texto": "Intervención en instituciones educativas para sanar y fortalecer la convivencia.",
     "ruta": "/servicios/edukartes-escolar"},
    {"icono": "heart-handshake", "titulo": "Asesoría personalizada", "duracion": "1 hora", "precio": "30.000",
     "texto": "Acompañamiento íntimo y focalizado para desafíos personales, familiares o laborales.",
     "ruta": "/servicios/asesorias-y-acompanamiento-personalizado"},
]

VALORES = ["Solidaridad", "Compromiso", "Inclusión", "Respeto", "Innovación", "Desarrollo humano"]


def inicio(request):
    if request.method == "POST":
        form = PreinscripcionForm(request.POST)
        if antispam.es_robot(request):
            # A un robot no se le avisa: ve el mismo mensaje de éxito, pero no se guarda nada
            messages.success(request, "¡Gracias! Recibimos tu inscripción. Pronto te escribiremos.")
            return redirect("/#unete")
        if antispam.limite_superado(f"preinscripcion:{antispam.ip_de(request)}", 5, 3600):
            form.add_error(None, "Recibimos varias inscripciones desde esta conexión. Intenta de nuevo en una hora.")
        elif form.is_valid():
            pre = form.save()
            messages.success(
                request,
                f"¡Gracias, {pre.nombre.split()[0]}! Recibimos tu inscripción. Pronto te escribiremos.",
            )
            return redirect("/#unete")
    else:
        form = PreinscripcionForm()

    return render(request, "core/inicio.html", {
        "form": form,
        "programas": PROGRAMAS,
        "ruta": RUTA,
        "valores": VALORES,
        "servicios": SERVICIOS_EDUKARTES,
        "fmu": settings.FUNDACION,
        "proximos_talleres": Taller.objects.filter(publicado=True, cancelado=False, inicio__gte=timezone.now()).annotate(
            n_inscritos=Count("inscripciones", filter=Q(inscripciones__estado="inscrito"))).select_related("facilitador")[:3],
        "destacados": Emprendimiento.objects.filter(publicado=True, dueno__is_active=True, dueno__aprobado=True).annotate(n=Count("productos")).order_by("-actualizado")[:6],
    })


def privacidad(request):
    return render(request, "core/privacidad.html", {"fmu": settings.FUNDACION})


def salud(request):
    """Revisión rápida para el monitoreo del servidor: base de datos y tiempo real."""
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer
    from django.db import connection
    from django.http import JsonResponse
    estado = {"base_de_datos": "ok", "tiempo_real": "ok"}
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
    except Exception:  # noqa: BLE001
        estado["base_de_datos"] = "error"
    try:
        capa = get_channel_layer()
        async_to_sync(capa.group_send)("salud", {"type": "ping"})  # grupo vacío: solo prueba la conexión
    except Exception:  # noqa: BLE001
        estado["tiempo_real"] = "error"
    ok = all(v == "ok" for v in estado.values())
    return JsonResponse({"estado": "ok" if ok else "con_fallas", **estado}, status=200 if ok else 503)
