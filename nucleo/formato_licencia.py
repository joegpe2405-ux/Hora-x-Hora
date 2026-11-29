"""Formato de las licencias: cómo se firman y cómo se revisan. Sin Django, para que lo use también
scripts/licencias/emitir.py en la PC del titular.

Una licencia es un solo renglón de texto que se puede copiar y pegar o mandar por correo:

    PLAT1.<datos>.<firma>

- <datos> es un JSON en base64 (url-safe, sin "=") con quién tiene la licencia y qué incluye.
- <firma> es la firma Ed25519 de "PLAT1.<datos>" hecha con la llave PRIVADA del titular.

La plataforma solo trae la llave PÚBLICA: con ella revisa que la licencia sea auténtica y que nadie le haya
cambiado ni una letra, pero no puede crear licencias nuevas. La llave privada nunca sale de la PC del titular.
"""
import base64
import binascii
import json
from datetime import date

PREFIJO = "PLAT1"

# Lo que trae cada licencia. "vence" en None = perpetua; "modulos" ["*"] = todos los servicios.
CAMPOS = ("id", "cliente", "planta", "tipo", "modulos", "emitida", "vence")
TIPOS = {
    "anual": "Suscripción anual",
    "perpetua": "Perpetua",
    "piloto": "Piloto",
}


class LicenciaInvalida(ValueError):
    """El texto no es una licencia válida. El mensaje ya viene listo para mostrarlo en pantalla."""


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).decode("ascii").rstrip("=")


def _desde_b64(texto: str) -> bytes:
    return base64.b64decode(texto + "=" * (-len(texto) % 4), altchars=b"-_", validate=True)


def _llave_privada(pem: bytes):
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    return load_pem_private_key(pem, password=None)


def _llave_publica(b64: str):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(_desde_b64(b64))


def generar_llaves() -> tuple[bytes, str]:
    """Un par nuevo: (llave privada en PEM, llave pública en base64)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    privada = Ed25519PrivateKey.generate()
    pem = privada.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    publica = privada.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return pem, _b64(publica)


def validar_datos(datos: dict) -> dict:
    """Revisa que los datos tengan todo lo necesario. Devuelve una copia con las fechas como date."""
    if not isinstance(datos, dict):
        raise LicenciaInvalida("La licencia no trae datos.")
    faltan = [c for c in CAMPOS if c not in datos]
    if faltan:
        raise LicenciaInvalida(f"A la licencia le falta: {', '.join(faltan)}.")
    limpio = dict(datos)
    if limpio["tipo"] not in TIPOS:
        raise LicenciaInvalida(f"Tipo de licencia desconocido: {limpio['tipo']}.")
    modulos = limpio["modulos"]
    if not isinstance(modulos, list) or not modulos or not all(isinstance(m, str) and m for m in modulos):
        raise LicenciaInvalida("La licencia no dice qué servicios incluye.")
    try:
        limpio["emitida"] = date.fromisoformat(limpio["emitida"])
        limpio["vence"] = date.fromisoformat(limpio["vence"]) if limpio["vence"] else None
    except (TypeError, ValueError) as e:
        raise LicenciaInvalida("Las fechas de la licencia no se pueden leer.") from e
    if limpio["vence"] and limpio["vence"] < limpio["emitida"]:
        raise LicenciaInvalida("La licencia vence antes de emitirse.")
    if not str(limpio["cliente"]).strip():
        raise LicenciaInvalida("La licencia no dice a qué cliente se otorgó.")
    return limpio


def firmar(datos: dict, llave_privada_pem: bytes) -> str:
    """Arma el texto de la licencia. Solo lo usa el titular (scripts/licencias/emitir.py)."""
    validar_datos(datos)
    carga = _b64(json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    mensaje = f"{PREFIJO}.{carga}"
    firma = _llave_privada(llave_privada_pem).sign(mensaje.encode("ascii"))
    return f"{mensaje}.{_b64(firma)}"


def leer(texto: str, llave_publica_b64: str) -> dict:
    """Revisa la firma y devuelve los datos de la licencia (fechas como date). Si algo falla, LicenciaInvalida."""
    if not llave_publica_b64:
        raise LicenciaInvalida("Esta copia de la plataforma todavía no tiene la llave pública del titular, así "
                               "que no puede revisar licencias. Pide al titular una copia actualizada.")
    try:
        from cryptography.exceptions import InvalidSignature
    except ImportError as e:  # instalación vieja sin la librería nueva
        raise LicenciaInvalida("Falta un componente para revisar licencias. Corre «1 INSTALAR.bat» otra vez.") from e

    limpio = "".join((texto or "").split())  # el correo a veces parte el renglón o agrega espacios
    partes = limpio.split(".")
    if len(partes) != 3 or partes[0] != PREFIJO:
        raise LicenciaInvalida("Ese texto no es una licencia de la plataforma. Copia el renglón completo, "
                               f"empieza con «{PREFIJO}.».")
    try:
        carga, firma = _desde_b64(partes[1]), _desde_b64(partes[2])
        llave = _llave_publica(llave_publica_b64)
    except (ValueError, binascii.Error) as e:
        raise LicenciaInvalida("La licencia está incompleta o cortada. Cópiala otra vez completa.") from e
    try:
        llave.verify(firma, f"{PREFIJO}.{partes[1]}".encode("ascii"))
    except InvalidSignature as e:
        raise LicenciaInvalida("La licencia no es auténtica o fue modificada.") from e
    try:
        datos = json.loads(carga.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise LicenciaInvalida("Los datos de la licencia no se pueden leer.") from e
    return validar_datos(datos)
