from django.db.models import Q

from horaxhora.models import CategoriaParo

from .models import HojaTurno


def filas_hoja(hoja: HojaTurno) -> list[dict]:
    """Filas de la hoja con acumulados, como en el formato de papel."""
    tipos, categorias = columnas(hoja)
    registros = hoja.registros.prefetch_related("defectos__tipo", "paros__categoria").select_related(
        "modelo", "capturado_por")
    filas, meta_acum, real_acum = [], 0, 0
    defectos_acum = dict.fromkeys(tipos, 0)
    for r in registros:
        meta_acum += r.meta
        defectos = dict.fromkeys(tipos, 0)
        for d in r.defectos.all():
            defectos[d.tipo.nombre] = d.cantidad
        paros = dict.fromkeys(categorias, 0)
        for p in r.paros.all():
            paros[p.categoria.nombre] = p.minutos
        if r.real is None:
            estado = "sin_capturar"
        else:
            real_acum += r.real
            for k, v in defectos.items():
                defectos_acum[k] = defectos_acum.get(k, 0) + v
            estado = "ok" if r.real >= r.meta else "bajo"
        filas.append({
            "registro": r, "meta": r.meta, "meta_acum": meta_acum, "real": r.real, "real_acum": real_acum,
            "defectos": defectos, "defectos_acum": dict(defectos_acum), "paros": paros, "estado": estado,
        })
    return filas


def columnas(hoja: HojaTurno) -> tuple[list[str], list[str]]:
    """Columnas de defectos y de paros de la hoja: las activas, más las que ya se desactivaron pero
    tienen algo capturado en esta hoja (para que una hoja vieja se siga viendo completa en una auditoría)."""
    tipos = hoja.linea.tipos_defecto.filter(
        Q(activo=True) | Q(defectohora__registro__hoja=hoja, defectohora__cantidad__gt=0)).distinct()
    categorias = CategoriaParo.objects.filter(
        Q(activa=True) | Q(parohora__registro__hoja=hoja, parohora__minutos__gt=0)).distinct()
    return [t.nombre for t in tipos], [c.nombre for c in categorias]
