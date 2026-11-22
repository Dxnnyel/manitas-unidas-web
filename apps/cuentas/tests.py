from io import StringIO
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.core.models import Preinscripcion

from .models import Usuario

R = Usuario.Rol


def crear(email, rol, password="ClaveSegura#2026", **extra):
    return Usuario.objects.create_user(email=email, password=password, first_name="Ana", last_name="Pérez", rol=rol, **extra)


class RegistroYLoginTests(TestCase):
    def test_registro_crea_emprendedor_con_contrasena_cifrada(self):
        r = self.client.post(reverse("cuentas:registro"), {
            "first_name": "Luisa", "last_name": "Mejía", "email": "Luisa@Correo.com", "telefono": "3001234567",
            "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026", "acepta_datos": "on",
        })
        self.assertRedirects(r, reverse("panel:inicio"))
        u = Usuario.objects.get(email="luisa@correo.com")
        self.assertEqual(u.rol, R.EMPRENDEDOR)
        self.assertTrue(u.acepta_datos)
        self.assertNotEqual(u.password, "ClaveSegura#2026")
        self.assertTrue(u.password.startswith("pbkdf2_"))

    def test_registro_no_permite_elegir_rol(self):
        self.client.post(reverse("cuentas:registro"), {
            "first_name": "X", "last_name": "Y", "email": "x@y.com", "rol": "director",
            "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026", "acepta_datos": "on",
        })
        self.assertEqual(Usuario.objects.get(email="x@y.com").rol, R.EMPRENDEDOR)

    def test_registro_sin_consentimiento_falla(self):
        self.client.post(reverse("cuentas:registro"), {
            "first_name": "X", "last_name": "Y", "email": "x@y.com",
            "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026",
        })
        self.assertFalse(Usuario.objects.exists())

    def test_login_con_correo(self):
        crear("ana@fmu.org", R.MENTOR)
        r = self.client.post(reverse("cuentas:login"), {"username": "ANA@fmu.org", "password": "ClaveSegura#2026"})
        self.assertRedirects(r, reverse("panel:inicio"))

    def test_panel_exige_login(self):
        r = self.client.get(reverse("panel:inicio"))
        self.assertRedirects(r, f"{reverse('cuentas:login')}?next={reverse('panel:inicio')}")


class PermisosTests(TestCase):
    def setUp(self):
        self.director = crear("dir@fmu.org", R.DIRECTOR)
        self.mentor = crear("men@fmu.org", R.MENTOR)
        self.contador = crear("con@fmu.org", R.CONTADOR)
        self.emp = crear("emp@fmu.org", R.EMPRENDEDOR)

    def acceso(self, usuario, nombre_url):
        self.client.force_login(usuario)
        return self.client.get(reverse(nombre_url)).status_code

    def test_equipo_solo_director(self):
        self.assertEqual(self.acceso(self.director, "panel:equipo"), 200)
        for u in (self.mentor, self.contador, self.emp):
            self.assertEqual(self.acceso(u, "panel:equipo"), 403)

    def test_preinscripciones_director_y_mentor(self):
        self.assertEqual(self.acceso(self.director, "panel:preinscripciones"), 200)
        self.assertEqual(self.acceso(self.mentor, "panel:preinscripciones"), 200)
        self.assertEqual(self.acceso(self.contador, "panel:preinscripciones"), 403)
        self.assertEqual(self.acceso(self.emp, "panel:preinscripciones"), 403)

    def test_inicio_para_todos_los_roles(self):
        for u in (self.director, self.mentor, self.contador, self.emp):
            self.assertEqual(self.acceso(u, "panel:inicio"), 200)

    def test_director_crea_cuenta_y_se_envia_invitacion(self):
        self.client.force_login(self.director)
        r = self.client.post(reverse("panel:miembro_crear"), {
            "first_name": "Pedro", "last_name": "Gómez", "email": "pedro@fmu.org", "rol": R.MENTOR, "is_active": "on",
        })
        self.assertRedirects(r, reverse("panel:equipo"))
        nuevo = Usuario.objects.get(email="pedro@fmu.org")
        self.assertFalse(nuevo.has_usable_password())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("contraseña", mail.outbox[0].body)

    def test_crear_cuenta_desde_preinscripcion(self):
        pre = Preinscripcion.objects.create(nombre="Rosa Díaz", telefono="3001112233", correo="rosa@x.com", etapa="idea", acepta_datos=True)
        self.client.force_login(self.director)
        self.client.post(reverse("panel:miembro_crear") + f"?desde={pre.pk}", {
            "first_name": "Rosa", "last_name": "Díaz", "email": "rosa@x.com", "rol": R.EMPRENDEDOR, "is_active": "on",
        })
        pre.refresh_from_db()
        self.assertEqual(pre.estado, Preinscripcion.Estado.INSCRITA)
        self.assertTrue(Usuario.objects.get(email="rosa@x.com").acepta_datos)

    def test_director_no_puede_desactivarse(self):
        self.client.force_login(self.director)
        self.client.post(reverse("panel:miembro_editar", args=[self.director.pk]), {
            "first_name": "Ana", "last_name": "Pérez", "email": "dir@fmu.org", "rol": R.DIRECTOR,
        })
        self.director.refresh_from_db()
        self.assertTrue(self.director.is_active)

    def test_disponibilidad_solo_equipo(self):
        self.client.force_login(self.mentor)
        self.client.post(reverse("cuentas:disponibilidad"))
        self.mentor.refresh_from_db()
        self.assertTrue(self.mentor.disponible)
        self.client.force_login(self.emp)
        self.client.post(reverse("cuentas:disponibilidad"))
        self.emp.refresh_from_db()
        self.assertFalse(self.emp.disponible)

    def test_enlace_de_invitacion_permite_crear_contrasena(self):
        import re
        self.client.force_login(self.director)
        self.client.post(reverse("panel:miembro_crear"), {
            "first_name": "Pedro", "last_name": "Gómez", "email": "pedro@fmu.org", "rol": R.MENTOR, "is_active": "on",
        })
        self.client.logout()
        enlace = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
        r = self.client.get(enlace, follow=True)
        r = self.client.post(r.redirect_chain[-1][0], {"new_password1": "OtraClave#2026", "new_password2": "OtraClave#2026"})
        self.assertRedirects(r, reverse("cuentas:recuperar_listo"))
        self.assertTrue(self.client.login(username="pedro@fmu.org", password="OtraClave#2026"))


class ContenidoPresentacionTests(TestCase):
    """El contenido de ejemplo se crea una vez, nadie puede ingresar con él y se borra completo."""

    def test_crear_y_borrar(self):
        from django.core.management import call_command
        from apps.emprendimientos.models import Emprendimiento
        from apps.finanzas.models import Movimiento
        from apps.talleres.models import Taller
        call_command("contenido_presentacion", "--crear", stdout=StringIO())
        call_command("contenido_presentacion", "--crear", stdout=StringIO())  # idempotente
        ejemplo = Usuario.objects.filter(email__endswith="@ejemplo.fmu")
        self.assertEqual(ejemplo.count(), 9)
        self.assertFalse(any(u.has_usable_password() for u in ejemplo))
        self.assertEqual(Emprendimiento.objects.count(), 6)
        self.assertTrue(Movimiento.objects.exists())
        call_command("contenido_presentacion", "--borrar", stdout=StringIO())
        self.assertFalse(Usuario.objects.filter(email__endswith="@ejemplo.fmu").exists())
        self.assertEqual(Emprendimiento.objects.count() + Taller.objects.count() + Movimiento.objects.count(), 0)
