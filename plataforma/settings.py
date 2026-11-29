"""Configuración de la Plataforma. Variables de entorno (todas opcionales en esta PC):

PLAT_SECRET_KEY  clave secreta; si no está, se crea sola en secreto.txt (no se comparte ni se sube a git)
PLAT_DEBUG       1 = modo de pruebas (por omisión), 0 = servidor
PLAT_HOSTS       nombres/IP con que se abre la plataforma, separados por coma (vacío = cualquiera de la red local)
PLAT_DB_PATH     ruta del archivo SQLite (por omisión db.sqlite3 en esta carpeta)
PLAT_RESPALDOS   carpeta de los respaldos (por omisión respaldos\\ en esta carpeta). La copia en la red se elige en
                 Administración → General: ajustes
PLAT_ARCHIVO_HXH carpeta del archivo de auditoría de Hora x Hora: una copia de cada hoja (por omisión archivo-horaxhora\\)
PLAT_NOMBRE      nombre que se muestra arriba (por omisión "Plataforma de Planta")
"""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _clave_secreta() -> str:
    if os.environ.get("PLAT_SECRET_KEY"):
        return os.environ["PLAT_SECRET_KEY"]
    archivo = BASE_DIR / "secreto.txt"
    if not archivo.exists():
        archivo.write_text(secrets.token_urlsafe(50), encoding="utf-8")
    return archivo.read_text(encoding="utf-8").strip()


SECRET_KEY = _clave_secreta()
DEBUG = os.environ.get("PLAT_DEBUG", "1") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("PLAT_HOSTS", "").split(",") if h.strip()] or ["*"]
CSRF_TRUSTED_ORIGINS = [f"http://{h}{p}" for h in ALLOWED_HOSTS if h != "*" for p in ("", ":8000")]

PLATAFORMA_NOMBRE = os.environ.get("PLAT_NOMBRE", "Plataforma de Planta")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Núcleo común a todos los servicios
    "nucleo",
    "cuentas",
    "catalogo",
    "avisos",  # reportes cada hora a DingTalk
    # Servicios (módulos). Para agregar uno nuevo: crea su carpeta, agrégalo aquí y en plataforma/urls.py.
    "horaxhora",
    "desensamble",
    "documentos",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "nucleo.middleware.ControlDeLicencia",  # servicios incluidos y modo solo consulta (nucleo/licencia.py)
]

ROOT_URLCONF = "plataforma.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "nucleo.contexto.plataforma",
                "catalogo.plantas.contexto",
                "desensamble.permisos.contexto",
            ],
        },
    },
]

WSGI_APPLICATION = "plataforma.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("PLAT_DB_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {
            # Varios celulares y PCs guardan a la vez: cada guardado espera su turno hasta 20 s (no falla),
            # WAL deja leer mientras alguien guarda y synchronous=FULL asegura en disco cada guardado terminado,
            # aunque se vaya la luz.
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;",
        },
    }
}

AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "/entrar/"

LANGUAGE_CODE = "es-mx"
TIME_ZONE = os.environ.get("PLAT_TIME_ZONE", "America/Mexico_City")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Sesión normal: un turno (10 h). La captura de Hora x Hora la acorta a 10 min al entrar con PIN.
SESSION_COOKIE_AGE = 10 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

PLAT_RESPALDOS = os.environ.get("PLAT_RESPALDOS", str(BASE_DIR / "respaldos"))
PLAT_ARCHIVO_HXH = os.environ.get("PLAT_ARCHIVO_HXH", str(BASE_DIR / "archivo-horaxhora"))

if not DEBUG:
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
        "handlers": {"archivo": {"class": "logging.FileHandler", "filename": str(BASE_DIR / "plataforma.log"),
                                 "encoding": "utf-8", "formatter": "simple"}},
        "root": {"handlers": ["archivo"], "level": "WARNING"},
        # Los errores 500 quedan en plataforma.log con su detalle (antes solo iban a la consola)
        "loggers": {"django": {"handlers": ["archivo"], "level": "WARNING", "propagate": False}},
    }
