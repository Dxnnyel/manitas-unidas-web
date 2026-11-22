"""QR de asistencia (SVG) y constancia de participación (PDF)."""
from io import BytesIO

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

NARANJA = colors.HexColor("#F07F22")
VERDE = colors.HexColor("#1E4A16")
GRIS = colors.HexColor("#5B6657")

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def qr_svg(texto):
    img = qrcode.make(texto, image_factory=qrcode.image.svg.SvgPathImage, box_size=12, border=2)
    buf = BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


def fecha_larga(dt):
    d = timezone.localtime(dt)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def constancia_pdf(inscripcion):
    t, u = inscripcion.taller, inscripcion.usuario
    buf = BytesIO()
    W, H = landscape(letter)
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"Constancia - {t.titulo}")
    c.setAuthor(settings.FUNDACION["nombre"])

    # Marco y franjas de color
    c.setFillColor(colors.HexColor("#FFF8F0")); c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(NARANJA); c.rect(0, H - 0.6 * cm, W, 0.6 * cm, fill=1, stroke=0)
    c.setFillColor(VERDE); c.rect(0, 0, W, 0.6 * cm, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#F2DCC8")); c.setLineWidth(2)
    c.roundRect(1.2 * cm, 1.2 * cm, W - 2.4 * cm, H - 2.4 * cm, 18, stroke=1, fill=0)
    # Círculos decorativos (como el logo)
    for i, (x, y, r, col) in enumerate([(2.6, H / cm - 2.6, .45, NARANJA), (3.6, H / cm - 2.2, .3, VERDE), (W / cm - 2.6, 2.6, .45, VERDE), (W / cm - 3.6, 2.2, .3, NARANJA)]):
        c.setFillColor(col); c.circle(x * cm, y * cm, r * cm, fill=1, stroke=0)

    logo = settings.BASE_DIR / "apps/core/static/core/img/logo.jpg"
    c.drawImage(str(logo), W / 2 - 1.6 * cm, H - 5.4 * cm, width=3.2 * cm, height=3.2 * cm, mask="auto")

    c.setFillColor(GRIS); c.setFont("Helvetica", 12)
    c.drawCentredString(W / 2, H - 6.3 * cm, "LA FUNDACIÓN MANITAS UNIDAS HACE CONSTAR QUE")
    c.setFillColor(VERDE); c.setFont("Helvetica-Bold", 30)
    c.drawCentredString(W / 2, H - 7.8 * cm, (u.get_full_name() or u.email)[:48])
    c.setStrokeColor(NARANJA); c.setLineWidth(1.5)
    c.line(W / 2 - 7 * cm, H - 8.3 * cm, W / 2 + 7 * cm, H - 8.3 * cm)

    c.setFillColor(GRIS); c.setFont("Helvetica", 13)
    c.drawCentredString(W / 2, H - 9.4 * cm, "participó en el taller")
    c.setFillColor(NARANJA); c.setFont("Helvetica-Bold", 20)
    c.drawCentredString(W / 2, H - 10.6 * cm, f"«{t.titulo[:70]}»")
    c.setFillColor(GRIS); c.setFont("Helvetica", 12)
    horas = t.duracion_min / 60
    dur = f"{horas:g} hora{'s' if horas != 1 else ''}" if t.duracion_min >= 60 else f"{t.duracion_min} minutos"
    c.drawCentredString(W / 2, H - 11.7 * cm, f"realizado el {fecha_larga(t.inicio)}, con una intensidad de {dur} ({t.get_modalidad_display().lower()}).")
    if t.facilitador:
        c.drawCentredString(W / 2, H - 12.5 * cm, f"Facilitado por {t.facilitador.get_full_name()}.")

    # Firma
    c.setStrokeColor(GRIS); c.setLineWidth(.8)
    c.line(W / 2 - 4 * cm, 7.2 * cm, W / 2 + 4 * cm, 7.2 * cm)
    c.setFillColor(GRIS); c.setFont("Helvetica", 9.5)
    c.drawCentredString(W / 2, 6.7 * cm, "Dirección · Fundación Manitas Unidas")
    c.setFont("Helvetica-Oblique", 11)
    c.drawCentredString(W / 2, 4.8 * cm, "“Con educación, propósito y acción, todo emprendedor puede transformar su vida y su comunidad.”")
    c.setFont("Helvetica", 8.5)
    c.drawString(1.8 * cm, 1.7 * cm, f"{settings.FUNDACION['nombre']} · NIT 900352607-5 · {settings.FUNDACION['ciudad']}")
    c.drawRightString(W - 1.8 * cm, 1.7 * cm, f"Código de verificación: {t.codigo}-{inscripcion.pk:05d} · Expedida el {fecha_larga(timezone.now())}")
    c.showPage()
    c.save()
    return buf.getvalue()
