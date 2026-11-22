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
