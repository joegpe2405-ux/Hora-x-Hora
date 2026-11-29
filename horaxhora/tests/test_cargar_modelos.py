import pytest
from django.core.management import CommandError, call_command

from horaxhora.models import Modelo


def _csv(tmp_path, texto):
    ruta = tmp_path / "modelos.csv"
    ruta.write_text(texto, encoding="utf-8-sig")
    return str(ruta)


def _lineas(nombre):
    return sorted(Modelo.objects.get(nombre=nombre).lineas.values_list("codigo", flat=True))


def test_crea_modelos_con_sus_lineas(db, tmp_path):
    call_command("cargar_modelos", _csv(tmp_path, "nombre,lineas\n"
                                                  "CMR2 1.0,LIN2\n"
                                                  "VELA 1.5,LIN2 LIN3\n"
                                                  "AX10,TODAS\n"))
    assert _lineas("CMR2 1.0") == ["LIN2"]
    assert _lineas("VELA 1.5") == ["LIN2", "LIN3"]
    assert len(_lineas("AX10")) == 7  # TODAS = todas las líneas de todas las plantas (Planta 1 + LIN5 de la Planta 2)


def test_es_idempotente_y_reactiva(db, tmp_path):
    Modelo.objects.create(nombre="UV62", activo=False)
    call_command("cargar_modelos", _csv(tmp_path, "nombre;lineas\nUV62;LIN3\n"))
    call_command("cargar_modelos", _csv(tmp_path, "nombre;lineas\nUV62;LIN3 LIN4\n"))
    assert Modelo.objects.filter(nombre="UV62").count() == 1
    assert Modelo.objects.get(nombre="UV62").activo
    assert _lineas("UV62") == ["LIN3", "LIN4"]


def test_linea_inexistente_no_guarda_nada(db, tmp_path):
    with pytest.raises(CommandError, match="LIN9"):
        call_command("cargar_modelos", _csv(tmp_path, "nombre,lineas\nBX20,LIN2\nKX20,LIN9\n"))
    assert not Modelo.objects.exists()
