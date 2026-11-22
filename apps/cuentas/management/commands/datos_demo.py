"""Crea usuarios y preinscripciones de PRUEBA para ver el panel funcionando.

Uso:  python manage.py datos_demo
Todos los usuarios de prueba tienen la contraseña: Demo#2026
No usar en producción.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.models import Preinscripcion
from apps.cuentas.models import Usuario
from apps.emprendimientos.models import Emprendimiento, Producto
from apps.chat.models import Conversacion, Mensaje, Participacion
from apps.videollamadas.models import SolicitudVideollamada
from apps.talleres.models import Inscripcion, Taller
from apps.finanzas.models import Movimiento, Tercero

R = Usuario.Rol
CLAVE = "Demo#2026"

USUARIOS = [
    ("director@demo.fmu", "Directora", "Demo", R.DIRECTOR, True),
    ("mentora@demo.fmu", "Mentora", "Demo", R.MENTOR, True),
    ("mentor@demo.fmu", "Mentor", "Demo", R.MENTOR, False),
    ("contador@demo.fmu", "Contador", "Demo", R.CONTADOR, False),
    ("emprendedora@demo.fmu", "Emprendedora", "Demo", R.EMPRENDEDOR, False),
    ("emprendedor@demo.fmu", "Emprendedor", "Demo", R.EMPRENDEDOR, False),
    ("emprendedora2@demo.fmu", "Emprendedora", "Dos", R.EMPRENDEDOR, False),
    ("emprendedor3@demo.fmu", "Emprendedor", "Tres", R.EMPRENDEDOR, False),
    ("emprendedora4@demo.fmu", "Emprendedora", "Cuatro", R.EMPRENDEDOR, False),
]

# Emprendimientos FICTICIOS para probar la vitrina (dueño, nombre, categoría, etapa, frase, descripción, barrio, productos)
EMPRENDIMIENTOS = [
    ("emprendedora@demo.fmu", "Sabores de la Abuela (demo)", "gastronomia", "crecimiento", "Comida típica cordobesa hecha en casa",
     "Preparamos bollos, pasteles y dulces típicos con recetas de familia. Hacemos pedidos para reuniones y eventos.", "La Granja",
     [("Bollo de yuca x 3", 6000, True), ("Pastel de arroz", 9000, False), ("Dulce de coco (frasco)", 12000, False), ("Bandeja para 10 personas", 85000, False)]),
    ("emprendedor@demo.fmu", "Mochilas del Sinú (demo)", "artesanias", "inicio", "Tejidos hechos a mano con identidad caribeña",
     "Tejemos mochilas, manillas y accesorios con hilos de colores inspirados en el río Sinú.", "Centro",
     [("Mochila grande", 120000, True), ("Mochila mediana", 80000, False), ("Manilla tejida", 10000, False)]),
    ("emprendedora2@demo.fmu", "Uñas y Estilo (demo)", "belleza", "inicio", "Belleza a domicilio, puntual y con cariño",
     "Manicure, pedicure y diseño de uñas a domicilio en Montería. Agenda tu cita por WhatsApp.", "Mocarí",
     [("Manicure tradicional", 15000, False), ("Uñas semipermanentes", 35000, True), ("Pedicure spa", 30000, False)]),
    ("emprendedor3@demo.fmu", "Huerta Viva (demo)", "agro", "idea", "Hortalizas frescas sin químicos",
     "Cultivamos hortalizas y aromáticas en huerta urbana y las llevamos a tu casa cada semana.", "El Recreo",
     [("Canasta semanal", 35000, True), ("Cilantro y cebollín (atado)", 3000, False)]),
    ("emprendedora4@demo.fmu", "Costura Bonita (demo)", "confeccion", "formalizado", "Ropa a tu medida y arreglos rápidos",
     "Confeccionamos uniformes, vestidos y hacemos arreglos de ropa con entrega rápida.", "Cantaclaro",
     [("Arreglo de bota", 8000, False), ("Vestido a la medida", 150000, True), ("Uniforme escolar", 70000, False)]),
]

PREINSCRIPCIONES = [
    ("Persona de prueba Uno", "3000000001", "idea", "Comida típica", "Quiero aprender a poner precios.", "nueva"),
    ("Persona de prueba Dos", "3000000002", "inicio", "Confección", "", "nueva"),
    ("Persona de prueba Tres", "3000000003", "crecer", "Belleza a domicilio", "Necesito ayuda con redes sociales.", "contactada"),
    ("Persona de prueba Cuatro", "3000000004", "inicio", "Artesanías", "", "inscrita"),
]


class Command(BaseCommand):
    help = "Crea datos de prueba (usuarios y preinscripciones)."

    def handle(self, *args, **opts):
        for email, nombre, apellido, rol, disponible in USUARIOS:
            u, creado = Usuario.objects.get_or_create(email=email, defaults={
                "first_name": nombre, "last_name": apellido, "rol": rol, "disponible": disponible,
                "acepta_datos": True, "fecha_autorizacion": timezone.now(), "is_staff": rol == R.DIRECTOR,
            })
            if creado:
                u.set_password(CLAVE)
                u.save()
        for nombre, tel, etapa, negocio, msj, estado in PREINSCRIPCIONES:
            Preinscripcion.objects.get_or_create(nombre=nombre, defaults={
                "telefono": tel, "etapa": etapa, "tipo_negocio": negocio, "mensaje": msj, "estado": estado, "acepta_datos": True,
            })
        for email, nombre, cat, etapa, eslogan, desc, barrio, productos in EMPRENDIMIENTOS:
            dueno = Usuario.objects.get(email=email)
            emp, creado = Emprendimiento.objects.get_or_create(nombre=nombre, defaults={
                "dueno": dueno, "categoria": cat, "etapa": etapa, "eslogan": eslogan, "descripcion": desc,
                "barrio": barrio, "whatsapp": "3000000000", "instagram": "", "publicado": True,
            })
            if creado:
                for pn, precio, estrella in productos:
                    Producto.objects.create(emprendimiento=emp, nombre=pn, precio=precio, destacado=estrella)
        # Chat de prueba
        if not Mensaje.objects.exists():
            u = {x.email.split("@")[0]: x for x in Usuario.objects.filter(email__endswith="@demo.fmu")}
            com = Conversacion.comunidad()
            for usr in u.values():
                Participacion.objects.get_or_create(conversacion=com, usuario=usr)
            for autor, texto in [
                ("director", "¡Bienvenidos a la comunidad de Manitas Unidas! 🌻 Este es el espacio para conocernos, compartir y ayudarnos."),
                ("emprendedora", "¡Hola a todos! Soy de Sabores de la Abuela, hacemos comida típica. ¿Alguien sabe dónde comprar empaques biodegradables al por mayor?"),
                ("emprendedor", "Hola! En el centro hay un proveedor bueno, te paso el contacto por privado 👍"),
                ("mentora", "Recuerden: este jueves es el taller de precios. ¡Traigan la lista de sus costos!"),
                ("emprendedora2", "¡Ahí estaré! 💅"),
            ]:
                Mensaje.objects.create(conversacion=com, autor=u[autor], texto=texto)
            dm, _ = Conversacion.directa_entre(u["emprendedora"], u["mentora"])
            for autor, texto in [("emprendedora", "Hola, ¿me ayudas a revisar mis precios? Siento que estoy perdiendo plata con las bandejas."),
                                 ("mentora", "¡Claro! Envíame tus costos de ingredientes y empaque y lo revisamos juntas.")]:
                Mensaje.objects.create(conversacion=dm, autor=u[autor], texto=texto)
            g = Conversacion.objects.create(tipo="grupo", nombre="Taller de precios (demo)", descripcion="Grupo del taller de diciembre", creada_por=u["mentora"])
            for k in ("mentora", "emprendedora", "emprendedor", "emprendedora2"):
                Participacion.objects.create(conversacion=g, usuario=u[k])
            Mensaje.objects.create(conversacion=g, autor=u["mentora"], texto="👋 Aquí compartiremos la plantilla de costos y las tareas del taller.")
        # Historial de videollamadas de prueba
        if not SolicitudVideollamada.objects.exists():
            from datetime import timedelta
            ahora = timezone.now()
            u = {x.email.split("@")[0]: x for x in Usuario.objects.filter(email__endswith="@demo.fmu")}
            for emp, mentor, motivo, dias, mins, estrellas, notas in [
                ("emprendedora", "mentora", "finanzas", 2, 25, 5, "Calculamos costo por bandeja. Subir precio a $95.000."),
                ("emprendedor", "mentora", "marketing", 4, 18, 4, "Abrir Instagram del negocio y publicar 3 veces por semana."),
                ("emprendedora2", "mentor", "formalizacion", 6, 30, 5, "Explicados pasos para RUT y Cámara de Comercio."),
                ("emprendedor3", "", "ventas", 7, 0, None, ""),
            ]:
                creada = ahora - timedelta(days=dias)
                SolicitudVideollamada.objects.create(
                    emprendedor=u[emp], motivo=motivo, creada=creada,
                    estado="finalizada" if mentor else "expirada",
                    atendida_por=u.get(mentor), aceptada_en=creada + timedelta(minutes=2) if mentor else None,
                    finalizada_en=creada + timedelta(minutes=2 + mins) if mentor else None,
                    calificacion=estrellas, notas=notas, proveedor="jitsi" if mentor else "")
        # Talleres de prueba
        if not Taller.objects.exists():
            from datetime import timedelta
            ahora = timezone.now().replace(minute=0, second=0, microsecond=0)
            u = {x.email.split("@")[0]: x for x in Usuario.objects.filter(email__endswith="@demo.fmu")}
            emps = [u[k] for k in ("emprendedora", "emprendedor", "emprendedora2", "emprendedor3", "emprendedora4")]
            sede = "Sede de la fundación – Calle 9A #23-32, Chuchurubí"
            datos = [
                ("Precios que sí dejan ganancia", "finanzas", "presencial", 3, 120, 25, "mentora", 3, [], "Calcular tus costos reales\nPoner un precio justo y competitivo\nSaber cuánto ganas de verdad"),
                ("Instagram y WhatsApp Business para vender más", "marketing", "virtual", 6, 90, 3, "mentor", 5, [], "Crear un perfil que venda\nTomar buenas fotos con el celular\nResponder rápido con WhatsApp Business"),
                ("Liderazgo y autoestima emprendedora", "liderazgo", "mixta", 10, 120, 30, "mentora", 1, [], "Reconocer tus fortalezas\nComunicarte con seguridad"),
                ("Formaliza tu emprendimiento paso a paso", "finanzas", "presencial", 0, 150, 20, "mentor", 4, [], "RUT y Cámara de Comercio\nFacturación electrónica básica"),
                ("Taller de empaques sostenibles", "sostenible", "presencial", -12, 120, 20, "mentora", 5, [0, 1, 2, 4], "Materiales biodegradables\nPresentación que vende"),
                ("De la idea al negocio", "idea", "presencial", -25, 180, 20, "mentora", 4, [0, 2, 3], "Validar tu idea\nTu primer plan de ventas"),
            ]
            for titulo, tema, mod, dias, dur, cupo, fac, n_ins, asistentes, aprenderas in datos:
                inicio = ahora + timedelta(days=dias) + timedelta(hours=(10 if dias else -1))
                t = Taller.objects.create(titulo=titulo, tema=tema, modalidad=mod, inicio=inicio, duracion_min=dur, cupo=cupo,
                    facilitador=u[fac], creado_por=u["director"], lugar=sede if mod != "virtual" else "",
                    enlace_virtual="https://meet.jit.si/fmu-demo-taller" if mod != "presencial" else "",
                    descripcion=f"Taller práctico de la Fundación Manitas Unidas: {titulo.lower()}. Trae tus preguntas y casos reales de tu negocio.",
                    aprenderas=aprenderas)
                for i, e in enumerate(emps[:n_ins]):
                    estado = "inscrito" if i < cupo else "espera"
                    Inscripcion.objects.create(taller=t, usuario=e, estado=estado, asistio=i in asistentes,
                        hora_asistencia=inicio + timedelta(minutes=5) if i in asistentes else None,
                        registro_asistencia="qr" if i in asistentes else "")
        # Finanzas de prueba (12 meses, montos y nombres FICTICIOS)
        if not Movimiento.objects.exists():
            import random
            from datetime import date
            rnd = random.Random(7)
            contador = Usuario.objects.get(email="contador@demo.fmu")
            ter = {n: Tercero.objects.create(nombre=n, tipo=t) for n, t in [
                ("Aliado Empresarial (demo)", "empresa"), ("Fondo de Cooperación (demo)", "ong"),
                ("Donante Persona Uno (demo)", "persona"), ("Donante Persona Dos (demo)", "persona"),
                ("Papelería Proveedora (demo)", "proveedor"), ("Transportes Proveedor (demo)", "proveedor")]}
            hoy = timezone.localdate()
            for k in range(11, -1, -1):
                y, mth = hoy.year, hoy.month - k
                while mth <= 0:
                    y, mth = y - 1, mth + 12
                dia = lambda: min(28, rnd.randint(1, 28)) if (y, mth) != (hoy.year, hoy.month) else rnd.randint(1, max(1, hoy.day))
                M = lambda **kw: Movimiento.objects.create(fecha=date(y, mth, dia()), registrado_por=contador, **kw)
                M(tipo="ingreso", categoria="donacion", concepto="Donación mensual", monto=rnd.choice([300000, 400000, 500000]), tercero=ter["Donante Persona Uno (demo)"])
                if mth % 2 == 0:
                    M(tipo="ingreso", categoria="donacion", concepto="Donación campaña", monto=rnd.choice([250000, 600000]), tercero=ter["Donante Persona Dos (demo)"], metodo="billetera")
                if mth in (3, 9):
                    M(tipo="ingreso", categoria="patrocinio", concepto="Patrocinio semestral de talleres", monto=3000000, tercero=ter["Aliado Empresarial (demo)"], proyecto="Talleres de formación")
                if mth == 6:
                    M(tipo="ingreso", categoria="convocatoria", concepto="Convocatoria de fortalecimiento", monto=6000000, tercero=ter["Fondo de Cooperación (demo)"], proyecto="Fortalecimiento de emprendimientos")
                if mth in (5, 12):
                    M(tipo="ingreso", categoria="evento", concepto="Feria de emprendedores", monto=rnd.choice([900000, 1200000]))
                M(tipo="egreso", categoria="servicios", concepto="Arriendo e internet de la sede", monto=850000, metodo="transferencia")
                M(tipo="egreso", categoria="materiales", concepto="Materiales para talleres", monto=rnd.choice([150000, 220000, 310000]), tercero=ter["Papelería Proveedora (demo)"], metodo="efectivo")
                if mth % 3 == 0:
                    M(tipo="egreso", categoria="apoyo", concepto="Capital semilla a emprendedores", monto=rnd.choice([800000, 1200000]), proyecto="Fortalecimiento de emprendimientos")
                if mth % 2 == 1:
                    M(tipo="egreso", categoria="transporte", concepto="Transporte a feria", monto=rnd.choice([120000, 180000]), tercero=ter["Transportes Proveedor (demo)"])
                if mth in (4, 10):
                    M(tipo="egreso", categoria="publicidad", concepto="Piezas para redes y volantes", monto=280000)
                M(tipo="egreso", categoria="bancarios", concepto="Gastos bancarios", monto=rnd.choice([18000, 22000]), metodo="transferencia")
        self.stdout.write(self.style.SUCCESS(f"Listo. Ingresa con director@demo.fmu (o cualquier otro) y la clave {CLAVE}"))
