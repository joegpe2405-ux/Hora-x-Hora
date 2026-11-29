"""Pantallas de captura de los líderes de línea. Se entra a Hora x Hora con usuario y PIN; el líder ve aquí
solo sus líneas. En la PC compartida, la sesión del líder se cierra al guardar o tras 2 min sin uso."""
from django.contrib.auth import logout
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Linea
from catalogo.plantas import lineas_visibles
from nucleo.models import ajustes
from horaxhora.models import CategoriaParo, Modelo

from .captura import CapturaInvalida, guardar_registro, puede_editar, validar
from .generacion import ubicar
from .models import RegistroHora
from .permisos import LIDER, SESION_CAPTURA_SEG, roles  # noqa: F401  (SESION_CAPTURA_SEG: compatibilidad)


def cerrar_sesion_de_captura(request) -> None:
    """La PC de captura es compartida: la sesión de un líder (solo captura) se cierra al terminar.
    La sesión de un gerente o del administrador no se toca."""
    if request.user.is_authenticated and request.session.get("captura"):
        logout(request)


def _lineas_de(request):
    """Líneas que esa persona captura: el líder, las suyas; el administrador, todas las de la planta elegida."""
    if request.user.es_admin:
        return lineas_visibles(request)
    return request.user.lineas.filter(activa=True, en_horaxhora=True, planta__activa=True).select_related("planta").order_by(
        "planta__codigo", "codigo")


def _linea_propia(request, codigo) -> Linea:
    linea = get_object_or_404(Linea, codigo=codigo, activa=True, en_horaxhora=True)
    if not (request.user.es_admin or request.user.lineas.filter(pk=linea.pk).exists()):
        raise Http404
    return linea


@roles(LIDER)
def lineas(request):
    propias = list(_lineas_de(request))
    if len(propias) == 1 and not request.user.es_admin:
        return redirect("captura:linea", codigo=propias[0].codigo)  # una sola línea: directo a la hora actual
    return render(request, "captura/lineas.html", {"lineas": propias})


@roles(LIDER)
def linea(request, codigo):
    """Abre la hora actual de esa línea."""
    linea = _linea_propia(request, codigo)
    _, reg = ubicar(linea, timezone.now())
    return redirect("captura:hora", codigo=linea.codigo, registro_id=reg.pk)


def salir(request):
    logout(request)
    return redirect("reportes:entrar")


def _entero(valor, campo, errores, requerido=False):
    valor = (valor or "").strip()
    if valor == "":
        if requerido:
            errores[campo] = "Escribe un número."
        return None if requerido else 0
    try:
        return int(valor)
    except ValueError:
        errores[campo] = "Debe ser un número entero."
        return None


@roles(LIDER)
def hora(request, codigo, registro_id):
    linea = get_object_or_404(Linea, codigo=codigo)
    if not (request.user.es_admin or request.user.lineas.filter(pk=linea.pk).exists()):
        raise Http404
    registro = get_object_or_404(RegistroHora.objects.select_related("hoja"), pk=registro_id, hoja__linea=linea)
    hoja = registro.hoja

    tipos = list(linea.tipos_defecto.filter(activo=True))
    categorias = list(CategoriaParo.objects.filter(activa=True))
    errores, avisos = {}, []
    valores = {
        "real": "" if registro.real is None else registro.real,
        "problema": registro.problema,
        "defectos": {d.tipo_id: d.cantidad for d in registro.defectos.all()},
        "paros": {p.categoria_id: p.minutos for p in registro.paros.all()},
        "modelo": registro.modelo_id or hoja.modelo_id,
    }

    if request.method == "POST":
        post = request.POST
        real = _entero(post.get("real"), "real", errores, requerido=True)
        defectos = {t.pk: _entero(post.get(f"defecto_{t.pk}"), "defectos", errores) for t in tipos}
        paros = {c.pk: _entero(post.get(f"paro_{c.pk}"), "paros", errores) for c in categorias}
        problema = post.get("problema", "").strip()
        modelo_id = int(post["modelo"]) if post.get("modelo", "").isdigit() else None
        if modelo_id and not Modelo.objects.filter(pk=modelo_id, activo=True, lineas=linea).exists():
            errores["modelo"] = "El modelo elegido no es válido para esta línea."
        valores.update(real=post.get("real", ""), problema=problema, modelo=modelo_id,
                       defectos={k: post.get(f"defecto_{k}", "") for k in defectos},
                       paros={k: post.get(f"paro_{k}", "") for k in paros})
        if not errores:
            errores = validar(registro, real, defectos, paros)
        if not errores:
            justificado = sum(paros.values()) > 0 and problema
            if real < registro.meta and not justificado and post.get("confirmar_faltante") != "1":
                avisos = [f"Faltan {registro.meta - real} piezas: registra el problema y los minutos de paro."]
            else:
                try:
                    guardar_registro(registro, request.user, real, defectos, paros, problema, modelo_id,
                                     encabezado=_encabezado(post))
                except CapturaInvalida as e:
                    errores = e.errores
                else:
                    nombre = str(request.user)
                    sesion_de_captura = bool(request.session.get("captura")) and ajustes().hxh_cerrar_al_guardar
                    if sesion_de_captura:
                        cerrar_sesion_de_captura(request)
                    return render(request, "captura/guardado.html", {
                        "registro": registro, "linea": linea, "nombre": nombre,
                        "sesion_cerrada": sesion_de_captura,
                    })

    capturados = hoja.registros.filter(orden__lte=registro.orden)
    contexto = {
        "linea": linea, "hoja": hoja, "registro": registro,
        "tipos": [(t, valores["defectos"].get(t.pk, "")) for t in tipos],
        "categorias": [(c, valores["paros"].get(c.pk, "")) for c in categorias],
        "valores": valores, "errores": errores, "avisos": avisos,
        "editable": puede_editar(hoja, request.user),
        "primera_captura": not hoja.registros.filter(real__isnull=False).exists(),
        "modelos": Modelo.objects.filter(activo=True, lineas=linea),
        "meta_acum": capturados.aggregate(s=Sum("meta"))["s"] or 0,
        "real_acum": hoja.registros.filter(orden__lt=registro.orden).aggregate(s=Sum("real"))["s"] or 0,
        "bloques": hoja.registros.all(),
        "url_hoja": reverse("hoja:detalle", args=[linea.codigo, hoja.fecha.isoformat(), hoja.turno]),
        "sesion_de_captura": bool(request.session.get("captura")),
        "inactividad_ms": ajustes().hxh_inactividad_min * 60_000,
        "varias_lineas": request.user.es_admin or request.user.lineas.filter(activa=True, en_horaxhora=True).count() > 1,
    }
    return render(request, "captura/hora.html", contexto)


def _encabezado(post) -> dict:
    datos = {}
    for campo in ("supervisor", "centro_trabajo"):
        if campo in post:
            datos[campo] = post.get(campo, "").strip()
    if post.get("num_personas", "").strip().isdigit():
        datos["num_personas"] = int(post["num_personas"])
    return datos
