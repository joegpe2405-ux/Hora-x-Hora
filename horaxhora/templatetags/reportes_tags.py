from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def pct(valor):
    """Razón 0–1 → '80.5 %'."""
    if valor is None:
        return "—"
    return f"{Decimal(valor) * 100:.1f} %"


@register.filter
def ancho(valor, maximo=None):
    """Ancho de barra en % (0–100). Con 'maximo' escala contra ese valor."""
    if valor is None:
        return 0
    v = Decimal(valor)
    if maximo:
        v = v / Decimal(maximo)
    return float(max(min(v * 100, 100), 0))


@register.filter
def miles(valor):
    """798726 → '798,726'."""
    try:
        return f"{int(valor):,}"
    except (TypeError, ValueError):
        return valor
