"""scripts/servir.py: en el servidor escucha a toda la red; en modo local (otra PC) solo a esa PC."""
import runpy
from pathlib import Path

import waitress

SERVIR = Path(__file__).resolve().parents[2] / "scripts" / "servir.py"


def _arrancar(monkeypatch, tmp_path):
    llamadas = []
    monkeypatch.setattr(waitress, "serve", lambda app, **opciones: llamadas.append(opciones))
    from nucleo import red
    monkeypatch.setattr(red, "anunciar", lambda puerto: None)
    monkeypatch.setenv("PLAT_RESPALDO_AUTO", "0")  # sin anunciar en la red durante las pruebas
    monkeypatch.setenv("PLAT_AVISOS_AUTO", "0")  # ni mandar mensajes a DingTalk
    monkeypatch.chdir(tmp_path)  # servir.py cambia de carpeta; monkeypatch regresa a la original
    runpy.run_path(str(SERVIR), run_name="__main__")
    assert len(llamadas) == 1
    return llamadas[0]


def test_servidor_escucha_a_toda_la_red_por_omision(monkeypatch, tmp_path):
    monkeypatch.delenv("PLAT_ESCUCHAR", raising=False)
    monkeypatch.delenv("PLAT_PUERTO", raising=False)
    opciones = _arrancar(monkeypatch, tmp_path)
    assert opciones["host"] == "0.0.0.0"
    assert opciones["port"] in (80, 8020)  # 80 si está libre (el link no lleva número)


def test_si_el_primer_puerto_esta_ocupado_usa_el_siguiente(monkeypatch, tmp_path):
    import socket
    ocupado = socket.socket()
    ocupado.bind(("127.0.0.1", 0))
    ocupado.listen()
    puerto_ocupado = ocupado.getsockname()[1]
    monkeypatch.setenv("PLAT_ESCUCHAR", "127.0.0.1")
    monkeypatch.setenv("PLAT_PUERTO", f"{puerto_ocupado},8031")
    try:
        assert _arrancar(monkeypatch, tmp_path)["port"] == 8031
    finally:
        ocupado.close()


def test_modo_local_solo_escucha_en_esta_pc(monkeypatch, tmp_path):
    monkeypatch.setenv("PLAT_ESCUCHAR", "127.0.0.1")
    monkeypatch.setenv("PLAT_PUERTO", "8010")
    opciones = _arrancar(monkeypatch, tmp_path)
    assert opciones["host"] == "127.0.0.1"
    assert opciones["port"] == 8010
