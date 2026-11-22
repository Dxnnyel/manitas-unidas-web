from datetime import timedelta
from unittest import mock

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.cuentas.models import Usuario
from config.asgi import application

from . import proveedores, servicios
from .models import SolicitudVideollamada as S

R = Usuario.Rol


def usuario(email, rol=R.EMPRENDEDOR, nombre="Ana", **extra):
    return Usuario.objects.create_user(email=email, password="ClaveSegura#2026", first_name=nombre, last_name="Ruiz", rol=rol, **extra)


@override_settings(VIDEO_PROVEEDOR="jitsi", JITSI_DOMINIO="video.ejemplo.org")
class VideollamadaTests(TestCase):
    def setUp(self):
        self.emp = usuario("emp@x.com")
        self.otro = usuario("otro@x.com", nombre="Otro")
        self.m1 = usuario("m1@x.com", R.MENTOR, "Mónica", disponible=True)
        self.m2 = usuario("m2@x.com", R.MENTOR, "Mario", disponible=True)

    def test_flujo_completo(self):
        self.client.force_login(self.emp)
        self.client.post(reverse("videollamadas:solicitar"), {"motivo": "finanzas", "descripcion": "Precios"})
        sol = S.objects.get()
        self.assertEqual(sol.estado, S.Estado.PENDIENTE)
        # el mentor acepta
        self.client.force_login(self.m1)
        r = self.client.post(reverse("videollamadas:aceptar", args=[sol.pk]))
        self.assertRedirects(r, reverse("videollamadas:sala", args=[sol.pk]), fetch_redirect_response=False)
        sol.refresh_from_db()
        self.assertEqual((sol.estado, sol.atendida_por), (S.Estado.ACEPTADA, self.m1))
        self.assertEqual(sol.url_sala, f"https://video.ejemplo.org/{sol.sala}")
        self.m1.refresh_from_db()
        self.assertFalse(self.m1.disponible)  # ocupado mientras atiende
        # ambos pueden entrar a la sala; un tercero no
        self.assertContains(self.client.get(reverse("videollamadas:sala", args=[sol.pk])), sol.sala)
        with self.settings(JITSI_MODO="pestana"):
            r = self.client.get(reverse("videollamadas:sala", args=[sol.pk]))
            self.assertContains(r, "Entrar a la videollamada")  # pestaña aparte: sin el corte de 5 min de meet.jit.si
            self.assertContains(r, "config.prejoinPageEnabled=false")
        with self.settings(JITSI_MODO="incrustado"):
            self.assertContains(self.client.get(reverse("videollamadas:sala", args=[sol.pk])), 'id="marcoVideo"')
        self.client.force_login(self.emp)
        self.assertEqual(self.client.get(reverse("videollamadas:sala", args=[sol.pk])).status_code, 200)
        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(reverse("videollamadas:sala", args=[sol.pk])).status_code, 403)
        self.client.force_login(self.m2)
        self.assertEqual(self.client.get(reverse("videollamadas:sala", args=[sol.pk])).status_code, 403)
        # finaliza con notas y vuelve a quedar disponible
        self.client.force_login(self.m1)
        self.client.post(reverse("videollamadas:finalizar", args=[sol.pk]), {"notas": "Revisar costos"})
        sol.refresh_from_db(); self.m1.refresh_from_db()
        self.assertEqual(sol.estado, S.Estado.FINALIZADA)
        self.assertEqual(sol.notas, "Revisar costos")
        self.assertTrue(self.m1.disponible)
        # el emprendedor califica
        self.client.force_login(self.emp)
        self.client.post(reverse("videollamadas:calificar", args=[sol.pk]), {"calificacion": 5, "comentario": "¡Gracias!"})
        sol.refresh_from_db()
        self.assertEqual(sol.calificacion, 5)

    def test_solo_el_primero_se_queda_con_la_llamada(self):
        sol = servicios.solicitar(self.emp, "ventas")
        servicios.aceptar(self.m1, sol.pk)
        with self.assertRaisesMessage(servicios.ErrorVideo, "ya está atendiendo"):
            servicios.aceptar(self.m2, sol.pk)
        self.client.force_login(self.m2)
        r = self.client.post(reverse("videollamadas:aceptar", args=[sol.pk]), headers={"x-requested-with": "fetch"})
        self.assertEqual(r.status_code, 409)

    def test_una_solicitud_activa_a_la_vez(self):
        servicios.solicitar(self.emp, "ventas")
        with self.assertRaises(servicios.ErrorVideo):
            servicios.solicitar(self.emp, "otro")

    def test_equipo_no_solicita_y_emprendedor_no_acepta(self):
        with self.assertRaises(servicios.ErrorVideo):
            servicios.solicitar(self.m1, "ventas")
        sol = servicios.solicitar(self.emp, "ventas")
        with self.assertRaises(servicios.ErrorVideo):
            servicios.aceptar(self.otro, sol.pk)

    def test_cancelar(self):
        sol = servicios.solicitar(self.emp, "ventas")
        with self.assertRaises(servicios.ErrorVideo):
            servicios.cancelar(self.otro, sol.pk)
        servicios.cancelar(self.emp, sol.pk)
        sol.refresh_from_db()
        self.assertEqual(sol.estado, S.Estado.CANCELADA)
        with self.assertRaises(servicios.ErrorVideo):
            servicios.aceptar(self.m1, sol.pk)

    def test_vencen_a_los_30_minutos(self):
        sol = servicios.solicitar(self.emp, "ventas")
        S.objects.filter(pk=sol.pk).update(creada=timezone.now() - timedelta(minutes=31))
        with self.assertRaises(servicios.ErrorVideo):
            servicios.aceptar(self.m1, sol.pk)
        sol.refresh_from_db()
        self.assertEqual(sol.estado, S.Estado.EXPIRADA)

    def test_salas_con_nombre_impredecible(self):
        a = servicios.solicitar(self.emp, "ventas")
        b = servicios.solicitar(self.otro, "ventas")
        self.assertNotEqual(a.sala, b.sala)
        self.assertGreaterEqual(len(a.sala), 14)

    def test_bandeja_y_contador_para_equipo(self):
        servicios.solicitar(self.emp, "marketing", "Instagram")
        self.client.force_login(self.m1)
        r = self.client.get(reverse("videollamadas:inicio"))
        self.assertContains(r, "Esperando atención")
        self.assertContains(r, "Instagram")
        self.assertEqual(r.context["video_pendientes"], 1)

    def test_notas_no_visibles_para_emprendedor(self):
        sol = servicios.solicitar(self.emp, "ventas")
        servicios.aceptar(self.m1, sol.pk)
        S.objects.filter(pk=sol.pk).update(notas="NOTA-PRIVADA")
        self.client.force_login(self.emp)
        self.assertNotContains(self.client.get(reverse("videollamadas:sala", args=[sol.pk])), "NOTA-PRIVADA")
        self.assertEqual(self.client.post(reverse("videollamadas:notas", args=[sol.pk]), {"notas": "x"}).status_code, 403)

    @override_settings(VIDEO_PROVEEDOR="daily", DAILY_API_KEY="llave")
    def test_proveedor_daily(self):
        sol = servicios.solicitar(self.emp, "ventas")
        with mock.patch.object(proveedores, "_daily", side_effect=[{"url": "https://fmu.daily.co/sala"}, {"token": "TKN"}]) as llamada:
            servicios.aceptar(self.m1, sol.pk)
            sol.refresh_from_db()
            self.assertEqual((sol.proveedor, sol.url_sala), ("daily", "https://fmu.daily.co/sala"))
            datos = proveedores.datos_para_unirse(sol, self.emp)
        self.assertEqual(datos["url"], "https://fmu.daily.co/sala?t=TKN")
        self.assertEqual(llamada.call_args_list[0].args[1], "rooms")

    @override_settings(VIDEO_PROVEEDOR="daily", DAILY_API_KEY="")
    def test_si_falla_el_proveedor_la_solicitud_sigue_pendiente(self):
        sol = servicios.solicitar(self.emp, "ventas")
        with self.assertRaises(servicios.ErrorVideo):
            servicios.aceptar(self.m1, sol.pk)
        sol.refresh_from_db()
        self.assertEqual(sol.estado, S.Estado.PENDIENTE)


class AvisosEnVivoTests(TransactionTestCase):
    def cookie(self, user):
        c = Client(); c.force_login(user)
        return f"sessionid={c.cookies['sessionid'].value}".encode()

    @staticmethod
    def ws(cookie):
        return WebsocketCommunicator(application, "/ws/app/", headers=[(b"host", b"localhost"), (b"origin", b"http://localhost"), (b"cookie", cookie)])

    @override_settings(VIDEO_PROVEEDOR="jitsi")
    def test_equipo_recibe_solicitud_y_emprendedor_la_aceptacion(self):
        emp = usuario("emp@x.com")
        otro = usuario("otro@x.com")
        mentor = usuario("m@x.com", R.MENTOR, "Mónica", disponible=True)
        c_emp, c_otro, c_men = self.cookie(emp), self.cookie(otro), self.cookie(mentor)

        async def flujo():
            from channels.db import database_sync_to_async
            w_emp, w_otro, w_men = self.ws(c_emp), self.ws(c_otro), self.ws(c_men)
            for w in (w_emp, w_otro, w_men):
                assert (await w.connect())[0]
            sol = await database_sync_to_async(servicios.solicitar)(emp, "finanzas", "Ayuda")
            nueva = await w_men.receive_json_from(timeout=3)
            otro_nada = await w_otro.receive_nothing(timeout=0.4)
            await database_sync_to_async(servicios.aceptar)(mentor, sol.pk)
            aceptada = await w_emp.receive_json_from(timeout=3)
            for w in (w_emp, w_otro, w_men):
                await w.disconnect()
            return nueva, otro_nada, aceptada

        nueva, otro_nada, aceptada = async_to_sync(flujo)()
        self.assertEqual(nueva["tipo"], "video_nueva")
        self.assertEqual(nueva["datos"]["descripcion"], "Ayuda")
        self.assertTrue(otro_nada)  # otros emprendedores no se enteran
        self.assertEqual(aceptada["tipo"], "video_aceptada")
        self.assertEqual(aceptada["datos"]["atendida_por"], "Mónica Ruiz")

    @override_settings(VIDEO_PROVEEDOR="propio")
    def test_senales_webrtc_solo_entre_los_dos_participantes(self):
        """La videollamada propia: oferta/ICE viajan solo al otro participante; un tercero no puede escuchar ni enviar."""
        emp = usuario("emp@x.com")
        intruso = usuario("intruso@x.com")
        mentor = usuario("m@x.com", R.MENTOR, "Mónica", disponible=True)
        sol = servicios.solicitar(emp, "ventas", "Precios")
        servicios.aceptar(mentor, sol.pk)
        c_emp, c_int, c_men = self.cookie(emp), self.cookie(intruso), self.cookie(mentor)

        async def flujo():
            w_emp, w_int, w_men = self.ws(c_emp), self.ws(c_int), self.ws(c_men)
            for w in (w_emp, w_int, w_men):
                assert (await w.connect())[0]
            for w in (w_emp, w_men):           # descartar avisos previos (p. ej. disponibilidad)
                while not await w.receive_nothing(timeout=0.2):
                    await w.receive_json_from()
            await w_men.send_json_to({"accion": "rtc", "sol": sol.pk, "datos": {"tipo": "oferta", "gen": 1, "sdp": {"type": "offer", "sdp": "v=0"}}})
            llega = await w_emp.receive_json_from(timeout=3)
            intruso_no_oye = await w_int.receive_nothing(timeout=0.4)
            await w_int.send_json_to({"accion": "rtc", "sol": sol.pk, "datos": {"tipo": "hola"}})
            intruso_no_envia = await w_emp.receive_nothing(timeout=0.4) and await w_men.receive_nothing(timeout=0.1)
            for w in (w_emp, w_int, w_men):
                await w.disconnect()
            return llega, intruso_no_oye, intruso_no_envia

        llega, no_oye, no_envia = async_to_sync(flujo)()
        self.assertEqual(llega["tipo"], "rtc")
        self.assertEqual(llega["datos"]["de"], mentor.pk)
        self.assertEqual(llega["datos"]["senal"]["tipo"], "oferta")
        self.assertTrue(no_oye)
        self.assertTrue(no_envia)

    @override_settings(VIDEO_PROVEEDOR="propio")
    def test_sala_propia_dentro_de_la_plataforma(self):
        emp = usuario("emp2@x.com")
        mentor = usuario("m2@x.com", R.MENTOR, "Mónica", disponible=True)
        sol = servicios.solicitar(emp, "ventas", "")
        servicios.aceptar(mentor, sol.pk)
        c = Client(); c.force_login(emp)
        r = c.get(reverse("videollamadas:sala", args=[sol.pk]))
        self.assertContains(r, 'id="videoRemoto"')
        self.assertContains(r, "rtc.js")
        self.assertContains(r, "stun:")  # servidores ICE en los datos de la sala
