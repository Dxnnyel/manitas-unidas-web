from django import template

register = template.Library()


@register.filter
def cop(valor):
    """Formato de pesos colombianos: $1.234.567 (con signo − si es negativo)."""
    try:
        v = round(float(valor or 0))
    except (TypeError, ValueError):
        return valor
    txt = f"{abs(v):,}".replace(",", ".")
    return f"−${txt}" if v < 0 else f"${txt}"
