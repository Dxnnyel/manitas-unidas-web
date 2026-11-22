from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.cuentas.models import Usuario

from .models import Emprendimiento, Producto

R = Usuario.Rol


def usuario(email, rol):
    return Usuario.objects.create_user(email=email, password="ClaveSegura#2026", first_name="Ana", last_name="Ruiz", rol=rol)


def imagen_prueba(ancho=3000, alto=2000):
    buf = BytesIO()
    Image.new("RGB", (ancho, alto), "orange").save(buf, "PNG")
    return SimpleUploadedFile("foto.png", buf.getvalue(), content_type="image/png")


DATOS = {"nombre": "Sabores Ricos", "categoria": "gastronomia", "etapa": "inicio", "descripcion": "Comida típica",
         "municipio": "Montería", "whatsapp": "300 123 4567", "publicado": "on"}


@override_settings(MEDIA_ROOT="/tmp/fmu_test_media")
class EmprendimientoTests(TestCase):
    def setUp(self):
        self.emp_user = usuario("emp@x.com", R.EMPRENDEDOR)
        self.otro = usuario("otro@x.com", R.EMPRENDEDOR)
        self.mentor = usuario("men@x.com", R.MENTOR)
        self.contador = usuario("con@x.com", R.CONTADOR)

    def crear_emp(self, dueno=None, **extra):
        return Emprendimiento.objects.create(dueno=dueno or self.emp_user, nombre="Sabores", categoria="gastronomia", descripcion="x", **extra)

    def test_emprendedor_registra_su_emprendimiento(self):
        self.client.force_login(self.emp_user)
        r = self.client.post(reverse("emprendimientos:crear"), {**DATOS, "logo": imagen_prueba()})
        emp = Emprendimiento.objects.get()
        self.assertRedirects(r, reverse("emprendimientos:detalle", args=[emp.pk]))
        self.assertEqual(emp.dueno, self.emp_user)
        self.assertEqual(emp.whatsapp, "3001234567")
        self.assertEqual(emp.whatsapp_internacional, "573001234567")
        self.assertEqual(emp.slug, "sabores-ricos")
        with Image.open(emp.logo.path) as im:  # la imagen se redujo
            self.assertLessEqual(max(im.size), 500)

    def test_slug_unico(self):
        a = self.crear_emp()
        b = self.crear_emp(dueno=self.otro)
        self.assertNotEqual(a.slug, b.slug)

    def test_menu_redirige_a_crear_si_no_tiene(self):
        self.client.force_login(self.emp_user)
        self.assertRedirects(self.client.get(reverse("emprendimientos:mios")), reverse("emprendimientos:crear"))

    def test_otro_emprendedor_no_puede_ver_ni_editar(self):
        emp = self.crear_emp()
        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(reverse("emprendimientos:detalle", args=[emp.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("emprendimientos:editar", args=[emp.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("emprendimientos:producto_crear", args=[emp.pk]), {"nombre": "x", "precio": 1}).status_code, 403)

    def test_mentor_puede_editar_contador_solo_ver(self):
        emp = self.crear_emp()
        self.client.force_login(self.mentor)
        self.assertEqual(self.client.get(reverse("emprendimientos:editar", args=[emp.pk])).status_code, 200)
        self.client.force_login(self.contador)
        self.assertEqual(self.client.get(reverse("emprendimientos:detalle", args=[emp.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("emprendimientos:editar", args=[emp.pk])).status_code, 403)

    def test_crud_producto(self):
        emp = self.crear_emp()
        self.client.force_login(self.emp_user)
        self.client.post(reverse("emprendimientos:producto_crear", args=[emp.pk]), {"nombre": "Bollo", "precio": "5000", "disponible": "on"})
        p = Producto.objects.get()
        self.client.post(reverse("emprendimientos:producto_editar", args=[p.pk]), {"nombre": "Bollo x3", "precio": "6000"})
        p.refresh_from_db()
        self.assertEqual((p.nombre, p.precio, p.disponible), ("Bollo x3", 6000, False))
        self.client.post(reverse("emprendimientos:producto_eliminar", args=[p.pk]))
        self.assertFalse(Producto.objects.exists())

    def test_precio_negativo_no_se_acepta(self):
        emp = self.crear_emp()
        self.client.force_login(self.emp_user)
        self.client.post(reverse("emprendimientos:producto_crear", args=[emp.pk]), {"nombre": "X", "precio": "-5"})
        self.assertFalse(Producto.objects.exists())

    def test_directorio_e_informes_solo_equipo(self):
        emp = self.crear_emp()
        Producto.objects.create(emprendimiento=emp, nombre="Caro", precio=90000)
        Producto.objects.create(emprendimiento=emp, nombre="Barato", precio=2000)
        self.client.force_login(self.emp_user)
        for n in ("directorio", "informe_pdf", "exportar_csv"):
            self.assertEqual(self.client.get(reverse(f"emprendimientos:{n}")).status_code, 403)
        self.client.force_login(self.contador)
        r = self.client.get(reverse("emprendimientos:informe_pdf"))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        csv = self.client.get(reverse("emprendimientos:exportar_csv")).content.decode("utf-8-sig")
        self.assertIn("Sabores", csv)
        self.assertIn("46000", csv)  # promedio

    def test_vitrina_muestra_solo_publicados(self):
        self.crear_emp(publicado=True)
        oculto = Emprendimiento.objects.create(dueno=self.otro, nombre="Secreto", categoria="otro", descripcion="x", publicado=False)
        r = self.client.get(reverse("emprendimientos:vitrina"))
        self.assertContains(r, "Sabores")
        self.assertNotContains(r, "Secreto")
        self.assertEqual(self.client.get(oculto.get_absolute_url()).status_code, 403)

    def test_vitrina_no_muestra_productos_agotados(self):
        emp = self.crear_emp(publicado=True)
        Producto.objects.create(emprendimiento=emp, nombre="Visible", precio=1000)
        Producto.objects.create(emprendimiento=emp, nombre="Agotado", precio=1000, disponible=False)
        r = self.client.get(emp.get_absolute_url())
        self.assertContains(r, "Visible")
        self.assertNotContains(r, "Agotado")
