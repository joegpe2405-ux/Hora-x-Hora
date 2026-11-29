"""Reglas del proceso: qué se puede capturar y cómo avanza un folio de una etapa a la siguiente."""
import re
from datetime import datetime

from django.db import models, transaction
from django.utils import timezone

from catalogo.models import Linea, Operacion

from .models import Componente, Falla, Folio, FolioComponente, FolioFalla, Modelo

E = Folio.Etapa


class ErrorDeProceso(Exception):
    """El folio no está en la etapa que la acción necesita, o los datos no cuadran."""


MAXIMO = 99_999  # piezas por renglón; más que esto es un dedo de más, no un lote real
SOLO_DIGITOS = re.compile(r"[0-9]+")
D = FolioFalla.Estatus  # SCRAP / RECUPERAR: veredicto de una falla o disposición de un componente raw


def _entero(texto) -> int | None:
    """"" → 0; "12" → 12; cualquier otra cosa (letras, negativos, decimales, demasiado grande) → None."""
    texto = str(texto or "").strip()
    if not texto:
        return 0
    if not SOLO_DIGITOS.fullmatch(texto):
        return None
    n = int(texto)
    return n if n <= MAXIMO else None


def _id(texto) -> int | None:
    texto = str(texto or "").strip()
    return int(texto) if SOLO_DIGITOS.fullmatch(texto) and len(texto) <= 18 else None


def etiqueta(comp) -> str:
    """Nombre con su número de parte: hay modelos con dos componentes del mismo nombre (O ring)."""
    return f"{comp.nombre} ({comp.no_parte})" if comp.no_parte else comp.nombre


def componentes_permitidos(modelo, folio=None):
    """Lo que se puede capturar en un folio de ese modelo: el BOM activo, más (al corregir) lo que el folio ya
    trae aunque después haya salido del BOM, para que Calidad no lo pierda sin darse cuenta."""
    qs = Componente.objects.filter(modelo=modelo, activo=True)
    if folio is not None and folio.modelo_id == getattr(modelo, "pk", None):
        ya = folio.componentes.exclude(componente=None).values_list("componente_id", flat=True)
        qs = Componente.objects.filter(modelo=modelo).filter(models.Q(activo=True) | models.Q(pk__in=list(ya)))
    return qs.order_by("orden", "id")


def operaciones_permitidas(linea, folio=None):
    """Operaciones que se pueden elegir en esa línea: las activas, más (al corregir) las que los renglones del
    folio ya traen aunque después se hayan desactivado."""
    filtro = models.Q(activa=True)
    if folio is not None:
        usadas = {*folio.fallas.exclude(operacion=None).values_list("operacion_id", flat=True),
                  *folio.componentes.exclude(operacion=None).values_list("operacion_id", flat=True)}
        if usadas:
            filtro |= models.Q(pk__in=usadas)
    return Operacion.objects.filter(filtro, linea=linea).order_by("orden", "id")


def leer_formulario(post, folio: Folio | None = None) -> tuple[dict, list[str]]:
    """Convierte lo que mandó el formulario de validación en datos limpios + lista de errores.

    folio: el que se está corrigiendo (Validación 2). Su línea, modelo, fallas, operaciones y componentes se
    aceptan aunque después se hayan desactivado en el catálogo.

    Las fallas (plan de retrabajo) van en válvula completa y en raw: cada una con su operación, veredicto y
    piezas; solo se vale una operación de la línea del folio. En raw además cada pieza con cantidad lleva su
    disposición (la operación va solo en las fallas).
    """
    errores = []
    d = {"tipo": post.get("tipo", ""), "turno": post.get("turno", ""),
         "obs": (post.get("obs") or "").strip(), "linea": None, "modelo": None, "fecha": None,
         "fallas": [], "componentes": []}

    if d["tipo"] not in Folio.Tipo.values:
        errores.append("Elige el tipo de hoja.")
    if d["turno"] not in Folio.Turno.values:
        errores.append("Elige el turno.")
    linea_id, modelo_id = _id(post.get("linea")), _id(post.get("modelo"))
    if linea_id is not None:
        lineas = Linea.objects.filter(pk=linea_id)
        if not (folio and folio.linea_id == linea_id):
            lineas = lineas.filter(activa=True, en_desensamble=True)
        d["linea"] = lineas.first()
    if not d["linea"]:
        errores.append("Elige la línea.")
    # Operaciones que se valen en los renglones: solo las de la línea elegida (sin línea no se revisan)
    operaciones = {o.pk: o for o in operaciones_permitidas(d["linea"], folio)} if d["linea"] else {}
    falta_op = f"elige la operación (de la línea {d['linea']})."
    if modelo_id is not None:
        modelos = Modelo.objects.filter(pk=modelo_id)
        if not (folio and folio.modelo_id == modelo_id):
            modelos = modelos.filter(activo=True)
        d["modelo"] = modelos.first()
    if not d["modelo"]:
        errores.append("Elige el modelo.")
    try:
        d["fecha"] = datetime.strptime(post.get("fecha", ""), "%Y-%m-%d").date()
        if d["fecha"] > timezone.localdate():
            errores.append("La fecha de producción no puede ser futura.")
    except ValueError:
        errores.append("Escribe una fecha válida.")

    # Fallas (plan de retrabajo): en válvula completa y en raw, igual
    if d["tipo"] in Folio.Tipo.values:
        # Las que ya trae el folio se aceptan aunque después se hayan desactivado
        usadas = set(folio.fallas.values_list("falla_id", flat=True)) if folio else set()
        fallas = {f.pk: f for f in Falla.objects.all() if f.activa or f.pk in usadas}
        cantidades, estatus, ops = post.getlist("falla_cant"), post.getlist("falla_est"), post.getlist("falla_op")
        for n, fid in enumerate(post.getlist("falla"), start=1):
            cant = cantidades[n - 1] if n <= len(cantidades) else ""
            est = estatus[n - 1] if n <= len(estatus) else ""
            op = operaciones.get(_id(ops[n - 1] if n <= len(ops) else ""))
            if not (str(fid).strip() or str(cant).strip()):
                continue  # fila vacía
            falla = fallas.get(_id(fid))
            c = _entero(cant)
            if not falla:
                errores.append(f"Falla {n}: elige la descripción.")
            elif c is None:
                errores.append(f"Falla {n}: la cantidad debe ser un número entero entre 1 y {MAXIMO:,}.")
            elif not c:
                errores.append(f"Falla {n}: escribe una cantidad mayor que cero.")
            elif d["linea"] and not op:
                errores.append(f"Falla {n}: {falta_op}")
            elif est not in D.values:
                errores.append(f"Falla {n}: elige Scrap o Recuperar.")
            else:
                d["fallas"].append({"falla": falla, "cantidad": c, "operacion": op, "estatus": est})
        if not d["fallas"] and not errores:
            errores.append("Agrega al menos una falla con su cantidad.")

    # Componentes: solo los del BOM del modelo; los que quedan en 0 no van en el folio.
    # En raw cada componente lleva su disposición (Scrap o Recuperar). Ya no se captura la operación de cada
    # pieza (va en las fallas); la que una pieza ya traía se conserva al corregir, si es de la misma línea.
    if d["modelo"]:
        catalogo = {c.pk: c for c in componentes_permitidos(d["modelo"], folio)}
        previas = {c.componente_id: c.operacion for c in folio.componentes.select_related("operacion")
                   if c.operacion and c.operacion.linea_id == getattr(d["linea"], "pk", None)} if folio else {}
        cantidades = post.getlist("comp_cant")
        vistos = set()
        for i, cid in enumerate(post.getlist("comp")):
            comp = catalogo.get(_id(cid))
            if not comp or comp.pk in vistos:
                continue
            vistos.add(comp.pk)
            c = _entero(cantidades[i] if i < len(cantidades) else "")
            disp = post.get(f"disp_{comp.pk}", "")
            raw = d["tipo"] == Folio.Tipo.RAW
            if c is None:
                errores.append(f"{etiqueta(comp)}: la cantidad debe ser un número entero entre 0 y {MAXIMO:,}.")
            elif c and raw and disp not in D.values:
                errores.append(f"{etiqueta(comp)}: elige la disposición (Scrap o Recuperar).")
            elif c:
                d["componentes"].append({"componente": comp, "cantidad": c,
                                         "operacion": previas.get(comp.pk) if raw else None,
                                         "disposicion": disp if raw else ""})
        if not d["componentes"] and not errores:
            errores.append("Escribe la cantidad de al menos un componente.")

    if d["tipo"] == Folio.Tipo.RAW:
        d["cantidad"] = sum(c["cantidad"] for c in d["componentes"])
    else:
        d["cantidad"] = sum(f["cantidad"] for f in d["fallas"])
    return d, errores


def _escribir(folio: Folio, d: dict) -> None:
    for campo in ("tipo", "linea", "fecha", "turno", "modelo", "cantidad"):
        setattr(folio, campo, d[campo])
    folio.save()
    folio.fallas.all().delete()
    folio.componentes.all().delete()
    FolioFalla.objects.bulk_create(FolioFalla(folio=folio, **f) for f in d["fallas"])
    FolioComponente.objects.bulk_create(
        FolioComponente(folio=folio, componente=c["componente"], nombre=c["componente"].nombre,
                        no_parte=c["componente"].no_parte, cantidad=c["cantidad"],
                        operacion=c.get("operacion"), disposicion=c.get("disposicion", ""))
        for c in d["componentes"])


@transaction.atomic
def crear_folio(d: dict, usuario) -> Folio:
    """Validación 1: el auditor captura y nace el folio, que queda esperando a Calidad."""
    folio = Folio(creado_por=usuario, obs_v1=d["obs"])
    _escribir(folio, d)
    return folio


def _bloquear(pk: int) -> Folio:
    return Folio.objects.select_for_update().get(pk=pk)


@transaction.atomic
def corregir_folio(pk: int, d: dict, usuario, enviar: bool) -> Folio:
    """Validación 2: Calidad corrige lo capturado. Con enviar=True el folio pasa a Desensamble."""
    folio = _bloquear(pk)
    if folio.etapa not in (E.VALIDACION2, E.DESENSAMBLE):
        raise ErrorDeProceso(f"El folio {folio.numero} ya está en {folio.get_etapa_display()} y no se puede corregir.")
    if folio.componentes.filter(componente=None).exists():
        # Renglones sin liga al catálogo (agregados a mano en Administración): el formulario no los muestra
        # y al guardar se perderían. Mejor no tocar el folio.
        raise ErrorDeProceso(f"El folio {folio.numero} tiene componentes que no están en el catálogo; "
                             "corrígelo desde Administración.")
    folio.obs_v2 = d["obs"]
    if enviar or folio.etapa == E.DESENSAMBLE:
        folio.validado_por, folio.validado_en = usuario, timezone.now()
        folio.etapa = E.DESENSAMBLE
    _escribir(folio, d)
    return folio


@transaction.atomic
def cerrar_folio(pk: int, capturas: dict, obs: str, usuario) -> Folio:
    """Desensamble: capturas = {id de componente del folio: (scrap, recuperadas)}. Pasa a Final."""
    folio = _bloquear(pk)
    if folio.etapa != E.DESENSAMBLE:
        raise ErrorDeProceso(f"El folio {folio.numero} está en {folio.get_etapa_display()}, no en Desensamble.")
    comps = list(folio.componentes.all())
    for c in comps:
        scrap, rec = capturas.get(c.pk, (None, None))
        if scrap is None or rec is None:
            raise ErrorDeProceso(f"{c.nombre}: escribe scrap y recuperadas con números enteros.")
        if scrap + rec != c.cantidad:
            dif = c.cantidad - scrap - rec
            raise ErrorDeProceso(f"{c.nombre}: {'faltan' if dif > 0 else 'sobran'} {abs(dif)} "
                                 f"(scrap + recuperadas debe dar {c.cantidad}).")
        c.scrap, c.recuperadas = scrap, rec
    FolioComponente.objects.bulk_update(comps, ["scrap", "recuperadas"])
    folio.etapa, folio.cerrado_por, folio.cerrado_en, folio.obs_des = E.FINAL, usuario, timezone.now(), obs.strip()
    folio.save()
    return folio


def leer_capturas(post, folio: Folio) -> dict:
    capturas = {}
    for c in folio.componentes.all():
        s, r = post.get(f"scrap_{c.pk}", ""), post.get(f"rec_{c.pk}", "")
        s = _entero(s) if str(s).strip() else None
        r = _entero(r) if str(r).strip() else None
        capturas[c.pk] = (s, r)
    return capturas


@transaction.atomic
def cancelar_folio(pk: int, motivo: str, usuario) -> Folio:
    folio = _bloquear(pk)
    if folio.etapa not in (E.VALIDACION2, E.DESENSAMBLE):
        raise ErrorDeProceso(f"El folio {folio.numero} ya está en {folio.get_etapa_display()} y no se puede cancelar.")
    if not motivo.strip():
        raise ErrorDeProceso("Escribe el motivo de la cancelación.")
    folio.etapa, folio.cancelado_por, folio.cancelado_en = E.CANCELADO, usuario, timezone.now()
    folio.motivo_cancelacion = motivo.strip()
    folio.save()
    return folio
