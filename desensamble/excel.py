"""Exporta los folios filtrados a Excel: una hoja de folios, una de fallas y una de componentes."""
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def _hora(dt):
    return timezone.localtime(dt).replace(tzinfo=None) if dt else None


def _hoja(wb, titulo, encabezados, filas):
    ws = wb.create_sheet(titulo)
    ws.append(encabezados)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E5F")
    for fila in filas:
        ws.append(fila)
    for i, enc in enumerate(encabezados, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, len(enc) + 4)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def generar(folios) -> bytes:
    folios = list(folios.select_related("linea", "modelo", "creado_por", "validado_por", "cerrado_por")
                  .prefetch_related("fallas__falla", "fallas__operacion", "componentes").order_by("id"))
    wb = Workbook()
    wb.remove(wb.active)

    base = lambda f: [f.numero, f.get_etapa_display(), f.get_tipo_display(), f.linea.codigo, f.fecha,
                      f.get_turno_display(), f.modelo.nombre]
    enc_base = ["Folio", "Etapa", "Tipo", "Línea", "Fecha", "Turno", "Modelo"]
    op = lambda renglon: str(renglon.operacion) if renglon.operacion else None  # noqa: E731

    filas = []
    for f in folios:
        plan, res = f.plan(), f.resultado()
        filas.append(base(f) + [
            f.cantidad, plan["scrap"], plan["recuperar"],
            res["scrap"] if f.cerrado_en else None, res["recuperadas"] if f.cerrado_en else None,
            str(f.creado_por), _hora(f.creado_en), str(f.validado_por or ""), _hora(f.validado_en),
            str(f.cerrado_por or ""), _hora(f.cerrado_en), f.obs_v1, f.obs_v2, f.obs_des, f.motivo_cancelacion])
    _hoja(wb, "Folios", enc_base + [
        "Cantidad total", "Plan scrap (piezas)", "Plan recuperar (piezas)", "Componentes a scrap",
        "Componentes recuperados", "Auditor", "Validación 1", "Ing. de Calidad", "Validación 2",
        "Desensamble", "Cierre", "Obs. auditor", "Obs. calidad", "Obs. desensamble", "Motivo de cancelación"], filas)

    _hoja(wb, "Fallas", enc_base + ["Falla", "Operación", "Estatus", "Piezas"],
          [base(f) + [x.falla.nombre, op(x), x.get_estatus_display(), x.cantidad]
           for f in folios for x in f.fallas.all()])

    _hoja(wb, "Componentes", enc_base + ["Componente", "No. de parte", "Disposición (raw)",
                                         "Cantidad", "Scrap", "Recuperadas"],
          [base(f) + [c.nombre, c.no_parte, c.get_disposicion_display() if c.disposicion else None,
                      c.cantidad, c.scrap, c.recuperadas]
           for f in folios for c in f.componentes.all()])

    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()
