"""Arranca la plataforma en la red local con Waitress.

Uso: .venv\\Scripts\\python scripts\\servir.py
Variables: PLAT_PUERTO ("80,8020": usa el primero que esté libre; con 80 el link no lleva número),
           PLAT_ESCUCHAR (0.0.0.0 = toda la red; 127.0.0.1 = solo esta PC),
           PLAT_AVISOS_AUTO (1 = manda los reportes de cada hora a DingTalk; 0 = no).
"""
import os
import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.chdir(RAIZ)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plataforma.settings")
os.environ.setdefault("PLAT_DEBUG", "0")

from django.contrib.staticfiles.handlers import StaticFilesHandler  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402
from waitress import serve  # noqa: E402

from nucleo import red  # noqa: E402


def respaldo_diario():
    """Mientras la plataforma está abierta: el respaldo del día (aunque la PC no se apague en días), uno cada hora
    en que hubo capturas, y pone al día el archivo de auditoría de Hora x Hora (una copia de cada hoja)."""
    import logging
    import time
    from datetime import date, datetime

    from django.conf import settings
    from django.core.management import call_command

    from nucleo import respaldos
    log = logging.getLogger("nucleo.respaldos")
    vuelta = 0
    while True:
        carpeta = Path(settings.PLAT_RESPALDOS)
        hoy = carpeta / f"plataforma-{date.today():%Y%m%d}.sqlite3"
        try:
            if not respaldos.existe(hoy):
                call_command("respaldar")
            elif respaldos.toca_respaldo_de_hora(respaldos.base_actual(), carpeta, datetime.now()):
                call_command("respaldar", hora=True, verbosity=0)
        except Exception as e:  # noqa: BLE001 - un respaldo fallido no debe tumbar la plataforma
            print(f"\n*** No se pudo respaldar: {e}\n")
            log.error("No se pudo respaldar: %s", e)
        try:
            # Cada media hora. Solo escribe las hojas que faltan o que cambiaron
            if vuelta % 3 == 0:
                call_command("archivar_hojas", verbosity=0)
        except Exception as e:  # noqa: BLE001
            print(f"No se pudo guardar el archivo de auditoría de Hora x Hora: {e}")
        vuelta += 1
        time.sleep(10 * 60)  # revisa cada 10 minutos si toca el respaldo de la hora


def avisos_dingtalk():
    """Cada 30 s revisa si toca mandar el reporte de la hora a DingTalk (Administración → avisos a DingTalk)."""
    import logging
    import time

    from django.db import close_old_connections

    from avisos import programador
    log = logging.getLogger("avisos")
    time.sleep(15)  # que termine de arrancar
    while True:
        try:
            programador.revisar()
        except Exception as e:  # noqa: BLE001 - un aviso fallido no debe tumbar la plataforma
            log.error("Avisos a DingTalk: %s", e)
        finally:
            close_old_connections()
        time.sleep(30)


def puerto_libre(opciones: list[int], escuchar: str) -> int | None:
    for p in opciones:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((escuchar, p))
                return p
            except OSError:
                continue
    return None


if __name__ == "__main__":
    opciones = [int(p) for p in os.environ.get("PLAT_PUERTO", "80,8020").replace(";", ",").split(",") if p.strip()]
    escuchar = os.environ.get("PLAT_ESCUCHAR", "0.0.0.0")
    puerto = puerto_libre(opciones, escuchar)
    if puerto is None:
        sys.exit(f"Los puertos {opciones} están ocupados. ¿Ya hay otra ventana de la plataforma abierta?")
    os.environ["PLAT_PUERTO_ACTIVO"] = str(puerto)
    app = StaticFilesHandler(get_wsgi_application())  # sirve CSS/JS sin servidor web adicional
    from nucleo import respaldos
    candado = respaldos.abrir_candado(respaldos.base_actual())  # «5 RESTAURAR» no corre con la plataforma abierta
    import threading
    if os.environ.get("PLAT_RESPALDO_AUTO", "1") == "1":
        threading.Thread(target=respaldo_diario, daemon=True, name="respaldo-diario").start()
    if os.environ.get("PLAT_AVISOS_AUTO", "1") == "1":
        threading.Thread(target=avisos_dingtalk, daemon=True, name="avisos-dingtalk").start()
    print(f"Plataforma lista. En esta PC: http://localhost{'' if puerto == 80 else f':{puerto}'}/")
    if escuchar != "127.0.0.1":
        zc = red.anunciar(puerto)
        d = red.direcciones(puerto)
        print("Desde otra PC o un celular de la red:")
        print(f"   {d['ip']}")
        if zc:
            print(f"   {d['nombre']}   (si el celular no lo abre, usa el de arriba)")
        print("En la plataforma, el enlace 'Abrir en celular' muestra un código QR.")
    print("Deja esta ventana abierta. Para apagar: Ctrl+C.")
    if os.environ.get("PLAT_ABRIR_NAVEGADOR") == "1":
        import threading
        import webbrowser
        local = f"http://localhost{'' if puerto == 80 else f':{puerto}'}/"
        threading.Timer(1.5, webbrowser.open, args=[local]).start()
    serve(app, host=escuchar, port=puerto, threads=8)
