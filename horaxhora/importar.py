"""Lectura de los CSV de carga (líderes, modelos), compartida por los comandos."""
import csv

from django.core.management.base import CommandError

from catalogo.models import Linea


def leer_csv(archivo: str, columnas: set[str]) -> list[tuple[int, dict[str, str]]]:
    """Devuelve (número de fila, fila) sin renglones vacíos. Acepta ',' o ';' (Excel en español)."""
    try:
        with open(archivo, encoding="utf-8-sig", newline="") as f:
            renglones = f.read().splitlines()
    except OSError as e:
        raise CommandError(f"No se pudo abrir {archivo}: {e}")
    primera = renglones[0] if renglones else ""
    delim = ";" if primera.count(";") > primera.count(",") else ","
    lector = csv.DictReader(renglones, delimiter=delim)
    faltan = columnas - {(c or "").strip() for c in (lector.fieldnames or [])}
    if faltan:
        raise CommandError(f"Faltan columnas en el archivo: {', '.join(sorted(faltan))}")
    filas = []
    for n, fila in enumerate(lector, start=2):
        fila = {k.strip(): (v or "").strip() for k, v in fila.items() if k}
        if any(fila.values()):
            filas.append((n, fila))
    return filas


def lineas_de(texto: str, n: int) -> list[Linea]:
    """'TODAS' (o vacío) = todas las líneas; si no, códigos separados por espacio."""
    lineas = {l.codigo: l for l in Linea.objects.all()}
    codigos = texto.upper().split()
    if codigos in ([], ["TODAS"]):
        return list(lineas.values())
    desconocidas = [c for c in codigos if c not in lineas]
    if desconocidas:
        raise CommandError(f"Fila {n}: línea(s) que no existen: {', '.join(desconocidas)}")
    return [lineas[c] for c in codigos]
