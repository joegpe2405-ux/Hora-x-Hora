"""Los reportes que se mandan a DingTalk, en markdown de DingTalk (pocas líneas, para leer en el celular).

Cada función recibe la hora que se reporta [desde, hasta) y desde cuándo se suma el día, y regresa
Reporte(titulo, texto, hubo_movimiento). Para agregar Hora x Hora: una función aquí y su renglón en REPORTES de
models.py y en FUNCIONES de abajo.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone


@dataclass
class Reporte:
    titulo: str
    texto: str
    hubo_movimiento: bool
    png: bytes | None = None  # la gráfica, si el robot la pide


def _n(x) -> str:
    return f"{x:,}"


def _base_es_demo() -> bool:
    return "demo" in str(settings.DATABASES["default"]["NAME"]).lower()


def _pie(hasta: datetime) -> str:
    from nucleo.models import ajustes
    demo = " · **DEMO (datos de prueba)**" if _base_es_demo() else ""
    return f"###### {ajustes().nombre} · {timezone.localtime(hasta):%d/%m/%Y %H:%M}{demo}"


def desensamble(desde: datetime, hasta: datetime, inicio_dia: datetime, prueba: bool = False,
                barras: bool = False) -> Reporte:
    from desensamble.indicadores import atrasados
    from desensamble.models import Folio, FolioComponente, FolioFalla
    E = Folio.Etapa

    def resultado(folios):
        r = FolioComponente.objects.filter(folio__in=folios).aggregate(s=Sum("scrap"), r=Sum("recuperadas"))
        return r["s"] or 0, r["r"] or 0

    def plan(folios):
        """Lo que Calidad decidió: fallas en válvula completa, disposición de cada pieza en raw."""
        tot = Counter()
        for est, n in (FolioFalla.objects.filter(folio__in=folios, folio__tipo=Folio.Tipo.COMPLETA)
                       .values_list("estatus").annotate(n=Sum("cantidad")).order_by()):
            tot[est] += n
        for est, n in (FolioComponente.objects.filter(folio__in=folios, folio__tipo=Folio.Tipo.RAW,
                                                      disposicion__in=FolioFalla.Estatus.values)
                       .values_list("disposicion").annotate(n=Sum("cantidad")).order_by()):
            tot[est] += n
        return tot["SCRAP"], tot["RECUPERAR"]

    def piezas(folios):
        return folios.aggregate(p=Sum("cantidad"))["p"] or 0

    vivos = Folio.objects.exclude(etapa=E.CANCELADO)
    # --- En la hora
    h_nuevos = vivos.filter(creado_en__gte=desde, creado_en__lt=hasta)
    h_validados = vivos.filter(validado_en__gte=desde, validado_en__lt=hasta)
    h_cerrados = vivos.filter(etapa=E.FINAL, cerrado_en__gte=desde, cerrado_en__lt=hasta)
    h_cancelados = Folio.objects.filter(etapa=E.CANCELADO, cancelado_en__gte=desde, cancelado_en__lt=hasta)
    n_nuevos, n_val, n_cer, n_can = h_nuevos.count(), h_validados.count(), h_cerrados.count(), h_cancelados.count()
    movimiento = bool(n_nuevos or n_val or n_cer or n_can)

    # --- En el día (desde inicio_dia hasta el final de la hora reportada)
    d_nuevos = vivos.filter(creado_en__gte=inicio_dia, creado_en__lt=hasta)
    d_validados = vivos.filter(validado_en__gte=inicio_dia, validado_en__lt=hasta)
    d_cerrados = vivos.filter(etapa=E.FINAL, cerrado_en__gte=inicio_dia, cerrado_en__lt=hasta)
    d_scrap, d_rec = resultado(d_cerrados)
    p_scrap, p_rec = plan(d_validados)
    fallas = (FolioFalla.objects.filter(folio__in=d_nuevos).values_list("falla__nombre").annotate(n=Sum("cantidad"))
              .order_by("-n", "falla__nombre")[:3])
    por_linea = (d_nuevos.values_list("linea__codigo").annotate(n=Sum("cantidad")).order_by("-n", "linea__codigo"))

    # --- Ahora mismo
    en_v2 = Folio.objects.filter(etapa=E.VALIDACION2).count()
    en_des = Folio.objects.filter(etapa=E.DESENSAMBLE).count()
    viejos = atrasados(24)

    d, h = timezone.localtime(desde), timezone.localtime(hasta)
    ini = timezone.localtime(inicio_dia)
    hora = f"{d:%H:%M} a {h:%H:%M}"
    titulo = f"{'Prueba · ' if prueba else ''}Desensamble {hora}"
    r = [f"#### {'🧪 PRUEBA · ' if prueba else ''}Desensamble · {hora}", ""]

    r += ["**En la hora**", ""]
    if movimiento:
        r.append(f"- Folios levantados: {_n(n_nuevos)}" + (f" ({_n(piezas(h_nuevos))} piezas)" if n_nuevos else ""))
        r.append(f"- Validados por Calidad: {_n(n_val)}")
        linea = f"- Cerrados en Desensamble: {_n(n_cer)}"
        if n_cer:
            s, rc = resultado(h_cerrados)
            linea += f" · scrap {_n(s)} · recuperadas {_n(rc)}"
        r.append(linea)
        if n_can:
            r.append(f"- Cancelados: {_n(n_can)}")
    else:
        r.append("- Sin movimiento")
    r.append("")

    # «del 23/11» cuando el día empezó ayer (horario que cruza la medianoche)
    otro_dia = f" del {ini:%d/%m}" if ini.date() != (h - timedelta(minutes=1)).date() else ""
    r += [f"**Hoy desde las {ini:%H:%M}{otro_dia}**", ""]
    r.append(f"- Folios: {_n(d_nuevos.count())} ({_n(piezas(d_nuevos))} piezas) · cerrados {_n(d_cerrados.count())}")
    if por_linea and not barras:
        r.append("- Piezas por línea: " + " · ".join(f"{c} {_n(n)}" for c, n in por_linea))
    if p_scrap or p_rec:
        r.append(f"- Calidad marcó: scrap {_n(p_scrap)} · recuperar {_n(p_rec)}")
    if d_scrap or d_rec:
        pct = round(100 * d_rec / (d_scrap + d_rec))
        r.append(f"- Desensamble: scrap {_n(d_scrap)} · recuperadas {_n(d_rec)} ({pct}% recuperado)")
    if fallas and not barras:
        r.append("- Fallas principales: " + " · ".join(f"{nombre} {_n(n)}" for nombre, n in fallas))
    r.append("")
    if barras:
        from .grafica import barras_desensamble
        r += barras_desensamble(inicio_dia, hasta)

    r += ["**Pendientes ahora**", ""]
    r.append(f"- En Validación 2: {_n(en_v2)} · en Desensamble: {_n(en_des)}")
    if viejos:
        r.append(f"- ⚠️ {_n(viejos)} con más de 24 h esperando")
    r += ["", _pie(hasta)]
    return Reporte(titulo, "\n".join(r), movimiento)


def _corto(texto: str, largo: int = 70) -> str:
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + "…"


def horaxhora(desde: datetime, hasta: datetime, inicio_dia: datetime, prueba: bool = False,
              barras: bool = False) -> Reporte:
    """Cada línea: la hora que terminó (real contra meta, NG, paro y problema) y lo que lleva del día. Solo lee las
    hojas que ya existen (no crea ninguna)."""
    from catalogo.models import Linea
    from horaxhora.models import DefectoHora, HojaTurno, ParoHora, RegistroHora

    lineas = list(Linea.objects.filter(activa=True, en_horaxhora=True).select_related("planta")
                  .order_by("planta__orden", "codigo"))
    fechas = {(inicio_dia - timedelta(days=1)).date(), inicio_dia.date(), (hasta - timedelta(minutes=1)).date()}
    registros = [r for r in (RegistroHora.objects
                             .filter(hoja__fecha__in=fechas, hoja__linea__in=lineas)
                             .exclude(hoja__estado=HojaTurno.Estado.SIN_PRODUCCION)
                             .select_related("hoja__linea"))
                 if inicio_dia < r.fin_dt <= hasta]
    de_la_hora = [r for r in registros if r.fin_dt > desde]
    capturados = [r for r in registros if r.real is not None]

    def sumas(regs):
        ids = [r.pk for r in regs]
        ng = DefectoHora.objects.filter(registro_id__in=ids).aggregate(s=Sum("cantidad"))["s"] or 0
        paro = ParoHora.objects.filter(registro_id__in=ids).aggregate(s=Sum("minutos"))["s"] or 0
        return sum(r.real for r in regs), sum(r.meta for r in regs), ng, paro

    def pct(real, meta):
        return f"{round(100 * real / meta)}%" if meta else "—"

    d, h = timezone.localtime(desde), timezone.localtime(hasta)
    ini = timezone.localtime(inicio_dia)
    hora = f"{d:%H:%M} a {h:%H:%M}"
    titulo = f"{'Prueba · ' if prueba else ''}Hora x Hora {hora}"
    r = [f"#### {'🧪 PRUEBA · ' if prueba else ''}Hora x Hora · {hora}", "", "**En la hora**", ""]

    movimiento = bool(de_la_hora)
    if not de_la_hora:
        r.append("- Sin horas programadas")
    for linea in lineas:
        regs = [x for x in de_la_hora if x.hoja.linea_id == linea.pk]
        if not regs:
            continue
        hechos = [x for x in regs if x.real is not None]
        if not hechos:
            r.append(f"- ⏳ {linea.codigo}: sin capturar")
            continue
        real, meta, ng, paro = sumas(hechos)
        marca = "✅" if real >= meta else "⚠️"
        extra = []
        if ng:
            extra.append(f"NG {_n(ng)}")
        if paro:
            extra.append(f"paro {_n(paro)} min")
        problema = "; ".join(_corto(x.problema) for x in hechos if x.problema.strip())
        if problema:
            extra.append(problema)
        falta = " (falta capturar una parte)" if len(hechos) < len(regs) else ""
        r.append(f"- {marca} {linea.codigo}: {_n(real)} / {_n(meta)} ({pct(real, meta)})"
                 + (" · " + " · ".join(extra) if extra else "") + falta)
    r.append("")

    otro_dia = f" del {ini:%d/%m}" if ini.date() != (h - timedelta(minutes=1)).date() else ""
    r += [f"**Hoy desde las {ini:%H:%M}{otro_dia}**", ""]
    if capturados:
        real, meta, ng, paro = sumas(capturados)
        r.append(f"- Total: {_n(real)} / {_n(meta)} piezas ({pct(real, meta)})"
                 + (f" · NG {_n(ng)}" if ng else "") + (f" · paro {_n(paro)} min" if paro else ""))
        filas = []
        for linea in lineas:
            regs = [x for x in capturados if x.hoja.linea_id == linea.pk]
            if regs:
                filas.append((linea.codigo, sum(x.real for x in regs), sum(x.meta for x in regs)))
        if not barras:
            r.append("- Por línea: " + " · ".join(f"{c} {pct(real, meta)}" for c, real, meta in filas))
        ids = [x.pk for x in capturados]
        paros = (ParoHora.objects.filter(registro_id__in=ids, minutos__gt=0).values_list("categoria__nombre")
                 .annotate(s=Sum("minutos")).order_by("-s", "categoria__nombre")[:3])
        defectos = (DefectoHora.objects.filter(registro_id__in=ids, cantidad__gt=0).values_list("tipo__nombre")
                    .annotate(s=Sum("cantidad")).order_by("-s", "tipo__nombre")[:3])
        if paros:
            r.append("- Paros principales: " + " · ".join(f"{n} {_n(m)} min" for n, m in paros))
        if defectos:
            r.append("- Defectos principales: " + " · ".join(f"{n} {_n(c)}" for n, c in defectos))
        if barras:
            r += ["", "**Avance contra la meta** (🟩 hecho · ⬜ falta)", ""]
            for codigo, real, meta in filas:
                llenos = min(10, int(10 * real / meta)) if meta else 10  # lleno solo al llegar a la meta
                llenos = max(llenos, 1) if real else llenos
                r.append(f"- {'🟩' * llenos}{'⬜' * (10 - llenos)} {pct(real, meta)} · {codigo} "
                         f"{_n(real)} / {_n(meta)}")
            r.append("")
    else:
        r.append("- Todavía no hay horas capturadas")
    pendientes = len([x for x in registros if x.real is None])
    if pendientes:
        r.append(f"- ⏳ {_n(pendientes)} hora(s) sin capturar")
    r += ["", _pie(hasta)]
    return Reporte(titulo, "\n".join(r).replace("\n\n\n", "\n\n"), movimiento)


FUNCIONES = {"desensamble": desensamble, "horaxhora": horaxhora}
