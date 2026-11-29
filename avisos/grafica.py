"""Gráfica del reporte de Desensamble como imagen PNG (para mandarla a DingTalk).

Dos paneles con la misma leyenda: fallas principales del día y piezas por línea del día, cada barra partida en
Scrap / Recuperar (y Sin veredicto en las líneas). Usa Pillow; si no está instalado, el reporte sale sin gráfica.
"""
import io
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from django.db.models import Sum
from django.utils import timezone

# Colores (paleta categórica validada: azul y naranja son vecinos seguros para daltonismo); el gris es «sin dato»
SUPERFICIE, TEXTO, TEXTO_2, REJILLA = "#ffffff", "#191919", "#666666", "#e7e7e7"
COLORES = {"scrap": "#f47230", "recuperar": "#257de0", "pendiente": "#c9c9c9"}
NOMBRES = {"scrap": "Scrap", "recuperar": "Recuperar", "pendiente": "Sin veredicto"}

ANCHO = 1080
MAX_FALLAS = 6

_FUENTES = {
    False: ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"],
    True: ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}
_CARPETAS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts")]


def disponible() -> bool:
    try:
        import PIL  # noqa: F401
    except ImportError:
        return False
    return True


def _fuente(tam: int, negrita=False):
    from PIL import ImageFont
    for nombre in _FUENTES[negrita]:
        for carpeta in _CARPETAS:
            ruta = carpeta / nombre
            if ruta.exists():
                return ImageFont.truetype(str(ruta), tam)
    return ImageFont.load_default(tam)


def datos_desensamble(desde: datetime, hasta: datetime) -> dict:
    """Fallas y piezas por línea de los folios levantados en [desde, hasta) (sin cancelados)."""
    from desensamble.models import Folio, FolioComponente, FolioFalla
    folios = (Folio.objects.exclude(etapa=Folio.Etapa.CANCELADO)
              .filter(creado_en__gte=desde, creado_en__lt=hasta))

    fallas = defaultdict(lambda: {"scrap": 0, "recuperar": 0})
    for nombre, est, n in (FolioFalla.objects.filter(folio__in=folios).values_list("falla__nombre", "estatus")
                           .annotate(n=Sum("cantidad")).order_by()):
        fallas[nombre]["scrap" if est == "SCRAP" else "recuperar"] += n
    fallas = sorted(({"nombre": k, **v} for k, v in fallas.items()),
                    key=lambda f: (-(f["scrap"] + f["recuperar"]), f["nombre"]))

    # Piezas por línea con el veredicto de Calidad: fallas en válvula completa, disposición por pieza en raw
    lineas = defaultdict(lambda: {"scrap": 0, "recuperar": 0, "total": 0})
    for codigo, n in folios.values_list("linea__codigo").annotate(n=Sum("cantidad")).order_by():
        lineas[codigo]["total"] += n
    for codigo, est, n in (FolioFalla.objects.filter(folio__in=folios, folio__tipo=Folio.Tipo.COMPLETA)
                           .values_list("folio__linea__codigo", "estatus").annotate(n=Sum("cantidad")).order_by()):
        lineas[codigo]["scrap" if est == "SCRAP" else "recuperar"] += n
    for codigo, est, n in (FolioComponente.objects.filter(folio__in=folios, folio__tipo=Folio.Tipo.RAW,
                                                          disposicion__in=FolioFalla.Estatus.values)
                           .values_list("folio__linea__codigo", "disposicion").annotate(n=Sum("cantidad")).order_by()):
        lineas[codigo]["scrap" if est == "SCRAP" else "recuperar"] += n
    filas = []
    for codigo, v in lineas.items():
        pendiente = max(v["total"] - v["scrap"] - v["recuperar"], 0)
        filas.append({"nombre": codigo, "scrap": v["scrap"], "recuperar": v["recuperar"], "pendiente": pendiente})
    filas.sort(key=lambda f: (-(f["scrap"] + f["recuperar"] + f["pendiente"]), f["nombre"]))
    return {"fallas": fallas[:MAX_FALLAS], "otras_fallas": max(len(fallas) - MAX_FALLAS, 0), "lineas": filas}


def _corta(draw, texto, fuente, ancho):
    if draw.textlength(texto, font=fuente) <= ancho:
        return texto
    while texto and draw.textlength(texto + "…", font=fuente) > ancho:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def png_desensamble(desde: datetime, hasta: datetime, titulo: str) -> bytes | None:
    """La imagen, o None si no hay folios en el periodo o falta Pillow."""
    if not disponible():
        return None
    datos = datos_desensamble(desde, hasta)
    if not datos["fallas"] and not datos["lineas"]:
        return None
    from PIL import Image, ImageDraw

    f_titulo, f_sub, f_txt, f_num = _fuente(38, True), _fuente(26, True), _fuente(24), _fuente(22)
    M, ETIQ, ALTO_BARRA, PASO, ESP = 40, 380, 30, 54, 2   # márgenes, ancho de etiquetas, barra, renglón, separación
    x0, x1 = M + ETIQ, ANCHO - M - 70                     # zona de barras (70 px para el total)

    paneles = [("Fallas principales (piezas)", datos["fallas"], ("scrap", "recuperar")),
               ("Piezas por línea", datos["lineas"], ("scrap", "recuperar", "pendiente"))]
    paneles = [p for p in paneles if p[1]]
    alto = 150 + sum(50 + len(filas) * PASO + 30 for _, filas, _ in paneles) + (50 if datos["otras_fallas"] else 10)
    img = Image.new("RGB", (ANCHO, alto), SUPERFICIE)
    d = ImageDraw.Draw(img)

    d.text((M, 30), titulo, font=f_titulo, fill=TEXTO)
    # Leyenda (una para los dos paneles)
    x = M
    for clave in ("scrap", "recuperar", "pendiente"):
        d.rounded_rectangle((x, 98, x + 22, 120), radius=4, fill=COLORES[clave])
        d.text((x + 32, 95), NOMBRES[clave], font=f_txt, fill=TEXTO_2)
        x += 32 + d.textlength(NOMBRES[clave], font=f_txt) + 36

    y = 150
    for nombre, filas, partes in paneles:
        d.text((M, y), nombre, font=f_sub, fill=TEXTO)
        y += 50
        mayor = max(sum(f[p] for p in partes) for f in filas) or 1
        escala = (x1 - x0) / mayor
        for i in range(0, 5):  # rejilla tenue
            gx = x0 + (x1 - x0) * i / 4
            d.line((gx, y - 6, gx, y + len(filas) * PASO - 10), fill=REJILLA, width=1)
        for fila in filas:
            d.text((M, y + 2), _corta(d, fila["nombre"], f_txt, ETIQ - 16), font=f_txt, fill=TEXTO)
            x = x0
            segmentos = [(p, fila[p]) for p in partes if fila[p] > 0]
            for j, (p, n) in enumerate(segmentos):
                w = max(n * escala - (ESP if j < len(segmentos) - 1 else 0), 2)
                ultimo = j == len(segmentos) - 1
                # extremo de datos redondeado (4 px) solo al final; el inicio va pegado a la base
                if ultimo:
                    d.rounded_rectangle((x, y, x + w, y + ALTO_BARRA), radius=4, fill=COLORES[p])
                    d.rectangle((x, y, x + min(4, w), y + ALTO_BARRA), fill=COLORES[p])
                else:
                    d.rectangle((x, y, x + w, y + ALTO_BARRA), fill=COLORES[p])
                # número dentro del segmento si cabe
                txt = f"{n:,}"
                if w - 12 > d.textlength(txt, font=f_num):
                    color = TEXTO if p == "pendiente" else "#ffffff"
                    d.text((x + 8, y + 3), txt, font=f_num, fill=color)
                x += w + (ESP if not ultimo else 0)
            total = sum(fila[p] for p in partes)
            d.text((x + 10, y + 3), f"{total:,}", font=f_num, fill=TEXTO_2)
            y += PASO
        y += 30
    if datos["otras_fallas"]:
        d.text((M, alto - 45), f"+{datos['otras_fallas']} fallas más (en el dashboard de Desensamble)",
               font=f_num, fill=TEXTO_2)
    salida = io.BytesIO()
    img.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


def titulo_desensamble(desde: datetime, hasta: datetime) -> str:
    d, h = timezone.localtime(desde), timezone.localtime(hasta)
    return f"Desensamble · {d:%d/%m} {d:%H:%M} a {h:%H:%M}"


def desensamble(inicio_dia: datetime, hasta: datetime) -> bytes | None:
    """La gráfica del día (desde el corte del día hasta el final de la hora reportada)."""
    return png_desensamble(inicio_dia, hasta, titulo_desensamble(inicio_dia, hasta))


# ------------------------------------------------------------------ barras con texto (sin imagen)
CUADROS = {"scrap": "🟧", "recuperar": "🟦", "pendiente": "⬜"}
LARGO = 10  # cuadros de la barra más larga


def _barra(fila: dict, partes, unidad: float) -> str:
    """Cuadros de colores proporcionales; una parte que no es cero lleva al menos un cuadro."""
    return "".join(CUADROS[p] * (max(1, round(fila[p] / unidad)) if fila[p] else 0) for p in partes)


def barras_desensamble(inicio_dia: datetime, hasta: datetime) -> list[str]:
    """Renglones de markdown con las dos «gráficas» del día hechas con cuadros de colores (se ven en cualquier
    celular). La barra va primero para que todas empiecen alineadas aunque los nombres midan distinto."""
    datos = datos_desensamble(inicio_dia, hasta)
    r = []
    for titulo, filas, partes in (
            ("Fallas principales hoy", datos["fallas"], ("scrap", "recuperar")),
            ("Piezas por línea hoy", datos["lineas"], ("scrap", "recuperar", "pendiente"))):
        if not filas:
            continue
        usadas = [p for p in partes if any(f[p] for f in filas)]
        leyenda = " · ".join(f"{CUADROS[p]} {NOMBRES[p].lower()}" for p in usadas)
        r += [f"**{titulo}** ({leyenda})", ""]
        unidad = (max(sum(f[p] for p in partes) for f in filas) or 1) / LARGO
        for f in filas:
            r.append(f"- {_barra(f, partes, unidad)} {sum(f[p] for p in partes):,} · {f['nombre']}")
        if titulo.startswith("Fallas") and datos["otras_fallas"]:
            r.append(f"- y {datos['otras_fallas']} fallas más")
        r.append("")
    return r


FUNCIONES = {"desensamble": desensamble}
