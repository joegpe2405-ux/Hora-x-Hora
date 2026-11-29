"""Cálculo de OEE, paretos y agrupaciones a partir de los registros por hora."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from django.db.models import F, IntegerField, OuterRef, Q, QuerySet, Subquery, Sum
from django.db.models.functions import Coalesce

from catalogo.models import Planta
from horaxhora.models import DefectoHora, HojaTurno, ParoHora, RegistroHora

CUATRO = Decimal("0.0001")


@dataclass
class Indicadores:
    """Regla de la planta: producción real = piezas buenas; las NG van aparte.
    total = buenas + NG; calidad = FTQ = buenas / total."""
    real: int = 0      # producción real capturada = piezas buenas
    ng: int = 0
    buenas: int = 0    # igual a real (se deja por claridad en reportes)
    total: int = 0     # piezas en total = buenas + NG
    meta: int = 0
    minutos_programados: int = 0
    minutos_paro: int = 0
    eficiencia: Decimal | None = None
    disponibilidad: Decimal | None = None
    desempeno: Decimal | None = None
    calidad: Decimal | None = None
    sin_justificar: int = 0


def _ratio(a, b) -> Decimal | None:
    if not b:
        return None
    return (Decimal(a) / Decimal(b)).quantize(CUATRO, rounding=ROUND_HALF_UP)


def registros_filtrados(
    desde: date, hasta: date, lineas: list[str] | None = None, turno: int | None = None,
    planta: Planta | None = None,
) -> QuerySet[RegistroHora]:
    qs = RegistroHora.objects.filter(
        hoja__fecha__range=(desde, hasta), real__isnull=False,
    ).exclude(hoja__estado=HojaTurno.Estado.SIN_PRODUCCION)
    if planta:
        qs = qs.filter(hoja__linea__planta=planta)
    if lineas:
        qs = qs.filter(hoja__linea__codigo__in=lineas)
    if turno:
        qs = qs.filter(hoja__turno=turno)
    return qs.select_related("hoja__linea")


def _suma_por_registro(modelo, campo) -> Coalesce:
    """Total de 'campo' de los paros/defectos de cada hora, calculado dentro de la misma consulta."""
    sub = (modelo.objects.filter(registro=OuterRef("pk")).order_by()
           .values("registro").annotate(s=Sum(campo)).values("s"))
    return Coalesce(Subquery(sub, output_field=IntegerField()), 0)


@dataclass(slots=True)
class _Hora:
    """Solo los datos de una hora que necesitan los indicadores (mucho más ligero que el modelo)."""
    real: int
    meta: int
    minutos: int
    problema: str
    paro_min: int
    ng_total: int
    fecha: date
    turno: int
    linea: str
    planta_orden: int
    planta: str


def _horas(registros: QuerySet[RegistroHora]) -> list[_Hora]:
    """Una sola consulta: cada hora con sus minutos de paro y su NG ya sumados. Así los reportes no
    consultan hora por hora ni arman listas largas de IDs (SQLite no acepta más de 32,766 valores)."""
    filas = registros.annotate(
        paro_min=_suma_por_registro(ParoHora, "minutos"),
        ng_total=_suma_por_registro(DefectoHora, "cantidad"),
    ).values_list("real", "meta", "minutos", "problema", "paro_min", "ng_total",
                  "hoja__fecha", "hoja__turno", "hoja__linea__codigo",
                  "hoja__linea__planta__orden", "hoja__linea__planta__nombre")
    return [_Hora(*f) for f in filas]


def _sin_justificar(h: _Hora) -> bool:
    """Misma regla que produccion.captura.sin_justificar, con los totales ya calculados."""
    if h.real is None or h.real >= h.meta:
        return False
    return not (h.paro_min > 0 and h.problema.strip())


def calcular(registros) -> Indicadores:
    """'registros' es un QuerySet de horas, o una lista de _Hora (la usa agrupar)."""
    horas = _horas(registros) if isinstance(registros, QuerySet) else registros
    i = Indicadores()
    capacidad = Decimal(0)
    for h in horas:
        i.ng += h.ng_total
        i.real += h.real
        i.meta += h.meta
        i.minutos_programados += h.minutos
        i.minutos_paro += h.paro_min
        # Usa la meta guardada en el bloque, no la meta actual de la línea (no reescribe la historia).
        capacidad += Decimal(h.meta) * max(h.minutos - h.paro_min, 0) / h.minutos
    i.buenas = i.real                      # la producción real ya son las piezas buenas
    i.total = i.buenas + i.ng              # piezas en total
    i.eficiencia = _ratio(i.buenas, i.meta)
    i.disponibilidad = _ratio(i.minutos_programados - i.minutos_paro, i.minutos_programados)
    i.desempeno = _ratio(i.total, capacidad)   # todo lo que se fabricó contra lo que se podía
    i.calidad = _ratio(i.buenas, i.total)      # FTQ
    i.sin_justificar = sum(1 for h in horas if _sin_justificar(h))
    return i


def pareto_paros(registros) -> list[tuple[str, int]]:
    filas = (
        ParoHora.objects.filter(registro__in=registros, minutos__gt=0)
        .values_list("categoria__nombre").annotate(s=Sum("minutos")).order_by("-s")
    )
    return [(n, s) for n, s in filas]


def pareto_defectos(registros) -> list[tuple[str, int]]:
    filas = (
        DefectoHora.objects.filter(registro__in=registros, cantidad__gt=0)
        .values_list("tipo__nombre").annotate(s=Sum("cantidad")).order_by("-s")
    )
    return [(n, s) for n, s in filas]


def problemas(registros) -> QuerySet[RegistroHora]:
    """Horas con problema escrito o por debajo de la meta, filtradas en la base de datos.
    (El problema se guarda sin espacios a los lados, así que '' = sin problema.)"""
    return (registros.filter(Q(problema__gt="") | Q(real__lt=F("meta")))
            .select_related("hoja__linea", "capturado_por")
            .order_by("hoja__fecha", "hoja__turno", "orden"))


Agrupacion = Literal["planta", "linea", "turno", "dia", "semana", "mes"]


def _clave(h: _Hora, por: Agrupacion) -> tuple:
    f = h.fecha
    if por == "planta":
        return (h.planta_orden, h.planta), h.planta
    if por == "linea":
        return (h.linea,), h.linea
    if por == "turno":
        return (h.turno,), f"Turno {h.turno}"
    if por == "dia":
        return (f,), f.strftime("%d/%m/%Y")
    if por == "semana":
        anio, semana, _ = f.isocalendar()
        return (anio, semana), f"Semana {semana:02d}/{anio}"
    return (f.year, f.month), f"{f.month:02d}/{f.year}"


def agrupar(registros, por: Agrupacion) -> list[tuple[str, Indicadores]]:
    grupos: dict[tuple, list] = defaultdict(list)
    etiquetas = {}
    for h in _horas(registros):
        orden, etiqueta = _clave(h, por)
        grupos[orden].append(h)
        etiquetas[orden] = etiqueta
    return [(etiquetas[k], calcular(grupos[k])) for k in sorted(grupos)]


def produccion_diaria(registros) -> dict:
    """Piezas buenas por día y por línea contra la meta de las horas capturadas.

    dias:    [{fecha, real, meta, ng, pct, cumple, alto_real, alto_meta}]  (alto = % de la barra)
    lineas:  [(planta, [codigos...])] en orden de planta
    matriz:  {fecha: {codigo: {real, meta, pct}}}
    """
    por_dia: dict = defaultdict(lambda: {"real": 0, "meta": 0, "ng": 0})
    celdas: dict = defaultdict(lambda: {"real": 0, "meta": 0})
    tot_linea: dict = defaultdict(lambda: {"real": 0, "meta": 0})
    plantas: dict = {}
    for h in _horas(registros):
        d = por_dia[h.fecha]
        d["real"] += h.real
        d["meta"] += h.meta
        d["ng"] += h.ng_total
        c = celdas[(h.fecha, h.linea)]
        c["real"] += h.real
        c["meta"] += h.meta
        t = tot_linea[h.linea]
        t["real"] += h.real
        t["meta"] += h.meta
        plantas.setdefault((h.planta_orden, h.planta), set()).add(h.linea)
    mayor = max((max(d["real"], d["meta"]) for d in por_dia.values()), default=0) or 1
    dias = []
    for f in sorted(por_dia):
        d = por_dia[f]
        dias.append({"fecha": f, **d, "pct": _ratio(d["real"], d["meta"]),
                     "cumple": d["meta"] > 0 and d["real"] >= d["meta"],
                     "alto_real": round(100 * d["real"] / mayor, 1), "alto_meta": round(100 * d["meta"] / mayor, 1)})
    lineas = [(nombre, sorted(cods)) for (_, nombre), cods in sorted(plantas.items())]
    matriz = {}
    for (f, cod), c in celdas.items():
        matriz.setdefault(f, {})[cod] = {**c, "pct": _ratio(c["real"], c["meta"])}
    for cod, t in tot_linea.items():
        t["pct"] = _ratio(t["real"], t["meta"])
    real = sum(d["real"] for d in dias)
    meta = sum(d["meta"] for d in dias)
    mejor = max(dias, key=lambda d: d["real"], default=None)
    return {
        "dias": dias, "lineas": lineas, "matriz": matriz, "tot_linea": dict(tot_linea),
        "real": real, "meta": meta, "ng": sum(d["ng"] for d in dias), "pct": _ratio(real, meta),
        "promedio": round(real / len(dias)) if dias else 0, "mejor": mejor,
        "dias_cumplen": sum(1 for d in dias if d["cumple"]), "num_dias": len(dias),
    }
