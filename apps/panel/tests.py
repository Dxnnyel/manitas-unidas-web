from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.cuentas.models import Usuario

R = Usuario.Rol


def usuario(email, rol):
    return Usuario.objects.create_user(email=email, password="ClaveSegura#2026", first_name="Ana", last_name="Ruiz", rol=rol)


class ImpactoTests(TestCase):
    def test_impacto_solo_director_y_mentor(self):
        for rol, codigo in ((R.DIRECTOR, 200), (R.MENTOR, 200), (R.CONTADOR, 403), (R.EMPRENDEDOR, 403)):
            self.client.force_login(usuario(f"{rol}@x.com", rol))
            self.assertEqual(self.client.get(reverse("panel:impacto")).status_code, codigo, rol)

    def test_impacto_con_datos_y_pdf(self):
        from django.core.management import call_command
        call_command("datos_demo", stdout=open("/dev/null", "w"))
        self.client.force_login(Usuario.objects.get(email="director@demo.fmu"))
        r = self.client.get(reverse("panel:impacto"))
        d = r.context["d"]
        self.assertEqual(d["emprendimientos"], 5)
        self.assertEqual(len(d["serie_emprendedores"]["puntos"]), 12)
        self.assertGreater(d["horas_formacion"], 0)
        self.assertContains(r, "Uso de los recursos")
        self.assertTrue(self.client.get(reverse("panel:impacto_pdf")).content.startswith(b"%PDF"))
        # el mentor no ve las finanzas
        self.client.force_login(Usuario.objects.get(email="mentora@demo.fmu"))
        self.assertNotContains(self.client.get(reverse("panel:impacto")), "Uso de los recursos")


class SeguridadTests(TestCase):
    def setUp(self):
        cache.clear()
        usuario("ana@x.com", R.EMPRENDEDOR)

    def test_bloqueo_por_intentos_fallidos(self):
        url = reverse("cuentas:login")
        for _ in range(5):
            self.client.post(url, {"username": "ana@x.com", "password": "mala"})
        r = self.client.post(url, {"username": "ana@x.com", "password": "ClaveSegura#2026"})
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, "Demasiados intentos", status_code=429)
        cache.clear()
        r = self.client.post(url, {"username": "ana@x.com", "password": "ClaveSegura#2026"})
        self.assertRedirects(r, reverse("panel:inicio"))

    def test_olvide_contrasena_desbloquea_y_llega_a_cuentas_invitadas(self):
        """Bloqueado por intentos → «olvidé contraseña» → llega el correo → nueva clave → entra sin esperar."""
        import re
        from django.core import mail
        invitado = Usuario.objects.create_user(email="invitada@x.com", first_name="Inés", rol=R.MENTOR)
        invitado.set_unusable_password(); invitado.save()
        url = reverse("cuentas:login")
        for _ in range(5):
            self.client.post(url, {"username": "Invitada@x.com", "password": "mala"})
        self.assertEqual(self.client.post(url, {"username": "invitada@x.com", "password": "x"}).status_code, 429)
        # Antes no llegaba nada porque la cuenta nunca había creado contraseña
        self.client.post(reverse("cuentas:recuperar"), {"email": "INVITADA@x.com"})
        self.assertEqual(len(mail.outbox), 1)
        enlace = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
        r = self.client.get(enlace, follow=True)
        self.client.post(r.redirect_chain[-1][0], {"new_password1": "NuevaClave#2026", "new_password2": "NuevaClave#2026"})
        r = self.client.post(url, {"username": "invitada@x.com", "password": "NuevaClave#2026"})
        self.assertRedirects(r, reverse("panel:inicio"))

    def test_olvide_contrasena_no_envia_a_cuentas_inactivas(self):
        from django.core import mail
        u = usuario("inactiva@x.com", R.EMPRENDEDOR); u.is_active = False; u.save()
        self.client.post(reverse("cuentas:recuperar"), {"email": "inactiva@x.com"})
        self.assertEqual(len(mail.outbox), 0)

    def test_salud(self):
        r = self.client.get(reverse("core:salud"))
        self.assertEqual(r.json()["estado"], "ok")

    def test_pagina_404_con_marca(self):
        r = self.client.get("/no-existe-esta-pagina/")
        self.assertEqual(r.status_code, 404)


class SeguridadNuevaTests(TestCase):
    """Aprobación de cuentas, dos pasos, sesiones cortas, CSP y auditoría."""

    def setUp(self):
        cache.clear()
        self.directora = usuario("dir@x.com", R.DIRECTOR)
        self.mentor = usuario("men@x.com", R.MENTOR)

    def _registrar(self, email="nuevo@x.com"):
        return self.client.post(reverse("cuentas:registro"), {
            "first_name": "Nuevo", "last_name": "Emprendedor", "email": email, "telefono": "3001112233",
            "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026", "acepta_datos": "on"})

    def test_registro_publico_queda_en_revision_y_la_directora_aprueba(self):
        from apps.chat.models import Conversacion
        from apps.chat import servicios as chat
        from apps.core.models import RegistroAuditoria
        self._registrar()
        nuevo = Usuario.objects.get(email="nuevo@x.com")
        self.assertFalse(nuevo.aprobado)
        self.assertContains(self.client.get(reverse("panel:inicio")), "Tu cuenta está en revisión")
        # No puede escribir en la comunidad, pero sí al equipo
        with self.assertRaises(chat.ErrorChat):
            chat.enviar_mensaje(nuevo, Conversacion.comunidad().pk, "hola a todos")
        conv, _ = Conversacion.directa_entre(nuevo, self.mentor)
        chat.enviar_mensaje(nuevo, conv.pk, "hola mentor")
        # La directora lo ve y lo aprueba
        self.client.force_login(self.directora)
        self.assertContains(self.client.get(reverse("panel:inicio")), "espera tu aprobación")
        self.client.post(reverse("panel:miembro_aprobar", args=[nuevo.pk]))
        nuevo.refresh_from_db()
        self.assertTrue(nuevo.aprobado)
        chat.enviar_mensaje(nuevo, Conversacion.comunidad().pk, "¡ya puedo!")
        self.assertTrue(RegistroAuditoria.objects.filter(accion="cuenta_aprobada", actor=self.directora).exists())

    def test_emprendimiento_sin_aprobar_no_sale_en_la_vitrina(self):
        from apps.emprendimientos.models import Emprendimiento
        self._registrar("vende@x.com")
        u = Usuario.objects.get(email="vende@x.com")
        e = Emprendimiento.objects.create(dueno=u, nombre="Arepas Doña Ana", categoria="gastronomia", municipio="Montería", publicado=True)
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("emprendimientos:vitrina")), "Arepas Doña Ana")
        self.assertIn(self.client.get(reverse("emprendimientos:vitrina_detalle", args=[e.slug])).status_code, (403, 404))
        u.aprobado = True; u.save()
        self.assertContains(self.client.get(reverse("emprendimientos:vitrina")), "Arepas Doña Ana")

    def test_dos_pasos_activar_e_ingresar_con_codigo(self):
        from apps.cuentas import dos_pasos
        self.client.force_login(self.directora)
        self.client.get(reverse("cuentas:dos_pasos"))
        secreto = self.client.session["dos_pasos_nuevo"]
        self.client.post(reverse("cuentas:dos_pasos"), {"accion": "activar", "codigo": dos_pasos.codigo_actual(secreto)})
        self.directora.refresh_from_db()
        self.assertTrue(self.directora.dos_pasos_activo)
        self.client.logout(); cache.clear()
        r = self.client.post(reverse("cuentas:login"), {"username": "dir@x.com", "password": "ClaveSegura#2026"})
        self.assertRedirects(r, reverse("cuentas:dos_pasos_verificar"))
        # Sin el código no entra a nada
        self.assertRedirects(self.client.get(reverse("finanzas:tablero")), reverse("cuentas:dos_pasos_verificar"))
        r = self.client.post(reverse("cuentas:dos_pasos_verificar"), {"codigo": "000000"})
        self.assertContains(r, "no es correcto")
        r = self.client.post(reverse("cuentas:dos_pasos_verificar"), {"codigo": dos_pasos.codigo_actual(secreto)})
        self.assertRedirects(r, reverse("panel:inicio"))
        self.assertEqual(self.client.get(reverse("finanzas:tablero")).status_code, 200)

    def test_dos_pasos_bloquea_tras_5_codigos_malos_y_no_reutiliza(self):
        from apps.cuentas import dos_pasos
        s = dos_pasos.generar_secreto()
        bueno = dos_pasos.codigo_actual(s)
        self.assertTrue(dos_pasos.verificar(1, s, bueno))
        self.assertFalse(dos_pasos.verificar(1, s, bueno))  # el mismo código no sirve dos veces
        for _ in range(5):
            dos_pasos.verificar(2, s, "111111")
        with self.assertRaises(dos_pasos.Bloqueado):
            dos_pasos.verificar(2, s, dos_pasos.codigo_actual(s))

    def test_sesion_corta_para_directora_y_larga_para_mentor(self):
        from django.conf import settings
        self.client.force_login(self.directora)
        self.client.get(reverse("panel:inicio"))
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESION_SENSIBLE_SEGUNDOS)
        self.client.force_login(self.mentor)
        self.client.get(reverse("panel:inicio"))
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def test_cabeceras_de_seguridad(self):
        r = self.client.get(reverse("core:inicio"))
        self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertIn("camera=(self)", r.headers["Permissions-Policy"])

    def test_plantillas_sin_javascript_en_linea(self):
        """La CSP bloquea scripts dentro del HTML: ninguna plantilla debe tenerlos."""
        import pathlib, re
        malos = []
        for p in pathlib.Path("apps").rglob("templates/**/*.html"):
            t = p.read_text(encoding="utf-8")
            if re.search(r"\son(click|change|input|submit|load|error|keyup|keydown)=", t) or re.search(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)", t):
                malos.append(str(p))
        self.assertEqual(malos, [])

    def test_auditoria_de_cambio_de_rol_y_solo_la_ve_la_directora(self):
        from apps.core.models import RegistroAuditoria
        self.client.force_login(self.directora)
        self.client.post(reverse("panel:miembro_editar", args=[self.mentor.pk]), {
            "first_name": "Ana", "last_name": "Ruiz", "email": "men@x.com", "telefono": "", "rol": R.CONTADOR, "is_active": "on"})
        reg = RegistroAuditoria.objects.get(accion="rol_cambiado")
        self.assertEqual(reg.detalle, "Mentor(a) → Contador(a)")
        self.assertContains(self.client.get(reverse("panel:auditoria")), "Mentor(a) → Contador(a)")
        self.client.force_login(self.mentor)
        self.assertEqual(self.client.get(reverse("panel:auditoria")).status_code, 403)
