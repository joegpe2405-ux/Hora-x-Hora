"""BOM de Desensamble: leer el Excel (o su CSV) de componentes por modelo y dejar el catálogo exactamente igual.

El Excel manda. Cada fila es un componente del modelo, en el mismo orden, con el nombre y el número de parte
tal cual vienen. Si la celda del número de parte dice #N/A, #REF! u otra cosa, se guarda ese texto; si está
vacía, se queda vacía. No se inventa ni se completa nada.

Lo que ya no viene en el Excel no se borra si algún folio lo usa (se desactiva para que no salga en folios
nuevos y el historial no cambie). Si nadie lo usa, se borra.
"""
import csv
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

# El BOM vigente: el CSV que calidad guardó desde BOM_nuevo.xlsx (20/11/2026). El .xlsx de la empresa sale
# cifrado y Python no lo puede abrir; el CSV de Excel trae exactamente lo que se ve en pantalla.
EXCEL = Path(__file__).resolve().parent / "datos" / "BOM_nuevo.csv"

# Encabezados que se buscan en la primera fila (sin importar mayúsculas)
COLUMNAS = {"modelo": ("modelo",), "componente": ("componente",), "no_parte": ("no. de parte", "no de parte",
                                                                          "numero de parte", "número de parte")}
LARGO = {"modelo": 60, "componente": 120, "no_parte": 60}


class ErrorBOM(Exception):
    """El Excel tiene algo que no se puede cargar sin adivinar. No se cambia nada."""

    def __init__(self, problemas: list[str]):
        self.problemas = problemas
        super().__init__("\n".join(problemas))


def _nombre_modelo(texto: str) -> str:
    return " ".join(texto.split())


def _texto(celda) -> str | None:
    """Texto de la celda tal cual (#N/A y #REF! llegan como texto). None si es número o fecha: Excel pudo
    haberle quitado ceros o dígitos y no se puede saber cuál era el valor real."""
    v = celda.value
    if v is None:
        return ""
    return v.strip() if isinstance(v, str) else None


class _Celda:
    """Celda de un CSV: siempre texto (así la guarda Excel al exportar)."""

    def __init__(self, valor, fila):
        self.value, self.row = (valor if valor != "" else None), fila


NOTACION_CIENTIFICA = re.compile(r"\d+([.,]\d+)?[Ee][+-]?\d+")


def _filas_csv(ruta: Path):
    datos = ruta.read_bytes()
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):  # "CSV UTF-8" de Excel, o el CSV normal de Windows
        try:
            texto = datos.decode(codificacion)
            break
        except UnicodeDecodeError:
            continue
    muestra = texto[:2000]
    separador = ";" if muestra.count(";") > muestra.count(",") else ","  # Excel en español a veces usa ;
    for n, fila in enumerate(csv.reader(texto.splitlines(), delimiter=separador), start=1):
        yield [_Celda(v, n) for v in fila]


def leer_excel(ruta=EXCEL) -> list[tuple[str, str, str]]:
    """Filas (modelo, componente, no_parte) en el orden del archivo (.xlsx o .csv). Lanza ErrorBOM si algo
    no cuadra."""
    ruta = Path(ruta)
    if not ruta.exists():
        raise ErrorBOM([f"No se encontró el archivo {ruta}."])
    if ruta.suffix.lower() == ".csv":
        filas_hoja = list(_filas_csv(ruta))
        titulo = ruta.name
    else:
        try:
            libro = load_workbook(ruta)  # sin read_only: así se ve el tipo real de cada celda
        except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError):
            raise ErrorBOM([f"No se pudo abrir {ruta.name}: no es un Excel normal (¿está protegido o cifrado "
                            "por la empresa?). Guárdalo como «CSV UTF-8 (delimitado por comas)» y carga ese CSV."])
        hoja = libro["BOM"] if "BOM" in libro.sheetnames else libro.worksheets[0]
        filas_hoja = list(hoja.iter_rows())
        titulo = hoja.title
    if not filas_hoja:
        raise ErrorBOM([f"{ruta.name} está vacío."])
    encabezado = [str(c.value or "").strip().lower() for c in filas_hoja[0]]
    col = {}
    for clave, nombres in COLUMNAS.items():
        for i, enc in enumerate(encabezado):
            if any(enc.startswith(n) for n in nombres):
                col[clave] = i
                break
    faltan = [c for c in COLUMNAS if c not in col]
    if faltan:
        raise ErrorBOM([f"«{titulo}» no tiene las columnas Modelo, Componente y No. de parte "
                        f"en la primera fila (faltan: {', '.join(faltan)})."])

    filas, problemas = [], []
    for fila in filas_hoja[1:]:
        if not fila:
            continue
        n = fila[0].row
        celdas = {k: fila[i] if i < len(fila) else None for k, i in col.items()}
        valores = {k: (_texto(c) if c is not None else "") for k, c in celdas.items()}
        if not any(valores.values()):
            continue  # fila vacía
        if valores["modelo"] is None or valores["componente"] is None:
            problemas.append(f"Fila {n}: el modelo y el componente deben ser texto.")
            continue
        if valores["no_parte"] is None:
            problemas.append(f"Fila {n}: el número de parte ({celdas['no_parte'].value}) está guardado como número; "
                             "Excel pudo quitarle ceros. Ponle formato de Texto y escríbelo de nuevo.")
            continue
        if NOTACION_CIENTIFICA.fullmatch(valores["no_parte"]):
            problemas.append(f"Fila {n}: el número de parte «{valores['no_parte']}» está dañado por Excel "
                             "(notación científica). Ponle formato de Texto, escríbelo de nuevo y vuelve a guardar.")
            continue
        modelo = _nombre_modelo(valores["modelo"])
        if not modelo:
            problemas.append(f"Fila {n}: falta el modelo.")
            continue
        if not valores["componente"]:
            problemas.append(f"Fila {n}: falta el nombre del componente ({modelo}).")
            continue
        for clave, texto in (("modelo", modelo), ("componente", valores["componente"]),
                             ("no_parte", valores["no_parte"])):
            if len(texto) > LARGO[clave]:
                problemas.append(f"Fila {n}: «{texto}» es muy largo (máximo {LARGO[clave]} letras).")
        filas.append((modelo, valores["componente"], valores["no_parte"]))
    if not filas and not problemas:
        problemas.append("El Excel no tiene filas de componentes.")
    vistos = {}
    for modelo, _, _ in filas:
        otro = vistos.setdefault(modelo.casefold(), modelo)
        if otro != modelo:
            problemas.append(f"Los modelos «{otro}» y «{modelo}» solo cambian en mayúsculas; deja uno solo.")
            vistos[modelo.casefold()] = modelo
    if problemas:
        raise ErrorBOM(problemas)
    return filas


@dataclass
class Resumen:
    modelos_nuevos: list[str] = field(default_factory=list)
    modelos_renombrados: list[str] = field(default_factory=list)
    modelos_desactivados: list[str] = field(default_factory=list)
    modelos_reactivados: list[str] = field(default_factory=list)
    componentes_nuevos: int = 0
    componentes_iguales: int = 0
    componentes_borrados: int = 0
    componentes_desactivados: int = 0

    def texto(self) -> str:
        partes = [f"{self.componentes_iguales} componentes sin cambio, {self.componentes_nuevos} nuevos, "
                  f"{self.componentes_borrados} quitados, {self.componentes_desactivados} desactivados "
                  "(ya no están en el Excel pero algún folio los usa)"]
        for titulo, lista in (("Modelos nuevos", self.modelos_nuevos),
                              ("Modelos renombrados", self.modelos_renombrados),
                              ("Modelos reactivados", self.modelos_reactivados),
                              ("Modelos desactivados (no están en el Excel)", self.modelos_desactivados)):
            if lista:
                partes.append(f"{titulo}: {', '.join(lista)}")
        return "\n".join(partes)


def sincronizar(filas, Modelo, Componente, FolioComponente) -> Resumen:
    """Deja Modelo/Componente igual a `filas`. Recibe las clases para poder usarse desde una migración.

    Llamarla dentro de una transacción (el comando y la migración ya lo hacen).
    """
    r = Resumen()
    por_modelo: dict[str, list[tuple[str, str]]] = {}
    for modelo, nombre, parte in filas:
        por_modelo.setdefault(modelo, []).append((nombre, parte))

    existentes = {m.nombre.casefold(): m for m in Modelo.objects.all()}
    usados = set()
    for nombre_modelo, componentes in por_modelo.items():
        m = existentes.get(nombre_modelo.casefold())
        if m is None:
            m = Modelo.objects.create(nombre=nombre_modelo, activo=True)
            r.modelos_nuevos.append(nombre_modelo)
        else:
            cambios = []
            if m.nombre != nombre_modelo:
                r.modelos_renombrados.append(f"{m.nombre} → {nombre_modelo}")
                m.nombre = nombre_modelo
                cambios.append("nombre")
            if not m.activo:
                m.activo = True
                cambios.append("activo")
                r.modelos_reactivados.append(nombre_modelo)
            if cambios:
                m.save(update_fields=cambios)
        usados.add(m.pk)

        libres = list(Componente.objects.filter(modelo=m).order_by("orden", "id"))
        for orden, (nombre, parte) in enumerate(componentes, start=1):
            igual = next((c for c in libres if c.nombre == nombre and c.no_parte == parte), None)
            if igual is None:
                Componente.objects.create(modelo=m, nombre=nombre, no_parte=parte, orden=orden, activo=True)
                r.componentes_nuevos += 1
                continue
            libres.remove(igual)
            r.componentes_iguales += 1
            if igual.orden != orden or not igual.activo:
                igual.orden, igual.activo = orden, True
                igual.save(update_fields=["orden", "activo"])
        for c in libres:
            if FolioComponente.objects.filter(componente_id=c.pk).exists():
                if c.activo:
                    c.activo = False
                    c.save(update_fields=["activo"])
                    r.componentes_desactivados += 1
            else:
                c.delete()
                r.componentes_borrados += 1

    for m in Modelo.objects.exclude(pk__in=usados).filter(activo=True):
        m.activo = False
        m.save(update_fields=["activo"])
        r.modelos_desactivados.append(m.nombre)
    return r


def diferencias(filas, Modelo, Componente) -> list[str]:
    """Lo que no coincide entre el catálogo activo y `filas`. Lista vacía = idénticos."""
    esperado: dict[str, list[tuple[str, str]]] = {}
    for modelo, nombre, parte in filas:
        esperado.setdefault(modelo, []).append((nombre, parte))
    real = {m.nombre: [(c.nombre, c.no_parte) for c in
                       Componente.objects.filter(modelo=m, activo=True).order_by("orden", "id")]
            for m in Modelo.objects.filter(activo=True)}
    dif = []
    for modelo in sorted(set(esperado) | set(real)):
        if modelo not in real:
            dif.append(f"{modelo}: está en el Excel pero no en la plataforma")
        elif modelo not in esperado:
            dif.append(f"{modelo}: está activo en la plataforma pero no en el Excel")
        elif esperado[modelo] != real[modelo]:
            dif.append(f"{modelo}: sus componentes no son iguales al Excel")
    return dif
