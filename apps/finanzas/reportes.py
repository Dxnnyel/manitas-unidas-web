"""Cálculos y documentos del módulo de finanzas: resúmenes, gráficas, Excel y PDF."""
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Movimiento

MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
CERO = Decimal(0)


def pesos(v):
    return "$ " + f"{round(v or 0):,}".replace(",", ".")


def totales(qs):
    r = qs.values("tipo").annotate(t=Sum("monto"))
    d = {x["tipo"]: x["t"] or CERO for x in r}
    ing, egr = d.get("ingreso", CERO), d.get("egreso", CERO)
    return {"ingresos": ing, "egresos": egr, "balance": ing - egr}


def serie_mensual(qs, meses=12):
    """Ingresos y egresos de los últimos N meses (incluye meses en cero)."""
    hoy = timezone.localdate()
    inicio = date(hoy.year, hoy.month, 1)
    for _ in range(meses - 1):
        inicio = date(inicio.year - (inicio.month == 1), 12 if inicio.month == 1 else inicio.month - 1, 1)
    datos = {}
    for fila in qs.filter(fecha__gte=inicio).annotate(m=TruncMonth("fecha")).values("m", "tipo").annotate(t=Sum("monto")):
        datos[(fila["m"].year, fila["m"].month, fila["tipo"])] = fila["t"]
    serie, cursor = [], inicio
    for _ in range(meses):
        ing = datos.get((cursor.year, cursor.month, "ingreso"), CERO)
        egr = datos.get((cursor.year, cursor.month, "egreso"), CERO)
        serie.append({"etiqueta": f"{MESES_CORTOS[cursor.month - 1]}", "anio": cursor.year,
                      "titulo": f"{MESES[cursor.month - 1]} {cursor.year}", "ingresos": ing, "egresos": egr, "balance": ing - egr})
        cursor = date(cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1)
    # escala del eje con números redondos
    maximo = max([max(m["ingresos"], m["egresos"]) for m in serie] + [CERO])
    paso = _paso_redondo(maximo / 4 if maximo else 1)
    tope = paso * 4 if maximo <= paso * 4 else paso * 5
    for m in serie:
        m["alto_ing"] = float(m["ingresos"] / tope * 100) if tope else 0
        m["alto_egr"] = float(m["egresos"] / tope * 100) if tope else 0
    ejes = [{"valor": tope - paso * i, "txt": _compacto(tope - paso * i)} for i in range(int(tope / paso) + 1)]
    return serie, ejes


def _paso_redondo(x):
    x = float(x)
    base = 10 ** (len(str(int(x))) - 1) if x >= 1 else 1
    for m in (1, 2, 2.5, 5, 10):
        if m * base >= x:
            return Decimal(str(m * base))
    return Decimal(str(10 * base))


def _compacto(v):
    v = float(v)
    if v >= 1_000_000:
        return f"{v / 1_000_000:g} M"
    if v >= 1_000:
        return f"{v / 1_000:g} mil"
    return f"{v:g}"


def por_categoria(qs, tipo):
    nombres = dict(Movimiento.Categoria.choices)
    filas = list(qs.filter(tipo=tipo).values("categoria").annotate(t=Sum("monto"), n=Count("id")).order_by("-t"))
    total = sum((f["t"] for f in filas), CERO)
    for f in filas:
        f["nombre"] = nombres.get(f["categoria"], f["categoria"])
        f["pct"] = float(f["t"] / total * 100) if total else 0
    return filas, total


def top_terceros(qs, tipo="ingreso", n=5):
    return list(qs.filter(tipo=tipo, tercero__isnull=False).values("tercero__id", "tercero__nombre")
                .annotate(t=Sum("monto"), c=Count("id")).order_by("-t")[:n])


# ---------------- Excel ----------------
VERDE = "1E4A16"
NARANJA_HEX = "F07F22"


def excel(qs, titulo_periodo):
    wb = Workbook()
    enc = Font(bold=True, color="FFFFFF")
    fondo = PatternFill("solid", fgColor=VERDE)
    moneda = '"$" #,##0'

    ws = wb.active
    ws.title = "Resumen"
    t = totales(qs)
    ws.append([f"{settings.FUNDACION['nombre']} – Informe financiero"])
    ws["A1"].font = Font(bold=True, size=14, color=VERDE)
    ws.append([f"Periodo: {titulo_periodo}"])
    ws.append([f"Generado: {timezone.localtime():%d/%m/%Y %H:%M}"])
    ws.append([])
    for etiqueta, valor in (("Ingresos", t["ingresos"]), ("Egresos", t["egresos"]), ("Balance", t["balance"])):
        ws.append([etiqueta, float(valor)])
        ws.cell(ws.max_row, 2).number_format = moneda
        ws.cell(ws.max_row, 1).font = Font(bold=True)
    ws.append([])
    for tipo, nombre in (("ingreso", "Ingresos por categoría"), ("egreso", "Egresos por categoría")):
        ws.append([nombre])
        ws.cell(ws.max_row, 1).font = Font(bold=True, color=NARANJA_HEX)
        ws.append(["Categoría", "Movimientos", "Total", "% del total"])
        for c in ws[ws.max_row]:
            c.font, c.fill = enc, fondo
        filas, _ = por_categoria(qs, tipo)
        for f in filas:
            ws.append([f["nombre"], f["n"], float(f["t"]), f["pct"] / 100])
            ws.cell(ws.max_row, 3).number_format = moneda
            ws.cell(ws.max_row, 4).number_format = "0.0%"
        ws.append([])
    for col, ancho in zip("ABCD", (34, 14, 18, 12)):
        ws.column_dimensions[col].width = ancho

    ws2 = wb.create_sheet("Movimientos")
    cab = ["Consecutivo", "Fecha", "Tipo", "Categoría", "Concepto", "Tercero", "Proyecto", "Forma de pago", "Valor", "Registró", "Estado"]
    ws2.append(cab)
    for c in ws2[1]:
        c.font, c.fill, c.alignment = enc, fondo, Alignment(vertical="center")
    for m in qs.select_related("tercero", "registrado_por").order_by("fecha", "numero"):
        valor = float(m.monto) * (1 if m.es_ingreso else -1)
        ws2.append([m.numero, m.fecha, m.get_tipo_display(), m.get_categoria_display(), m.concepto,
                    m.tercero.nombre if m.tercero else "", m.proyecto, m.get_metodo_display(), valor,
                    m.registrado_por.get_full_name() if m.registrado_por else "", "Anulado" if m.anulado else "Activo"])
        ws2.cell(ws2.max_row, 2).number_format = "dd/mm/yyyy"
        ws2.cell(ws2.max_row, 9).number_format = moneda
    for i, ancho in enumerate((13, 12, 10, 26, 40, 28, 24, 22, 15, 22, 10), start=1):
        ws2.column_dimensions[get_column_letter(i)].width = ancho
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = ws2.dimensions

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------- PDF ----------------
C_NARANJA = colors.HexColor("#F07F22")
C_VERDE = colors.HexColor("#1E4A16")
C_CREMA = colors.HexColor("#FFF8F0")
C_GRIS = colors.HexColor("#5B6657")


def _tabla(datos, anchos, color=C_VERDE):
    t = Table(datos, colWidths=anchos, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), color), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_CREMA]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E7DFD4")),
        ("ALIGN", (-1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _pie(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(C_GRIS)
    canvas.drawString(1.8 * cm, 1 * cm, f"{settings.FUNDACION['nombre']} · NIT 900352607-5 · Documento interno")
    canvas.drawRightString(letter[0] - 1.8 * cm, 1 * cm, f"Página {doc.page}")
    canvas.setFillColor(C_NARANJA)
    canvas.rect(0, letter[1] - 0.35 * cm, letter[0], 0.35 * cm, fill=1, stroke=0)
    canvas.restoreState()


def pdf_informe(qs, titulo_periodo):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.5 * cm, bottomMargin=1.6 * cm,
                            title="Informe financiero", author=settings.FUNDACION["nombre"])
    st = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=st["Title"], textColor=C_VERDE, fontSize=19, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=st["Heading2"], textColor=C_NARANJA, fontSize=12.5, spaceBefore=12, spaceAfter=5)
    centro = ParagraphStyle("c", parent=st["Normal"], fontSize=9, textColor=C_GRIS, alignment=1)
    celda = ParagraphStyle("cel", parent=st["Normal"], fontSize=8.2, leading=10)

    logo = settings.BASE_DIR / "apps/core/static/core/img/logo.jpg"
    h = [Image(str(logo), width=2.3 * cm, height=2.3 * cm), Paragraph("Informe financiero", h1),
         Paragraph(f"Periodo: {titulo_periodo} · Generado el {timezone.localtime():%d/%m/%Y %I:%M %p}", centro), Spacer(1, 10)]
    t = totales(qs)
    res = _tabla([["Ingresos", "Egresos", "Balance"], [pesos(t["ingresos"]), pesos(t["egresos"]), pesos(t["balance"])]], [5.6 * cm] * 3, C_NARANJA)
    res.setStyle(TableStyle([("FONTSIZE", (0, 1), (-1, 1), 13), ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    h.append(res)

    for tipo, nombre in (("ingreso", "Ingresos por categoría"), ("egreso", "Egresos por categoría")):
        filas, total = por_categoria(qs, tipo)
        h.append(Paragraph(nombre, h2))
        datos = [["Categoría", "Movimientos", "% del total", "Total"]] + [[f["nombre"], f["n"], f"{f['pct']:.1f}%", pesos(f["t"])] for f in filas]
        datos.append(["Total", "", "", pesos(total)])
        tb = _tabla(datos, [7.5 * cm, 3 * cm, 3 * cm, 3.4 * cm])
        tb.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
        h.append(tb)

    tops = top_terceros(qs)
    if tops:
        h.append(Paragraph("Principales donantes y aliados", h2))
        h.append(_tabla([["Donante / aliado", "Aportes", "Total"]] + [[x["tercero__nombre"], x["c"], pesos(x["t"])] for x in tops],
                        [9.5 * cm, 3 * cm, 4.4 * cm]))

    h.append(Paragraph("Detalle de movimientos", h2))
    datos = [["N.º", "Fecha", "Concepto", "Categoría", "Valor"]]
    for m in qs.select_related("tercero").order_by("fecha", "numero"):
        signo = "" if m.es_ingreso else "− "
        datos.append([m.numero, m.fecha.strftime("%d/%m/%Y"), Paragraph(m.concepto + (f" <font color='#5B6657'>· {m.tercero.nombre}</font>" if m.tercero else ""), celda),
                      Paragraph(m.get_categoria_display(), celda), signo + pesos(m.monto)])
    if len(datos) == 1:
        datos.append(["", "", "Sin movimientos en el periodo", "", ""])
    h.append(_tabla(datos, [2.1 * cm, 2 * cm, 7.2 * cm, 3.4 * cm, 2.5 * cm]))
    doc.build(h, onFirstPage=_pie, onLaterPages=_pie)
    return buf.getvalue()


def pdf_constancia_donacion(m):
    """Constancia de recibo de donación (no reemplaza el certificado tributario firmado por contador/revisor fiscal)."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=2.4 * cm, rightMargin=2.4 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                            title=f"Constancia de donación {m.numero}", author=settings.FUNDACION["nombre"])
    st = getSampleStyleSheet()
    titulo = ParagraphStyle("t", parent=st["Title"], textColor=C_VERDE, fontSize=18)
    normal = ParagraphStyle("n", parent=st["Normal"], fontSize=11, leading=17, alignment=4)
    peq = ParagraphStyle("p", parent=st["Normal"], fontSize=8.5, textColor=C_GRIS, leading=11)
    logo = settings.BASE_DIR / "apps/core/static/core/img/logo.jpg"
    f = m.fecha
    tercero = m.tercero.nombre if m.tercero else "Donante anónimo"
    doc_ter = f", identificado(a) con {m.tercero.documento}," if m.tercero and m.tercero.documento else ""
    especie = " en especie, con un valor estimado de" if m.metodo == "especie" else " por valor de"
    h = [Image(str(logo), width=3 * cm, height=3 * cm), Spacer(1, 6),
         Paragraph(f"Constancia de {m.get_categoria_display().lower()} N.º {m.numero}", titulo), Spacer(1, 14),
         Paragraph(f"La <b>{settings.FUNDACION['nombre']}</b>, entidad sin ánimo de lucro identificada con NIT 900352607-5, "
                   f"con domicilio en {settings.FUNDACION['direccion']}, {settings.FUNDACION['ciudad']}, hace constar que recibió de "
                   f"<b>{tercero}</b>{doc_ter} un aporte{especie} <b>{pesos(m.monto)} COP</b>, el día {f.day} de {MESES[f.month - 1]} de {f.year}, "
                   f"por concepto de: <i>{m.concepto}</i>.", normal), Spacer(1, 10)]
    if m.proyecto:
        h.append(Paragraph(f"Estos recursos se destinarán a: <b>{m.proyecto}</b>, en desarrollo del objeto social de la fundación: "
                           "formar y acompañar a emprendedores y familias de la región.", normal))
    else:
        h.append(Paragraph("Estos recursos se destinarán al desarrollo del objeto social de la fundación: formar y acompañar a "
                           "emprendedores y familias de la región.", normal))
    h += [Spacer(1, 12), Paragraph("Agradecemos profundamente su compromiso con nuestra comunidad. 💛".replace("💛", ""), normal), Spacer(1, 50),
          Table([["_______________________________", "_______________________________"],
                 ["Representante legal", "Contador(a)"]], colWidths=[8 * cm, 8 * cm],
                style=[("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONTSIZE", (0, 0), (-1, -1), 10), ("TEXTCOLOR", (0, 1), (-1, 1), C_GRIS)]),
          Spacer(1, 40),
          Paragraph(f"Expedida el {timezone.localdate():%d/%m/%Y}. Esta constancia acredita la recepción del aporte. "
                    "Para efectos tributarios (descuento por donaciones a entidades del Régimen Tributario Especial), el certificado "
                    "debe ser firmado por el revisor fiscal o contador público de la fundación según la normativa vigente.", peq)]
    doc.build(h, onFirstPage=_pie, onLaterPages=_pie)
    return buf.getvalue()
