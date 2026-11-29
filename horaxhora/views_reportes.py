from datetime import date, timedelta
from decimal import Decimal

from django.shortcuts import render
from django.utils import timezone

from horaxhora.metas import objetivo_oee
from catalogo.models import Linea
from catalogo.plantas import lineas_visibles, planta_seleccionada
from horaxhora.generacion import ubicar
from horaxhora.resumen import filas_hoja

from .excel import exportar
from .permisos import GERENTE, roles
from .indicadores import (agrupar, calcular, pareto_defectos, pareto_paros, problemas, produccion_diaria,
                          registros_filtrados)

AGRUPACIONES = [("dia", "Día"), ("semana", "Semana"), ("mes", "Mes"), ("planta", "Planta"),
                ("linea", "Línea"), ("turno", "Turno")]
# Renglones de "Registro de problemas" en pantalla (los más recientes); el Excel trae todos.
LIMITE_LISTA = 300


def _fecha(texto, defecto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return defecto


def _filtros(request):
    hoy = timezone.localdate()
    desde = _fecha(request.GET.get("desde"), hoy - timedelta(days=6))
    hasta = _fecha(request.GET.get("hasta"), hoy)
    if desde > hasta:
        desde, hasta = hasta, desde
    lineas = [c for c in request.GET.getlist("linea") if c]
    turno = request.GET.get("turno")
    turno = int(turno) if turno in ("1", "2") else None
    planta = planta_seleccionada(request)
    return {
        "desde": desde, "hasta": hasta, "lineas_sel": lineas, "turno": turno, "planta": planta,
        "todas_lineas": lineas_visibles(request),
        "registros": registros_filtrados(desde, hasta, lineas or None, turno, planta),
    }


def _objetivo(f) -> Decimal:
    linea = Linea.objects.filter(codigo__in=f["lineas_sel"]).first() if len(f["lineas_sel"]) == 1 else None
    return objetivo_oee(linea, f["hasta"].year, f["hasta"].month, planta=f["planta"]) / 100


def _archivo(nombre, f):
    planta = f"-{f['planta'].codigo}" if f["planta"] else ""
    return f"hora-x-hora-{nombre}{planta}-{f['desde']:%Y%m%d}_{f['hasta']:%Y%m%d}.xlsx"


def _pct(v):
    return None if v is None else float(v * 100)


@roles(GERENTE)
def tablero(request):
    ahora = timezone.now()
    tarjetas = []
    for linea in lineas_visibles(request):
        hoja, actual = ubicar(linea, ahora)
        filas = [f for f in filas_hoja(hoja) if f["registro"].orden <= actual.orden]
        real = filas[-1]["real_acum"] if filas else 0
        meta = sum(f["meta"] for f in filas if f["real"] is not None)
        pendientes = [f["registro"] for f in filas if f["real"] is None and f["registro"].fin_dt <= ahora]
        tarjetas.append({
            "linea": linea, "hoja": hoja, "actual": actual, "real": real, "meta": meta,
            "meta_turno": sum(r.meta for r in hoja.registros.all()),
            "avance": (Decimal(real) / meta) if meta else None, "pendientes": pendientes,
        })
    return render(request, "reportes/tablero.html", {"tarjetas": tarjetas, "ahora": ahora})


@roles(GERENTE)
def oee(request):
    f = _filtros(request)
    por = request.GET.get("por") if request.GET.get("por") in dict(AGRUPACIONES) else "dia"
    grupos = agrupar(f["registros"], por)
    total = calcular(f["registros"])
    if request.GET.get("formato") == "xlsx":
        enc = ["Grupo", "Buenas (real)", "NG", "Total (buenas + NG)", "Meta", "Eficiencia %", "Disponibilidad %",
               "Desempeño %", "Calidad FTQ %", "Min. paro", "Horas sin justificar"]
        filas = [[g, i.buenas, i.ng, i.total, i.meta, _pct(i.eficiencia), _pct(i.disponibilidad),
                  _pct(i.desempeno), _pct(i.calidad), i.minutos_paro, i.sin_justificar]
                 for g, i in grupos + [("Total", total)]]
        return exportar("OEE", enc, filas, _archivo("oee", f))
    return render(request, "reportes/oee.html", {
        **f, "grupos": grupos, "total": total, "por": por, "agrupaciones": AGRUPACIONES,
        "objetivo": _objetivo(f),
    })


@roles(GERENTE)
def paros(request):
    f = _filtros(request)
    pareto = pareto_paros(f["registros"])
    lista = problemas(f["registros"])
    if request.GET.get("formato") == "xlsx":
        enc = ["Fecha", "Línea", "Turno", "Horario", "Buenas (real)", "Meta", "Problema", "Capturó"]
        filas = [[r.hoja.fecha, r.hoja.linea.codigo, r.hoja.turno, str(r), r.real, r.meta,
                  r.problema or "(sin justificar)", str(r.capturado_por or "")] for r in lista]
        return exportar("Paros", enc, filas, _archivo("paros", f))
    maximo = pareto[0][1] if pareto else 1
    total_lista = lista.count()
    recientes = lista.order_by("-hoja__fecha", "-hoja__turno", "-orden")[:LIMITE_LISTA]
    return render(request, "reportes/paros.html", {
        **f, "pareto": pareto, "maximo": maximo, "lista": recientes, "total_lista": total_lista,
        "mostrados": min(total_lista, LIMITE_LISTA), "total_paro": sum(m for _, m in pareto),
    })


@roles(GERENTE)
def defectos(request):
    f = _filtros(request)
    pareto = pareto_defectos(f["registros"])
    if request.GET.get("formato") == "xlsx":
        return exportar("Defectos", ["Defecto", "Piezas"], [list(p) for p in pareto], _archivo("defectos", f))
    maximo = pareto[0][1] if pareto else 1
    return render(request, "reportes/defectos.html", {**f, "pareto": pareto, "maximo": maximo,
                                                       "total": calcular(f["registros"])})


@roles(GERENTE)
def comparativo(request):
    f = _filtros(request)
    por_planta = agrupar(f["registros"], "planta")
    por_linea = agrupar(f["registros"], "linea")
    por_turno = agrupar(f["registros"], "turno")
    if request.GET.get("formato") == "xlsx":
        enc = ["Grupo", "Buenas (real)", "Total (buenas + NG)", "Meta", "Eficiencia %", "Min. paro", "NG"]
        filas = [[g, i.buenas, i.total, i.meta, _pct(i.eficiencia), i.minutos_paro, i.ng]
                 for g, i in por_planta + por_linea + por_turno]
        return exportar("Comparativo", enc, filas, _archivo("comparativo", f))
    return render(request, "reportes/comparativo.html", {
        **f, "por_planta": por_planta, "por_linea": por_linea, "por_turno": por_turno,
        "objetivo": _objetivo(f),
    })


@roles(GERENTE)
def produccion(request):
    """Piezas por día: real contra meta, por día y por línea."""
    f = _filtros(request)
    p = produccion_diaria(f["registros"])
    if request.GET.get("formato") == "xlsx":
        codigos = [c for _, cods in p["lineas"] for c in cods]
        enc = ["Fecha", *[f"{c} buenas" for c in codigos], "Total buenas", "Meta", "Cumplimiento %", "NG"]
        filas = [[d["fecha"], *[p["matriz"].get(d["fecha"], {}).get(c, {}).get("real") for c in codigos],
                  d["real"], d["meta"], _pct(d["pct"]), d["ng"]] for d in p["dias"]]
        filas.append(["Total", *[p["tot_linea"][c]["real"] for c in codigos], p["real"], p["meta"], _pct(p["pct"]), p["ng"]])
        return exportar("Producción", enc, filas, _archivo("produccion", f))
    filas = []
    for d in p["dias"]:
        celdas = p["matriz"].get(d["fecha"], {})
        filas.append({"d": d, "celdas": [[celdas.get(c) for c in cods] for _, cods in p["lineas"]]})
    totales = [[p["tot_linea"][c] for c in cods] for _, cods in p["lineas"]]
    return render(request, "reportes/produccion.html", {**f, "p": p, "filas": filas, "totales": totales})
