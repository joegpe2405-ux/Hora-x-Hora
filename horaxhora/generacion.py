from datetime import date, datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from horaxhora.metas import meta_de_linea, plantilla_para
from catalogo.models import Linea

from .models import HojaTurno, RegistroHora

TURNOS = (1, 2)


def _hoja_anterior(linea: Linea, fecha: date, turno: int) -> HojaTurno | None:
    return (
        HojaTurno.objects.filter(linea=linea)
        .filter(fecha__lt=fecha) | HojaTurno.objects.filter(linea=linea, fecha=fecha, turno__lt=turno)
    ).order_by("-fecha", "-turno").first()


def obtener_o_generar_hoja(linea: Linea, fecha: date, turno: int) -> HojaTurno:
    existente = HojaTurno.objects.filter(linea=linea, fecha=fecha, turno=turno).first()
    if existente:
        return existente
    previa = _hoja_anterior(linea, fecha, turno)
    try:
        with transaction.atomic():
            hoja = HojaTurno.objects.create(
                linea=linea, fecha=fecha, turno=turno,
                modelo=previa.modelo if previa else None,
                supervisor=previa.supervisor if previa else "",
                num_personas=previa.num_personas if previa else None,
                centro_trabajo=linea.centro_trabajo or (previa.centro_trabajo if previa else ""),
            )
            bloques = list(plantilla_para(linea, turno).bloques.order_by("orden"))
            primera = bloques[0].hora_inicio if bloques else None
            RegistroHora.objects.bulk_create([
                RegistroHora(
                    hoja=hoja, orden=b.orden,
                    dia_offset=1 if b.hora_inicio < primera else 0,
                    hora_inicio=b.hora_inicio, hora_fin=b.hora_fin, minutos=b.minutos,
                    meta=b.meta_manual if b.meta_manual is not None else meta_de_linea(linea, b.minutos),
                    modelo=hoja.modelo,
                )
                for b in bloques
            ])
            return hoja
    except IntegrityError:  # otra petición la creó al mismo tiempo
        return HojaTurno.objects.get(linea=linea, fecha=fecha, turno=turno)


def actualizar_metas_pendientes(linea: Linea, antes: Linea) -> int:
    """Al cambiar la meta de una línea, las horas que aún no terminan y no tienen captura toman la
    meta nueva (las hojas se generan por adelantado y guardan la meta de ese momento). Solo cambia
    las horas cuya meta era la calculada con los valores anteriores, así se respetan las metas
    manuales de la plantilla. Las horas ya capturadas o ya terminadas no cambian (no reescribe la historia)."""
    ahora = timezone.now()
    pendientes = RegistroHora.objects.filter(
        hoja__linea=linea, hoja__estado=HojaTurno.Estado.ABIERTA, real__isnull=True,
        hoja__fecha__gte=timezone.localdate() - timedelta(days=1),
    ).select_related("hoja")
    cambiados = []
    for r in pendientes:
        nueva = meta_de_linea(linea, r.minutos)
        if r.fin_dt > ahora and r.meta == meta_de_linea(antes, r.minutos) and r.meta != nueva:
            r.meta = nueva
            cambiados.append(r)
    RegistroHora.objects.bulk_update(cambiados, ["meta"])
    return len(cambiados)


def generar_hojas_del_dia(fecha: date) -> int:
    creadas = 0
    for linea in Linea.objects.filter(activa=True, en_horaxhora=True):
        for turno in TURNOS:
            if not HojaTurno.objects.filter(linea=linea, fecha=fecha, turno=turno).exists():
                obtener_o_generar_hoja(linea, fecha, turno)
                creadas += 1
    return creadas


GRACIA_INICIO = timedelta(minutes=20)  # valor de siempre; el vigente está en Administración → General: ajustes


def ubicar(linea: Linea, ahora: datetime) -> tuple[HojaTurno, RegistroHora]:
    """Hoja y bloque a capturar en 'ahora': el último bloque que ya empezó. Si ese bloque empezó
    hace menos de 20 min, se abre el anterior del mismo turno (la hora que acaba de terminar)."""
    hoy = timezone.localtime(ahora).date()
    mejor = None
    for fecha in (hoy - timedelta(days=1), hoy):
        for turno in TURNOS:
            hoja = obtener_o_generar_hoja(linea, fecha, turno)
            for reg in hoja.registros.all():
                if reg.inicio_dt <= ahora and (mejor is None or reg.inicio_dt > mejor.inicio_dt):
                    mejor = reg
    from nucleo.models import ajustes  # minutos de gracia: Administración → General: ajustes
    gracia = timedelta(minutes=ajustes().hxh_gracia_min)
    if ahora - mejor.inicio_dt < gracia and ahora < mejor.fin_dt:
        anterior = mejor.hoja.registros.filter(orden__lt=mejor.orden).order_by("-orden").first()
        if anterior and anterior.fin_dt == mejor.inicio_dt:
            mejor = anterior
    return mejor.hoja, mejor
