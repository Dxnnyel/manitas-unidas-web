"""Informe PDF de emprendimientos y productos (requisito original de la fundación)."""
from io import BytesIO

from django.conf import settings
from django.db.models import Avg, Count, Max, Min
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Emprendimiento, Producto

NARANJA = colors.HexColor("#F07F22")
VERDE = colors.HexColor("#1E4A16")
CREMA = colors.HexColor("#FFF8F0")
GRIS = colors.HexColor("#5B6657")


def pesos(valor):
    return "—" if valor is None else "$ " + f"{round(valor):,}".replace(",", ".")


def _tabla(datos, anchos, encabezado_color=VERDE):
    t = Table(datos, colWidths=anchos, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), encabezado_color),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CREMA]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E7DFD4")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def generar_pdf(emprendimientos, filtros=None):
    ids = list(emprendimientos.values_list("id", flat=True))
    emps = Emprendimiento.objects.filter(id__in=ids).select_related("dueno").annotate(
        n=Count("productos"), promedio=Avg("productos__precio"), maximo=Max("productos__precio"), minimo=Min("productos__precio"))
    prods = Producto.objects.filter(emprendimiento_id__in=ids).select_related("emprendimiento")
    general = prods.aggregate(promedio=Avg("precio"), maximo=Max("precio"), minimo=Min("precio"), total=Count("id"))

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title="Informe de emprendimientos", author=settings.FUNDACION["nombre"])
    st = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=st["Title"], textColor=VERDE, fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=st["Heading2"], textColor=NARANJA, fontSize=13, spaceBefore=14, spaceAfter=6)
    normal = ParagraphStyle("n", parent=st["Normal"], fontSize=9, textColor=GRIS)
    celda = ParagraphStyle("c", parent=st["Normal"], fontSize=8.5, leading=10)
    centro = ParagraphStyle("centro", parent=normal, alignment=TA_CENTER)

    logo = settings.BASE_DIR / "apps/core/static/core/img/logo.jpg"
    historia = [Image(str(logo), width=2.6 * cm, height=2.6 * cm), Spacer(1, 4),
                Paragraph("Informe de emprendimientos y productos", h1),
                Paragraph(f"{settings.FUNDACION['nombre']} · Generado el {timezone.localtime():%d/%m/%Y %I:%M %p}", centro)]
    if filtros and any(filtros.values()):
        txt = ", ".join(f"{k}: {v}" for k, v in filtros.items() if v)
        historia.append(Paragraph(f"Filtros aplicados — {txt}", centro))
    historia.append(Spacer(1, 12))

    # Resumen general
    resumen = [["Emprendimientos", "Productos", "Precio promedio", "Precio más alto", "Precio más bajo"],
               [str(len(ids)), str(general["total"]), pesos(general["promedio"]), pesos(general["maximo"]), pesos(general["minimo"])]]
    t = _tabla(resumen, [3.4 * cm] * 5, NARANJA)
    t.setStyle(TableStyle([("FONTSIZE", (0, 1), (-1, 1), 12), ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    historia.append(t)

    # Por categoría
    historia.append(Paragraph("Por categoría", h2))
    filas = [["Categoría", "Emprendimientos", "Productos", "Precio promedio"]]
    nombres = dict(Emprendimiento.Categoria.choices)
    for c in emps.values("categoria").annotate(ne=Count("id", distinct=True), np=Count("productos"), pr=Avg("productos__precio")).order_by("-ne"):
        filas.append([nombres.get(c["categoria"], c["categoria"]), c["ne"], c["np"], pesos(c["pr"])])
    historia.append(_tabla(filas, [6 * cm, 3.6 * cm, 3.4 * cm, 4 * cm]))

    # Productos más caros y más económicos
    for titulo, orden in (("Productos con el precio más alto", "-precio"), ("Productos más económicos", "precio")):
        historia.append(Paragraph(titulo, h2))
        filas = [["Producto", "Emprendimiento", "Precio"]]
        for p in prods.order_by(orden)[:5]:
            filas.append([Paragraph(p.nombre, celda), Paragraph(p.emprendimiento.nombre, celda), pesos(p.precio)])
        if len(filas) == 1:
            filas.append(["Sin productos registrados", "", ""])
        historia.append(_tabla(filas, [7.5 * cm, 6.5 * cm, 3 * cm]))

    # Detalle por emprendimiento
    historia.append(Paragraph("Detalle por emprendimiento", h2))
    filas = [["Emprendimiento", "Emprendedor(a)", "Categoría", "Productos", "Promedio", "Rango de precios"]]
    for e in emps:
        rango = f"{pesos(e.minimo)} – {pesos(e.maximo)}" if e.n else "—"
        filas.append([Paragraph(e.nombre, celda), Paragraph(e.dueno.get_full_name(), celda), Paragraph(e.get_categoria_display(), celda),
                      e.n, pesos(e.promedio), Paragraph(rango, celda)])
    if len(filas) == 1:
        filas.append(["No hay emprendimientos con estos filtros", "", "", "", "", ""])
    historia.append(_tabla(filas, [3.8 * cm, 3.4 * cm, 2.8 * cm, 1.7 * cm, 2.2 * cm, 3.1 * cm]))

    def pie(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(1.8 * cm, 1 * cm, f"{settings.FUNDACION['nombre']} · Información confidencial — Ley 1581 de 2012")
        canvas.drawRightString(letter[0] - 1.8 * cm, 1 * cm, f"Página {doc_.page}")
        canvas.setFillColor(NARANJA)
        canvas.rect(0, letter[1] - 0.35 * cm, letter[0], 0.35 * cm, fill=1, stroke=0)
        canvas.restoreState()

    doc.build(historia, onFirstPage=pie, onLaterPages=pie)
    return buf.getvalue()
