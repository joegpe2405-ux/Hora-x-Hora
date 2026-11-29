"""Las operaciones de cada línea deben ser exactamente las de datos/operaciones.csv (la hoja OPERACIONES de la base
de datos de planta, guardada como CSV): las de su bloque de excepciones o, si la línea no tiene bloque, la lista
general (APLICA A = TODAS). Mismo orden, mismos textos. Nada inventado, nada de menos."""
import csv
import importlib
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from openpyxl import Workbook

from catalogo import operaciones
from catalogo.models import Linea, Operacion, Planta

pytestmark = pytest.mark.django_db

ARCHIVO = Path(__file__).resolve().parents[1] / "datos" / "operaciones.csv"


def _hoja_cruda():
    """Lectura independiente del CSV (sin usar catalogo.operaciones): {línea: [(op, proceso, desc, comentario)]}
    y la lista general."""
    with open(ARCHIVO, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.reader(f))
    assert filas[0] == ["OPERACIÓN", "PROCESO", "DESCRIPCIÓN", "APLICA A", "CONFIRMA", "COMENTARIO / CORRECCIÓN"]
    generales, i = [], 1
    while any(filas[i]):
        op, proceso, desc, aplica, confirma, coment = filas[i]
        assert (aplica, confirma) == ("TODAS", "SI")
        generales.append((op, proceso, desc, coment))
        i += 1
    propias = {}
    for f in filas[i:]:
        if len(f) == 6 and f[0] == "P1" and f[1]:
            ops = propias.setdefault(f[1], [])
            op = (f[2], f[3], f[4], f[5])
            if op not in ops:  # el bloque de EMP1 viene dos veces, idéntico
                ops.append(op)
    return generales, propias


def _en_plataforma():
    return {l.codigo: [(o.codigo, o.proceso, o.descripcion, o.comentario)
                       for o in l.operaciones.filter(activa=True).order_by("orden", "id")]
            for l in Linea.objects.all()}


def _foto():
    return sorted(Operacion.objects.values_list("linea__codigo", "codigo", "proceso", "descripcion", "comentario",
                                                "orden", "activa"))


def test_cada_linea_tiene_exactamente_sus_operaciones_de_la_hoja():
    generales, propias = _hoja_cruda()
    plataforma = _en_plataforma()
    assert set(propias) == {"LIN2", "LIN3", "LIN4", "EMP1", "EMP2", "EMP3"}
    for linea, ops in plataforma.items():
        assert ops == propias.get(linea, generales), linea
    # LIN5 (Planta 2) no tiene bloque de excepciones: usa la lista general
    assert plataforma["LIN5"] == generales and len(generales) == 11
    assert {l: len(o) for l, o in plataforma.items()} == {"LIN2": 9, "LIN3": 7, "LIN4": 6, "EMP1": 4, "EMP2": 4,
                                                         "EMP3": 4, "LIN5": 11}


def test_textos_raros_de_la_hoja_se_guardan_tal_cual():
    ops = {(o.linea.codigo, o.codigo): o for o in Operacion.objects.select_related("linea")}
    assert str(ops["LIN4", "4010"]) == "4010 - Assembly"  # sin «OP», como en la hoja
    assert str(ops["EMP2", "2130-A"]) == "2130-A - Inspección"
    assert str(ops["LIN2", "OP 2050"]) == "OP 2050 - 0°"
    assert str(ops["LIN5", "60"]) == "OP 60 - Calibración 0°"  # la general trae su descripción
    assert ops["LIN3", "OP 3025"].comentario == ("Solo aplica para UV62 EVX (o sea solo se usa esa operación "
                                                 "para ese modelo)")
    assert ops["LIN2", "OP 2045"].comentario.startswith("Depende del modelo")
    assert ("LIN2", "OP 2070") not in ops  # la hoja no la trae: no se inventa


def test_la_migracion_trae_lo_mismo_que_la_hoja():
    mig = importlib.import_module("catalogo.migrations.0004_operaciones_de_la_hoja")
    hoja = operaciones.leer(ARCHIVO)
    assert mig.GENERALES == hoja.generales
    assert {k: v for k, v in mig.EXCEPCIONES.items()} == hoja.excepciones


def test_cargar_operaciones_dos_veces_no_cambia_nada(capsys):
    antes = _foto()
    call_command("cargar_operaciones")
    call_command("cargar_operaciones")
    assert _foto() == antes
    call_command("cargar_operaciones", "--revisar")
    salida = capsys.readouterr().out
    assert "Coincide con la hoja: 45 operaciones activas." in salida
    assert "P1 EMP1 1090" in salida  # avisa del bloque repetido


ENCABEZADO_G = "OPERACIÓN,PROCESO,DESCRIPCIÓN,APLICA A,CONFIRMA,COMENTARIO / CORRECCIÓN"
ENCABEZADO_E = "PLANTA,LÍNEA,OPERACIÓN,PROCESO,DESCRIPCIÓN,COMENTARIO"


def _csv(tmp_path, *lineas, nombre="ops.csv", codificacion="utf-8-sig"):
    ruta = tmp_path / nombre
    ruta.write_bytes("\r\n".join(lineas).encode(codificacion))
    return ruta


@pytest.mark.parametrize("lineas,mensaje", [
    ([ENCABEZADO_E, "P1,LIN9,OP 1,Torque,,"], "La línea LIN9 (planta P1) no existe"),
    ([ENCABEZADO_E, "P2,LIN2,OP 1,Torque,,"], "es de la planta P1"),
    ([ENCABEZADO_G, "10,Ensamble,,LIN2,SI,"], "«APLICA A» dice «LIN2»"),
    ([ENCABEZADO_G, "10,Ensamble,,TODAS,NO,"], "CONFIRMA dice «NO»"),
    ([ENCABEZADO_G, "10,Ensamble,,TODAS,,"], "CONFIRMA dice «»"),
    ([ENCABEZADO_E, "P1,LIN2,OP 1,Torque,,", "P1,LIN2,OP 1,Helio,,"], "viene dos veces con datos distintos"),
    ([ENCABEZADO_E, "P1,LIN2,OP 1,,,"], "falta la operación o el proceso"),
    ([ENCABEZADO_E, "P1,,OP 1,Torque,,"], "falta la planta o la línea"),
    (["P1,LIN2,OP 1,Torque,,"], "no está debajo de un encabezado"),
    (["PLANTA,LÍNEA,OPERACIÓN", "P1,LIN2,OP 1"], "faltan columnas (proceso)"),
    ([ENCABEZADO_E, "P1,LIN2," + "X" * 31 + ",Torque,,"], "es muy largo"),
    ([",,,,,"], "no tiene operaciones"),
])
def test_hoja_con_errores_no_cambia_nada(tmp_path, lineas, mensaje):
    antes = _foto()
    with pytest.raises(CommandError, match=r"No se cargó nada") as e:
        call_command("cargar_operaciones", "--archivo", str(_csv(tmp_path, *lineas)))
    assert mensaje in str(e.value)
    assert _foto() == antes


def test_un_error_en_cualquier_bloque_detiene_todo(tmp_path):
    """Aunque las demás líneas estén bien, si una falla no se carga ninguna (nada a medias)."""
    antes = _foto()
    ruta = _csv(tmp_path, ENCABEZADO_G, "10,Ensamble,OP 10 - Ensamble,TODAS,SI,", "", ENCABEZADO_E,
                "P1,LIN2,OP 1,Torque,,", "", ENCABEZADO_E, "P1,LIN8,OP 2,Torque,,")
    with pytest.raises(CommandError):
        call_command("cargar_operaciones", "--archivo", str(ruta))
    assert _foto() == antes


def test_archivo_que_no_existe_o_xlsx_cifrado(tmp_path):
    with pytest.raises(CommandError, match="No se encontró"):
        call_command("cargar_operaciones", "--archivo", str(tmp_path / "no.csv"))
    cifrado = tmp_path / "BASE.xlsx"
    cifrado.write_bytes(b"\x18\x1b\x03\x1a" + b"\x00" * 200)  # así sale el Excel protegido por la empresa
    with pytest.raises(CommandError, match="CSV UTF-8"):
        call_command("cargar_operaciones", "--archivo", str(cifrado))


def test_lo_que_sale_de_la_hoja_se_desactiva_si_un_folio_lo_usa_y_lo_nuevo_entra_en_orden(tmp_path, capsys):
    from django.utils import timezone

    from cuentas.models import Usuario
    from desensamble.models import Folio, Modelo
    lin2 = Linea.objects.get(codigo="LIN2")
    usada = Operacion.objects.get(linea=lin2, codigo="OP 2010")
    u = Usuario.objects.create_user(username="ana")
    folio = Folio.objects.create(tipo="RAW", linea=lin2, fecha=timezone.localdate(), turno="DIA",
                                 modelo=Modelo.objects.first(), cantidad=1, creado_por=u)
    pieza = folio.componentes.create(nombre="Power element", cantidad=1, operacion=usada, disposicion="SCRAP")
    # Nueva hoja: LIN2 pierde OP 2010 (usada) y OP 2025 (sin usar), corrige el texto de OP 2040 y estrena OP 2099
    generales, propias = _hoja_cruda()
    lineas = [ENCABEZADO_G] + [f"{a},{b},{c},TODAS,SI,{d}" for a, b, c, d in generales] + [""]
    for linea, ops in propias.items():
        lineas.append(ENCABEZADO_E)
        for a, b, c, d in ops:
            if linea == "LIN2" and a in ("OP 2010", "OP 2025"):
                continue
            if linea == "LIN2" and a == "OP 2040":
                b = "Torque final"
            lineas.append(f'P1,{linea},{a},{b},{c},"{d}"')
            if linea == "LIN2" and a == "OP 2090":
                lineas.append("P1,LIN2,OP 2099,Empaque,,")
        lineas.append("")
    call_command("cargar_operaciones", "--archivo", str(_csv(tmp_path, *lineas)))
    salida = capsys.readouterr().out
    assert "1 nuevas, 1 con texto corregido, 1 quitadas, 1 desactivadas" in salida
    usada.refresh_from_db()
    pieza.refresh_from_db()
    assert not usada.activa and pieza.operacion == usada  # el folio no pierde su dato
    assert not Operacion.objects.filter(linea=lin2, codigo="OP 2025").exists()
    assert [o.codigo for o in lin2.operaciones.filter(activa=True).order_by("orden")] == \
        ["OP 2030", "OP 2040", "OP 2045", "OP 2050", "OP 2060", "OP 2080", "OP 2090", "OP 2099"]
    assert str(Operacion.objects.get(linea=lin2, codigo="OP 2040")) == "OP 2040 - Torque final"
    # Si vuelve a la hoja, se reactiva la misma (no se duplica)
    call_command("cargar_operaciones")
    usada.refresh_from_db()
    assert usada.activa and Operacion.objects.filter(linea=lin2, codigo="OP 2010").count() == 1
    assert _en_plataforma()["LIN2"] == propias["LIN2"]


@pytest.mark.parametrize("separador,codificacion", [(";", "utf-8-sig"), (",", "cp1252"), (";", "cp1252")])
def test_el_csv_con_otro_separador_o_codificacion_da_lo_mismo(tmp_path, separador, codificacion):
    texto = ARCHIVO.read_text(encoding="utf-8-sig")
    filas = list(csv.reader(texto.splitlines()))
    ruta = tmp_path / "ops.csv"
    with open(ruta, "w", encoding=codificacion, newline="") as f:
        csv.writer(f, delimiter=separador).writerows(filas)
    a, b = operaciones.leer(ARCHIVO), operaciones.leer(ruta)
    assert (a.generales, a.excepciones) == (b.generales, b.excepciones)


def test_tambien_lee_el_xlsx_si_no_esta_cifrado(tmp_path):
    texto = ARCHIVO.read_text(encoding="utf-8-sig")
    wb = Workbook()
    wb.active.title = "MODELOS"
    ws = wb.create_sheet("OPERACIONES")
    for fila in csv.reader(texto.splitlines()):
        # Excel guarda 4010 o 10 como número: se leen como el mismo texto
        ws.append([int(c) if c.isdigit() else (c or None) for c in fila])
    ruta = tmp_path / "BASE.xlsx"
    wb.save(ruta)
    a, b = operaciones.leer(ARCHIVO), operaciones.leer(ruta)
    assert (a.generales, a.excepciones) == (b.generales, b.excepciones)


def test_linea_nueva_sin_bloque_recibe_la_lista_general():
    Linea.objects.create(planta=Planta.objects.get(codigo="P2"), codigo="LIN6", nombre="LIN6")
    call_command("cargar_operaciones")
    generales, _ = _hoja_cruda()
    assert _en_plataforma()["LIN6"] == generales


def test_admin_de_lineas_muestra_y_protege_las_operaciones(client):
    from django.utils import timezone

    from cuentas.models import Usuario
    from desensamble.models import Folio, Modelo
    jefe = Usuario.objects.create_superuser("jefe", password="x")
    client.force_login(jefe)
    lin3 = Linea.objects.get(codigo="LIN3")
    r = client.get(f"/admin/desensamble/lineadesensamble/{lin3.pk}/change/")
    assert r.status_code == 200 and "OP 3025" in r.content.decode()
    r = client.get("/admin/desensamble/lineadesensamble/")
    assert r.status_code == 200
    # Borrar desde Administración una operación que usa un folio: avisa, no truena ni la borra
    op = lin3.operaciones.get(codigo="OP 3010")
    f = Folio.objects.create(tipo="COMPLETA", linea=lin3, fecha=timezone.localdate(), turno="DIA",
                             modelo=Modelo.objects.first(), cantidad=1, creado_por=jefe)
    from desensamble.models import Falla
    f.fallas.create(falla=Falla.objects.get_or_create(nombre="Mal torque")[0], cantidad=1, operacion=op,
                    estatus="SCRAP")
    ops = list(lin3.operaciones.order_by("orden", "id"))
    datos = {"planta": lin3.planta_id, "codigo": lin3.codigo, "nombre": lin3.nombre, "activa": "on",
             "centro_trabajo": lin3.centro_trabajo, "meta_hora": lin3.meta_hora, "meta_45": lin3.meta_45 or "",
             "meta_30": lin3.meta_30 or "", "ritmo_att_seg": lin3.ritmo_att_seg,
             "tipos_defecto-TOTAL_FORMS": "0", "tipos_defecto-INITIAL_FORMS": "0",
             "operaciones-TOTAL_FORMS": str(len(ops)), "operaciones-INITIAL_FORMS": str(len(ops))}
    for i, o in enumerate(ops):
        datos.update({f"operaciones-{i}-id": o.pk, f"operaciones-{i}-linea": lin3.pk,
                      f"operaciones-{i}-orden": o.orden, f"operaciones-{i}-codigo": o.codigo,
                      f"operaciones-{i}-proceso": o.proceso, f"operaciones-{i}-descripcion": o.descripcion,
                      f"operaciones-{i}-comentario": o.comentario, f"operaciones-{i}-activa": "on"})
    datos["operaciones-0-DELETE"] = "on"
    r = client.post(f"/admin/desensamble/lineadesensamble/{lin3.pk}/change/", datos)
    assert r.status_code == 200 and "objetos relacionados protegidos" in r.content.decode()
    assert Operacion.objects.filter(pk=op.pk).exists()
    # Repetir el código de una operación en la misma línea: avisa, no truena
    datos.pop("operaciones-0-DELETE")
    datos["operaciones-1-codigo"] = "OP 3010"
    r = client.post(f"/admin/desensamble/lineadesensamble/{lin3.pk}/change/", datos)
    assert r.status_code == 200 and "errorlist" in r.content.decode()
    assert lin3.operaciones.filter(codigo="OP 3010").count() == 1
