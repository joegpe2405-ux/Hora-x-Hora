"""Auditoría de Hora x Hora: buscar cualquier hoja de turno (aunque sea de hace años) para mostrarla a un cliente."""
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.utils import timezone

from catalogo.models import Linea
from catalogo.plantas import planta_seleccionada

from .archivo import NO_CORRECCION, ruta_de
from .excel import exportar
from .permisos import GERENTE, roles
from .models import Bitacora, HojaTurno, RegistroHora
from .views_reportes import _fecha

LIMITE = 500  # renglones en pantalla; el Excel trae todos


def _cambios():
    """Correcciones: cambios a un dato que ya tenía valor (la primera captura de cada hora no cuenta)."""
    return Coalesce(Subquery(
        Bitacora.objects.filter(hoja=OuterRef("pk")).exclude(valor_anterior="").exclude(campo__in=NO_CORRECCION).order_by().values("hoja")
        .annotate(n=Count("pk")).values("n"), output_field=IntegerField()), 0)


@roles(GERENTE)
def auditoria(request):
    hoy = timezone.localdate()
    g = request.GET
    desde = _fecha(g.get("desde"), hoy - timedelta(days=30))
    hasta = _fecha(g.get("hasta"), hoy)
    if desde > hasta:
        desde, hasta = hasta, desde
    planta = planta_seleccionada(request)
    # Todas las líneas, también las que ya no están activas: una auditoría puede pedir una hoja de una línea vieja
    lineas = Linea.objects.select_related("planta")
    if planta:
        lineas = lineas.filter(planta=planta)
    linea = g.get("linea") or ""
    turno = int(g["turno"]) if g.get("turno") in ("1", "2") else None
    estado = g.get("estado") if g.get("estado") in HojaTurno.Estado.values else ""
    vacias = g.get("hojas") == "todas"

    hojas = HojaTurno.objects.filter(fecha__range=(desde, hasta), linea__in=lineas)
    if linea:
        hojas = hojas.filter(linea__codigo=linea)
    if turno:
        hojas = hojas.filter(turno=turno)
    if estado:
        hojas = hojas.filter(estado=estado)
    if not vacias:
        capturadas = RegistroHora.objects.filter(real__isnull=False).values("hoja_id")
        hojas = hojas.filter(Q(pk__in=capturadas) | ~Q(estado=HojaTurno.Estado.ABIERTA))
    hojas = (hojas.select_related("linea__planta", "modelo", "confirmada_lider_por", "confirmada_gerente_por")
             .annotate(meta_total=Sum("registros__meta"), real_total=Sum("registros__real"), cambios=_cambios())
             .order_by("-fecha", "linea__codigo", "turno"))

    if g.get("formato") == "xlsx":
        enc = ["Fecha", "Planta", "Línea", "Turno", "Modelo", "Supervisor", "Meta", "Real (buenas)", "Estado",
               "Confirmó líder", "Fecha confirmación líder", "Confirmó gerente", "Fecha confirmación gerente",
               "Correcciones", "Archivo de auditoría"]
        filas = [[h.fecha, str(h.linea.planta), h.linea.codigo, h.turno, str(h.modelo or ""), h.supervisor,
                  h.meta_total, h.real_total, h.get_estado_display(), str(h.confirmada_lider_por or ""),
                  _local(h.confirmada_lider_en), str(h.confirmada_gerente_por or ""), _local(h.confirmada_gerente_en),
                  h.cambios, str(ruta_de(h))] for h in hojas]
        return exportar("Auditoría", enc, filas, f"auditoria-hora-x-hora-{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx")

    total = hojas.count()
    primera = HojaTurno.objects.order_by("fecha").values_list("fecha", flat=True).first()
    return render(request, "reportes/auditoria.html", {
        "hojas": hojas[:LIMITE], "total": total, "limite": LIMITE,
        "desde": desde, "hasta": hasta, "lineas": lineas, "linea": linea, "turno": turno,
        "estado": estado, "estados": HojaTurno.Estado.choices, "vacias": vacias, "primera": primera,
        "carpeta_archivo": settings.PLAT_ARCHIVO_HXH, "carpeta_respaldos": settings.PLAT_RESPALDOS,
    })


def _local(momento):
    return timezone.localtime(momento).replace(tzinfo=None) if momento else None
