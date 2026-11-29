"""Respaldos revisados, cada hora, copia en la red, restaurar, y comandos de prueba bloqueados en la base real."""
import os
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from nucleo import respaldos
from nucleo.models import Ajustes


def _base(ruta: Path, folios: int) -> Path:
    """Una base con lo mínimo que revisa restaurar: django_migrations y una tabla de folios."""
    con = sqlite3.connect(ruta)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS django_migrations (id integer)")
    con.execute("CREATE TABLE IF NOT EXISTS desensamble_folio (id integer, creado_en text)")
    con.execute("CREATE TABLE IF NOT EXISTS horaxhora_hojaturno (id integer)")
    con.execute("DELETE FROM desensamble_folio")
    con.executemany("INSERT INTO desensamble_folio VALUES (?, '2026-11-24 13:28:41.096134')",
                    [(i,) for i in range(folios)])
    con.commit()
    con.close()
    return ruta


def _folios(ruta: Path) -> int:
    with respaldos.como_sqlite(ruta) as sqlite:  # los respaldos van en .zip
        con = sqlite3.connect(sqlite)
        try:
            return con.execute("SELECT COUNT(*) FROM desensamble_folio").fetchone()[0]
        finally:
            con.close()


@pytest.fixture
def entorno(tmp_path, settings, monkeypatch, db):
    carpeta = tmp_path / "Respaldos Plataforma"  # con espacio, como en la PC
    settings.PLAT_RESPALDOS = str(carpeta)
    base = _base(tmp_path / "db.sqlite3", 6)
    monkeypatch.setattr(respaldos, "base_actual", lambda: base)
    return base, carpeta


def test_respaldo_revisado_en_un_solo_archivo(entorno):
    base, carpeta = entorno
    call_command("respaldar")
    diario = next(carpeta.glob("plataforma-*.sqlite3.zip"))  # comprimido: unas 10 veces más chico
    assert respaldos.revisar(diario, es_de_la_plataforma=True) == "ok"
    with respaldos.como_sqlite(diario) as sqlite:
        con = sqlite3.connect(sqlite)
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "delete"  # sin -wal aparte: se copia completo
        con.close()
    assert not list(carpeta.glob("plataforma-*.sqlite3"))  # sin la copia sin comprimir
    assert _folios(diario) == 6
    assert not list(carpeta.rglob("*.tmp"))


def test_respaldo_de_cada_hora_y_se_borran_los_de_mas_de_48_horas(entorno):
    base, carpeta = entorno
    viejo = carpeta / "por-hora" / f"plataforma-{datetime.now() - timedelta(hours=49):%Y%m%d-%H}.sqlite3"
    reciente = carpeta / "por-hora" / f"plataforma-{datetime.now() - timedelta(hours=47):%Y%m%d-%H}.sqlite3"
    viejo.parent.mkdir(parents=True)
    viejo.write_bytes(b"")
    reciente.write_bytes(b"")
    call_command("respaldar", hora=True)
    assert (carpeta / "por-hora" / f"plataforma-{datetime.now():%Y%m%d-%H}.sqlite3.zip").exists()
    assert not viejo.exists() and reciente.exists()
    assert not list(carpeta.glob("plataforma-*"))  # --hora no toca el diario


def test_respaldo_de_la_hora_solo_si_hubo_cambios(entorno):
    base, carpeta = entorno
    ahora = datetime.now()
    assert respaldos.toca_respaldo_de_hora(base, carpeta, ahora)  # todavía no hay ninguno
    call_command("respaldar", hora=True)
    assert not respaldos.toca_respaldo_de_hora(base, carpeta, ahora)  # ya está el de esta hora
    siguiente = ahora + timedelta(hours=1)
    ultimo = next((carpeta / "por-hora").glob("*.sqlite3.zip"))
    hace_rato = time.time() - 600
    os.utime(base, (hace_rato, hace_rato))
    if Path(f"{base}-wal").exists():
        os.utime(f"{base}-wal", (hace_rato, hace_rato))
    assert not respaldos.toca_respaldo_de_hora(base, carpeta, siguiente)  # sin capturas: no repite
    _base(base, 7)
    os.utime(ultimo, (hace_rato, hace_rato))
    assert respaldos.toca_respaldo_de_hora(base, carpeta, siguiente)


def test_base_daniada_no_borra_respaldos_viejos_y_avisa(entorno):
    base, carpeta = entorno
    viejo = carpeta / "plataforma-20200101.sqlite3"
    carpeta.mkdir(parents=True)
    viejo.write_bytes(b"")
    base.write_bytes(b"esto no es una base de datos" * 200)
    Path(f"{base}-wal").unlink(missing_ok=True)
    with pytest.raises(CommandError) as e:
        call_command("respaldar")
    assert e.value.returncode == 3 and "dañada" in str(e.value)
    assert viejo.exists()  # pudo ser el último bueno


def test_copia_en_la_carpeta_de_la_red(entorno, tmp_path):
    base, carpeta = entorno
    red = tmp_path / "red"
    Ajustes.objects.update_or_create(pk=1, defaults={"respaldos_carpeta_red": str(red)})
    call_command("respaldar")
    call_command("respaldar", hora=True)
    hoy = datetime.now()
    propia = red / "Plataforma de Planta"  # su propia carpeta, para no mezclarse con lo demás de la red
    assert _folios(propia / "diarios" / f"plataforma-{hoy:%Y%m%d}.sqlite3.zip") == 6
    assert (propia / "mensuales" / f"plataforma-{hoy:%Y%m}.sqlite3.zip").exists()
    assert (propia / "por-hora" / f"plataforma-{hoy:%Y%m%d-%H}.sqlite3.zip").exists()
    assert "5 RESTAURAR" in (propia / "LEEME.txt").read_text(encoding="utf-8")
    assert {r.tipo for r in respaldos.disponibles(propia, en_red=True)} == {"diario", "mensual", "de la hora"}


def test_boton_respaldar_y_subir_a_la_red_sube_lo_que_falta(entorno, tmp_path, admin_user):
    from django.test import Client
    base, carpeta = entorno
    carpeta.mkdir(parents=True)
    respaldos.copiar(base, carpeta / "plataforma-20261120.sqlite3")  # de antes de tener carpeta de red
    red = tmp_path / "red"
    Ajustes.objects.update_or_create(pk=1, defaults={"respaldos_carpeta_red": str(red)})
    c = Client()
    c.force_login(admin_user)
    assert c.get("/admin/nucleo/ajustes/respaldar-ahora/").status_code == 405  # solo con el botón
    html = c.post("/admin/nucleo/ajustes/respaldar-ahora/", follow=True).content.decode()
    assert "subidos a" in html
    assert (red / "Plataforma de Planta" / "diarios" / "plataforma-20261120.sqlite3.zip").exists()
    assert "Respaldar y subir a la red ahora" in html


def test_boton_sin_carpeta_de_red_respalda_aqui_y_avisa(entorno, admin_user):
    from django.test import Client
    base, carpeta = entorno
    c = Client()
    c.force_login(admin_user)
    html = c.post("/admin/nucleo/ajustes/respaldar-ahora/", follow=True).content.decode()
    assert "primero escribe y guarda la carpeta de la red" in html
    assert list(carpeta.glob("plataforma-*.sqlite3.zip"))


def test_si_la_red_falla_el_respaldo_local_si_queda(entorno, tmp_path, capsys):
    base, carpeta = entorno
    tapon = tmp_path / "no-es-carpeta"
    tapon.write_text("x")
    Ajustes.objects.update_or_create(pk=1, defaults={"respaldos_carpeta_red": str(tapon / "red")})
    call_command("respaldar")
    assert list(carpeta.glob("plataforma-*.sqlite3.zip"))
    assert "carpeta de la red" in capsys.readouterr().err


def test_copia_antes_de_actualizar_solo_si_hay_cambios_pendientes(entorno, monkeypatch):
    from nucleo.management.commands import respaldar
    base, carpeta = entorno
    monkeypatch.setattr(respaldar, "_actualizacion_pendiente", lambda: False)
    call_command("respaldar", antes_de_actualizar=True)
    assert not (carpeta / "antes-de-actualizar").exists()
    monkeypatch.setattr(respaldar, "_actualizacion_pendiente", lambda: True)
    call_command("respaldar", antes_de_actualizar=True)
    assert len(list((carpeta / "antes-de-actualizar").glob("*.sqlite3.zip"))) == 1


def test_restaurar_regresa_la_base_y_guarda_la_de_antes(entorno):
    base, carpeta = entorno
    call_command("respaldar")
    respaldo = next(carpeta.glob("plataforma-*.sqlite3.zip"))  # el bat 5 lo descomprime solo
    _base(base, 9)  # se capturaron 3 folios más... y algo salió mal
    call_command("restaurar", archivo=str(respaldo), si=True)
    assert _folios(base) == 6
    previo = next((carpeta / "antes-de-restaurar").glob("*.sqlite3.zip"))
    assert _folios(previo) == 9  # lo de después no se pierde: se puede deshacer


def test_restaurar_no_acepta_un_archivo_que_no_es_respaldo(entorno, tmp_path):
    base, carpeta = entorno
    otro = tmp_path / "otro.sqlite3"
    sqlite3.connect(otro).execute("CREATE TABLE t (x)").connection.close()
    with pytest.raises(CommandError, match="no es un respaldo sano"):
        call_command("restaurar", archivo=str(otro), si=True)
    assert _folios(base) == 6


def test_restaurar_no_corre_con_la_plataforma_abierta(entorno, monkeypatch):
    base, carpeta = entorno
    candado = respaldos.abrir_candado(base)
    try:
        # En Windows un archivo abierto no se puede borrar; aquí se simula
        monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(PermissionError()))
        with pytest.raises(CommandError, match="está abierta"):
            call_command("restaurar", archivo=str(base), si=True)
    finally:
        candado.close()


def test_candado_viejo_de_una_ventana_cerrada_de_golpe_no_estorba(entorno):
    base, carpeta = entorno
    Path(f"{base}.abierta").write_text("123")
    assert not respaldos.plataforma_abierta(base)


def test_lista_de_respaldos_del_mas_nuevo_al_mas_viejo(entorno):
    base, carpeta = entorno
    call_command("respaldar")
    call_command("respaldar", hora=True)
    lista = respaldos.disponibles(carpeta)
    assert {r.tipo for r in lista} == {"diario", "mensual", "de la hora"}
    assert "6 folios" in respaldos.resumen(lista[0].archivo)


@pytest.mark.parametrize("comando", ["cargar_demo", "cargar_demo_desensamble"])
def test_datos_demo_nunca_en_la_base_real(db, monkeypatch, comando):
    monkeypatch.setitem(connection.settings_dict, "NAME", r"C:\Plataforma Unificada\db.sqlite3")
    with pytest.raises(CommandError, match="base real"):
        call_command(comando)


def test_preparar_lanzamiento_no_borra_la_base_real_sin_confirmar(db, monkeypatch):
    monkeypatch.setitem(connection.settings_dict, "NAME", r"C:\Plataforma Unificada\db.sqlite3")
    with pytest.raises(CommandError, match="borrar-datos-reales"):
        call_command("preparar_lanzamiento")


def test_la_base_demo_si_es_de_prueba(db, monkeypatch):
    from nucleo.proteccion import es_base_de_prueba
    monkeypatch.setitem(connection.settings_dict, "NAME", r"C:\Plataforma Unificada\db_demo.sqlite3")
    assert es_base_de_prueba()


def test_carpeta_de_la_red_que_no_sirve_no_se_guarda(db, tmp_path):
    from django.core.exceptions import ValidationError
    tapon = tmp_path / "archivo"
    tapon.write_text("x")
    a = Ajustes(pk=1, respaldos_carpeta_red=str(tapon / "red"))
    with pytest.raises(ValidationError, match="no puede escribir"):
        a.full_clean()


def test_ajustes_muestran_los_ultimos_respaldos(entorno, admin_user):
    from django.test import Client
    call_command("respaldar")
    c = Client()
    c.force_login(admin_user)
    html = c.get("/admin/nucleo/ajustes/", follow=True).content.decode()
    assert "ltimos respaldos" in html and "(diario)" in html and "En esta PC" in html and "sin carpeta de la red" in html


def test_los_respaldos_de_antes_del_zip_se_comprimen_y_se_siguen_pudiendo_restaurar(entorno):
    base, carpeta = entorno
    viejo = carpeta / "plataforma-20261122.sqlite3"  # como los que ya hay en la PC
    carpeta.mkdir(parents=True)
    con = sqlite3.connect(base)
    con.execute("VACUUM INTO ?", (str(viejo),))
    con.close()
    antes = viejo.stat().st_mtime
    assert [r.archivo for r in respaldos.disponibles(carpeta)] == [viejo]  # se lista aunque no esté en .zip
    call_command("respaldar")
    comprimido = carpeta / "plataforma-20261122.sqlite3.zip"
    assert not viejo.exists() and comprimido.exists()
    assert comprimido.stat().st_mtime == antes  # conserva su fecha en la lista
    _base(base, 2)
    call_command("restaurar", archivo=str(comprimido), si=True)
    assert _folios(base) == 6


def test_un_zip_que_no_es_respaldo_no_se_restaura(entorno, tmp_path):
    import zipfile
    base, carpeta = entorno
    malo = tmp_path / "plataforma-20261101.sqlite3.zip"
    with zipfile.ZipFile(malo, "w") as z:
        z.writestr("otra-cosa.txt", "hola")
    with pytest.raises(CommandError, match="no es un respaldo sano"):
        call_command("restaurar", archivo=str(malo), si=True)
    assert _folios(base) == 6
