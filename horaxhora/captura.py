"""Reglas de negocio de la captura hora por hora y de la confirmación de turnos."""
from django.db import transaction
from django.utils import timezone

from cuentas.models import Usuario

from . import roles
from .models import Modelo
from .models import Bitacora, DefectoHora, HojaTurno, ParoHora, RegistroHora

Estado = HojaTurno.Estado


class CapturaInvalida(Exception):
    def __init__(self, errores: dict[str, str]):
        self.errores = errores
        super().__init__("; ".join(errores.values()))


def _es_lider_de(usuario: Usuario, hoja: HojaTurno) -> bool:
    return roles.tiene_rol(usuario, roles.LIDER) and usuario.lineas.filter(pk=hoja.linea_id).exists()


def puede_editar(hoja: HojaTurno, usuario: Usuario) -> bool:
    if usuario.es_admin:
        return True
    return _es_lider_de(usuario, hoja) and hoja.estado in (Estado.ABIERTA, Estado.CONFIRMADA_LIDER)


def sin_justificar(registro: RegistroHora) -> bool:
    if registro.real is None or registro.real >= registro.meta:
        return False
    hay_paro = registro.paros.filter(minutos__gt=0).exists()
    return not (hay_paro and registro.problema.strip())


def _log(usuario, hoja, registro, campo, antes, despues):
    if str(antes if antes is not None else "") != str(despues if despues is not None else ""):
        Bitacora.objects.create(
            usuario=usuario, hoja=hoja, registro=registro, campo=campo,
            valor_anterior="" if antes is None else str(antes),
            valor_nuevo="" if despues is None else str(despues),
        )


def guardar_registro(
    registro: RegistroHora, usuario: Usuario, real: int, defectos: dict[int, int],
    paros: dict[int, int], problema: str, modelo_id: int | None = None,
    encabezado: dict | None = None,
) -> list[str]:
    """Guarda una hora. 'encabezado' (supervisor, num_personas, centro_trabajo) actualiza la hoja."""
    hoja = registro.hoja
    if not puede_editar(hoja, usuario):
        raise CapturaInvalida({"permiso": "No tienes permiso para modificar esta hoja."})
    errores = validar(registro, real, defectos, paros)
    if errores:
        raise CapturaInvalida(errores)

    problema = (problema or "").strip()
    editables = ("supervisor", "num_personas") if hoja.linea.centro_trabajo else (
        "supervisor", "num_personas", "centro_trabajo")  # un centro fijo de la línea no se cambia al capturar
    with transaction.atomic():
        for campo in editables:
            if encabezado and campo in encabezado:
                _log(usuario, hoja, None, campo, getattr(hoja, campo), encabezado[campo])
                setattr(hoja, campo, encabezado[campo])
        if modelo_id and not hoja.registros.filter(real__isnull=False).exists():
            hoja.modelo_id = modelo_id
        hoja.save()
        _guardar(registro, usuario, hoja, real, defectos, paros, problema, modelo_id)

    if real < registro.meta and (sum(paros.values()) == 0 or not problema):
        return [f"Faltan {registro.meta - real} piezas: registra el problema y los minutos de paro."]
    return []


def validar(registro: RegistroHora, real, defectos: dict[int, int], paros: dict[int, int]) -> dict[str, str]:
    """La producción real son las piezas BUENAS y las NG van aparte (total = buenas + NG),
    así que puede haber 0 buenas y 70 NG en una hora."""
    errores = {}
    if real is None or real < 0:
        errores["real"] = "La producción real debe ser un número mayor o igual a 0."
    if any(v < 0 for v in defectos.values()):
        errores["defectos"] = "Los defectos no pueden ser negativos."
    if any(v < 0 for v in paros.values()):
        errores["paros"] = "Los minutos de paro no pueden ser negativos."
    if "paros" not in errores and sum(paros.values()) > registro.minutos:
        errores["paros"] = (
            f"Los minutos de paro ({sum(paros.values())}) no pueden pasar de los {registro.minutos} minutos del bloque."
        )
    return errores


def _guardar(registro, usuario, hoja, real, defectos, paros, problema, modelo_id):
    _log(usuario, hoja, registro, "real", registro.real, real)
    _log(usuario, hoja, registro, "problema", registro.problema, problema)
    if registro.capturado_por_id and registro.capturado_por_id != usuario.pk:
        # Otra persona vuelve a guardar la hora: queda en la bitácora aunque no cambie ningún dato
        _log(usuario, hoja, registro, "capturado_por", registro.capturado_por, usuario)
    registro.real = real
    registro.problema = problema
    registro.capturado_por = usuario
    registro.capturado_en = timezone.now()
    if modelo_id and modelo_id != registro.modelo_id:
        _log(usuario, hoja, registro, "modelo", registro.modelo, Modelo.objects.filter(pk=modelo_id).first())
        hoja.registros.filter(orden__gt=registro.orden, real__isnull=True).update(modelo_id=modelo_id)
        registro.modelo_id = modelo_id
    registro.save()

    for tipo_id, cantidad in defectos.items():
        d, nuevo = DefectoHora.objects.get_or_create(registro=registro, tipo_id=tipo_id)
        _log(usuario, hoja, registro, f"defecto:{d.tipo}", None if nuevo else d.cantidad, cantidad)
        d.cantidad = cantidad
        d.save()
    for cat_id, minutos in paros.items():
        p, nuevo = ParoHora.objects.get_or_create(registro=registro, categoria_id=cat_id)
        _log(usuario, hoja, registro, f"paro:{p.categoria}", None if nuevo else p.minutos, minutos)
        p.minutos = minutos
        p.save()


def confirmar_lider(hoja: HojaTurno, usuario: Usuario) -> None:
    if not (_es_lider_de(usuario, hoja) or usuario.es_admin):
        raise CapturaInvalida({"permiso": "Solo un líder de esta línea puede confirmar el turno."})
    if hoja.estado != Estado.ABIERTA:
        raise CapturaInvalida({"estado": "El turno ya fue confirmado o no tiene producción."})
    if not hoja.registros.filter(real__isnull=False).exists():
        raise CapturaInvalida({"estado": "No hay horas capturadas. Si no se trabajó (día festivo, sin luz, etc.), "
                                         "usa «Sin producción»."})
    hoja.estado = Estado.CONFIRMADA_LIDER
    hoja.confirmada_lider_por = usuario
    hoja.confirmada_lider_en = timezone.now()
    hoja.save()


def confirmar_gerente(hoja: HojaTurno, usuario: Usuario) -> None:
    if not roles.tiene_rol(usuario, roles.GERENTE) and not usuario.es_admin:
        raise CapturaInvalida({"permiso": "Solo el gerente de producción puede dar esta confirmación."})
    if hoja.estado != Estado.CONFIRMADA_LIDER:
        raise CapturaInvalida({"estado": "Primero debe confirmar el líder de turno."})
    hoja.estado = Estado.CONFIRMADA_GERENTE
    hoja.confirmada_gerente_por = usuario
    hoja.confirmada_gerente_en = timezone.now()
    hoja.save()


def marcar_sin_produccion(hoja: HojaTurno, usuario: Usuario) -> None:
    if not (_es_lider_de(usuario, hoja) or usuario.es_admin):
        raise CapturaInvalida({"permiso": "Solo un líder de esta línea o el administrador."})
    if hoja.registros.filter(real__isnull=False).exists():
        raise CapturaInvalida({"estado": "La hoja ya tiene horas capturadas."})
    hoja.estado = Estado.SIN_PRODUCCION
    hoja.save()
    Bitacora.objects.create(usuario=usuario, hoja=hoja, campo="estado", valor_nuevo=hoja.estado)
