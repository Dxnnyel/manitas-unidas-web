"""Indicadores de impacto de la fundación (para la dirección, la junta y los aliados)."""
from datetime import date, datetime, timedelta
from io import BytesIO

from django.conf import settings
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.chat.models import Mensaje
from apps.core.models import Preinscripcion
from apps.cuentas.models import Usuario
from apps.emprendimientos.models import Emprendimiento, Producto
from apps.finanzas.models import activos as movimientos_activos
from apps.finanzas.reportes import MESES, MESES_CORTOS, _compacto, _paso_redondo
from apps.talleres.models import Inscripcion, Taller
from apps.videollamadas.models import SolicitudVideollamada as Video


def _meses_atras(n):
    hoy = timezone.localdate()
    y, m = hoy.year, hoy.month
    salida = []
    for _ in range(n):
        salida.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return list(reversed(salida))


def serie(qs, campo_fecha, meses=12):
    """Conteo mensual de un queryset, con meses en cero y escala de eje redonda."""
    claves = _meses_atras(meses)
    inicio = timezone.make_aware(datetime(claves[0][0], claves[0][1], 1))
    datos = {(r["m"].year, r["m"].month): r["n"] for r in qs.filter(**{f"{campo_fecha}__gte": inicio}).annotate(m=TruncMonth(campo_fecha)).values("m").annotate(n=Count("id"))}
    puntos = [{"etiqueta": MESES_CORTOS[m - 1], "titulo": f"{MESES[m - 1]} {y}".capitalize(), "valor": datos.get((y, m), 0)} for y, m in claves]
    maximo = max([p["valor"] for p in puntos] + [0])
    paso = int(_paso_redondo(max(1, maximo) / 4))
    paso = max(1, paso)
    tope = paso * 4 if maximo <= paso * 4 else paso * 5
    for p in puntos:
        p["alto"] = p["valor"] / tope * 100 if tope else 0
    ejes = [{"valor": tope - paso * i, "txt": _compacto(tope - paso * i)} for i in range(int(tope / paso) + 1)]
    return {"puntos": puntos, "ejes": ejes, "total": sum(p["valor"] for p in puntos)}


def calcular():
    ahora = timezone.now()
    hoy = timezone.localdate()
    inicio_mes = date(hoy.year, hoy.month, 1)
    hace_30 = ahora - timedelta(days=30)

    emprendedores = Usuario.objects.filter(rol="emprendedor", is_active=True)
    emps = Emprendimiento.objects.all()
    talleres_hechos = Taller.objects.filter(cancelado=False, inicio__lt=ahora)
    ins_hechas = Inscripcion.objects.filter(taller__in=talleres_hechos, estado="inscrito")
    asistencias = Inscripcion.objects.filter(asistio=True)
    videos = Video.objects.filter(estado="finalizada")

    asistentes_unicos = asistencias.values("usuario").distinct().count()
    total_ins = ins_hechas.count()
    horas_formacion = sum(i.taller.duracion_min for i in asistencias.select_related("taller")) / 60
    espera = videos.exclude(aceptada_en=None).annotate(
        d=ExpressionWrapper(F("aceptada_en") - F("creada"), output_field=DurationField())).aggregate(p=Avg("d"))["p"]
    pre_total = Preinscripcion.objects.count()
    pre_inscritas = Preinscripcion.objects.filter(estado="inscrita").count()
    con_emp = emprendedores.filter(emprendimientos__isnull=False).distinct().count()

    nombres_cat = dict(Emprendimiento.Categoria.choices)
    por_categoria = list(emps.values("categoria").annotate(n=Count("id")).order_by("-n"))
    tot_emps = sum(c["n"] for c in por_categoria) or 1
    for c in por_categoria:
        c["nombre"] = nombres_cat.get(c["categoria"], c["categoria"])
        c["pct"] = c["n"] * 100 / tot_emps

    etapas = []
    conteo_etapas = dict(emps.values_list("etapa").annotate(n=Count("id")))
    for valor, nombre in Emprendimiento.Etapa.choices:
        etapas.append({"nombre": nombre, "n": conteo_etapas.get(valor, 0), "pct": conteo_etapas.get(valor, 0) * 100 / tot_emps})

    anio = movimientos_activos().filter(fecha__year=hoy.year)
    invertido_directo = anio.filter(tipo="egreso", categoria__in=["apoyo", "formacion", "materiales"]).aggregate(t=Sum("monto"))["t"] or 0
    egresos_anio = anio.filter(tipo="egreso").aggregate(t=Sum("monto"))["t"] or 0
    ingresos_anio = anio.filter(tipo="ingreso").aggregate(t=Sum("monto"))["t"] or 0

    return {
        "generado": ahora,
        "emprendedores": emprendedores.count(),
        "emprendedores_mes": emprendedores.filter(date_joined__date__gte=inicio_mes).count(),
        "emprendimientos": emps.count(),
        "emprendimientos_publicados": emps.filter(publicado=True).count(),
        "formalizados": emps.filter(etapa="formalizado").count(),
        "productos": Producto.objects.count(),
        "pct_con_emprendimiento": round(con_emp * 100 / emprendedores.count()) if emprendedores.exists() else 0,
        "talleres_realizados": talleres_hechos.count(),
        "talleres_proximos": Taller.objects.filter(cancelado=False, publicado=True, inicio__gte=ahora).count(),
        "asistencias": asistencias.count(),
        "asistentes_unicos": asistentes_unicos,
        "asistencia_pct": round(asistencias.filter(taller__in=talleres_hechos).count() * 100 / total_ins) if total_ins else None,
        "horas_formacion": round(horas_formacion),
        "videollamadas": videos.count(),
        "videollamadas_30": videos.filter(creada__gte=hace_30).count(),
        "minutos_acompanamiento": sum(v.duracion_min or 0 for v in videos),
        "calificacion": videos.aggregate(p=Avg("calificacion"))["p"],
        "espera_min": round(espera.total_seconds() / 60, 1) if espera else None,
        "sin_atender": Video.objects.filter(estado="expirada").count(),
        "mensajes_30": Mensaje.objects.filter(creado__gte=hace_30, eliminado=False).count(),
        "conversan_30": Mensaje.objects.filter(creado__gte=hace_30).values("autor").distinct().count(),
        "preinscripciones": pre_total,
        "conversion_pct": round(pre_inscritas * 100 / pre_total) if pre_total else None,
        "por_categoria": por_categoria,
        "etapas": etapas,
        "serie_emprendedores": serie(Usuario.objects.filter(rol="emprendedor"), "date_joined"),
        "serie_asistencias": serie(asistencias.exclude(hora_asistencia=None), "hora_asistencia"),
        "ingresos_anio": ingresos_anio,
        "egresos_anio": egresos_anio,
        "invertido_directo": invertido_directo,
        "pct_directo": round(float(invertido_directo) * 100 / float(egresos_anio)) if egresos_anio else None,
        "anio": hoy.year,
    }


# ---------------- PDF para aliados y asamblea ----------------

def pdf(d):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from apps.finanzas.reportes import _pie, pesos

    naranja, verde, crema, gris = colors.HexColor("#F07F22"), colors.HexColor("#1E4A16"), colors.HexColor("#FFF8F0"), colors.HexColor("#5B6657")
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.5 * cm, bottomMargin=1.6 * cm,
                            title="Informe de impacto", author=settings.FUNDACION["nombre"])
    st = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=st["Title"], textColor=verde, fontSize=20)
    h2 = ParagraphStyle("h2", parent=st["Heading2"], textColor=naranja, fontSize=13, spaceBefore=14, spaceAfter=6)
    centro = ParagraphStyle("c", parent=st["Normal"], fontSize=9.5, textColor=gris, alignment=1)
    cifra = ParagraphStyle("cifra", parent=st["Normal"], fontSize=20, leading=24, textColor=verde, fontName="Helvetica-Bold", alignment=1)
    etiqueta = ParagraphStyle("et", parent=st["Normal"], fontSize=8.5, leading=10.5, textColor=gris, alignment=1)

    def tarjetas(items):
        celdas = [[Paragraph(str(v), cifra) for v, _ in items], [Paragraph(t, etiqueta) for _, t in items]]
        t = Table(celdas, colWidths=[17.4 * cm / len(items)] * len(items))
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), crema), ("LINEABOVE", (0, 0), (-1, 0), 3, naranja),
                               ("TOPPADDING", (0, 0), (-1, 0), 10), ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
                               ("LINEAFTER", (0, 0), (-2, -1), 1, colors.white)]))
        return t

    def tabla(datos, anchos):
        t = Table(datos, colWidths=anchos)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), verde), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, crema]), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    logo = settings.BASE_DIR / "apps/core/static/core/img/logo.jpg"
    h = [Image(str(logo), width=2.6 * cm, height=2.6 * cm), Paragraph("Informe de impacto", h1),
         Paragraph(f"{settings.FUNDACION['nombre']} · {timezone.localtime(d['generado']):%d/%m/%Y}", centro), Spacer(1, 12),
         Paragraph("Emprendedores y emprendimientos", h2),
         tarjetas([(d["emprendedores"], "emprendedores acompañados"), (d["emprendimientos"], "emprendimientos registrados"),
                   (d["productos"], "productos en la vitrina"), (d["formalizados"], "emprendimientos formalizados")])]
    if d["por_categoria"]:
        h += [Spacer(1, 8), tabla([["Sector", "Emprendimientos", "%"]] + [[c["nombre"], c["n"], f"{c['pct']:.0f}%"] for c in d["por_categoria"]],
                                  [10 * cm, 4 * cm, 3.4 * cm])]
    h += [Paragraph("Formación", h2),
          tarjetas([(d["talleres_realizados"], "talleres realizados"), (d["asistentes_unicos"], "personas formadas"),
                    (d["horas_formacion"], "horas de formación entregadas"), (f"{d['asistencia_pct']}%" if d["asistencia_pct"] is not None else "—", "asistencia promedio")]),
          Paragraph("Acompañamiento", h2),
          tarjetas([(d["videollamadas"], "asesorías por videollamada"), (d["minutos_acompanamiento"], "minutos de mentoría"),
                    (f"{d['calificacion']:.1f} / 5" if d["calificacion"] else "—", "satisfacción de los emprendedores"), (d["conversan_30"], "personas activas en la comunidad (30 días)")]),
          Paragraph(f"Uso de los recursos · {d['anio']}", h2),
          tabla([["Concepto", "Valor"], ["Recursos recibidos", pesos(d["ingresos_anio"])], ["Recursos ejecutados", pesos(d["egresos_anio"])],
                 ["Invertido directamente en formación y emprendedores", pesos(d["invertido_directo"]) + (f"  ({d['pct_directo']}%)" if d["pct_directo"] is not None else "")]],
                [11.4 * cm, 6 * cm]),
          Spacer(1, 16),
          Paragraph("“Con educación, propósito y acción, todo emprendedor puede transformar su vida y su comunidad.”", centro)]
    doc.build(h, onFirstPage=_pie, onLaterPages=_pie)
    return buf.getvalue()
