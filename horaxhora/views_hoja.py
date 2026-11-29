"""Vista de la hoja de turno, impresión y confirmaciones.

El gerente ve las hojas de todas las líneas; el líder, solo las de sus líneas. Quien confirma es quien está
en sesión, y firma con su PIN."""
from datetime import date, timedelta

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Linea
from cuentas.pin import verificar_pin_con_bloqueo

from . import permisos
from .archivo import historial
from .captura import CapturaInvalida, confirmar_gerente, confirmar_lider, marcar_sin_produccion
from .generacion import obtener_o_generar_hoja
from .models import HojaTurno
from .resumen import columnas, filas_hoja
from .permisos import GERENTE, LIDER, roles
from .views_captura import cerrar_sesion_de_captura


def _fecha(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise Http404


# Por URL solo se generan hojas hasta un mes adelante; más allá solo se muestran si ya existen.
# (Antes, abrir una dirección con cualquier fecha, p. ej. 2099, creaba esa hoja en la base.)
DIAS_ADELANTE = 31


def _hoja(linea: Linea, fecha: date, turno: int) -> HojaTurno:
    if fecha <= timezone.localdate() + timedelta(days=DIAS_ADELANTE):
        return obtener_o_generar_hoja(linea, fecha, turno)
    return get_object_or_404(HojaTurno, linea=linea, fecha=fecha, turno=turno)


def _contexto_hoja(hoja: HojaTurno) -> dict:
    tipos, categorias = columnas(hoja)
    filas = filas_hoja(hoja)
    for f in filas:
        f["defectos_lista"] = [(f["defectos"][t], f["defectos_acum"][t]) for t in tipos]
        f["paros_lista"] = [f["paros"][c] for c in categorias]
    ultima = filas[-1] if filas else None
    return {
        "hoja": hoja, "filas": filas, "tipos": tipos, "categorias": categorias,
        "total_paros": [sum(f["paros"][c] for f in filas) for c in categorias],
        "ultima": ultima,
    }


def _linea_visible(request, codigo) -> Linea:
    linea = get_object_or_404(Linea, codigo=codigo)
    if not permisos.puede_ver_linea(request.user, linea):
        raise Http404
    return linea


@roles(LIDER, GERENTE)
def detalle(request, codigo, fecha, turno):
    linea = _linea_visible(request, codigo)
    if turno not in (1, 2):
        raise Http404
    hoja = _hoja(linea, _fecha(fecha), turno)
    ctx = _contexto_hoja(hoja)
    ctx["historial"] = historial(hoja)
    ctx["otro_turno"] = reverse("hoja:detalle", args=[codigo, fecha, 2 if turno == 1 else 1])
    lineas = Linea.objects.filter(activa=True, en_horaxhora=True, planta=linea.planta_id)
    if not permisos.tiene(request.user, GERENTE):
        lineas = lineas.filter(pk__in=request.user.lineas.values("pk"))
    ctx["lineas"] = lineas
    u = request.user
    ctx["acciones"] = [
        (clave, texto) for clave, texto, puede in (
            ("lider", "Confirmar como líder de turno",
             hoja.estado == HojaTurno.Estado.ABIERTA and (u.es_admin or permisos.tiene_rol_en_linea(u, LIDER, linea))),
            ("gerente", "Confirmar como gerente",
             hoja.estado == HojaTurno.Estado.CONFIRMADA_LIDER and permisos.tiene(u, GERENTE)),
            ("sin_produccion", "Marcar turno sin producción",
             hoja.estado == HojaTurno.Estado.ABIERTA and not (ctx["ultima"] and ctx["ultima"]["real_acum"])
             and (u.es_admin or permisos.tiene_rol_en_linea(u, LIDER, linea))),
        ) if puede
    ]
    return render(request, "hoja/detalle.html", ctx)


@roles(LIDER, GERENTE)
def imprimir(request, codigo, fecha):
    linea = _linea_visible(request, codigo)
    dia = _fecha(fecha)
    hojas = [_contexto_hoja(_hoja(linea, dia, t)) for t in (1, 2)]
    return render(request, "hoja/imprimir.html", {"linea": linea, "fecha": dia, "hojas": hojas})


@roles(LIDER, GERENTE)
def confirmar(request, hoja_id):
    hoja = get_object_or_404(HojaTurno, pk=hoja_id)
    if not permisos.puede_ver_linea(request.user, hoja.linea):
        raise Http404
    destino = reverse("hoja:detalle", args=[hoja.linea.codigo, hoja.fecha.isoformat(), hoja.turno])
    if request.method != "POST":
        return redirect(destino)
    usuario = request.user  # confirma quien está en sesión; el PIN es su firma
    if usuario.pin_hash:
        error = verificar_pin_con_bloqueo(usuario, request.POST.get("pin", ""), request)
    else:  # administrador sin PIN: firma con su contraseña
        error = None if usuario.check_password(request.POST.get("pin", "")) else "PIN incorrecto."
    if error:
        messages.error(request, error)
        return redirect(destino)
    accion = request.POST.get("accion")
    acciones = {"lider": confirmar_lider, "gerente": confirmar_gerente, "sin_produccion": marcar_sin_produccion}
    try:
        if accion not in acciones:
            raise CapturaInvalida({"accion": "Acción no válida."})
        acciones[accion](hoja, usuario)
    except CapturaInvalida as e:
        for m in e.errores.values():
            messages.error(request, m)
    else:
        messages.success(request, f"Listo: {hoja.get_estado_display()} ({usuario}).")
    if request.session.get("captura"):
        cerrar_sesion_de_captura(request)  # PC compartida: el líder termina su turno y se cierra su sesión
        return redirect("reportes:entrar")
    return redirect(destino)
