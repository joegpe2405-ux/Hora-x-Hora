"""Licencias: firma, vencimientos, evaluación, servicios incluidos y modo solo consulta."""
from datetime import date, timedelta

import pytest
from django.core.cache import cache
from django.core.management import call_command

from nucleo import formato_licencia as formato
from nucleo import licencia
from nucleo.models import Licencia
from scripts.licencias import emitir as emisor
from scripts.licencias import generar_llaves

HOY = date(2026, 11, 29)


@pytest.fixture
def llaves(monkeypatch):
    pem, publica = formato.generar_llaves()
    monkeypatch.setattr(licencia, "LLAVE_PUBLICA", publica)
    monkeypatch.setattr(licencia, "hoy", lambda: HOY)
    return pem


def _lic(pem, vence=HOY + timedelta(days=365), modulos=("*",), tipo="anual", **otros):
    datos = {"id": "LIC-2026-0001", "cliente": "Cliente S.A.", "planta": "Norte", "tipo": tipo,
             "modulos": list(modulos), "emitida": HOY.isoformat(), "vence": vence.isoformat() if vence else None}
    datos.update(otros)
    return formato.firmar(datos, pem)


def _estado(texto="", desde=HOY, dia=HOY):
    return licencia.calcular(Licencia(texto=texto, evaluacion_desde=desde), dia)


def _activar(texto):
    Licencia.objects.update_or_create(pk=1, defaults={"texto": texto, "evaluacion_desde": HOY})
    cache.clear()


# --- Firma

def test_firma_y_lectura(llaves):
    datos = licencia.leer(_lic(llaves))
    assert datos["cliente"] == "Cliente S.A." and datos["vence"] == HOY + timedelta(days=365)


def test_acepta_la_licencia_partida_en_renglones(llaves):
    texto = _lic(llaves)
    assert licencia.leer("  " + texto[:40] + "\n" + texto[40:] + "\n")["id"] == "LIC-2026-0001"


def test_rechaza_una_licencia_modificada(llaves):
    texto = _lic(llaves, cliente="Cliente A")
    _, carga, firma = texto.split(".")
    otro = _lic(llaves, cliente="Otro cliente").split(".")[1]
    with pytest.raises(formato.LicenciaInvalida, match="auténtica"):
        licencia.leer(f"PLAT1.{otro}.{firma}")
    assert carga != otro


def test_rechaza_licencia_firmada_con_otra_llave(llaves):
    otra, _ = formato.generar_llaves()
    with pytest.raises(formato.LicenciaInvalida, match="auténtica"):
        licencia.leer(_lic(otra))


def test_rechaza_texto_que_no_es_licencia(llaves):
    with pytest.raises(formato.LicenciaInvalida, match="no es una licencia"):
        licencia.leer("hola")
    with pytest.raises(formato.LicenciaInvalida, match="cortada"):
        licencia.leer("PLAT1.@@@.###")


def test_sin_llave_publica_no_acepta_licencias(llaves, monkeypatch):
    monkeypatch.setattr(licencia, "LLAVE_PUBLICA", "")
    with pytest.raises(formato.LicenciaInvalida, match="llave pública"):
        licencia.leer(_lic(llaves))


# --- Estados

def test_evaluacion_y_fin_de_evaluacion(llaves):
    est = _estado(dia=HOY + timedelta(days=10))
    assert est.clave == "evaluacion" and est.puede_capturar and est.dias == 20 and est.incluye("desensamble")
    assert _estado(dia=HOY + timedelta(days=30)).clave == "evaluacion"
    fin = _estado(dia=HOY + timedelta(days=31))
    assert fin.clave == "evaluacion_terminada" and not fin.puede_capturar


def test_licencia_activa_por_vencer_gracia_y_vencida(llaves):
    texto = _lic(llaves, vence=HOY + timedelta(days=100))
    assert _estado(texto).clave == "activa" and not _estado(texto).avisar
    assert _estado(texto, dia=HOY + timedelta(days=80)).clave == "por_vencer"
    gracia = _estado(texto, dia=HOY + timedelta(days=110))
    assert gracia.clave == "gracia" and gracia.puede_capturar
    vencida = _estado(texto, dia=HOY + timedelta(days=116))
    assert vencida.clave == "vencida" and not vencida.puede_capturar


def test_perpetua_no_vence(llaves):
    est = _estado(_lic(llaves, vence=None, tipo="perpetua"), dia=HOY + timedelta(days=4000))
    assert est.clave == "activa" and est.puede_capturar


def test_licencia_invalida_guardada_cuenta_como_evaluacion_y_dice_por_que(llaves):
    otra, _ = formato.generar_llaves()
    est = _estado(_lic(otra))
    assert est.clave == "evaluacion" and "auténtica" in est.error


def test_solo_los_servicios_incluidos(llaves):
    est = _estado(_lic(llaves, modulos=["horaxhora"]))
    assert est.incluye("horaxhora") and not est.incluye("desensamble")


# --- En la plataforma

def test_evaluacion_terminada_deja_ver_pero_no_guardar(client, lider, llaves):
    Licencia.objects.create(pk=1, evaluacion_desde=HOY - timedelta(days=40))
    client.force_login(lider)
    assert client.get("/").status_code == 200
    r = client.post("/horaxhora/captura/", {})
    assert r.status_code == 423 and "solo consulta" in r.content.decode()


def test_con_licencia_vigente_se_puede_guardar(client, lider, llaves):
    Licencia.objects.create(pk=1, evaluacion_desde=HOY - timedelta(days=400))
    _activar(_lic(llaves))
    client.force_login(lider)
    assert client.post("/horaxhora/captura/", {}).status_code != 423


def test_guardado_por_javascript_recibe_el_motivo(client, lider, llaves):
    Licencia.objects.create(pk=1, evaluacion_desde=HOY - timedelta(days=40))
    client.force_login(lider)
    r = client.post("/documentos/", {}, HTTP_X_REQUESTED_WITH="fetch")
    assert r.status_code == 423 and r.json()["ok"] is False and r.json()["errores"]


def test_entrar_y_salir_funcionan_aunque_este_vencida(client, lider, llaves):
    Licencia.objects.create(pk=1, evaluacion_desde=HOY - timedelta(days=40))
    assert client.post("/entrar/", {"usuario": "laura", "pin": "4821"}).status_code == 302
    assert client.post("/salir/").status_code == 302


def test_servicio_no_incluido_no_se_ve_ni_se_abre(client, admin_user, llaves):
    _activar(_lic(llaves, modulos=["horaxhora"]))
    client.force_login(admin_user)
    html = client.get("/").content.decode()
    assert "/horaxhora/" in html and "/desensamble/" not in html
    r = client.get("/desensamble/")
    assert r.status_code == 423 and "no está incluido" in r.content.decode()


def test_la_franja_de_aviso_sale_al_admin_durante_la_evaluacion(client, admin_user, lider, llaves):
    client.force_login(admin_user)
    assert "franja-licencia" in client.get("/").content.decode()
    client.force_login(lider)
    assert "franja-licencia" not in client.get("/").content.decode()  # al líder no le estorba


def test_el_admin_activa_la_licencia_desde_la_pagina(client, admin_user, llaves):
    client.force_login(admin_user)
    r = client.post("/licencia/", {"texto": _lic(llaves), "accion": "activar"})
    assert r.status_code == 302
    assert licencia.estado().clave == "activa"
    html = client.get("/licencia/").content.decode()
    assert "Cliente S.A." in html and "LIC-2026-0001" in html


def test_activar_con_archivo_y_quitar(client, admin_user, llaves):
    from django.core.files.uploadedfile import SimpleUploadedFile
    client.force_login(admin_user)
    archivo = SimpleUploadedFile("LIC.lic", (_lic(llaves) + "\n").encode())
    assert client.post("/licencia/", {"archivo": archivo, "accion": "activar"}).status_code == 302
    assert licencia.estado().clave == "activa"
    client.post("/licencia/", {"accion": "quitar"})
    assert licencia.estado().clave == "evaluacion"


def test_licencia_falsa_muestra_el_motivo(client, admin_user, llaves):
    client.force_login(admin_user)
    r = client.post("/licencia/", {"texto": "PLAT1.abc.def", "accion": "activar"})
    assert r.status_code == 200 and "caja-error" in r.content.decode()
    assert not Licencia.objects.get(pk=1).texto


def test_no_acepta_una_licencia_ya_vencida(llaves, db):
    with pytest.raises(formato.LicenciaInvalida, match="ya venció"):
        licencia.activar(_lic(llaves, vence=HOY - timedelta(days=60), emitida="2025-01-01"))


def test_solo_el_admin_activa(client, lider, llaves):
    client.force_login(lider)
    assert client.get("/licencia/").status_code == 200
    assert client.post("/licencia/", {"texto": _lic(llaves)}).status_code == 403


def test_comando_de_consola(llaves, db, tmp_path, capsys):
    archivo = tmp_path / "lic.lic"
    archivo.write_text(_lic(llaves), encoding="utf-8")
    call_command("licencia", activar=archivo)
    assert "activada" in capsys.readouterr().out
    assert licencia.estado().clave == "activa"


# --- Herramientas del titular

def test_emitir_desde_el_script_del_titular(llaves, tmp_path):
    (tmp_path / "llave_privada.pem").write_bytes(llaves)
    texto, archivo = emisor.emitir("Cliente", "Norte", "anual", ["horaxhora"], HOY + timedelta(days=365),
                                   tmp_path, hoy=HOY)
    assert archivo.name == "LIC-2026-0001.lic" and licencia.leer(texto)["modulos"] == ["horaxhora"]
    _, otro = emisor.emitir("Cliente 2", "", "perpetua", ["*"], None, tmp_path, hoy=HOY)
    assert otro.name == "LIC-2026-0002.lic"
    assert len((tmp_path / "emitidas.csv").read_text(encoding="utf-8").splitlines()) == 3


def test_generar_llaves_escribe_la_publica(tmp_path):
    copia = tmp_path / "licencia.py"
    copia.write_text('x = 1\nLLAVE_PUBLICA = ""\n', encoding="utf-8")
    generar_llaves.escribir_publica("ABC123", copia)
    assert 'LLAVE_PUBLICA = "ABC123"' in copia.read_text(encoding="utf-8")
