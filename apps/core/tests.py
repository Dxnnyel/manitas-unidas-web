from django.test import TestCase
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
