from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q

from catalogo.models import Linea, Planta

from .models import ObjetivoOEE, PlantillaTurno

OBJETIVO_OEE_DEFECTO = Decimal("68")


def meta_bloque(meta_hora: int, minutos: int) -> int:
    """Meta del bloque: meta por hora prorrateada a los minutos, redondeo .5 hacia arriba."""
    valor = Decimal(meta_hora) * Decimal(minutos) / Decimal(60)
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def meta_de_linea(linea: Linea, minutos: int) -> int:
    """Meta de un bloque de la línea: la de la tabla de su hoja física si está capturada
    (60, 45 o 30 min); si no, la meta por hora prorrateada."""
    fija = {60: linea.meta_hora, 45: linea.meta_45, 30: linea.meta_30}.get(minutos)
    return fija if fija is not None else meta_bloque(linea.meta_hora, minutos)


def plantilla_para(linea: Linea, numero: int) -> PlantillaTurno:
    """La de la línea; si no, la general de su planta; si la planta no tiene (planta nueva),
    la general de la primera planta. Solo cuentan plantillas que ya tienen bloques
    (una recién creada y vacía no debe dejar sin hoja a la línea)."""
    con_bloques = PlantillaTurno.objects.filter(numero=numero, bloques__isnull=False).distinct()
    generales = con_bloques.filter(linea__isnull=True)
    plantilla = (
        con_bloques.filter(linea=linea).first()
        or generales.filter(planta=linea.planta_id).first()
        or generales.order_by("planta__orden").first()
    )
    if plantilla is None:
        raise PlantillaTurno.DoesNotExist(f"No hay plantilla general para el turno {numero}.")
    return plantilla


def objetivo_oee(linea: Linea | None, anio: int, mes: int, planta: Planta | None = None) -> Decimal:
    """Objetivo vigente (el más reciente hasta ese mes): el de la línea gana al de su planta,
    y el de la planta al de toda la empresa. Sin línea ni planta devuelve el de la empresa."""
    hasta = Q(anio__lt=anio) | Q(anio=anio, mes__lte=mes)
    planta = linea.planta if linea else planta
    filtros = []
    if linea:
        filtros.append(Q(linea=linea))
    if planta:
        filtros.append(Q(linea__isnull=True, planta=planta))
    filtros.append(Q(linea__isnull=True, planta__isnull=True))
    for filtro in filtros:
        obj = ObjetivoOEE.objects.filter(hasta, filtro).order_by("-anio", "-mes").first()
        if obj:
            return obj.porcentaje
    from nucleo.models import ajustes  # Administración → General: ajustes
    return ajustes().hxh_objetivo_oee
