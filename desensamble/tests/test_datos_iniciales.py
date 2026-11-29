"""datos_iniciales (lo que corre "1 INSTALAR.bat"): carga las fallas y deja el BOM igual al archivo, sin duplicar
ni regresar el BOM viejo, y no se detiene si el Excel viene protegido."""
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from desensamble import bom
from desensamble.models import Falla

from .test_bom import _bom_en_plataforma, _excel_crudo

pytestmark = pytest.mark.django_db


def test_datos_iniciales_no_duplica_ni_regresa_el_bom_viejo():
    call_command("datos_iniciales")
    call_command("datos_iniciales")
    assert _bom_en_plataforma() == _excel_crudo()
    assert Falla.objects.count() == 27


def test_excel_protegido_avisa_sin_tronar(tmp_path, monkeypatch, capsys):
    cifrado = tmp_path / "BOM_nuevo.xlsx"
    cifrado.write_bytes(b"\x18\x1b\x03\x1a" + bytes(range(256)) * 40)  # como lo deja la protección de la empresa
    with pytest.raises(CommandError, match="protegido o cifrado"):
        call_command("cargar_bom", excel=str(cifrado))
    # La instalación (datos_iniciales) no se detiene por eso: el BOM ya está cargado
    monkeypatch.setattr(bom, "EXCEL", cifrado)
    call_command("datos_iniciales")
    assert "no se actualizó desde el Excel" in capsys.readouterr().out
    assert _bom_en_plataforma() == _excel_crudo()
