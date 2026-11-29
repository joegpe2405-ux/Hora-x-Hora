"""Pasa los datos de las apps anteriores (Hora x Hora y Plataforma Desensamble) a la plataforma.

Uso (con la plataforma recién instalada, antes de capturar nada en ella):
    .venv\\Scripts\\python manage.py importar_anteriores --horaxhora "..\\Hora x Hora\\db.sqlite3"
                                                       --desensamble "..\\Plataforma Desensamble\\db.sqlite3"

- Las bases anteriores solo se leen (se trabaja sobre una copia); no se modifican.
- Hora x Hora se copia completa con los mismos números internos: plantas, líneas, modelos, horarios,
  objetivos, hojas, capturas, bitácora y usuarios con su PIN y su rol.
- Desensamble se agrega encima: sus usuarios se juntan con los de Hora x Hora por nombre de usuario
  (si alguien ya existe, solo se le agrega su rol de Desensamble), y los folios conservan su número.
- Todo o nada: si algo falla, la plataforma queda como estaba.
"""
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from cuentas.models import Acceso, Usuario
from desensamble.models import Folio
from horaxhora.models import HojaTurno

# (tabla en Hora x Hora, tabla en la plataforma), en orden de dependencias
TABLAS_HXH = [
    ("catalogo_planta", "catalogo_planta"),
    ("catalogo_linea", "catalogo_linea"),
    ("catalogo_modelo", "horaxhora_modelo"),
    ("catalogo_modelo_lineas", "horaxhora_modelo_lineas"),
    ("catalogo_tipodefecto", "horaxhora_tipodefecto"),
    ("catalogo_categoriaparo", "horaxhora_categoriaparo"),
    ("catalogo_plantillaturno", "horaxhora_plantillaturno"),
    ("catalogo_bloqueplantilla", "horaxhora_bloqueplantilla"),
    ("catalogo_objetivooee", "horaxhora_objetivooee"),
    ("produccion_hojaturno", "horaxhora_hojaturno"),
    ("produccion_registrohora", "horaxhora_registrohora"),
    ("produccion_defectohora", "horaxhora_defectohora"),
    ("produccion_parohora", "horaxhora_parohora"),
    ("produccion_bitacora", "horaxhora_bitacora"),
]
TABLAS_DES_CATALOGO = [
    ("catalogo_modelo", "desensamble_modelo"),
    ("catalogo_componente", "desensamble_componente"),
    ("catalogo_falla", "desensamble_falla"),
]
USUARIOS_FOLIO = ("creado_por_id", "validado_por_id", "cerrado_por_id", "cancelado_por_id")
CAMPOS_USUARIO = ("password", "last_login", "is_superuser", "username", "first_name", "last_name", "email",
                  "is_staff", "is_active", "date_joined", "pin_hash")


def _copia_segura(origen: str, carpeta: Path) -> sqlite3.Connection:
    """Copia consistente de la base anterior (aunque esté abierta) para leerla sin tocarla."""
    ruta = Path(origen)
    if not ruta.is_file():
        raise CommandError(f"No encuentro la base {ruta}")
    destino = carpeta / ruta.name.replace(".", f"-{len(list(carpeta.iterdir()))}.")
    with sqlite3.connect(f"file:{ruta}?mode=ro", uri=True) as src, sqlite3.connect(destino) as dst:
        src.backup(dst)
    con = sqlite3.connect(destino)
    con.row_factory = sqlite3.Row
    return con


def _columnas(cursor, tabla) -> list[str]:
    if hasattr(cursor, "execute") and isinstance(cursor, sqlite3.Connection):
        return [r[1] for r in cursor.execute(f"PRAGMA table_info({tabla})")]
    cursor.execute(f"PRAGMA table_info({tabla})")
    return [r[1] for r in cursor.fetchall()]


class Command(BaseCommand):
    help = "Importa los datos de Hora x Hora y de Plataforma Desensamble (solo en una plataforma recién instalada)."

    def add_arguments(self, parser):
        parser.add_argument("--horaxhora", help="Archivo db.sqlite3 de Hora x Hora")
        parser.add_argument("--desensamble", help="Archivo db.sqlite3 de Plataforma Desensamble")

    def handle(self, *args, horaxhora=None, desensamble=None, **opts):
        if not (horaxhora or desensamble):
            raise CommandError("Indica al menos una base: --horaxhora y/o --desensamble.")
        if HojaTurno.objects.exists() or Folio.objects.exists():
            raise CommandError(
                "La plataforma ya tiene hojas o folios. La importación solo se hace en una plataforma recién "
                "instalada (borra db.sqlite3, corre 1 INSTALAR.bat y vuelve a importar).")
        with tempfile.TemporaryDirectory() as tmp:
            hxh = _copia_segura(horaxhora, Path(tmp)) if horaxhora else None
            des = _copia_segura(desensamble, Path(tmp)) if desensamble else None
            try:
                with transaction.atomic():
                    self._limpiar(con_hxh=hxh is not None)
                    if hxh is not None:
                        self._importar_hxh(hxh)
                    if des is not None:
                        self._importar_des(des)
                    self._asegurar_admin()
                    # Operaciones de cada línea (hoja OPERACIONES), también para las líneas que se acaban de crear
                    from django.core.management import call_command
                    try:
                        call_command("cargar_operaciones", stdout=self.stdout)
                    except CommandError as e:  # no detiene la importación: se corrige la hoja y se vuelve a cargar
                        self.stdout.write(self.style.WARNING(f"Operaciones: no se cargaron.\n{e}\nCorrige y corre "
                                                             "manage.py cargar_operaciones."))
            finally:
                for c in (hxh, des):
                    if c is not None:
                        c.close()
        self.stdout.write(self.style.SUCCESS("Importación terminada."))

    # ------------------------------------------------------------------ utilidades
    def _copiar(self, origen: sqlite3.Connection, tabla_origen: str, tabla_destino: str, cambios=None) -> int:
        """Copia las filas con los mismos id. `cambios` = función que ajusta cada fila (dict) o la descarta (None)."""
        with connection.cursor() as cur:
            destino = _columnas(cur, tabla_destino)
            filas = [dict(r) for r in origen.execute(f"SELECT * FROM {tabla_origen}")]
            if cambios:
                filas = [f for f in map(cambios, filas) if f is not None]
            if not filas:
                return 0
            cols = [c for c in destino if c in filas[0]]
            marcas = ", ".join(["%s"] * len(cols))
            cur.executemany(
                f'INSERT INTO {tabla_destino} ({", ".join(cols)}) VALUES ({marcas})',
                [[f[c] for c in cols] for f in filas],
            )
        self.stdout.write(f"  {tabla_destino}: {len(filas)}")
        return len(filas)

    def _limpiar(self, con_hxh: bool) -> None:
        """Quita los datos de arranque (catálogos de ejemplo y el admin inicial) para dejar los importados."""
        with connection.cursor() as cur:
            tablas = ["cuentas_acceso", "cuentas_usuario_lineas", "cuentas_usuario_groups",
                      "cuentas_usuario_user_permissions", "django_admin_log", "django_session", "cuentas_usuario",
                      "desensamble_foliocomponente", "desensamble_foliofalla", "desensamble_componente",
                      "desensamble_falla", "desensamble_modelo"]
            if con_hxh:
                # Las líneas se reemplazan por las de Hora x Hora; sus operaciones se vuelven a cargar al final
                tablas += ["catalogo_operacion"] + [d for _, d in reversed(TABLAS_HXH)]
            for t in tablas:
                cur.execute(f"DELETE FROM {t}")

    # ------------------------------------------------------------------ Hora x Hora
    def _importar_hxh(self, hxh: sqlite3.Connection) -> None:
        self.stdout.write("Hora x Hora:")
        roles = {}

        def usuario(f):
            roles[f["id"]] = f.get("rol")
            if f.get("rol") == "admin":
                f["is_superuser"] = 1
            f["is_staff"] = f["is_superuser"]
            return f

        # Usuarios primero: las hojas y la bitácora los referencian
        self._copiar(hxh, "cuentas_usuario", "cuentas_usuario", usuario)
        for origen, destino in TABLAS_HXH:
            self._copiar(hxh, origen, destino)
        self._copiar(hxh, "cuentas_usuario_lineas", "cuentas_usuario_lineas")
        accesos = [Acceso(usuario_id=uid, modulo="horaxhora", rol=rol)
                   for uid, rol in roles.items() if rol in ("lider", "gerente")]
        Acceso.objects.bulk_create(accesos)
        self.stdout.write(f"  accesos a Hora x Hora: {len(accesos)}")

    # ------------------------------------------------------------------ Desensamble
    def _importar_des(self, des: sqlite3.Connection) -> None:
        self.stdout.write("Desensamble:")
        # Usuarios: se juntan por nombre de usuario
        ids = {}
        juntados = nuevos = 0
        for f in (dict(r) for r in des.execute("SELECT * FROM cuentas_usuario ORDER BY id")):
            u = Usuario.objects.filter(username__iexact=f["username"]).first()
            for c in ("last_login", "date_joined"):
                if f.get(c):
                    f[c] = timezone.make_aware(datetime.fromisoformat(f[c]), dt_timezone.utc)
            if u is None:
                u = Usuario(**{c: f[c] for c in CAMPOS_USUARIO if c in f})
                u.is_superuser = bool(f["is_superuser"]) or f.get("rol") == "admin"
                u.save()
                nuevos += 1
            else:
                juntados += 1
                if not u.pin_hash and f.get("pin_hash"):
                    u.pin_hash = f["pin_hash"]
                if f.get("rol") == "admin" or f["is_superuser"]:
                    u.is_superuser = True
                u.save()
            if f.get("rol") and f["rol"] != "admin":
                u.dar_rol("desensamble", f["rol"])
            ids[f["id"]] = u.pk
        self.stdout.write(f"  usuarios: {nuevos} nuevos, {juntados} juntados con los de Hora x Hora")

        # Líneas: por código (las de Desensamble se llamaban igual que en Hora x Hora)
        from catalogo.models import Linea, Planta
        lineas = {}
        for f in des.execute("SELECT id, nombre, activa FROM catalogo_linea"):
            linea = Linea.objects.filter(codigo__iexact=f["nombre"].strip()).first()
            if linea is None:
                linea = Linea.objects.create(codigo=f["nombre"].strip(), nombre=f["nombre"].strip(),
                                             planta=Planta.objects.order_by("orden").first(), activa=bool(f["activa"]))
                self.stdout.write(f"  línea nueva: {linea.codigo} (revísala en Administración → Líneas)")
            lineas[f["id"]] = linea.pk

        for origen, destino in TABLAS_DES_CATALOGO:
            self._copiar(des, origen, destino)

        def folio(f):
            f["linea_id"] = lineas[f["linea_id"]]
            for campo in USUARIOS_FOLIO:
                if f.get(campo) is not None:
                    f[campo] = ids[f[campo]]
            return f

        self._copiar(des, "folios_folio", "desensamble_folio", folio)
        self._copiar(des, "folios_foliofalla", "desensamble_foliofalla")
        # La app anterior no tenía disposición por componente: se queda vacía (no se inventa)
        self._copiar(des, "folios_foliocomponente", "desensamble_foliocomponente",
                     lambda f: {**f, "disposicion": f.get("disposicion") or ""})
        # El catálogo de la app anterior se reemplaza por el BOM del Excel (lo que usan los folios
        # importados se conserva desactivado, para que su historial no cambie)
        from django.core.management import call_command
        call_command("cargar_bom", stdout=self.stdout)

    def _asegurar_admin(self) -> None:
        if not Usuario.objects.filter(is_superuser=True, is_active=True).exists():
            from .datos_iniciales import ADMIN_PIN, ADMIN_USUARIO
            admin = Usuario(username=ADMIN_USUARIO, first_name="Administrador", is_superuser=True)
            admin.set_pin(ADMIN_PIN)
            admin.save()
            self.stdout.write(self.style.WARNING(f"No había administrador: se creó '{ADMIN_USUARIO}' con PIN {ADMIN_PIN}."))
        sin_pin = Usuario.objects.filter(is_superuser=True, pin_hash="").values_list("username", flat=True)
        for nombre in sin_pin:
            self.stdout.write(self.style.WARNING(
                f"El administrador '{nombre}' no tiene PIN: entra con su contraseña y ponle un PIN en "
                "Administración → Usuarios."))
