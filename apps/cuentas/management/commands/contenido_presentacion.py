"""Contenido de EJEMPLO para presentar la plataforma, seguro para producción.

A diferencia de `datos_demo`, nadie puede ingresar con estas cuentas: no tienen contraseña,
usan el dominio @ejemplo.fmu y todo lleva la palabra «ejemplo». Así la vitrina, los talleres,
el chat, las finanzas y el impacto se ven con datos mientras llega el contenido real.

Se controla con la variable de entorno CONTENIDO_EJEMPLO (Render no tiene consola en el plan gratis,
por eso el comando corre en cada arranque):
  CONTENIDO_EJEMPLO=1  crea el contenido si no existe
  CONTENIDO_EJEMPLO=0  lo borra todo (usuarios @ejemplo.fmu y lo que cuelga de ellos)
  sin la variable      no hace nada
También: python manage.py contenido_presentacion --crear | --borrar
"""
import os
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.chat.models import Conversacion, Mensaje, Participacion
from apps.core.models import Preinscripcion
from apps.cuentas.models import Usuario
from apps.emprendimientos.models import Emprendimiento, Producto
from apps.finanzas.models import Movimiento, Tercero
from apps.talleres.models import Inscripcion, Taller
from apps.videollamadas.models import SolicitudVideollamada

DOMINIO = "@ejemplo.fmu"
MARCA = "(ejemplo)"
R = Usuario.Rol

USUARIOS = [  # clave, nombres, rol, disponible
    ("mentora", "Laura", R.MENTOR, True),
    ("mentor", "Andrés", R.MENTOR, False),
    ("contadora", "Patricia", R.CONTADOR, False),
    ("e1", "Rosa", R.EMPRENDEDOR, False),
    ("e2", "Carlos", R.EMPRENDEDOR, False),
    ("e3", "Yulieth", R.EMPRENDEDOR, False),
    ("e4", "José", R.EMPRENDEDOR, False),
    ("e5", "Marelvis", R.EMPRENDEDOR, False),
    ("e6", "Daniela", R.EMPRENDEDOR, False),
]

EMPRENDIMIENTOS = [
    ("e1", "Sabores de la Abuela", "gastronomia", "crecimiento", "Comida típica cordobesa hecha en casa",
     "Bollos, pasteles y dulces típicos con recetas de familia. Pedidos para reuniones y eventos.", "La Granja",
     [("Bollo de yuca x 3", 6000, True), ("Pastel de arroz", 9000, False), ("Dulce de coco (frasco)", 12000, False), ("Bandeja para 10 personas", 85000, False)]),
    ("e2", "Mochilas del Sinú", "artesanias", "inicio", "Tejidos hechos a mano con identidad caribeña",
     "Mochilas, manillas y accesorios tejidos con hilos de colores inspirados en el río Sinú.", "Centro",
     [("Mochila grande", 120000, True), ("Mochila mediana", 80000, False), ("Manilla tejida", 10000, False)]),
    ("e3", "Uñas y Estilo", "belleza", "inicio", "Belleza a domicilio, puntual y con cariño",
     "Manicure, pedicure y diseño de uñas a domicilio en Montería. Agenda tu cita por WhatsApp.", "Mocarí",
     [("Manicure tradicional", 15000, False), ("Uñas semipermanentes", 35000, True), ("Pedicure spa", 30000, False)]),
    ("e4", "Huerta Viva", "agro", "idea", "Hortalizas frescas sin químicos",
     "Hortalizas y aromáticas de huerta urbana, llevadas a tu casa cada semana.", "El Recreo",
     [("Canasta semanal", 35000, True), ("Cilantro y cebollín (atado)", 3000, False)]),
    ("e5", "Costura Bonita", "confeccion", "formalizado", "Ropa a tu medida y arreglos rápidos",
     "Uniformes, vestidos a la medida y arreglos de ropa con entrega rápida.", "Cantaclaro",
     [("Arreglo de bota", 8000, False), ("Vestido a la medida", 150000, True), ("Uniforme escolar", 70000, False)]),
    ("e6", "Arte en Totumo", "artesanias", "crecimiento", "Decoración y utensilios de totumo pintados a mano",
     "Piezas de totumo para la cocina y la casa, pintadas a mano con motivos del Caribe.", "Rancho Grande",
     [("Juego de 4 totumas", 40000, True), ("Lámpara de totumo", 65000, False)]),
]


def _correo(clave):
    return f"{clave}{DOMINIO}"


class Command(BaseCommand):
    help = "Crea o borra contenido de ejemplo seguro para presentar la plataforma."

    def add_arguments(self, parser):
        g = parser.add_mutually_exclusive_group()
        g.add_argument("--crear", action="store_true")
        g.add_argument("--borrar", action="store_true")

    def handle(self, *args, crear=False, borrar=False, **opts):
        if not (crear or borrar):
            valor = os.getenv("CONTENIDO_EJEMPLO", "").strip().lower()
            crear = valor in ("1", "true", "si", "sí")
            borrar = valor in ("0", "false", "no")
        if borrar:
            self.borrar()
        elif crear:
            if Usuario.objects.filter(email__endswith=DOMINIO).exists():
                self.stdout.write("Contenido de ejemplo: ya existe, no se toca.")
            else:
                self.crear()

    # ------------------------------------------------------------------ borrar
    @transaction.atomic
    def borrar(self):
        usuarios = Usuario.objects.filter(email__endswith=DOMINIO)
        if not usuarios.exists():
            return
        Movimiento.objects.filter(registrado_por__in=usuarios).delete()
        Tercero.objects.filter(nombre__endswith=MARCA).delete()
        Taller.objects.filter(titulo__endswith=MARCA).delete()
        Conversacion.objects.filter(nombre__endswith=MARCA).delete()
        Preinscripcion.objects.filter(nombre__endswith=MARCA).delete()
        n = usuarios.count()
        usuarios.delete()  # en cascada: emprendimientos, productos, mensajes, inscripciones, videollamadas
        self.stdout.write(self.style.SUCCESS(f"Contenido de ejemplo borrado ({n} cuentas)."))

    # ------------------------------------------------------------------- crear
    @transaction.atomic
    def crear(self):
        ahora = timezone.now()
        u = {}
        for clave, nombre, rol, disponible in USUARIOS:
            usr = Usuario(email=_correo(clave), first_name=nombre, last_name=MARCA, rol=rol, disponible=disponible,
                          acepta_datos=True, fecha_autorizacion=ahora, aprobado=True)
            usr.set_unusable_password()  # nadie puede ingresar con estas cuentas
            usr.save()
            u[clave] = usr
        directora = Usuario.objects.filter(rol=R.DIRECTOR, is_active=True).exclude(email__endswith=DOMINIO).first() or u["mentora"]

        # Vitrina
        for clave, nombre, cat, etapa, eslogan, desc, barrio, productos in EMPRENDIMIENTOS:
            emp = Emprendimiento.objects.create(
                dueno=u[clave], nombre=f"{nombre} {MARCA}", categoria=cat, etapa=etapa, eslogan=eslogan,
                descripcion=desc + " Emprendimiento de ejemplo para mostrar cómo se ve la vitrina.",
                barrio=barrio, whatsapp="", instagram="", publicado=True)
            for pn, precio, estrella in productos:
                Producto.objects.create(emprendimiento=emp, nombre=pn, precio=precio, destacado=estrella)

        # Talleres (próximos y pasados con asistencia)
        base = ahora.replace(minute=0, second=0, microsecond=0)
        sede = "Sede de la fundación – Calle 9A #23-32, Chuchurubí"
        emps = [u[k] for k in ("e1", "e2", "e3", "e4", "e5", "e6")]
        talleres = [
            ("Precios que sí dejan ganancia", "finanzas", "presencial", 4, 120, 25, "mentora", 5, [],
             "Calcular tus costos reales\nPoner un precio justo y competitivo\nSaber cuánto ganas de verdad"),
            ("Emociones y propósito: taller experiencial EdukArtes", "liderazgo", "presencial", 7, 240, 20, "mentora", 4, [],
             "Reconocer y nombrar tus emociones\nManejar el estrés del día a día\nConectar tu negocio con tu propósito"),
            ("Instagram y WhatsApp Business para vender más", "marketing", "virtual", 11, 90, 30, "mentor", 3, [],
             "Crear un perfil que venda\nTomar buenas fotos con el celular\nResponder rápido con WhatsApp Business"),
            ("Formaliza tu emprendimiento paso a paso", "finanzas", "presencial", -9, 150, 20, "mentor", 5, [0, 1, 2, 4],
             "RUT y Cámara de Comercio\nFacturación electrónica básica"),
            ("De la idea al negocio", "idea", "presencial", -23, 180, 20, "mentora", 6, [0, 2, 3, 5],
             "Validar tu idea\nTu primer plan de ventas"),
        ]
        for titulo, tema, mod, dias, dur, cupo, fac, n_ins, asistentes, aprenderas in talleres:
            inicio = (base + timedelta(days=dias)).replace(hour=15)  # 10:00 a. m. en Colombia (UTC-5)
            t = Taller.objects.create(
                titulo=f"{titulo} {MARCA}", tema=tema, modalidad=mod, inicio=inicio, duracion_min=dur, cupo=cupo,
                facilitador=u[fac], creado_por=directora, lugar=sede if mod != "virtual" else "",
                descripcion=f"Taller práctico de la Fundación Manitas Unidas: {titulo.lower()}. Trae tus preguntas y casos reales.",
                aprenderas=aprenderas)
            for i, e in enumerate(emps[:n_ins]):
                asistio = i in asistentes
                Inscripcion.objects.create(taller=t, usuario=e, estado="inscrito", asistio=asistio,
                                           hora_asistencia=inicio + timedelta(minutes=5) if asistio else None,
                                           registro_asistencia="qr" if asistio else "")

        # Chat: comunidad y un grupo
        com = Conversacion.comunidad()
        for usr in u.values():
            Participacion.objects.get_or_create(conversacion=com, usuario=usr)
        for autor, texto in [
            ("mentora", "¡Bienvenidos a la comunidad! Este es el espacio para conocernos y ayudarnos. (mensaje de ejemplo)"),
            ("e1", "¡Hola! Soy de Sabores de la Abuela. ¿Alguien sabe dónde comprar empaques biodegradables al por mayor?"),
            ("e2", "En el centro hay un proveedor bueno, te paso el contacto por privado."),
            ("mentora", "Recuerden: esta semana es el taller de precios. ¡Traigan la lista de sus costos!"),
            ("e3", "¡Ahí estaré!"),
        ]:
            Mensaje.objects.create(conversacion=com, autor=u[autor], texto=texto)
        g = Conversacion.objects.create(tipo="grupo", nombre=f"Taller de precios {MARCA}",
                                        descripcion="Grupo del próximo taller", creada_por=u["mentora"])
        for k in ("mentora", "e1", "e2", "e3"):
            Participacion.objects.create(conversacion=g, usuario=u[k])
        if directora != u["mentora"]:
            Participacion.objects.get_or_create(conversacion=g, usuario=directora)
        Mensaje.objects.create(conversacion=g, autor=u["mentora"], texto="Aquí compartiremos la plantilla de costos y las tareas del taller.")

        # Historial de videollamadas
        for emp, mentor, motivo, dias, mins, estrellas, notas in [
            ("e1", "mentora", "finanzas", 2, 25, 5, "Calculamos el costo por bandeja. Subir precio a $95.000."),
            ("e2", "mentora", "marketing", 4, 18, 4, "Abrir Instagram del negocio y publicar 3 veces por semana."),
            ("e3", "mentor", "formalizacion", 6, 30, 5, "Explicados los pasos para RUT y Cámara de Comercio."),
            ("e6", "mentora", "ventas", 9, 22, 5, "Preparar catálogo para la feria navideña."),
            ("e4", "", "ventas", 7, 0, None, ""),
        ]:
            creada = ahora - timedelta(days=dias)
            SolicitudVideollamada.objects.create(
                emprendedor=u[emp], motivo=motivo, creada=creada, estado="finalizada" if mentor else "expirada",
                atendida_por=u.get(mentor), aceptada_en=creada + timedelta(minutes=2) if mentor else None,
                finalizada_en=creada + timedelta(minutes=2 + mins) if mentor else None,
                calificacion=estrellas, notas=notas, proveedor="propio" if mentor else "")

        # Preinscripciones
        for nombre, etapa, negocio, msj, estado in [
            ("Persona Uno", "idea", "Comida típica", "Quiero aprender a poner precios.", "nueva"),
            ("Persona Dos", "inicio", "Confección", "", "nueva"),
            ("Persona Tres", "crecer", "Belleza a domicilio", "Necesito ayuda con redes sociales.", "contactada"),
        ]:
            Preinscripcion.objects.create(nombre=f"{nombre} {MARCA}", telefono="3000000000", etapa=etapa,
                                          tipo_negocio=negocio, mensaje=msj, estado=estado, acepta_datos=True)

        # Finanzas: 6 meses, montos y terceros ficticios
        contadora = u["contadora"]
        ter = {n: Tercero.objects.create(nombre=f"{n} {MARCA}", tipo=t) for n, t in [
            ("Aliado Empresarial", "empresa"), ("Fondo de Cooperación", "ong"), ("Donante Uno", "persona"),
            ("Papelería Proveedora", "proveedor")]}
        hoy = timezone.localdate()
        for k in range(5, -1, -1):
            y, m = hoy.year, hoy.month - k
            while m <= 0:
                y, m = y - 1, m + 12
            dia = min(hoy.day, 5) if k == 0 else 5

            def M(**kw):
                Movimiento.objects.create(fecha=date(y, m, dia), registrado_por=contadora, **kw)
            M(tipo="ingreso", categoria="donacion", concepto="Donación mensual", monto=400000, tercero=ter["Donante Uno"])
            M(tipo="ingreso", categoria="evento", concepto="Talleres EdukArtes a empresas y colegios", monto=[600000, 800000, 400000, 1000000, 600000, 800000][k])
            if k in (4, 1):
                M(tipo="ingreso", categoria="patrocinio", concepto="Patrocinio de talleres", monto=2500000,
                  tercero=ter["Aliado Empresarial"], proyecto="Talleres de formación")
            if k == 2:
                M(tipo="ingreso", categoria="convocatoria", concepto="Convocatoria de fortalecimiento", monto=5000000,
                  tercero=ter["Fondo de Cooperación"], proyecto="Fortalecimiento de emprendimientos")
            M(tipo="egreso", categoria="servicios", concepto="Arriendo e internet de la sede", monto=850000, metodo="transferencia")
            M(tipo="egreso", categoria="materiales", concepto="Materiales para talleres", monto=[150000, 220000, 310000, 180000, 260000, 200000][k],
              tercero=ter["Papelería Proveedora"], metodo="efectivo")
            if k in (3, 1):
                M(tipo="egreso", categoria="apoyo", concepto="Capital semilla a emprendedores", monto=1000000,
                  proyecto="Fortalecimiento de emprendimientos")
        self.stdout.write(self.style.SUCCESS("Contenido de ejemplo creado."))
