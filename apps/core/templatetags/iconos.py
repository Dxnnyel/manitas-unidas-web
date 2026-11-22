"""{% icono "nombre" %} → SVG de línea en línea. Registrado como builtin (no hace falta {% load %})."""
from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.core.iconos_svg import ICONOS

register = template.Library()

SVG = ('<svg class="{}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
       'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{}</svg>')


def svg_icono(nombre, clase="ico"):
    return format_html(SVG, clase, mark_safe(ICONOS.get(nombre, ICONOS["circle"])))


@register.simple_tag
def icono(nombre, clase="ico"):
    return svg_icono(nombre, clase)


@register.simple_tag
def trampa_antispam():
    """Campos ocultos contra robots (ver apps/core/antispam.py)."""
    from apps.core.antispam import CAMPO_TIEMPO, CAMPO_TRAMPA, ficha_tiempo
    return format_html(
        '<div class="campo-trampa" aria-hidden="true"><label>No llenes este campo <input type="text" name="{}" '
        'tabindex="-1" autocomplete="off"></label></div><input type="hidden" name="{}" value="{}">',
        CAMPO_TRAMPA, CAMPO_TIEMPO, ficha_tiempo())
