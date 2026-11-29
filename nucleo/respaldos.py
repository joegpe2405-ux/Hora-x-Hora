"""Respaldos de la base SQLite: copiar sin detener la plataforma, revisar la copia, guardar en la red y restaurar.

Carpeta de respaldos (PLAT_RESPALDOS). Cada respaldo va comprimido (….sqlite3.zip, unas 10 veces más chico); los de
antes de comprimir (….sqlite3 solos) se siguen leyendo, se comprimen solos y se borran a su tiempo:
    plataforma-AAAAMMDD.sqlite3.zip              uno por día (los días de Ajustes, 30 por omisión)
    mensuales/plataforma-AAAAMM.sqlite3.zip      el primero de cada mes (24 meses mínimo)
    por-hora/plataforma-AAAAMMDD-HH.sqlite3.zip  uno por hora con cambios (las horas de Ajustes, 48 por omisión)
    antes-de-actualizar/…                    el estado justo antes de aplicar una actualización (los 10 últimos)
    antes-de-restaurar/…                     el estado justo antes de restaurar un respaldo (los 10 últimos)

Si en Ajustes hay una carpeta de la red, cada respaldo se copia también a <carpeta>\\Plataforma de Planta\\ con
la misma estructura, salvo que allá los diarios van en «diarios» (y lleva un LEEME.txt).
"""
import logging
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from django.conf import settings

log = logging.getLogger("nucleo.respaldos")

MENSUALES = "mensuales"
DIARIOS = "diarios"                       # solo en la red: en esta PC los diarios van en la raíz
CARPETA_EN_RED = "Plataforma de Planta"   # dentro de la carpeta de la red, para no mezclarse con otras cosas
POR_HORA = "por-hora"
ANTES_DE_ACTUALIZAR = "antes-de-actualizar"
ANTES_DE_RESTAURAR = "antes-de-restaurar"
ESPECIALES_CONSERVAR = 10   # antes-de-actualizar y antes-de-restaurar: los últimos 10 de cada uno


class BaseDaniada(Exception):
    """La copia recién hecha no pasó la revisión: la base de la plataforma tiene un problema."""


# --------------------------------------------------------------------------- nombres y .zip
ZIP = ".zip"


def _raiz(f: Path) -> str:
    """plataforma-20261124.sqlite3(.zip) → plataforma-20261124"""
    nombre = f.name[:-len(ZIP)] if f.name.endswith(ZIP) else f.name
    return nombre[:-len(".sqlite3")] if nombre.endswith(".sqlite3") else Path(nombre).stem


def _respaldos_en(carpeta: Path) -> list[Path]:
    """Los respaldos de una carpeta, comprimidos o no (sin los temporales ni los …-DANADO)."""
    lista = list(carpeta.glob("plataforma-*.sqlite3")) + list(carpeta.glob("plataforma-*.sqlite3.zip"))
    return [f for f in lista if not _raiz(f).endswith("-DANADO")]


def existe(destino: Path) -> Path | None:
    """El respaldo con ese nombre, comprimido o no (o None si no hay)."""
    for f in (destino.with_name(destino.name + ZIP), destino):
        if f.exists():
            return f
    return None


@contextmanager
def como_sqlite(archivo: Path):
    """Da la ruta de un .sqlite3 para leer el respaldo: el mismo archivo o, si es .zip, una copia descomprimida
    en una carpeta temporal que se borra al terminar."""
    if not archivo.name.endswith(ZIP):
        if not _marcado_wal(archivo) or Path(f"{archivo}-wal").exists():
            yield archivo
            return
        # Respaldo de antes del 24/11, marcado en modo WAL: abrirlo deja archivos -wal/-shm a su lado. Se lee una
        # copia (en modo normal) y el original no se toca.
        with tempfile.TemporaryDirectory(prefix="plataforma-") as tmp:
            copia = Path(tmp) / archivo.name
            shutil.copyfile(archivo, copia)
            con = sqlite3.connect(copia)
            try:
                con.execute("PRAGMA journal_mode=DELETE")
            finally:
                con.close()
            yield copia
        return
    with tempfile.TemporaryDirectory(prefix="plataforma-") as tmp, zipfile.ZipFile(archivo) as z:
        dentro = [n for n in z.namelist() if n.endswith(".sqlite3")]
        if len(dentro) != 1:
            raise zipfile.BadZipFile("el .zip no trae un respaldo de la plataforma")
        yield Path(z.extract(dentro[0], tmp))


def _marcado_wal(archivo: Path) -> bool:
    """El encabezado de SQLite dice «modo WAL» (bytes 18 y 19 = 2)."""
    try:
        with open(archivo, "rb") as f:
            encabezado = f.read(20)
    except OSError:
        return False
    return len(encabezado) == 20 and encabezado[18] == 2 and encabezado[19] == 2


def _comprimir(sqlite: Path, destino_zip: Path) -> Path:
    """Comprime a un temporal, revisa que el .zip se lea completo y luego lo pone en su lugar."""
    temporal = destino_zip.with_name(destino_zip.name + ".tmp")
    with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(sqlite, arcname=destino_zip.name[:-len(ZIP)])
    with zipfile.ZipFile(temporal) as z:
        if z.testzip() is not None:
            temporal.unlink(missing_ok=True)
            raise OSError(f"El .zip de {sqlite.name} salió mal")
    temporal.replace(destino_zip)
    return destino_zip


def duplicar(respaldo: Path, destino: Path) -> Path:
    """Copia un respaldo ya hecho con otro nombre (el mensual, el de antes de actualizar). destino: ….sqlite3"""
    destino.parent.mkdir(parents=True, exist_ok=True)
    final = destino.with_name(destino.name + ZIP) if respaldo.name.endswith(ZIP) else destino
    if final.name.endswith(ZIP):
        # El nombre de adentro debe coincidir con el nuevo: se vuelve a comprimir desde el original
        with como_sqlite(respaldo) as sqlite:
            return _comprimir(sqlite, final)
    temporal = final.with_name(final.name + ".tmp")
    shutil.copyfile(respaldo, temporal)
    temporal.replace(final)
    return final


def comprimir_viejos(carpeta: Path) -> int:
    """Comprime los respaldos de antes de que hubiera .zip (y borra el original solo si el .zip quedó bien)."""
    hechos = 0
    for sub in ("", MENSUALES, POR_HORA, ANTES_DE_ACTUALIZAR, ANTES_DE_RESTAURAR):
        for f in (carpeta / sub).glob("plataforma-*.sqlite3"):
            if _raiz(f).endswith("-DANADO"):
                continue
            destino = f.with_name(f.name + ZIP)
            if not destino.exists():
                if revisar(f) != "ok":
                    continue  # uno raro se deja como está
                with como_sqlite(f) as sqlite:  # en modo normal, sin -wal/-shm
                    _comprimir(sqlite, destino)
            mtime = f.stat().st_mtime
            os.utime(destino, (mtime, mtime))  # conserva la fecha: la lista para restaurar ordena por ella
            f.unlink()
            for extra in (Path(f"{f}-shm"), Path(f"{f}-wal")):
                if extra.exists() and (extra.name.endswith("-shm") or extra.stat().st_size == 0):
                    extra.unlink()  # restos de haberlo abierto antes (vacíos)
            hechos += 1
    return hechos


# --------------------------------------------------------------------------- copiar y revisar
def _solo_lectura(archivo: Path | str, timeout: float = 20) -> sqlite3.Connection:
    """Abre un respaldo sin poder cambiarlo (as_uri escapa los espacios de «Respaldos Plataforma»)."""
    if str(archivo).startswith(("\\\\", "//")):  # carpeta de red (\\servidor\...): SQLite no la acepta como URI
        return sqlite3.connect(archivo, timeout=timeout)
    con = sqlite3.connect(Path(archivo).resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout)
    try:
        con.execute("PRAGMA schema_version").fetchone()
    except sqlite3.OperationalError:
        # Los respaldos de antes del 24/11 quedaron marcados en modo WAL; en Windows, sin permiso de escribir no
        # siempre abren. Así sí (solo se lee; los archivos -wal/-shm temporales se borran al cerrar).
        con.close()
        con = sqlite3.connect(archivo, timeout=timeout)
    return con


def revisar(archivo: Path | str, es_de_la_plataforma: bool = False) -> str:
    """'ok' si el respaldo (.sqlite3 o .zip) está sano; si no, la descripción del problema. No lo modifica."""
    try:
        with como_sqlite(Path(archivo)) as sqlite:
            con = _solo_lectura(sqlite)
            try:
                resultado = con.execute("PRAGMA quick_check").fetchone()[0]
                if es_de_la_plataforma:
                    con.execute("SELECT COUNT(*) FROM django_migrations").fetchone()
            finally:
                con.close()
    except (sqlite3.DatabaseError, zipfile.BadZipFile, OSError) as e:
        return str(e)
    return resultado


def copiar(origen: Path | str, destino: Path) -> Path:
    """Copia consistente (aunque la plataforma esté capturando) a un temporal, la revisa, la comprime y luego la
    pone en su lugar (destino: ….sqlite3; queda ….sqlite3.zip). Si la copia sale mal, queda como
    …-DANADO.sqlite3 y se lanza BaseDaniada: nunca reemplaza un respaldo bueno con uno malo."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_name(destino.name + ".tmp")
    src = sqlite3.connect(origen, timeout=20)
    dst = sqlite3.connect(temporal)
    try:
        src.backup(dst)
        # La copia queda en modo normal (un solo archivo), lista para copiarse o restaurarse
        dst.execute("PRAGMA journal_mode=DELETE")
    except sqlite3.DatabaseError as e:
        texto = str(e).lower()
        if not any(d in texto for d in ("malformed", "not a database", "corrupt")):
            raise  # p. ej. sin permiso en la carpeta: no es que la base esté dañada
        dst.close()
        temporal.unlink(missing_ok=True)
        raise BaseDaniada(f"No se pudo leer la base ({e}).") from e
    finally:
        dst.close()
        src.close()
    estado = revisar(temporal)
    if estado != "ok":
        daniado = destino.with_name(destino.stem + "-DANADO.sqlite3")
        temporal.replace(daniado)
        raise BaseDaniada(f"El respaldo salió con errores ({estado}). Se guardó aparte como {daniado.name}.")
    try:
        final = _comprimir(temporal, destino.with_name(destino.name + ZIP))
    finally:
        temporal.unlink(missing_ok=True)
    destino.unlink(missing_ok=True)  # el mismo respaldo sin comprimir, de antes del .zip
    return final


# --------------------------------------------------------------------------- carpeta de la red
def carpeta_red() -> Path | None:
    try:
        from nucleo.models import Ajustes
        ruta = (Ajustes.cargar().respaldos_carpeta_red or "").strip()
    except Exception:  # noqa: BLE001 - antes de aplicar una actualización la columna puede no existir
        ruta = ""
    return Path(ruta) / CARPETA_EN_RED if ruta else None


LEEME_RED = """Respaldos de la Plataforma de Planta (los copia sola la PC de la plataforma; no edites estos archivos).

diarios\\              plataforma-AAAAMMDD.sqlite3.zip      el estado de cada día (se guardan 30 días)
por-hora\\             plataforma-AAAAMMDD-HH.sqlite3.zip   cada hora en que hubo capturas (se guardan 48 horas)
mensuales\\            plataforma-AAAAMM.sqlite3.zip        el primero de cada mes (se guardan 24 meses)
antes-de-actualizar\\  plataforma-AAAAMMDD-HHMMSS.sqlite3.zip  justo antes de cada actualización (los 10 últimos)

Cada .zip trae la base completa (Desensamble, Hora x Hora, usuarios y ajustes), comprimida.
Para regresar a uno: copia el .zip, tal cual, a la carpeta "Documentos\\Respaldos Plataforma" de la PC de la
plataforma y usa "5 RESTAURAR UN RESPALDO.bat" (lo descomprime solo).
Si esa PC se descompuso: instala la plataforma en otra PC con "1 INSTALAR.bat"; descomprime el .zip más nuevo
(clic derecho → Extraer todo), pon el archivo de adentro en la carpeta de la plataforma con el nombre db.sqlite3
(en lugar del que creó el instalador) y abre "2 ABRIR PLATAFORMA.bat".
"""


def _en_red(relativo: Path) -> Path:
    """Los diarios van en la raíz de la carpeta de esta PC; en la red, en su propia subcarpeta «diarios»."""
    return Path(DIARIOS) / relativo if len(relativo.parts) == 1 else relativo


def a_la_red(archivo: Path, local: Path) -> str | None:
    """Copia un respaldo a la carpeta de la red (misma subcarpeta). Devuelve el aviso si no se pudo; un problema
    de red nunca detiene el respaldo local."""
    red = carpeta_red()
    if red is None:
        return None
    try:
        destino = red / _en_red(archivo.relative_to(local))
        destino.parent.mkdir(parents=True, exist_ok=True)
        leeme = red / "LEEME.txt"
        if not leeme.exists() or leeme.read_text(encoding="utf-8") != LEEME_RED:
            leeme.write_text(LEEME_RED, encoding="utf-8")
        temporal = destino.with_name(destino.name + ".tmp")
        shutil.copyfile(archivo, temporal)
        temporal.replace(destino)
        if destino.name.endswith(ZIP):  # allá también se quita la copia sin comprimir del mismo respaldo
            destino.with_name(destino.name[:-len(ZIP)]).unlink(missing_ok=True)
    except OSError as e:
        aviso = f"No se pudo copiar el respaldo a la carpeta de la red ({red}): {e}"
        log.warning(aviso)
        return aviso
    return None


# --------------------------------------------------------------------------- cuánto se guarda
def _conservar() -> tuple[int, int, int]:
    """Días de diarios, meses de mensuales y horas de los de cada hora (Administración → General: ajustes)."""
    try:
        from nucleo.models import Ajustes
        a = Ajustes.cargar()
        return a.respaldos_dias, max(a.respaldos_meses, 24), getattr(a, "respaldos_horas", 48)
    except Exception:  # noqa: BLE001
        return 30, 24, 48


def _fecha_diario(f: Path) -> date | None:
    try:
        return date(int(_raiz(f)[-8:-4]), int(_raiz(f)[-4:-2]), int(_raiz(f)[-2:]))
    except ValueError:
        return None


def _mes_mensual(f: Path) -> int | None:
    """plataforma-AAAAMM → número de mes absoluto (año*12 + mes)."""
    try:
        anio, mes = int(_raiz(f)[-6:-2]), int(_raiz(f)[-2:])
    except ValueError:
        return None
    return anio * 12 + mes if 1 <= mes <= 12 else None


def _hora(f: Path) -> datetime | None:
    try:
        return datetime.strptime(_raiz(f)[-11:], "%Y%m%d-%H")
    except ValueError:
        return None


def podar(carpeta: Path, hoy: date, ahora: datetime, diarios: Path | None = None) -> int:
    """Borra lo que ya pasó del tiempo que se guarda. Solo toca archivos con el nombre de un respaldo."""
    dias, meses, horas = _conservar()
    borrados = 0
    limite = hoy - timedelta(days=dias)
    for f in _respaldos_en(diarios or carpeta):
        fecha = _fecha_diario(f)
        if fecha and fecha < limite:
            f.unlink()
            borrados += 1
    limite_mes = hoy.year * 12 + hoy.month - meses
    for f in _respaldos_en(carpeta / MENSUALES):
        mes = _mes_mensual(f)
        if mes and mes < limite_mes:
            f.unlink()
            borrados += 1
    limite_hora = ahora - timedelta(hours=horas)
    for f in _respaldos_en(carpeta / POR_HORA):
        h = _hora(f)
        if h and h < limite_hora:
            f.unlink()
            borrados += 1
    for sub in (ANTES_DE_ACTUALIZAR, ANTES_DE_RESTAURAR):
        viejos = sorted(_respaldos_en(carpeta / sub), key=_raiz)[:-ESPECIALES_CONSERVAR]
        for f in viejos:
            f.unlink()
            borrados += 1
    return borrados


def podar_red(hoy: date, ahora: datetime) -> None:
    red = carpeta_red()
    if red is not None:
        try:
            podar(red, hoy, ahora, diarios=red / DIARIOS)
            for sub in (DIARIOS, MENSUALES, POR_HORA, ANTES_DE_ACTUALIZAR):
                for f in (red / sub).glob("plataforma-*.sqlite3"):
                    if f.with_name(f.name + ZIP).exists():
                        f.unlink()  # ya está su .zip
        except OSError as e:
            log.warning("No se pudieron borrar los respaldos viejos de la red: %s", e)


# --------------------------------------------------------------------------- lista para restaurar
@dataclass
class Respaldo:
    archivo: Path
    tipo: str
    fecha: datetime

    @property
    def nombre(self) -> str:
        return f"{self.tipo:<20} {self.fecha:%d/%m/%Y %H:%M}"


def disponibles(carpeta: Path, en_red: bool = False) -> list[Respaldo]:
    """Todos los respaldos de la carpeta, del más nuevo al más viejo (la hora es la de la última modificación)."""
    grupos = ((DIARIOS if en_red else "", "diario"), (POR_HORA, "de la hora"), (MENSUALES, "mensual"),
              (ANTES_DE_ACTUALIZAR, "antes de actualizar"), (ANTES_DE_RESTAURAR, "antes de restaurar"))
    lista = []
    for sub, tipo in grupos:
        for f in _respaldos_en(carpeta / sub):
            lista.append(Respaldo(f, tipo, datetime.fromtimestamp(f.stat().st_mtime)))
    return sorted(lista, key=lambda r: r.fecha, reverse=True)


def resumen(archivo: Path) -> str:
    """Cuántos folios de Desensamble y hojas de Hora x Hora trae un respaldo (para escoger el bueno)."""
    try:
        with como_sqlite(archivo) as sqlite:
            con = _solo_lectura(sqlite)
            try:
                folios = con.execute("SELECT COUNT(*), MAX(creado_en) FROM desensamble_folio").fetchone()
                hojas = con.execute("SELECT COUNT(*) FROM horaxhora_hojaturno").fetchone()[0]
            finally:
                con.close()
    except (sqlite3.DatabaseError, zipfile.BadZipFile, OSError):
        return "(no se pudo leer)"
    ultimo = ""
    if folios[1]:
        from zoneinfo import ZoneInfo
        try:
            utc = datetime.fromisoformat(folios[1]).replace(tzinfo=ZoneInfo("UTC"))
            ultimo = f", el último del {utc.astimezone(ZoneInfo(settings.TIME_ZONE)):%d/%m %H:%M}"
        except ValueError:
            pass
    return f"{folios[0]} folio{'' if folios[0] == 1 else 's'}{ultimo}; {hojas} hojas HxH"


# --------------------------------------------------------------------------- ¿está abierta la plataforma?
def _candado(base: Path | str) -> Path:
    return Path(f"{base}.abierta")


def abrir_candado(base: Path | str):
    """La ventana de la plataforma mantiene abierto este archivo. En Windows un archivo abierto no se puede borrar,
    así que restaurar sabe si la plataforma sigue abierta. Devuelve el archivo (hay que conservarlo)."""
    f = open(_candado(base), "w", encoding="utf-8")  # noqa: SIM115
    f.write(f"{os.getpid()}\n")
    f.flush()
    return f


def plataforma_abierta(base: Path | str) -> bool:
    candado = _candado(base)
    if not candado.exists():
        return False
    try:
        candado.unlink()  # se quedó de una vez que la ventana se cerró de golpe
    except PermissionError:
        return True
    return False


# --------------------------------------------------------------------------- restaurar
def restaurar(respaldo: Path, base: Path, carpeta: Path) -> Path:
    """Pone el contenido del respaldo en la base. Antes guarda la base actual en antes-de-restaurar/, así que
    restaurar también se puede deshacer. Devuelve ese respaldo previo."""
    estado = revisar(respaldo, es_de_la_plataforma=True)
    if estado != "ok":
        raise BaseDaniada(f"Ese archivo no es un respaldo sano de la plataforma ({estado}); escoge otro.")
    previo = carpeta / ANTES_DE_RESTAURAR / f"plataforma-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
    if base.exists():
        try:
            previo = copiar(base, previo)
        except BaseDaniada:
            # La base actual está dañada: igual se guardó aparte (…-DANADO) y se puede restaurar encima
            previo = previo.with_name(previo.stem + "-DANADO.sqlite3")
    with como_sqlite(respaldo) as sqlite:
        src = _solo_lectura(sqlite)
        dst = sqlite3.connect(base, timeout=20)
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=WAL")
            dst.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            dst.close()
            src.close()
    estado = revisar(base)
    if estado != "ok":
        raise BaseDaniada(f"La base quedó con errores después de restaurar ({estado}). El estado anterior está en "
                          f"{previo}.")
    return previo


def base_actual() -> Path:
    from django.db import connection
    return Path(connection.settings_dict["NAME"])


def carpeta_local() -> Path:
    return Path(settings.PLAT_RESPALDOS)


def toca_respaldo_de_hora(base: Path, carpeta: Path, ahora: datetime) -> bool:
    """Falta el respaldo de esta hora y la base cambió desde el último (de noche, sin capturas, no se repite)."""
    por_hora = carpeta / POR_HORA
    if existe(por_hora / f"plataforma-{ahora:%Y%m%d-%H}.sqlite3"):
        return False
    ultimos = [f.stat().st_mtime for f in _respaldos_en(por_hora)]
    if not ultimos:
        return True
    cambios = [p.stat().st_mtime for p in (base, Path(f"{base}-wal")) if p.exists()]
    return max(cambios, default=0) > max(ultimos)


def sincronizar_red() -> tuple[int, list[str]]:
    """Copia a la red todos los respaldos de esta PC que allá falten o sean distintos (la primera vez sube los 30
    diarios y los mensuales). Devuelve cuántos copió y los avisos."""
    local = carpeta_local()
    red = carpeta_red()
    if red is None:
        return 0, ["No hay carpeta de la red en los ajustes."]
    copiados, avisos = 0, []
    for sub in ("", MENSUALES, POR_HORA, ANTES_DE_ACTUALIZAR):
        for f in _respaldos_en(local / sub):
            destino = red / _en_red(f.relative_to(local))
            try:
                if destino.exists() and destino.stat().st_size == f.stat().st_size \
                        and destino.stat().st_mtime >= f.stat().st_mtime:
                    continue
            except OSError:
                pass
            aviso = a_la_red(f, local)
            if aviso:
                return copiados, [aviso]
            copiados += 1
    return copiados, avisos
