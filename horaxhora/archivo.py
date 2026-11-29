"""Archivo de auditoría de Hora x Hora: una copia fija (HTML) de cada hoja de turno en una carpeta.

La base de datos nunca borra hojas, pero si un cliente pide ver una hoja de hace dos años se necesita
algo que no dependa de que la plataforma esté abierta ni de cómo esté hoy el catálogo. Por eso, cada día,
cada hoja de un día ya terminado se guarda como un archivo que se abre con cualquier navegador y se imprime:

    <carpeta>/2026/2026-11/2026-11-23 LIN2 Turno 1.html

- Se guardan las hojas con algo capturado y las marcadas "Sin producción" (no las vacías).
- Si una hoja se corrige o se confirma después de archivada, su archivo se vuelve a escribir.
- Los archivos no se borran solos.
"""
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.db.models import Max, Q
from django.template.loader import render_to_string
from django.utils import timezone

from .models import Bitacora, HojaTurno, RegistroHora

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre"]

CAMPOS = {
    "real": "Producción real", "problema": "Registro de problemas", "modelo": "Modelo", "supervisor": "Supervisor",
    "num_personas": "Número de personas", "centro_trabajo": "Centro de trabajo", "estado": "Estado",
    "linea": "Línea", "fecha": "Fecha", "turno": "Turno", "capturado_por": "Quién capturó la hora",
}

# No son correcciones: otra persona volvió a guardar la hora
NO_CORRECCION = {"capturado_por"}


def carpeta() -> Path:
    return Path(settings.PLAT_ARCHIVO_HXH)


def _limpio(texto: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "-", str(texto)).strip() or "sin-nombre"


def ruta_de(hoja: HojaTurno, base: Path | None = None) -> Path:
    base = base or carpeta()
    f = hoja.fecha
    return base / f"{f:%Y}" / f"{f:%Y-%m}" / f"{f:%Y-%m-%d} {_limpio(hoja.linea.codigo)} Turno {hoja.turno}.html"


def campo_legible(campo: str) -> str:
    if campo.startswith("defecto:"):
        return f"Defecto {campo[8:]}"
    if campo.startswith("paro:"):
        return f"Paro {campo[5:]} (min)"
    return CAMPOS.get(campo, campo)


def historial(hoja: HojaTurno) -> list[dict]:
    """Bitácora de la hoja en orden de tiempo, legible para un auditor."""
    estados = dict(HojaTurno.Estado.choices)
    filas = []
    for b in hoja.bitacora.select_related("usuario", "registro").order_by("en", "pk"):
        antes, despues = b.valor_anterior, b.valor_nuevo
        if not antes and despues in ("", "0"):
            continue  # primera captura en cero (paros y defectos sin nada): no aporta
        if b.campo == "estado":
            antes, despues = estados.get(antes, antes), estados.get(despues, despues)
        # Corrección = se cambió un dato que ya tenía valor (la primera captura sale con "Antes" vacío)
        filas.append({"en": b.en, "usuario": b.usuario, "bloque": b.registro, "campo": campo_legible(b.campo),
                      "antes": antes, "despues": despues, "correccion": bool(b.valor_anterior) and b.campo not in NO_CORRECCION})
    return filas


def archivables():
    """Hojas de días ya terminados con algo que guardar (capturas o "Sin producción")."""
    hoy = timezone.localdate()
    capturadas = RegistroHora.objects.filter(real__isnull=False).values("hoja_id")
    return (HojaTurno.objects.filter(fecha__lt=hoy)
            .filter(Q(pk__in=capturadas) | ~Q(estado=HojaTurno.Estado.ABIERTA))
            .select_related("linea__planta", "modelo", "confirmada_lider_por", "confirmada_gerente_por"))


def _ultimos_cambios() -> dict[int, datetime]:
    """Momento del último cambio de cada hoja (captura, corrección o confirmación)."""
    cambios: dict[int, datetime] = {}

    def subir(hoja_id, momento):
        if momento and (hoja_id not in cambios or momento > cambios[hoja_id]):
            cambios[hoja_id] = momento

    for fila in RegistroHora.objects.values("hoja_id").annotate(m=Max("capturado_en")):
        subir(fila["hoja_id"], fila["m"])
    for fila in Bitacora.objects.values("hoja_id").annotate(m=Max("en")):
        subir(fila["hoja_id"], fila["m"])
    for h in HojaTurno.objects.values("pk", "confirmada_lider_en", "confirmada_gerente_en"):
        subir(h["pk"], h["confirmada_lider_en"])
        subir(h["pk"], h["confirmada_gerente_en"])
    return cambios


def html_de(hoja: HojaTurno) -> str:
    from .views_hoja import _contexto_hoja  # evita importación circular
    ctx = _contexto_hoja(hoja)
    ctx.update({"historial": historial(hoja), "generado": timezone.localtime(),
                "nombre_plataforma": getattr(settings, "PLATAFORMA_NOMBRE", "Plataforma de Planta")})
    return render_to_string("hoja/archivo.html", ctx)


def _copiar_logo(base: Path) -> None:
    destino = base / "logo.jpg"
    if destino.exists():
        return
    origen = finders.find("img/logo.jpg")
    if origen:
        shutil.copyfile(origen, destino)


def _leeme(base: Path) -> None:
    leeme = base / "LEEME.txt"
    if leeme.exists():
        return
    leeme.write_text(
        "ARCHIVO DE AUDITORÍA - HORA X HORA\r\n\r\n"
        "Aquí la Plataforma guarda sola una copia de cada hoja de turno de Hora x Hora, por año y mes:\r\n"
        "    AAAA\\AAAA-MM\\AAAA-MM-DD LÍNEA Turno N.html\r\n\r\n"
        "Cada archivo se abre con cualquier navegador (doble clic) y se puede imprimir o guardar como PDF.\r\n"
        "Trae la hoja completa, quién capturó cada hora, quién confirmó y el historial de cambios.\r\n\r\n"
        "Se guardan al menos 2 años. No borres ni muevas estos archivos: son el respaldo para auditorías.\r\n"
        "logo.jpg es el logo que usan las hojas; déjalo en esta carpeta.\r\n",
        encoding="utf-8",
    )


def archivar(base: Path | None = None, todas: bool = False) -> dict:
    """Escribe las hojas que faltan o que cambiaron desde la última vez. Devuelve cuántas escribió."""
    base = base or carpeta()
    base.mkdir(parents=True, exist_ok=True)
    _copiar_logo(base)
    _leeme(base)
    cambios = _ultimos_cambios()
    nuevas = actualizadas = 0
    for hoja in archivables().order_by("fecha", "linea__codigo", "turno"):
        ruta = ruta_de(hoja, base)
        if ruta.exists() and not todas:
            escrito = timezone.make_aware(datetime.fromtimestamp(ruta.stat().st_mtime))
            ultimo = cambios.get(hoja.pk)
            # margen de 2 s por la precisión de la fecha de los archivos
            if ultimo is None or ultimo <= escrito - timedelta(seconds=2):
                continue
        existia = ruta.exists()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".tmp")
        temporal.write_text(html_de(hoja), encoding="utf-8")
        temporal.replace(ruta)  # nunca queda un archivo a medias
        if existia:
            actualizadas += 1
        else:
            nuevas += 1
    return {"carpeta": base, "nuevas": nuevas, "actualizadas": actualizadas}


def quitar_de_prueba(hojas, usuario, motivo: str, base: Path | None = None) -> int:
    """Borra hojas de prueba con todo lo suyo (horas, defectos, paros, bitácora) y su copia en el archivo.

    Queda constancia en dos lugares: el historial de Administración (Acciones recientes) y
    hojas-borradas.txt en la carpeta del archivo de auditoría.
    """
    from django.contrib.admin.models import DELETION, LogEntry
    from django.contrib.contenttypes.models import ContentType
    from django.db import transaction

    base = base or carpeta()
    tipo = ContentType.objects.get_for_model(HojaTurno)
    ahora = timezone.localtime()
    renglones = []
    n = 0
    with transaction.atomic():
        for hoja in hojas.select_related("linea"):
            horas = hoja.registros.filter(real__isnull=False).count()
            detalle = (f"Hoja de prueba borrada: {hoja.linea.codigo} {hoja.fecha:%d/%m/%Y} Turno {hoja.turno} "
                       f"({hoja.get_estado_display()}, {horas} horas capturadas). Motivo: {motivo}")
            LogEntry.objects.create(
                user_id=usuario.pk, content_type_id=tipo.pk, object_id=str(hoja.pk),
                object_repr=str(hoja)[:200], action_flag=DELETION, change_message=detalle)
            renglones.append(f"{ahora:%Y-%m-%d %H:%M}\t{usuario}\t{detalle}")
            ruta = ruta_de(hoja, base)
            hoja.delete()
            n += 1
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                pass  # la carpeta puede no estar disponible; la hoja ya no se vuelve a archivar
    if renglones:
        try:
            base.mkdir(parents=True, exist_ok=True)
            with open(base / "hojas-borradas.txt", "a", encoding="utf-8") as f:
                f.write("\r\n".join(renglones) + "\r\n")
        except OSError:
            pass
    return n
