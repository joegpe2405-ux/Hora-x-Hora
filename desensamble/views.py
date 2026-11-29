import re
from collections import defaultdict
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from catalogo.models import Linea, Operacion

from . import excel, indicadores, servicios
from .models import Componente, Falla, Folio, FolioComponente, FolioFalla, Modelo
from .permisos import AUDITOR, CONSULTA, DESENSAMBLE, INGENIERO, inicio_de, roles, tiene

E = Folio.Etapa
LECTORES = (INGENIERO, DESENSAMBLE, CONSULTA)  # roles que consultan folios con sus pantallas de siempre
# El auditor crea folios y además los consulta en su propia pestaña («Consultar folios»), solo para ver.


def _folios():
    return Folio.objects.select_related("linea", "modelo", "creado_por", "validado_por", "cerrado_por")


def _con_renglones():
    """Para las pantallas que muestran las fallas y piezas del folio con su operación."""
    return _folios().prefetch_related("fallas__falla", "fallas__operacion", "componentes")


@login_required
def inicio(request):
    destino = inicio_de(request.user)
    if destino is None:
        raise PermissionDenied
    return redirect(destino)


# ---------------------------------------------------------------- formulario (Validación 1 y 2)
def _catalogos(folio=None):
    """Listas del formulario. Al corregir un folio se agregan su línea, operación, modelo, fallas y componentes
    aunque después se hayan desactivado, para que se vean tal como se capturaron."""
    modelos = Modelo.objects.filter(activo=True)
    lineas = Linea.objects.filter(activa=True, en_desensamble=True)
    fallas = Falla.objects.filter(activa=True)
    if folio is not None:
        modelos = Modelo.objects.filter(Q(activo=True) | Q(pk=folio.modelo_id))
        lineas = Linea.objects.filter(Q(activa=True, en_desensamble=True) | Q(pk=folio.linea_id))
        fallas = Falla.objects.filter(Q(activa=True) | Q(pk__in=folio.fallas.values("falla_id")))
    operaciones = {l.pk: [{"id": o.pk, "nombre": str(o), "nota": o.comentario, "baja": not o.activa}
                          for o in servicios.operaciones_permitidas(l, folio)]
                   for l in lineas}
    comps = {}
    for m in modelos:
        comps[m.pk] = [{"id": c.pk, "nombre": c.nombre, "parte": c.no_parte, "baja": not c.activo}
                       for c in servicios.componentes_permitidos(m, folio)]
    return {
        "lineas": lineas,
        "modelos": modelos,
        "tipos": Folio.Tipo.choices,
        "turnos": Folio.Turno.choices,
        "datos_js": {"componentes": comps, "operaciones": operaciones,
                     "fallas": [{"id": f.pk, "nombre": f.nombre} for f in fallas]},
    }


def _estado_de_post(post):
    """Lo que se había escrito, para volver a pintar la hoja tal cual cuando hay errores."""
    cantidades = post.getlist("comp_cant")
    columnas = [post.getlist(k) for k in ("falla_cant", "falla_op", "falla_est")]
    en = lambda lista, i: lista[i] if i < len(lista) else ""  # noqa: E731
    return {
        "tipo": post.get("tipo", ""), "linea": post.get("linea", ""), "fecha": post.get("fecha", ""),
        "turno": post.get("turno", ""), "modelo": post.get("modelo", ""), "obs": post.get("obs", ""),
        "fallas": [{"falla": f, "cant": en(columnas[0], i), "op": en(columnas[1], i), "est": en(columnas[2], i)}
                   for i, f in enumerate(post.getlist("falla"))],
        "comps": {cid: {"cant": en(cantidades, i), "disp": post.get(f"disp_{cid}", "")}
                  for i, cid in enumerate(post.getlist("comp"))},
    }


def _estado_de_folio(folio, obs):
    return {
        "tipo": folio.tipo, "linea": str(folio.linea_id), "fecha": folio.fecha.isoformat(),
        "turno": folio.turno, "modelo": str(folio.modelo_id), "obs": obs,
        "fallas": [{"falla": str(f.falla_id), "cant": str(f.cantidad), "op": str(f.operacion_id or ""),
                    "est": f.estatus} for f in folio.fallas.all()],
        "comps": {str(c.componente_id): {"cant": str(c.cantidad), "disp": c.disposicion}
                  for c in folio.componentes.all() if c.componente_id},
    }


@roles(AUDITOR)
def nuevo(request):
    errores = []
    if request.method == "POST":
        datos, errores = servicios.leer_formulario(request.POST)
        if not errores:
            folio = servicios.crear_folio(datos, request.user)
            return redirect("desensamble:creado", pk=folio.pk)
        estado = _estado_de_post(request.POST)
    else:
        estado = {"tipo": "COMPLETA", "fecha": timezone.localdate().isoformat(), "fallas": [], "comps": {}}
    recientes = Folio.objects.filter(creado_por=request.user).select_related("modelo", "linea")[:5]
    return render(request, "folios/formulario.html", {
        **_catalogos(), "estado": estado, "errores": errores, "recientes": recientes,
        "titulo": "Nuevo folio", "subtitulo": "Validación 1 — captura la hoja y se generará el folio",
    })


@roles(AUDITOR)
def creado(request, pk):
    folio = get_object_or_404(_folios(), pk=pk)
    # El auditor solo ve la etiqueta de sus folios; si además consulta folios (otro rol), ve todos
    if folio.creado_por_id != request.user.pk and not tiene(request.user, *LECTORES):
        raise PermissionDenied
    return render(request, "folios/creado.html", {"folio": folio, "plan": folio.plan()})


@roles(INGENIERO)
def por_validar(request):
    folios = _folios().filter(etapa=E.VALIDACION2).order_by("id")
    return render(request, "folios/bandeja.html", {
        "folios": folios, "titulo": "Por validar", "destino": "desensamble:validar", "accion": "Validar",
        "subtitulo": "Folios que creó el auditor y esperan la Validación 2",
        "vacio": "No hay folios esperando validación.",
    })


@roles(INGENIERO)
def validar(request, pk):
    folio = get_object_or_404(_folios(), pk=pk)
    if folio.etapa not in (E.VALIDACION2, E.DESENSAMBLE):
        messages.warning(request, f"El folio {folio.numero} ya está en {folio.get_etapa_display()}; no se puede corregir.")
        return redirect("desensamble:detalle", pk=pk)
    errores = []
    if request.method == "POST":
        datos, errores = servicios.leer_formulario(request.POST, folio)
        if not errores:
            try:
                enviar = request.POST.get("accion") == "enviar"
                folio = servicios.corregir_folio(pk, datos, request.user, enviar)
            except servicios.ErrorDeProceso as e:
                errores = [str(e)]
            else:
                if folio.etapa == E.DESENSAMBLE:
                    messages.success(request, f"Folio {folio.numero} validado. Ya lo puede ver Desensamble.")
                    return redirect("desensamble:por_validar") if enviar else redirect("desensamble:detalle", pk=pk)
                messages.success(request, f"Cambios guardados en el folio {folio.numero}. Sigue pendiente de validar.")
                return redirect("desensamble:validar", pk=pk)
        estado = _estado_de_post(request.POST)
    else:
        estado = _estado_de_folio(folio, folio.obs_v2)
    return render(request, "folios/formulario.html", {
        **_catalogos(folio), "estado": estado, "errores": errores, "folio": folio, "pasos": folio.pasos(),
        "titulo": f"Folio {folio.numero}",
        "subtitulo": "Validación 2 — revisa lo que capturó el auditor y corrige lo necesario",
    })


@require_POST
@roles(INGENIERO)
def cancelar(request, pk):
    try:
        folio = servicios.cancelar_folio(pk, request.POST.get("motivo", ""), request.user)
        messages.success(request, f"Folio {folio.numero} cancelado.")
    except servicios.ErrorDeProceso as e:
        messages.error(request, str(e))
    return redirect("desensamble:detalle", pk=pk)


# ---------------------------------------------------------------- Desensamble
@roles(DESENSAMBLE)
def por_desensamblar(request):
    folios = _folios().filter(etapa=E.DESENSAMBLE).order_by("validado_en")
    return render(request, "folios/bandeja.html", {
        "folios": folios, "titulo": "Por desensamblar", "destino": "desensamble:desensamblar", "accion": "Abrir",
        "subtitulo": "Folios validados por Calidad. Busca el número que viene en la etiqueta.",
        "vacio": "No hay folios esperando en Desensamble.", "buscador": True,
    })


@roles(DESENSAMBLE)
def desensamblar(request, pk):
    folio = get_object_or_404(_con_renglones(), pk=pk)
    if folio.etapa != E.DESENSAMBLE:
        if folio.etapa == E.VALIDACION2:
            messages.warning(request, f"El folio {folio.numero} todavía no lo valida Calidad.")
        return redirect("desensamble:detalle", pk=pk)
    error, valores = None, {}
    if request.method == "POST":
        capturas = servicios.leer_capturas(request.POST, folio)
        try:
            servicios.cerrar_folio(pk, capturas, request.POST.get("obs", ""), request.user)
        except servicios.ErrorDeProceso as e:
            error = str(e)
            valores = {k: v for k, v in request.POST.items() if k.startswith(("scrap_", "rec_"))}
        else:
            messages.success(request, f"Folio {folio.numero} cerrado. Pasó a Final.")
            return redirect("desensamble:por_desensamblar")
    componentes = [{"c": c, "scrap": valores.get(f"scrap_{c.pk}", ""), "rec": valores.get(f"rec_{c.pk}", "")}
                   for c in folio.componentes.all()]
    return render(request, "folios/desensamblar.html", {
        "folio": folio, "pasos": folio.pasos(), "plan": folio.plan(), "componentes": componentes,
        "error": error, "obs": request.POST.get("obs", ""),
    })


# ---------------------------------------------------------------- consulta
@roles(*LECTORES)
def tablero(request):
    hoy = timezone.localdate()
    columnas = [
        {"etapa": "V2", "titulo": "Validación 2", "nota": "Esperan al Ing. de Calidad",
         "folios": _folios().filter(etapa=E.VALIDACION2).order_by("id")},
        {"etapa": "DES", "titulo": "Desensamble", "nota": "Esperan a Desensamble",
         "folios": _folios().filter(etapa=E.DESENSAMBLE).order_by("validado_en")},
        {"etapa": "FIN", "titulo": "Final", "nota": "Cerrados en los últimos 7 días",
         "folios": _folios().filter(etapa=E.FINAL, cerrado_en__date__gte=hoy - timedelta(days=7)).order_by("-cerrado_en")},
    ]
    creados_hoy = Folio.objects.filter(creado_en__date=hoy).count()
    return render(request, "folios/tablero.html", {
        "columnas": columnas, "creados_hoy": creados_hoy, "atrasados": indicadores.atrasados(),
    })


def _fecha(texto):
    try:
        return datetime.strptime(texto or "", "%Y-%m-%d").date()
    except ValueError:
        return None


def _filtrar(request, dias_defecto=None):
    """Aplica los filtros de la URL. Devuelve (queryset, filtros para volver a pintar el formulario)."""
    g = request.GET
    desde, hasta = _fecha(g.get("desde")), _fecha(g.get("hasta"))
    if dias_defecto and not (g.get("desde") or g.get("hasta")):
        hasta = timezone.localdate()
        desde = hasta - timedelta(days=dias_defecto)
    qs = _folios()
    if desde:
        qs = qs.filter(fecha__gte=desde)
    if hasta:
        qs = qs.filter(fecha__lte=hasta)
    linea, modelo = servicios._id(g.get("linea")), servicios._id(g.get("modelo"))
    if linea is not None:
        qs = qs.filter(linea_id=linea)
    if modelo is not None:
        qs = qs.filter(modelo_id=modelo)
    if g.get("etapa") in E.values:
        qs = qs.filter(etapa=g["etapa"])
    operacion = servicios._id(g.get("operacion"))
    if operacion is not None:
        # Folios con al menos un renglón (falla, o pieza raw de antes) en esa operación
        qs = qs.filter(Q(pk__in=FolioFalla.objects.filter(operacion_id=operacion).values("folio_id"))
                       | Q(pk__in=FolioComponente.objects.filter(operacion_id=operacion).values("folio_id")))
    filtros = {"desde": desde.isoformat() if desde else "", "hasta": hasta.isoformat() if hasta else "",
               "linea": g.get("linea", ""), "modelo": g.get("modelo", ""), "etapa": g.get("etapa", ""),
               "operacion": g.get("operacion", "")}
    return qs, filtros


def _opciones_filtro():
    operaciones = defaultdict(list)
    for op in Operacion.objects.select_related("linea").order_by("linea__codigo", "orden", "id"):
        operaciones[op.linea].append(op)
    return {"lineas": Linea.objects.all(), "modelos": Modelo.objects.all(), "etapas": E.choices,
            "operaciones": dict(operaciones)}


@roles(*LECTORES)
def lista(request):
    qs, filtros = _filtrar(request)
    pagina = Paginator(qs, 50).get_page(request.GET.get("p"))
    consulta = request.GET.copy()
    consulta.pop("p", None)
    return render(request, "folios/lista.html", {
        "pagina": pagina, "filtros": filtros, "consulta": consulta.urlencode(), **_opciones_filtro(),
    })


@roles(*LECTORES)
def exportar(request):
    qs, _ = _filtrar(request)
    respuesta = HttpResponse(
        excel.generar(qs),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = f'attachment; filename="Folios_Desensamble_{timezone.localdate():%Y%m%d}.xlsx"'
    return respuesta


@roles(*LECTORES, AUDITOR)
def buscar(request):
    folio_id = servicios._id(re.sub(r"[^0-9]", "", request.GET.get("q", "")).lstrip("0") or "0")
    folio = Folio.objects.filter(pk=folio_id).first() if folio_id is not None else None
    if not folio:
        messages.error(request, f"No existe el folio «{request.GET.get('q', '')}».")
        return redirect(request.META.get("HTTP_REFERER") or "desensamble:inicio")
    if folio.etapa == E.DESENSAMBLE and tiene(request.user, DESENSAMBLE):
        return redirect("desensamble:desensamblar", pk=folio.pk)
    if folio.etapa == E.VALIDACION2 and tiene(request.user, INGENIERO):
        return redirect("desensamble:validar", pk=folio.pk)
    if not tiene(request.user, *LECTORES):  # solo es auditor: lo abre en su pestaña, solo para ver
        return redirect("desensamble:auditoria_detalle", pk=folio.pk)
    return redirect("desensamble:detalle", pk=folio.pk)


@roles(*LECTORES)
def detalle(request, pk):
    folio = get_object_or_404(_con_renglones(), pk=pk)
    abierto = folio.etapa in (E.VALIDACION2, E.DESENSAMBLE)
    return render(request, "folios/detalle.html", {
        "folio": folio, "pasos": folio.pasos(), "plan": folio.plan(), "resultado": folio.resultado(),
        "puede_corregir": abierto and tiene(request.user, INGENIERO),
        "puede_desensamblar": folio.etapa == E.DESENSAMBLE and tiene(request.user, DESENSAMBLE),
    })


# ---------------------------------------------------------------- Consultar folios (auditores, solo lectura)
# Solo GET: aquí no se guarda, corrige, cancela ni cambia de etapa nada. Las pantallas que sí cambian un folio
# (validar, cancelar, desensamblar) siguen cerradas para quien solo es auditor.
@require_safe
@roles(AUDITOR)
def auditoria(request):
    qs, filtros = _filtrar(request)
    numero = re.sub(r"[^0-9]", "", request.GET.get("q", "")).lstrip("0")
    if request.GET.get("q", "").strip():
        qs = qs.filter(pk=int(numero)) if numero and len(numero) <= 9 else qs.none()
    if request.GET.get("mios"):
        qs = qs.filter(creado_por=request.user)
    filtros.update(q=request.GET.get("q", ""), mios=bool(request.GET.get("mios")))
    pagina = Paginator(qs, 50).get_page(request.GET.get("p"))
    consulta = request.GET.copy()
    consulta.pop("p", None)
    return render(request, "folios/auditoria.html", {
        "pagina": pagina, "filtros": filtros, "consulta": consulta.urlencode(), **_opciones_filtro(),
    })


@require_safe
@roles(AUDITOR)
def auditoria_detalle(request, pk):
    folio = get_object_or_404(_con_renglones(), pk=pk)
    return render(request, "folios/detalle.html", {
        "folio": folio, "pasos": folio.pasos(), "plan": folio.plan(), "resultado": folio.resultado(),
        "solo_lectura": True, "puede_corregir": False, "puede_desensamblar": False,
    })


@roles(INGENIERO, CONSULTA)
def dashboard(request):
    qs, filtros = _filtrar(request, dias_defecto=30)
    return render(request, "folios/dashboard.html", {
        "k": indicadores.calcular(qs, operacion=servicios._id(request.GET.get("operacion"))),
        "filtros": filtros, **_opciones_filtro(),
    })
