from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.chat.models import Mensaje
from apps.cuentas.models import Usuario

from . import servicios
from .models import Inscripcion, Taller

R = Usuario.Rol
E = Inscripcion.Estado


def usuario(email, rol=R.EMPRENDEDOR, nombre="Ana"):
    return Usuario.objects.create_user(email=email, password="ClaveSegura#2026", first_name=nombre, last_name="Ruiz", rol=rol)


def taller(**extra):
    datos = {"titulo": "Precios que sí dejan ganancia", "tema": "finanzas", "descripcion": "x", "lugar": "Sede",
             "inicio": timezone.now() + timedelta(days=3), "cupo": 2}
    datos.update(extra)
    return Taller.objects.create(**datos)


class TalleresTests(TestCase):
    def setUp(self):
        self.a, self.b, self.c = usuario("a@x.com", nombre="Ana"), usuario("b@x.com", nombre="Beto"), usuario("c@x.com", nombre="Caro")
        self.mentor = usuario("m@x.com", R.MENTOR, "Mónica")
        self.contador = usuario("con@x.com", R.CONTADOR)

    def test_cupo_y_lista_de_espera_con_promocion(self):
        t = taller(cupo=2)
        self.assertEqual(servicios.inscribir(self.a, t.pk).estado, E.INSCRITO)
        self.assertEqual(servicios.inscribir(self.b, t.pk).estado, E.INSCRITO)
        self.assertEqual(servicios.inscribir(self.c, t.pk).estado, E.ESPERA)
        self.assertEqual(t.cupos_libres, 0)
        promovido = servicios.cancelar(self.a, t.pk)
        self.assertEqual(promovido.usuario, self.c)
        self.assertEqual(Inscripcion.objects.get(taller=t, usuario=self.c).estado, E.INSCRITO)
        self.assertEqual(t.inscritos_count, 2)

    def test_no_doble_inscripcion_y_reinscribirse(self):
        t = taller()
        servicios.inscribir(self.a, t.pk)
        with self.assertRaises(servicios.ErrorTaller):
            servicios.inscribir(self.a, t.pk)
        servicios.cancelar(self.a, t.pk)
        self.assertEqual(servicios.inscribir(self.a, t.pk).estado, E.INSCRITO)

    def test_no_inscribir_en_cancelado_o_terminado(self):
        with self.assertRaises(servicios.ErrorTaller):
            servicios.inscribir(self.a, taller(cancelado=True).pk)
        with self.assertRaises(servicios.ErrorTaller):
            servicios.inscribir(self.a, taller(inicio=timezone.now() - timedelta(days=1)).pk)

    def test_asistencia_por_qr(self):
        t = taller(inicio=timezone.now() - timedelta(minutes=10), cupo=5)
        servicios.inscribir(self.a, t.pk)
        self.client.force_login(self.a)
        r = self.client.get(reverse("talleres:checkin", args=[t.slug, t.codigo]))
        self.assertContains(r, "quedó registrada")
        ins = Inscripcion.objects.get(taller=t, usuario=self.a)
        self.assertTrue(ins.asistio)
        self.assertEqual(ins.registro_asistencia, "qr")
        # llegó sin inscribirse: se inscribe en el momento si hay cupo
        self.client.force_login(self.b)
        self.client.get(reverse("talleres:checkin", args=[t.slug, t.codigo]))
        self.assertTrue(Inscripcion.objects.get(taller=t, usuario=self.b).asistio)

    def test_qr_codigo_invalido_o_fuera_de_horario(self):
        t = taller(inicio=timezone.now() - timedelta(minutes=10))
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse("talleres:checkin", args=[t.slug, "MALO"])).status_code, 400)
        futuro = taller(titulo="Otro", inicio=timezone.now() + timedelta(days=2))
        servicios.inscribir(self.a, futuro.pk)
        self.assertEqual(self.client.get(reverse("talleres:checkin", args=[futuro.slug, futuro.codigo])).status_code, 400)
        self.assertFalse(Inscripcion.objects.get(taller=futuro, usuario=self.a).asistio)

    def test_asistencia_manual_solo_gestores(self):
        t = taller()
        ins = servicios.inscribir(self.a, t.pk)
        url = reverse("talleres:marcar_asistencia", args=[ins.pk])
        self.client.force_login(self.b)
        self.assertEqual(self.client.post(url, {"asistio": "1"}).status_code, 403)
        self.client.force_login(self.contador)
        self.assertEqual(self.client.post(url, {"asistio": "1"}).status_code, 403)
        self.client.force_login(self.mentor)
        r = self.client.post(url, {"asistio": "1"})
        self.assertEqual(r.json(), {"asistio": True, "total": 1})

    def test_constancia_solo_si_asistio_y_termino(self):
        t = taller(inicio=timezone.now() - timedelta(days=1), duracion_min=120)
        Inscripcion.objects.create(taller=t, usuario=self.a, asistio=True)
        Inscripcion.objects.create(taller=t, usuario=self.b, asistio=False)
        self.client.force_login(self.a)
        r = self.client.get(reverse("talleres:constancia", args=[t.slug]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(reverse("talleres:constancia", args=[t.slug])).status_code, 404)

    def test_crear_taller_y_anunciar(self):
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse("talleres:crear")).status_code, 403)
        self.client.force_login(self.mentor)
        inicio = (timezone.localtime() + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("talleres:crear"), {
            "titulo": "Instagram para vender", "tema": "marketing", "descripcion": "Aprende", "modalidad": "virtual",
            "enlace_virtual": "https://meet.google.com/abc", "inicio": inicio, "duracion_min": 90, "cupo": 30,
            "facilitador": self.mentor.pk, "publicado": "on", "anunciar": "on"})
        t = Taller.objects.get()
        self.assertRedirects(r, reverse("talleres:detalle", args=[t.slug]))
        self.assertIn("Instagram para vender", Mensaje.objects.get().texto)

    def test_validaciones_del_formulario(self):
        self.client.force_login(self.mentor)
        inicio = (timezone.localtime() + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("talleres:crear"), {"titulo": "X", "tema": "otro", "descripcion": "x", "modalidad": "virtual",
                                                     "inicio": inicio, "duracion_min": 60, "cupo": 10})
        self.assertFalse(Taller.objects.exists())  # virtual sin enlace

    def test_enlace_virtual_solo_para_inscritos(self):
        t = taller(modalidad="virtual", enlace_virtual="https://meet.google.com/secreto")
        self.client.force_login(self.a)
        self.assertNotContains(self.client.get(reverse("talleres:detalle", args=[t.slug])), "secreto")
        servicios.inscribir(self.a, t.pk)
        self.assertContains(self.client.get(reverse("talleres:detalle", args=[t.slug])), "secreto")
        self.assertNotContains(self.client.get(reverse("talleres:publico_lista")), "secreto")

    def test_borrador_no_visible(self):
        t = taller(publicado=False)
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse("talleres:detalle", args=[t.slug])).status_code, 404)
        self.client.force_login(self.mentor)
        self.assertEqual(self.client.get(reverse("talleres:detalle", args=[t.slug])).status_code, 200)

    def test_paginas_publicas(self):
        t = taller()
        self.assertContains(self.client.get(reverse("talleres:publico_lista")), t.titulo)
        self.assertContains(self.client.get(t.get_absolute_url()), "Crear cuenta e inscribirme")
        self.assertContains(self.client.get(reverse("core:inicio")), t.titulo)

    def test_qr_y_exportar_para_gestores(self):
        t = taller()
        servicios.inscribir(self.a, t.pk)
        self.client.force_login(self.mentor)
        self.assertContains(self.client.get(reverse("talleres:qr", args=[t.slug])), "<svg")
        csv = self.client.get(reverse("talleres:exportar", args=[t.slug])).content.decode("utf-8-sig")
        self.assertIn("Ana Ruiz", csv)
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse("talleres:qr", args=[t.slug])).status_code, 403)
