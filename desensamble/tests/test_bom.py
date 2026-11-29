"""El BOM de cada modelo debe ser exactamente el de datos/BOM_nuevo.csv (BOM_nuevo.xlsx guardado como CSV):
mismos componentes, mismo orden, mismos números de parte (incluidos #N/D, #¡REF! y vacíos). Nada inventado,
nada de menos."""
import csv
import importlib
import json
import re
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from openpyxl import Workbook, load_workbook

from desensamble import bom
from desensamble.models import Componente, Modelo

pytestmark = pytest.mark.django_db

EXCEL = Path(__file__).resolve().parents[1] / "datos" / "BOM_nuevo.csv"


def _filas_crudas():
    """Lectura independiente del archivo (sin usar desensamble.bom), renglón por renglón."""
    with open(EXCEL, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.reader(f))
    assert filas[0] == ["Modelo", "Componente", "No. de parte (Infor)"]
    return [tuple(f) for f in filas[1:]]


def _excel_crudo():
    esperado = {}
    for m, c, p in _filas_crudas():
        esperado.setdefault(m, []).append((c, p))
    return esperado


def _bom_en_plataforma():
    return {m.nombre: [(c.nombre, c.no_parte) for c in m.componentes.filter(activo=True).order_by("orden", "id")]
            for m in Modelo.objects.filter(activo=True)}


def test_cada_modelo_tiene_exactamente_su_bom_del_excel():
    esperado = _excel_crudo()
    assert len(esperado) == 25 and sum(map(len, esperado.values())) == 337
    assert _bom_en_plataforma() == esperado


def test_casos_raros_del_excel_se_guardan_tal_cual():
    b = _bom_en_plataforma()
    assert ("Up push pin", "#N/D") in b["AX10 -M"]
    assert ("Up push pin", "#¡REF!") in b["BX20"]
    assert ("Up push pin", "") in b["MET"]
    assert ("Adjusting Spring", "93361228X6837") in b["MET"]
    assert [p for n, p in b["AX12"] if n == "Down push pin"] == ["101190369"]
    assert not any(n.lower() == "valve core" for n, _ in b["Vela 1.5"])
    assert len(b["GEO"]) == 13 and len(b["EVX"]) == 20 and len(b["Norte"]) == 12
    assert [n for n, _ in b["EVX"] if n.startswith("O-Ring")] == ["O-Ring BA", "O-Ring PP", "O-Ring Common 1",
                                                                   "O-Ring Common 2"]
    assert [p for n, p in b["EVX"] if n == "Bolt"] == ["94977706X6019", "99491591X7875"]
    assert [n for n, _ in b["AX10 -M"] if n.startswith("O ring")] == ["O ring BA", "O ring PP"]
    # Del BOM anterior ya no queda nada que no esté en el Excel
    assert not Componente.objects.filter(activo=True, nombre__contains="Válvula de expansión").exists()


def test_la_migracion_trae_las_mismas_filas_que_el_excel():
    migracion = importlib.import_module("desensamble.migrations.0003_bom_nuevo")
    filas = _filas_crudas()
    assert migracion.FILAS == filas
    assert bom.leer_excel(EXCEL) == filas


def test_formulario_muestra_el_bom_de_cada_modelo(client):
    from cuentas.models import Usuario
    u = Usuario.objects.create_user(username="ana")
    u.dar_rol("desensamble", "auditor")
    client.force_login(u)
    html = client.get("/desensamble/nuevo/").content.decode()
    datos = json.loads(re.search(r'<script id="datos" type="application/json">(.*?)</script>', html, re.S).group(1))
    esperado = _excel_crudo()
    modelos = {str(m.pk): m.nombre for m in Modelo.objects.all()}
    en_pantalla = {modelos[k]: [(c["nombre"], c["parte"]) for c in v] for k, v in datos["componentes"].items()}
    assert en_pantalla == esperado
    for nombre in esperado:  # y cada modelo está en la lista para elegir
        assert f">{nombre}</option>" in html


def test_cargar_bom_dos_veces_no_cambia_nada(capsys):
    antes = list(Componente.objects.values_list("id", "nombre", "no_parte", "orden", "activo"))
    call_command("cargar_bom")
    assert "0 nuevos, 0 quitados, 0 desactivados" in capsys.readouterr().out
    assert list(Componente.objects.values_list("id", "nombre", "no_parte", "orden", "activo")) == antes
    call_command("cargar_bom", revisar=True)
    assert "Coincide con el Excel: 25 modelos, 337 componentes" in capsys.readouterr().out


def _excel(tmp_path, filas, encabezado=("Modelo", "Componente", "No. de parte (Infor)")):
    wb = Workbook()
    ws = wb.active
    ws.title = "BOM"
    ws.append(list(encabezado))
    for f in filas:
        ws.append(list(f))
    ruta = tmp_path / "bom.xlsx"
    wb.save(ruta)
    return ruta


@pytest.mark.parametrize("filas,mensaje", [
    ([("GEO", "Valve body", 11051274)], "guardado como número"),
    ([("GEO", "Valve body", 1.01e12)], "guardado como número"),
    ([("GEO", None, "91637843X9421")], "falta el nombre del componente"),
    ([(None, "Valve body", "91637843X9421")], "falta el modelo"),
    ([("GEO", "x" * 121, "1")], "muy largo"),
    ([("GEO", "Valve body", "1"), ("geo", "PE", "2")], "solo cambian en mayúsculas"),
    ([], "no tiene filas"),
])
def test_excel_con_errores_no_cambia_nada(tmp_path, filas, mensaje):
    antes = list(Componente.objects.values_list("id", "nombre", "no_parte", "orden", "activo"))
    with pytest.raises(CommandError, match=mensaje):
        call_command("cargar_bom", excel=str(_excel(tmp_path, filas)))
    assert list(Componente.objects.values_list("id", "nombre", "no_parte", "orden", "activo")) == antes


def test_excel_sin_columnas_no_cambia_nada(tmp_path):
    with pytest.raises(CommandError, match="no tiene las columnas"):
        call_command("cargar_bom", excel=str(_excel(tmp_path, [("GEO", "PE", "1")], ("Model", "Part", "PN"))))
    assert _bom_en_plataforma() == _excel_crudo()


def test_modelo_que_sale_del_excel_se_desactiva_y_lo_nuevo_entra_en_orden(tmp_path, capsys):
    ruta = _excel(tmp_path, [("GEO", "Valve body", "91637843X9421"), ("GEO", "Pieza nueva", "#N/A"),
                             ("Nuevo X", "PE", "")])
    call_command("cargar_bom", excel=str(ruta))
    salida = capsys.readouterr().out
    assert "Modelos nuevos: Nuevo X" in salida and "Modelos desactivados" in salida
    assert _bom_en_plataforma() == {"GEO": [("Valve body", "91637843X9421"), ("Pieza nueva", "#N/A")],
                                    "Nuevo X": [("PE", "")]}
    # y al volver a cargar el Excel bueno, todo regresa igual (los modelos se reactivan)
    call_command("cargar_bom")
    assert _bom_en_plataforma() == _excel_crudo()
    assert not Modelo.objects.filter(nombre="Nuevo X", activo=True).exists()


def _como_csv(tmp_path, separador=",", codificacion="utf-8-sig"):
    """El mismo BOM guardado con otro separador o codificación (Excel en español a veces usa ; o ANSI)."""
    ruta = tmp_path / "BOM_nuevo.csv"
    with open(ruta, "w", newline="", encoding=codificacion) as f:
        w = csv.writer(f, delimiter=separador)
        w.writerow(["Modelo", "Componente", "No. de parte (Infor)"])
        w.writerows(_filas_crudas())
    return ruta


@pytest.mark.parametrize("separador,codificacion", [(";", "utf-8-sig"), (",", "cp1252")])
def test_el_csv_con_otro_separador_o_codificacion_da_lo_mismo(tmp_path, separador, codificacion):
    ruta = _como_csv(tmp_path, separador, codificacion)
    assert bom.leer_excel(ruta) == bom.leer_excel(EXCEL)
    call_command("cargar_bom", excel=str(ruta))
    assert _bom_en_plataforma() == _excel_crudo()


def test_tambien_lee_el_xlsx_si_no_esta_cifrado(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "BOM"
    ws.append(["Modelo", "Componente", "No. de parte (Infor)"])
    for m, c, p in _filas_crudas():
        ws.append([m, c, p or None])
        for celda in ws[ws.max_row]:
            celda.number_format = "@"
    ruta = tmp_path / "BOM_nuevo.xlsx"
    wb.save(ruta)
    assert bom.leer_excel(ruta) == bom.leer_excel(EXCEL) == _filas_crudas()


def test_csv_con_numero_de_parte_danado_no_cambia_nada(tmp_path):
    ruta = tmp_path / "bom.csv"
    ruta.write_text("Modelo,Componente,No. de parte\nGEO,Valve body,1.01E+12\n", encoding="utf-8-sig")
    with pytest.raises(CommandError, match="notación científica"):
        call_command("cargar_bom", excel=str(ruta))
    assert _bom_en_plataforma() == _excel_crudo()
