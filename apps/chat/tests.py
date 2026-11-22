from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from apps.cuentas.models import Usuario
from config.asgi import application

from . import servicios
from .models import Conversacion, Mensaje, conversaciones_de, total_no_leidos

R = Usuario.Rol


def usuario(email, rol=R.EMPRENDEDOR, nombre="Ana"):
    return Usuario.objects.create_user(email=email, password="ClaveSegura#2026", first_name=nombre, last_name="Ruiz", rol=rol)


class ChatTests(TestCase):
    def setUp(self):
        self.ana = usuario("ana@x.com", nombre="Ana")
        self.beto = usuario("beto@x.com", nombre="Beto")
        self.caro = usuario("caro@x.com", nombre="Caro")
        self.mentor = usuario("men@x.com", R.MENTOR, "Mentor")

    def test_comunidad_visible_para_todos(self):
        self.client.force_login(self.ana)
        r = self.client.get(reverse("chat:inicio"), follow=True)
        self.assertContains(r, "Comunidad Manitas Unidas")

    def test_directa_es_unica_y_privada(self):
        c1, nueva = Conversacion.directa_entre(self.ana, self.beto)
        c2, nueva2 = Conversacion.directa_entre(self.beto, self.ana)
        self.assertTrue(nueva)
        self.assertFalse(nueva2)
        self.assertEqual(c1, c2)
        self.client.force_login(self.caro)
        self.assertEqual(self.client.get(reverse("chat:conversacion", args=[c1.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("chat:mensajes", args=[c1.pk])).status_code, 403)
        r = self.client.post(reverse("chat:enviar", args=[c1.pk]), {"texto": "hola"}, headers={"x-requested-with": "fetch"})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Mensaje.objects.exists())

    def test_historial_se_guarda_y_no_leidos(self):
        conv, _ = Conversacion.directa_entre(self.ana, self.beto)
        self.client.force_login(self.ana)
        self.client.post(reverse("chat:enviar", args=[conv.pk]), {"texto": "Hola Beto 👋"})
        self.client.post(reverse("chat:enviar", args=[conv.pk]), {"texto": "¿Cómo vas?"})
        self.assertEqual(Mensaje.objects.filter(conversacion=conv).count(), 2)
        self.assertEqual(total_no_leidos(self.beto), 2)
        self.assertEqual(total_no_leidos(self.ana), 0)
        self.client.force_login(self.beto)
        r = self.client.get(reverse("chat:conversacion", args=[conv.pk]))
        self.assertContains(r, "¿Cómo vas?")
        self.assertEqual(total_no_leidos(self.beto), 0)

    def test_no_leidos_por_conversacion(self):
        conversaciones_de(self.beto)  # Beto entra a la plataforma (se une a la comunidad)
        conv, _ = Conversacion.directa_entre(self.ana, self.beto)
        servicios.enviar_mensaje(self.ana, conv.pk, "uno")
        servicios.enviar_mensaje(self.ana, Conversacion.comunidad().pk, "para todos")
        datos = {c.pk: c.no_leidos for c in conversaciones_de(self.beto)}
        self.assertEqual(datos[conv.pk], 1)
        self.assertEqual(datos[Conversacion.comunidad().pk], 1)

    def test_validaciones(self):
        conv = Conversacion.comunidad()
        with self.assertRaises(servicios.ErrorChat):
            servicios.enviar_mensaje(self.ana, conv.pk, "   ")
        with self.assertRaises(servicios.ErrorChat):
            servicios.enviar_mensaje(self.ana, conv.pk, "x" * 2001)
        for i in range(servicios.MAX_MENSAJES_10S):
            servicios.enviar_mensaje(self.ana, conv.pk, f"m{i}")
        with self.assertRaises(servicios.ErrorChat):
            servicios.enviar_mensaje(self.ana, conv.pk, "spam")

    def test_eliminar_propio_y_moderacion(self):
        conv = Conversacion.comunidad()
        m1 = servicios.enviar_mensaje(self.ana, conv.pk, "mío")
        m2 = servicios.enviar_mensaje(self.beto, conv.pk, "de Beto")
        with self.assertRaises(servicios.ErrorChat):
            servicios.eliminar_mensaje(self.ana, m2.pk)  # no puede borrar el de otro
        servicios.eliminar_mensaje(self.ana, m1.pk)
        servicios.eliminar_mensaje(self.mentor, m2.pk)  # el equipo modera
        m1.refresh_from_db(); m2.refresh_from_db()
        self.assertTrue(m1.eliminado and m2.eliminado)
        self.assertFalse(m1.como_dict()["moderado"])
        self.assertTrue(m2.como_dict()["moderado"])
        self.assertEqual(m2.como_dict()["texto"], "")

    def test_texto_no_se_interpreta_como_html(self):
        conv = Conversacion.comunidad()
        servicios.enviar_mensaje(self.ana, conv.pk, "<script>alert(1)</script>")
        self.client.force_login(self.beto)
        r = self.client.get(reverse("chat:conversacion", args=[conv.pk]))
        self.assertNotContains(r, "<script>alert(1)</script>")

    def test_grupos_solo_equipo(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get(reverse("chat:grupo_crear")).status_code, 403)
        self.client.force_login(self.mentor)
        self.client.post(reverse("chat:grupo_crear"), {"nombre": "Taller finanzas", "participantes": [self.ana.pk, self.beto.pk]})
        g = Conversacion.objects.get(tipo="grupo")
        self.assertEqual(set(g.participantes.all()), {self.ana, self.beto, self.mentor})
        self.assertFalse(g.es_participante(self.caro))

    def test_buscar_personas(self):
        self.client.force_login(self.ana)
        datos = self.client.get(reverse("chat:personas"), {"q": "Bet"}).json()["personas"]
        self.assertEqual([p["nombre"] for p in datos], ["Beto Ruiz"])


class WebSocketTests(TransactionTestCase):
    """Cada prueba corre todo su flujo en un solo ciclo async (así lo exige el comunicador de Channels)."""

    def setUp(self):
        self.ana = usuario("ana@x.com", nombre="Ana")
        self.beto = usuario("beto@x.com", nombre="Beto")
        self.caro = usuario("caro@x.com", nombre="Caro")

    def cookie(self, user):
        c = Client()  # un cliente por persona: si no, cada login borra la sesión anterior
        c.force_login(user)
        return f"sessionid={c.cookies['sessionid'].value}".encode()

    @staticmethod
    def comunicador(cookie=None):
        h = [(b"host", b"localhost"), (b"origin", b"http://localhost")]
        if cookie:
            h.append((b"cookie", cookie))
        return WebsocketCommunicator(application, "/ws/app/", headers=h)

    def test_anonimo_rechazado(self):
        async def flujo():
            com = self.comunicador()
            ok, _ = await com.connect()
            return ok
        self.assertFalse(async_to_sync(flujo)())

    def test_mensaje_directo_llega_en_vivo_solo_al_destinatario(self):
        conv, _ = Conversacion.directa_entre(self.ana, self.beto)
        cookies = [self.cookie(u) for u in (self.ana, self.beto, self.caro)]

        async def flujo():
            ana, beto, caro = (self.comunicador(c) for c in cookies)
            for w in (ana, beto, caro):
                ok, _ = await w.connect()
                assert ok
            await ana.send_json_to({"accion": "enviar", "conversacion": conv.pk, "texto": "Hola en vivo"})
            recibido = await beto.receive_json_from(timeout=3)
            nada_para_caro = await caro.receive_nothing(timeout=0.5)
            for w in (ana, beto, caro):
                await w.disconnect()
            return recibido, nada_para_caro

        recibido, nada_para_caro = async_to_sync(flujo)()
        self.assertEqual(recibido["tipo"], "mensaje")
        self.assertEqual(recibido["mensaje"]["texto"], "Hola en vivo")
        self.assertFalse(recibido["propio"])
        self.assertTrue(nada_para_caro)
        self.assertEqual(Mensaje.objects.get().texto, "Hola en vivo")

    def test_no_puede_escribir_en_conversacion_ajena(self):
        conv, _ = Conversacion.directa_entre(self.ana, self.beto)
        cookie = self.cookie(self.caro)

        async def flujo():
            caro = self.comunicador(cookie)
            await caro.connect()
            await caro.send_json_to({"accion": "enviar", "conversacion": conv.pk, "texto": "intruso"})
            r = await caro.receive_json_from(timeout=3)
            await caro.disconnect()
            return r

        self.assertEqual(async_to_sync(flujo)()["tipo"], "error")
        self.assertFalse(Mensaje.objects.exists())
