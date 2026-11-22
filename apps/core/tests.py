from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Preinscripcion


class PaginaPublicaTests(TestCase):
    def test_inicio_carga(self):
        r = self.client.get(reverse("core:inicio"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Manitas Unidas")

    def test_privacidad_carga(self):
        self.assertEqual(self.client.get(reverse("core:privacidad")).status_code, 200)

    def test_preinscripcion_valida_se_guarda(self):
        r = self.client.post(reverse("core:inicio"), {
            "nombre": "María Ruiz", "telefono": "300 123 4567", "etapa": "idea",
            "acepta_datos": "on",
        })
        self.assertEqual(r.status_code, 302)
        p = Preinscripcion.objects.get()
        self.assertEqual(p.telefono, "3001234567")

    def test_sin_consentimiento_no_se_guarda(self):
        r = self.client.post(reverse("core:inicio"), {
            "nombre": "María Ruiz", "telefono": "3001234567", "etapa": "idea",
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Preinscripcion.objects.count(), 0)


class CorreoBrevoTests(TestCase):
    """El correo sale por la API HTTPS de Brevo (Render gratis bloquea SMTP)."""

    @override_settings(EMAIL_BACKEND="apps.core.correo.BrevoBackend", BREVO_API_KEY="llave-prueba",
                       DEFAULT_FROM_EMAIL="Fundación Manitas Unidas <fmu@ejemplo.com>")
    def test_envia_por_api_https(self):
        import json
        from unittest import mock
        from django.core.mail import send_mail

        class Resp:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *a): return False

        with mock.patch("apps.core.correo.urllib.request.urlopen", return_value=Resp()) as abrir:
            n = send_mail("Crea tu contraseña", "Hola", None, ["Ana <ana@ejemplo.com>"])
        self.assertEqual(n, 1)
        peticion = abrir.call_args[0][0]
        self.assertEqual(peticion.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(peticion.get_header("Api-key"), "llave-prueba")
        datos = json.loads(peticion.data)
        self.assertEqual(datos["sender"], {"email": "fmu@ejemplo.com", "name": "Fundación Manitas Unidas"})
        self.assertEqual(datos["to"], [{"email": "ana@ejemplo.com", "name": "Ana"}])
        self.assertEqual(datos["subject"], "Crea tu contraseña")

    @override_settings(EMAIL_BACKEND="apps.core.correo.BrevoBackend", BREVO_API_KEY="mala")
    def test_error_de_brevo_no_tumba_con_fail_silently(self):
        import io, urllib.error
        from unittest import mock
        from django.core.mail import send_mail
        err = urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b'{"message":"Key not found"}'))
        with mock.patch("apps.core.correo.urllib.request.urlopen", side_effect=err):
            self.assertEqual(send_mail("x", "y", None, ["a@b.co"], fail_silently=True), 0)


@override_settings(ANTISPAM_ACTIVO=True)
class AntispamTests(TestCase):
    """Formularios públicos: trampa invisible, tiempo mínimo y límite por conexión."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _datos(self, **extra):
        import time
        from django.core import signing
        from apps.core.antispam import _SAL
        d = {"nombre": "Ana Ruiz", "telefono": "3001234567", "correo": "", "etapa": "idea", "tipo_negocio": "", "mensaje": "",
             "acepta_datos": "on", "sitio_web": "", "fmu_t": signing.dumps(int(time.time()) - 10, salt=_SAL)}
        d.update(extra)
        return d

    def test_persona_real_se_guarda(self):
        self.client.post(reverse("core:inicio"), self._datos())
        self.assertEqual(Preinscripcion.objects.count(), 1)

    def test_robot_que_llena_la_trampa_no_se_guarda_pero_ve_exito(self):
        r = self.client.post(reverse("core:inicio"), self._datos(sitio_web="http://spam.example"), follow=True)
        self.assertEqual(Preinscripcion.objects.count(), 0)
        self.assertContains(r, "Recibimos tu inscripci")

    def test_envio_demasiado_rapido_o_sin_ficha_no_se_guarda(self):
        import time
        from django.core import signing
        from apps.core.antispam import _SAL
        self.client.post(reverse("core:inicio"), self._datos(fmu_t=signing.dumps(int(time.time()), salt=_SAL)))
        self.client.post(reverse("core:inicio"), self._datos(fmu_t="inventada"))
        self.assertEqual(Preinscripcion.objects.count(), 0)

    def test_limite_de_5_por_hora_por_conexion(self):
        for i in range(7):
            self.client.post(reverse("core:inicio"), self._datos(nombre=f"Persona {i}"))
        self.assertEqual(Preinscripcion.objects.count(), 5)

    def test_formulario_lleva_la_trampa(self):
        r = self.client.get(reverse("core:inicio"))
        self.assertContains(r, 'name="sitio_web"')
        self.assertContains(r, 'name="fmu_t"')
