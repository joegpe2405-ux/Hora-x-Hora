"""Números del dashboard. Todo se calcula de los folios; nada se guarda aparte."""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, F, Sum

from .models import Folio, FolioComponente, FolioFalla

E = Folio.Etapa


def _pct(parte, total):
    return round(100 * parte / total, 1) if total else None


def _barras(filas, clave="total"):
    """Agrega a cada fila el ancho de su barra (0–100) respecto a la mayor."""
    mayor = max((f[clave] for f in filas), default=0)
    for f in filas:
        f["ancho"] = round(100 * f[clave] / mayor, 1) if mayor else 0
        for parte in ("scrap", "recuperar"):
            if parte in f:
                f[f"ancho_{parte}"] = round(100 * f[parte] / mayor, 1) if mayor else 0
    return filas


def _horas(deltas):
    deltas = [d.total_seconds() / 3600 for d in deltas]
    return round(sum(deltas) / len(deltas), 1) if deltas else None


def _plan(folios):
    """Veredicto de las fallas de válvula completa: es su plan de Calidad."""
    return FolioFalla.objects.filter(folio__in=folios, folio__tipo=Folio.Tipo.COMPLETA).order_by()


def _fallas(folios, operacion=None):
    """Todas las fallas capturadas (válvula completa y raw), para la gráfica de fallas más frecuentes. El plan de
    un raw sale de la disposición de sus piezas, por eso sus fallas no entran en _plan. Con filtro de operación,
    solo las fallas de esa operación."""
    qs = FolioFalla.objects.filter(folio__in=folios).order_by()
    return qs.filter(operacion_id=operacion) if operacion is not None else qs


def _plan_raw(folios):
    """Disposición de cada componente en folios raw."""
    return (FolioComponente.objects.filter(folio__in=folios, folio__tipo=Folio.Tipo.RAW,
                                           disposicion__in=FolioFalla.Estatus.values).order_by())


def calcular(folios, operacion=None):
    """folios: queryset ya filtrado por fecha/línea/modelo/operación (puede incluir cancelados). Con operación, la
    gráfica de fallas cuenta solo las fallas de esa operación; lo demás es de los folios completos."""
    vivos = folios.exclude(etapa=E.CANCELADO)
    finales = vivos.filter(etapa=E.FINAL)

    por_etapa = dict(folios.values_list("etapa").annotate(n=Count("id")))
    piezas = vivos.aggregate(p=Sum("cantidad"))["p"] or 0

    # Plan de Calidad (fallas en válvula completa, disposición por componente en raw) y resultado real de
    # Desensamble (componentes)
    plan = defaultdict(int)
    for est, n in _plan(vivos).values_list("estatus").annotate(n=Sum("cantidad")):
        plan[est] += n
    for est, n in _plan_raw(vivos).values_list("disposicion").annotate(n=Sum("cantidad")):
        plan[est] += n
    real = FolioComponente.objects.filter(folio__in=finales).aggregate(s=Sum("scrap"), r=Sum("recuperadas"))
    scrap, rec = real["s"] or 0, real["r"] or 0

    tiempos = finales.values_list("creado_en", "validado_en", "cerrado_en")
    t_v2 = _horas([v - c for c, v, _ in tiempos if v])
    t_des = _horas([x - v for _, v, x in tiempos if v and x])

    # Fallas: piezas por falla, separando scrap y recuperar
    fallas = defaultdict(lambda: {"scrap": 0, "recuperar": 0})
    for nombre, est, n in (_fallas(vivos, operacion).values_list("falla__nombre", "estatus").annotate(n=Sum("cantidad"))):
        fallas[nombre]["scrap" if est == "SCRAP" else "recuperar"] += n
    pareto = sorted(({"nombre": k, **v, "total": v["scrap"] + v["recuperar"]} for k, v in fallas.items()),
                    key=lambda f: -f["total"])[:12]

    def desglose(campo):
        filas = (FolioComponente.objects.filter(folio__in=finales).values(grupo=F(campo))
                 .annotate(s=Sum("scrap"), r=Sum("recuperadas")).order_by())
        filas = [{"nombre": f["grupo"], "scrap": f["s"] or 0, "recuperar": f["r"] or 0,
                  "total": (f["s"] or 0) + (f["r"] or 0)} for f in filas]
        for f in filas:
            f["pct"] = _pct(f["recuperar"], f["total"])
        return _barras(sorted(filas, key=lambda f: -f["total"]))

    comp_scrap = list(FolioComponente.objects.filter(folio__in=finales, scrap__gt=0)
                      .values("nombre", "no_parte").annotate(total=Sum("scrap")).order_by("-total")[:10])

    # Folios y piezas por día de producción (se muestran los últimos 31 días con datos del rango)
    dias = list(vivos.values("fecha").annotate(folios=Count("id"), total=Sum("cantidad")).order_by("-fecha")[:31])
    dias.reverse()
    # Veredicto de Calidad por día: cuántas de esas piezas van a scrap y cuántas a recuperar
    plan_dia = defaultdict(lambda: {"SCRAP": 0, "RECUPERAR": 0})
    fechas = [d["fecha"] for d in dias]
    for f, est, n in (_plan(vivos).filter(folio__fecha__in=fechas)
                      .values_list("folio__fecha", "estatus").annotate(n=Sum("cantidad"))):
        plan_dia[f][est] += n
    for f, est, n in (_plan_raw(vivos).filter(folio__fecha__in=fechas)
                      .values_list("folio__fecha", "disposicion").annotate(n=Sum("cantidad"))):
        plan_dia[f][est] += n
    mayor = max((d["total"] for d in dias), default=0) or 1
    for d in dias:
        sc, rc = plan_dia[d["fecha"]]["SCRAP"], plan_dia[d["fecha"]]["RECUPERAR"]
        d["scrap"], d["recuperar"] = sc, rc
        d["sin_plan"] = max(d["total"] - sc - rc, 0)  # aún sin veredicto de Calidad
        d["alto_scrap"] = round(100 * sc / mayor, 1)
        d["alto_rec"] = round(100 * rc / mayor, 1)
        d["alto_sin"] = round(100 * d["sin_plan"] / mayor, 1)

    return {
        "total": vivos.count(),
        "en_v2": por_etapa.get(E.VALIDACION2, 0),
        "en_des": por_etapa.get(E.DESENSAMBLE, 0),
        "finales": por_etapa.get(E.FINAL, 0),
        "cancelados": por_etapa.get(E.CANCELADO, 0),
        "piezas": piezas,
        "plan_scrap": plan.get("SCRAP", 0), "plan_recuperar": plan.get("RECUPERAR", 0),
        "scrap": scrap, "recuperadas": rec, "pct_recuperacion": _pct(rec, scrap + rec),
        "t_v2": t_v2, "t_des": t_des,
        "pareto": _barras(pareto),
        "por_modelo": desglose("folio__modelo__nombre"),
        "por_linea": desglose("folio__linea__codigo"),
        "comp_scrap": _barras(comp_scrap),
        "dias": _barras(dias),
        "promedio_dia": round(piezas / len(dias)) if dias else 0,
    }


def atrasados(horas=24):
    """Folios que llevan más de `horas` esperando en su etapa actual."""
    from django.utils import timezone
    limite = timezone.now() - timedelta(hours=horas)
    return (Folio.objects.filter(etapa=E.VALIDACION2, creado_en__lt=limite).count()
            + Folio.objects.filter(etapa=E.DESENSAMBLE, validado_en__lt=limite).count())
