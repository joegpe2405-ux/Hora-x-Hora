"""Operaciones por línea: leer la hoja OPERACIONES (guardada como CSV) y dejar el catálogo exactamente igual.

Cómo viene la hoja (BASE DE DATOS DE PLANTA G, hoja OPERACIONES):

1. Una lista general con encabezado OPERACIÓN, PROCESO, DESCRIPCIÓN, APLICA A, CONFIRMA, COMENTARIO.
   «APLICA A = TODAS»: son las operaciones de cualquier línea que no tenga excepciones.
2. «EXCEPCIONES: LÍNEAS CON OPERACIONES DISTINTAS»: bloques con encabezado PLANTA, LÍNEA, OPERACIÓN, PROCESO,
   DESCRIPCIÓN, COMENTARIO. Una línea con bloque usa SOLO sus operaciones (no las generales).

Todo se guarda tal cual (OP 2010, 4010, 2130-A…). Si un renglón viene repetido idéntico se toma una vez; si la
misma operación viene dos veces con datos distintos, o algo no se puede leer sin adivinar, no se cambia nada.
"""
import csv
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from django.db.models import ProtectedError
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

ARCHIVO = Path(__file__).resolve().parent / "datos" / "operaciones.csv"
LARGO = {"codigo": 30, "proceso": 60, "descripcion": 120, "comentario": 300}


class ErrorOperaciones(Exception):
    """La hoja tiene algo que no se puede cargar sin adivinar. No se cambia nada."""

    def __init__(self, problemas: list[str]):
        self.problemas = problemas
        super().__init__("\n".join(problemas))


def _norma(texto: str) -> str:
    """Para comparar encabezados: sin acentos, en mayúsculas y sin espacios de más."""
    t = unicodedata.normalize("NFKD", texto or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).upper().split())


def _celda_xlsx(v, fila: int) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, bool):
        raise ErrorOperaciones([f"Fila {fila}: hay un valor VERDADERO/FALSO que no se entiende."])
    if isinstance(v, int) or (isinstance(v, float) and v.is_integer()):
        return str(int(v))  # 4010 guardado como número
    raise ErrorOperaciones([f"Fila {fila}: «{v}» está guardado como número con decimales; ponlo como texto."])


def _filas(ruta: Path) -> list[list[str]]:
    if ruta.suffix.lower() == ".csv":
        datos = ruta.read_bytes()
        for codificacion in ("utf-8-sig", "cp1252", "latin-1"):  # "CSV UTF-8" de Excel, o el CSV de Windows
            try:
                texto = datos.decode(codificacion)
                break
            except UnicodeDecodeError:
                continue
        muestra = texto[:2000]
        separador = ";" if muestra.count(";") > muestra.count(",") else ","
        return [[c.strip() for c in fila] for fila in csv.reader(texto.splitlines(), delimiter=separador)]
    try:
        libro = load_workbook(ruta, data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError):
        raise ErrorOperaciones([f"No se pudo abrir {ruta.name}: no es un Excel normal (¿está protegido o cifrado "
                                "por la empresa?). Abre la hoja OPERACIONES y guárdala como «CSV UTF-8»."])
    nombres = {_norma(n): n for n in libro.sheetnames}
    if "OPERACIONES" not in nombres:
        raise ErrorOperaciones([f"{ruta.name} no tiene una hoja llamada OPERACIONES."])
    hoja = libro[nombres["OPERACIONES"]]
    return [[_celda_xlsx(c.value, n) for c in fila] for n, fila in enumerate(hoja.iter_rows(), start=1)]


@dataclass
class Hoja:
    """Lo que trae la hoja. generales: [(codigo, proceso, descripcion, comentario)];
    excepciones: {(planta, linea): [(codigo, proceso, descripcion, comentario)]}, en el orden de la hoja."""
    generales: list = field(default_factory=list)
    excepciones: dict = field(default_factory=dict)
    repetidas: list = field(default_factory=list)  # renglones idénticos que se tomaron una sola vez


def _columnas(fila: list[str], requeridas: dict[str, tuple[str, ...]]) -> dict[str, int]:
    enc = [_norma(c) for c in fila]
    col = {}
    for clave, nombres in requeridas.items():
        for i, e in enumerate(enc):
            if any(e == n or e.startswith(n + " ") for n in nombres):
                col[clave] = i
                break
    return col


GENERAL = {"codigo": ("OPERACION",), "proceso": ("PROCESO",), "descripcion": ("DESCRIPCION",),
           "aplica": ("APLICA A",), "confirma": ("CONFIRMA",), "comentario": ("COMENTARIO",)}
EXCEPCION = {"planta": ("PLANTA",), "linea": ("LINEA",), "codigo": ("OPERACION",), "proceso": ("PROCESO",),
             "descripcion": ("DESCRIPCION",), "comentario": ("COMENTARIO",)}


def leer(ruta=ARCHIVO) -> Hoja:
    ruta = Path(ruta)
    if not ruta.exists():
        raise ErrorOperaciones([f"No se encontró el archivo {ruta}."])
    filas = _filas(ruta)
    hoja, problemas = Hoja(), []
    modo, col = None, {}
    vistos: dict[tuple, tuple] = {}  # (bloque, codigo) -> datos, para detectar repetidos

    for n, fila in enumerate(filas, start=1):
        valores = [c for c in fila if c]
        if not valores:
            continue
        enc = {_norma(c) for c in fila}
        if {"PLANTA", "LINEA", "OPERACION"} <= enc:
            modo, col = "excepcion", _columnas(fila, EXCEPCION)
            faltan = [k for k in ("planta", "linea", "codigo", "proceso") if k not in col]
            if faltan:
                problemas.append(f"Fila {n}: al encabezado le faltan columnas ({', '.join(faltan)}).")
                modo = None
            continue
        if "OPERACION" in enc and "APLICA A" in enc:
            modo, col = "general", _columnas(fila, GENERAL)
            faltan = [k for k in ("codigo", "proceso", "aplica") if k not in col]
            if faltan:
                problemas.append(f"Fila {n}: al encabezado le faltan columnas ({', '.join(faltan)}).")
                modo = None
            continue
        if len(valores) == 1 and _norma(valores[0]).startswith("EXCEPCIONES"):
            continue  # título de la sección
        if modo is None:
            problemas.append(f"Fila {n}: «{', '.join(valores)}» no está debajo de un encabezado que se entienda.")
            continue

        dato = lambda k: fila[col[k]] if k in col and col[k] < len(fila) else ""  # noqa: E731
        op = (dato("codigo"), dato("proceso"), dato("descripcion"), dato("comentario"))
        if not op[0] or not op[1]:
            problemas.append(f"Fila {n}: falta la operación o el proceso.")
            continue
        for clave, texto in zip(("codigo", "proceso", "descripcion", "comentario"), op):
            if len(texto) > LARGO[clave]:
                problemas.append(f"Fila {n}: «{texto[:40]}…» es muy largo (máximo {LARGO[clave]} letras).")
        if modo == "general":
            if _norma(dato("aplica")) != "TODAS":
                problemas.append(f"Fila {n}: «APLICA A» dice «{dato('aplica')}»; solo se entiende TODAS. Si es de "
                                 "algunas líneas, ponla en el bloque de excepciones de cada línea.")
                continue
            if "confirma" in col and _norma(dato("confirma")) not in ("SI",):
                problemas.append(f"Fila {n}: CONFIRMA dice «{dato('confirma')}». Si la operación va, pon SI; "
                                 "si no va, quítala de la hoja.")
                continue
            bloque, destino = ("TODAS",), hoja.generales
        else:
            if not dato("planta") or not dato("linea"):
                problemas.append(f"Fila {n}: falta la planta o la línea.")
                continue
            bloque = (dato("planta").upper(), dato("linea").upper())
            destino = hoja.excepciones.setdefault(bloque, [])
        llave = (bloque, op[0].upper())
        if llave in vistos:
            if vistos[llave] == op:
                hoja.repetidas.append(f"{' '.join(bloque)} {op[0]}")
            else:
                problemas.append(f"Fila {n}: la operación {op[0]} de {bloque[-1]} viene dos veces con datos distintos.")
            continue
        vistos[llave] = op
        destino.append(op)

    if not hoja.generales and not hoja.excepciones and not problemas:
        problemas.append("La hoja no tiene operaciones.")
    if problemas:
        raise ErrorOperaciones(problemas)
    return hoja


def por_linea(hoja: Hoja, Linea) -> dict:
    """{línea: [operaciones]} para todas las líneas del catálogo: las de su bloque de excepciones o, si no tiene,
    las generales (APLICA A = TODAS). Lanza ErrorOperaciones si un bloque nombra una línea que no existe."""
    lineas = {l.codigo.upper(): l for l in Linea.objects.select_related("planta")}
    problemas = []
    for planta, codigo in hoja.excepciones:
        l = lineas.get(codigo)
        if l is None:
            problemas.append(f"La línea {codigo} (planta {planta}) no existe en la plataforma. Dala de alta en "
                             "Administración → Líneas o corrige el nombre en la hoja.")
        elif l.planta.codigo.upper() != planta:
            problemas.append(f"La hoja dice que {codigo} es de la planta {planta}, pero en la plataforma es de la "
                             f"planta {l.planta.codigo}.")
    if problemas:
        raise ErrorOperaciones(problemas)
    propias = {codigo: ops for (_, codigo), ops in hoja.excepciones.items()}
    return {l: propias.get(c, hoja.generales) for c, l in lineas.items()}


@dataclass
class Resumen:
    nuevas: int = 0
    iguales: int = 0
    corregidas: int = 0
    borradas: int = 0
    desactivadas: int = 0
    por_linea: dict = field(default_factory=dict)

    def texto(self) -> str:
        lineas = ", ".join(f"{l} {n}" for l, n in self.por_linea.items())
        return (f"{self.iguales} operaciones sin cambio, {self.nuevas} nuevas, {self.corregidas} con texto corregido, "
                f"{self.borradas} quitadas, {self.desactivadas} desactivadas (ya no están en la hoja pero algún folio "
                f"las usa).\nPor línea: {lineas}")


def sincronizar(hoja: Hoja, Linea, Operacion) -> Resumen:
    """Deja las operaciones de cada línea igual a la hoja. Recibe las clases para poder usarse desde una
    migración. Llamarla dentro de una transacción (el comando y la migración ya lo hacen).

    Una operación que ya no viene en la hoja se borra; si algún registro la usa (un folio de Desensamble, o
    cualquier servicio que la ligue con PROTECT) no se puede borrar y se desactiva."""
    r = Resumen()
    for linea, ops in por_linea(hoja, Linea).items():
        existentes = {o.codigo.upper(): o for o in Operacion.objects.filter(linea=linea)}
        for orden, (codigo, proceso, descripcion, comentario) in enumerate(ops, start=1):
            o = existentes.pop(codigo.upper(), None)
            datos = {"codigo": codigo, "proceso": proceso, "descripcion": descripcion, "comentario": comentario,
                     "orden": orden, "activa": True}
            if o is None:
                Operacion.objects.create(linea=linea, **datos)
                r.nuevas += 1
                continue
            cambios = [k for k, v in datos.items() if getattr(o, k) != v]
            if any(k not in ("orden", "activa") for k in cambios):
                r.corregidas += 1
            else:
                r.iguales += 1
            if cambios:
                for k in cambios:
                    setattr(o, k, datos[k])
                o.save(update_fields=cambios)
        for o in existentes.values():
            try:
                o.delete()  # PROTECT avisa antes de borrar nada, así que la transacción sigue sana
                r.borradas += 1
            except ProtectedError:
                if o.activa:
                    o.activa = False
                    o.save(update_fields=["activa"])
                    r.desactivadas += 1
        r.por_linea[linea.codigo] = len(ops)
    return r


def diferencias(hoja: Hoja, Linea, Operacion) -> list[str]:
    """Lo que no coincide entre las operaciones activas y la hoja. Lista vacía = idénticas."""
    dif = []
    for linea, ops in por_linea(hoja, Linea).items():
        real = [(o.codigo, o.proceso, o.descripcion, o.comentario)
                for o in Operacion.objects.filter(linea=linea, activa=True).order_by("orden", "id")]
        if real != list(ops):
            dif.append(f"{linea.codigo}: sus operaciones no son iguales a la hoja")
    return dif
