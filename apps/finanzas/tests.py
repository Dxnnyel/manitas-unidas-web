import shutil
import tempfile
from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.cuentas.models import Usuario

from . import reportes
from .models import Movimiento, Tercero, activos

R = Usuario.Rol
TMP = tempfile.mkdtemp()


def usuario(email, rol, nombre="Ana"):
    return Usuario.objects.create_user(email=email, password="ClaveSegura#2026", first_name=nombre, last_name="Ruiz", rol=rol)


def mov(tipo, monto, categoria=None, **extra):
    return Movimiento.objects.create(tipo=tipo, monto=monto, concepto=extra.pop("concepto", "Prueba"),
                                     categoria=categoria or ("donacion" if tipo == "ingreso" else "materiales"), **extra)


@override_settings(PRIVADO_ROOT=TMP + "/privado", MEDIA_ROOT=TMP + "/media")
class FinanzasTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.contador = usuario("c@x.com", R.CONTADOR, "Carla")
        self.director = usuario("d@x.com", R.DIRECTOR)
        self.mentor = usuario("m@x.com", R.MENTOR)
        self.emp = usuario("e@x.com", R.EMPRENDEDOR)

    def test_solo_director_y_contador(self):
        for u, codigo in ((self.contador, 200), (self.director, 200), (self.mentor, 403), (self.emp, 403)):
            self.client.force_login(u)
            self.assertEqual(self.client.get(reverse("finanzas:tablero")).status_code, codigo, u.rol)
            self.assertEqual(self.client.get(reverse("finanzas:reporte", args=["pdf"])).status_code, codigo, u.rol)

    def test_consecutivos_independientes(self):
        a, b, c = mov("ingreso", 100), mov("ingreso", 200), mov("egreso", 50)
        self.assertEqual((a.numero, b.numero, c.numero), ("ING-00001", "ING-00002", "EGR-00001"))

    def test_totales_ignoran_anulados(self):
        mov("ingreso", 1_000_000)
        mov("egreso", 300_000)
        mov("ingreso", 999, anulado=True)
        self.assertEqual(reportes.totales(activos()), {"ingresos": 1_000_000, "egresos": 300_000, "balance": 700_000})

    def test_registrar_ingreso_con_tercero_nuevo_y_soporte(self):
        self.client.force_login(self.contador)
        r = self.client.post(reverse("finanzas:crear", args=["ingreso"]), {
            "fecha": "2026-11-10", "categoria": "donacion", "concepto": "Donación navidad", "monto": "500000",
            "metodo": "transferencia", "tercero_nuevo": "Ferretería El Sol",
            "soporte": SimpleUploadedFile("recibo.pdf", b"%PDF-1.4 prueba", content_type="application/pdf")})
        m = Movimiento.objects.get()
        self.assertRedirects(r, reverse("finanzas:detalle", args=[m.pk]))
        self.assertEqual((m.tipo, m.registrado_por, m.tercero.nombre), ("ingreso", self.contador, "Ferretería El Sol"))
        # el soporte NO queda en /media sino en la carpeta privada
        self.assertTrue(m.soporte.path.startswith(TMP + "/privado"))
        self.assertEqual(b"".join(self.client.get(reverse("finanzas:soporte", args=[m.pk])).streaming_content), b"%PDF-1.4 prueba")
        self.client.force_login(self.mentor)
        self.assertEqual(self.client.get(reverse("finanzas:soporte", args=[m.pk])).status_code, 403)

    def test_categoria_debe_corresponder_al_tipo(self):
        self.client.force_login(self.contador)
        self.client.post(reverse("finanzas:crear", args=["egreso"]), {
            "fecha": "2026-11-10", "categoria": "donacion", "concepto": "X", "monto": "10", "metodo": "efectivo"})
        self.assertFalse(Movimiento.objects.exists())

    def test_soporte_con_extension_no_permitida(self):
        self.client.force_login(self.contador)
        self.client.post(reverse("finanzas:crear", args=["egreso"]), {
            "fecha": "2026-11-10", "categoria": "materiales", "concepto": "X", "monto": "10", "metodo": "efectivo",
            "soporte": SimpleUploadedFile("virus.exe", b"MZ")})
        self.assertFalse(Movimiento.objects.exists())

    def test_anular_y_no_editar(self):
        m = mov("egreso", 5000)
        self.client.force_login(self.contador)
        self.client.post(reverse("finanzas:anular", args=[m.pk]), {"motivo": "x"})  # motivo muy corto
        m.refresh_from_db()
        self.assertFalse(m.anulado)
        self.client.post(reverse("finanzas:anular", args=[m.pk]), {"motivo": "Valor mal digitado"})
        m.refresh_from_db()
        self.assertTrue(m.anulado)
        self.assertEqual(m.anulado_por, self.contador)
        r = self.client.get(reverse("finanzas:editar", args=[m.pk]))
        self.assertRedirects(r, reverse("finanzas:detalle", args=[m.pk]))
        self.assertTrue(Movimiento.objects.filter(pk=m.pk).exists())  # nunca se borra

    def test_filtros(self):
        t = Tercero.objects.create(nombre="Aliado Uno")
        mov("ingreso", 100, tercero=t, fecha=date(2026, 1, 5))
        mov("ingreso", 200, fecha=date(2026, 6, 5))
        mov("egreso", 50, fecha=date(2026, 6, 6))
        self.client.force_login(self.contador)
        r = self.client.get(reverse("finanzas:movimientos"), {"tipo": "ingreso", "desde": "2026-06-01"})
        self.assertEqual(r.context["tot"]["ingresos"], 200)
        r = self.client.get(reverse("finanzas:movimientos"), {"tercero": t.pk})
        self.assertEqual(r.context["pagina"].paginator.count, 1)

    def test_serie_mensual_tiene_12_meses_y_escala_redonda(self):
        hoy = timezone.localdate()
        mov("ingreso", 3_200_000, fecha=hoy)
        serie, ejes = reportes.serie_mensual(activos())
        self.assertEqual(len(serie), 12)
        self.assertEqual(serie[-1]["ingresos"], 3_200_000)
        self.assertEqual(ejes[-1]["valor"], 0)
        self.assertGreaterEqual(ejes[0]["valor"], 3_200_000)
        self.assertLessEqual(serie[-1]["alto_ing"], 100)

    def test_reportes_pdf_y_excel(self):
        hoy = timezone.localdate()
        t = Tercero.objects.create(nombre="Aliado Uno")
        mov("ingreso", 800_000, tercero=t, fecha=hoy)
        mov("egreso", 200_000, categoria="formacion", fecha=hoy)
        self.client.force_login(self.contador)
        pdf = self.client.get(reverse("finanzas:reporte", args=["pdf"]), {"periodo": "mes"})
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        x = self.client.get(reverse("finanzas:reporte", args=["xlsx"]), {"periodo": "anio"})
        wb = load_workbook(BytesIO(x.content))
        self.assertEqual(wb.sheetnames, ["Resumen", "Movimientos"])
        self.assertEqual(wb["Resumen"]["B5"].value, 800_000)
        self.assertEqual(wb["Movimientos"].max_row, 3)

    def test_constancia_solo_para_donaciones(self):
        d = mov("ingreso", 100_000, "donacion")
        e = mov("ingreso", 100_000, "evento")
        self.client.force_login(self.contador)
        self.assertTrue(self.client.get(reverse("finanzas:constancia", args=[d.pk])).content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(reverse("finanzas:constancia", args=[e.pk])).status_code, 404)

    def test_filtro_cop(self):
        from .templatetags.finanzas_extras import cop
        self.assertEqual(cop(1234567), "$1.234.567")
        self.assertEqual(cop(-5000), "−$5.000")
