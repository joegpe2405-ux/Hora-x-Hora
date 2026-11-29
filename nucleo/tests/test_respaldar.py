"""Respaldos: uno por día (30 días) y uno por mes que se guarda 2 años."""
import sqlite3
from datetime import date

import pytest
from django.core.management import call_command

from nucleo.management.commands import respaldar


class _Hoy(date):
    actual = date(2026, 11, 23)

    @classmethod
    def today(cls):
        return cls.actual


@pytest.fixture
def entorno(tmp_path, settings, monkeypatch):
    origen = tmp_path / "db.sqlite3"
    with sqlite3.connect(origen) as c:
        c.execute("create table t (x)")
    carpeta = tmp_path / "respaldos"
    settings.PLAT_RESPALDOS = str(carpeta)
    monkeypatch.setattr(respaldar, "date", _Hoy)
    return origen, carpeta


def test_saca_diario_y_mensual(entorno):
    origen, carpeta = entorno
    call_command("respaldar", origen=str(origen))
    assert (carpeta / "plataforma-20261123.sqlite3.zip").exists()  # comprimidos
    assert (carpeta / "mensuales" / "plataforma-202611.sqlite3.zip").exists()


def test_el_mensual_es_el_primero_del_mes(entorno):
    origen, carpeta = entorno
    call_command("respaldar", origen=str(origen))
    mensual = carpeta / "mensuales" / "plataforma-202611.sqlite3.zip"
    antes = mensual.stat().st_mtime_ns
    _Hoy.actual = date(2026, 11, 24)
    try:
        call_command("respaldar", origen=str(origen))
    finally:
        _Hoy.actual = date(2026, 11, 23)
    assert mensual.stat().st_mtime_ns == antes


def test_borra_diarios_de_mas_de_30_dias_y_mensuales_de_mas_de_2_anios(entorno):
    origen, carpeta = entorno
    (carpeta / "mensuales").mkdir(parents=True)
    for nombre in ("plataforma-20261020.sqlite3", "plataforma-20261030.sqlite3"):
        (carpeta / nombre).write_bytes(b"")
    for nombre in ("plataforma-202410.sqlite3", "plataforma-202411.sqlite3", "plataforma-202512.sqlite3"):
        (carpeta / "mensuales" / nombre).write_bytes(b"")
    call_command("respaldar", origen=str(origen))
    assert not (carpeta / "plataforma-20261020.sqlite3").exists()
    assert (carpeta / "plataforma-20261030.sqlite3.zip").exists()  # el de antes del .zip se comprime
    assert not (carpeta / "mensuales" / "plataforma-202410.sqlite3").exists()
    assert (carpeta / "mensuales" / "plataforma-202411.sqlite3.zip").exists()  # justo 24 meses
    assert (carpeta / "mensuales" / "plataforma-202512.sqlite3.zip").exists()
