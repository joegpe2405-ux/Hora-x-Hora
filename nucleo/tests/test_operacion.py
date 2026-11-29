import importlib
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from django.core.management import call_command


def test_configuracion_de_servidor(monkeypatch):
    import plataforma.settings as conf
    monkeypatch.setenv("PLAT_HOSTS", "planta,10.0.0.5")
    monkeypatch.setenv("PLAT_SECRET_KEY", "x" * 50)
    monkeypatch.setenv("PLAT_DEBUG", "0")
    try:
        prod = importlib.reload(conf)
        assert prod.DEBUG is False and prod.SECRET_KEY == "x" * 50
        assert prod.ALLOWED_HOSTS == ["planta", "10.0.0.5"]
        assert "http://planta:8000" in prod.CSRF_TRUSTED_ORIGINS
    finally:
        monkeypatch.undo()
        importlib.reload(conf)


def test_respaldar_crea_copia_y_borra_viejos(db, tmp_path, settings):
    settings.PLAT_RESPALDOS = str(tmp_path)
    viejo = tmp_path / f"plataforma-{(date.today() - timedelta(days=31)):%Y%m%d}.sqlite3"
    reciente = tmp_path / f"plataforma-{(date.today() - timedelta(days=5)):%Y%m%d}.sqlite3"
    viejo.write_bytes(b"")
    reciente.write_bytes(b"")
    origen = tmp_path / "origen.sqlite3"
    with sqlite3.connect(origen) as c:
        c.execute("create table t (x int)")
        c.execute("insert into t values (42)")
    call_command("respaldar", "--origen", str(origen))
    from nucleo.respaldos import como_sqlite
    hoy = tmp_path / f"plataforma-{date.today():%Y%m%d}.sqlite3.zip"
    assert hoy.exists()
    with como_sqlite(hoy) as sqlite:
        c = sqlite3.connect(sqlite)
        assert c.execute("select x from t").fetchone() == (42,)
        c.close()
    assert not viejo.exists() and reciente.with_name(reciente.name + ".zip").exists()
