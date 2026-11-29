"""Direcciones con las que otras PCs y los celulares de la red abren la plataforma."""
import os
import socket

NOMBRE_MDNS = os.environ.get("PLAT_NOMBRE_RED", "plataforma")  # → http://plataforma.local/


def ip_local() -> str:
    """La IP de esta PC en la red de la planta (sin enviar nada: solo pregunta qué interfaz usaría)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _con_puerto(host: str, puerto: int) -> str:
    return f"http://{host}/" if puerto == 80 else f"http://{host}:{puerto}/"


def direcciones(puerto: int | None = None) -> dict:
    puerto = puerto or int(os.environ.get("PLAT_PUERTO_ACTIVO") or 80)
    return {
        "nombre": _con_puerto(f"{NOMBRE_MDNS}.local", puerto),
        "ip": _con_puerto(ip_local(), puerto),
        "equipo": _con_puerto(socket.gethostname().lower(), puerto),
    }


def anunciar(puerto: int):
    """Publica plataforma.local en la red (mDNS). Si falta la librería o falla, la plataforma sigue igual."""
    try:
        from zeroconf import ServiceInfo, Zeroconf
    except ImportError:
        return None
    try:
        ip = ip_local()
        zc = Zeroconf()
        info = ServiceInfo(
            "_http._tcp.local.", f"{NOMBRE_MDNS.capitalize()}._http._tcp.local.",
            addresses=[socket.inet_aton(ip)], port=puerto, server=f"{NOMBRE_MDNS}.local.",
            properties={"path": "/"},
        )
        zc.register_service(info, allow_name_change=True)
        return zc
    except Exception:  # noqa: BLE001 - un problema de red no debe impedir que arranque
        return None
