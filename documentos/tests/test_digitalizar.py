"""Digitalizar Documentos: formulario, PDF, carpeta de la red y respaldo en la PC si la red no responde."""
import io
from datetime import date, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from documentos import guardar
from documentos.models import Ajustes, Documento, TipoDocumento
from documentos.pdf import NoEsFoto, armar_pdf, medidas_jpeg

# JPEG mínimo de 3x2 px a color (sin Pillow): cabecera SOF0 con 3 componentes
def _jpeg(ancho=30, alto=40, comp=3) -> bytes:
    sof = b"\xff\xc0" + (8 + 3 * comp).to_bytes(2, "big") + b"\x08" + alto.to_bytes(2, "big") \
        + ancho.to_bytes(2, "big") + bytes([comp]) + b"\x01\x11\x00" * comp
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00" + b"\x00" * 20 + b"\xff\xd9"


def _foto(nombre="hoja1.jpg", **kw):
    return SimpleUploadedFile(nombre, _jpeg(**kw), content_type="image/jpeg")


@pytest.fixture(autouse=True)
def _carpetas(settings, tmp_path):
    settings.DOCS_SEGUNDO_PLANO = False
    settings.PLAT_DOCS_PENDIENTES = str(tmp_path / "pendientes")
    return tmp_path


@pytest.fixture
def red(tmp_path, db):
    carpeta = tmp_path / "red"
    carpeta.mkdir()
    Ajustes.objects.update_or_create(pk=1, defaults={"carpeta_red": str(carpeta)})
    return carpeta


@pytest.fixture
def lider(lider):
    """El líder de las pruebas tiene el rol «Digitaliza documentos»."""
    lider.agregar_rol("documentos", "digitalizar")
    return lider


@pytest.fixture
def hxh(db):
    return TipoDocumento.objects.get(nombre="Hora por Hora")


def _datos(hxh, linea, **extra):
    d = {"tipo": hxh.pk, "fecha": "2026-11-20", "linea": linea.pk, "turno": "1",
         "hojas": [_foto("a.jpg"), _foto("b.jpg", ancho=50, alto=20)]}
    d.update(extra)
    return d


def test_tipos_iniciales(db):
    assert list(TipoDocumento.objects.values_list("nombre", flat=True)) == ["Hora por Hora", "Liberaciones"]


def test_medidas_jpeg():
    assert medidas_jpeg(_jpeg(30, 40)) == (30, 40, 3)
    with pytest.raises(NoEsFoto):
        medidas_jpeg(b"%PDF-1.4 no es foto")
    with pytest.raises(NoEsFoto):
        medidas_jpeg(_jpeg(comp=4))


def test_pdf_una_hoja_por_foto():
    pdf = armar_pdf([_jpeg(30, 40), _jpeg(50, 20)], "Hora por Hora · LIN2")
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert b"/Count 2" in pdf and pdf.count(b"/Subtype /Image") == 2
    assert b"/MediaBox [0 0 612 816]" in pdf     # vertical: 8.5 in de ancho
    assert b"/MediaBox [0 0 1530 612]" in pdf    # horizontal: 8.5 in de alto
    # La tabla xref apunta bien a cada objeto
    xref = int(pdf.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    filas = pdf[xref:].split(b"\n")[3:]
    for num, fila in enumerate(filas[:7], start=1):
        pos = int(fila[:10])
        assert pdf[pos:].startswith(b"%d 0 obj" % num)


def test_sin_sesion_pide_entrar(client, db):
    r = client.get("/documentos/")
    assert r.status_code == 302 and r.url.startswith("/entrar/")


def test_sin_el_rol_no_lo_ve_ni_lo_abre(client, lider):
    lider.quitar_rol("documentos")
    client.force_login(lider)
    assert "/documentos/" not in client.get("/").content.decode()
    assert client.get("/documentos/").status_code == 403


def test_con_el_rol_lo_ve_en_el_inicio(client, lider):
    client.force_login(lider)
    assert "/documentos/" in client.get("/").content.decode()
    html = client.get("/documentos/").content.decode()
    assert "Hora por Hora" in html and "Liberaciones" in html and "LIN2" in html
    assert 'capture="environment"' in html


def test_sin_sesion_el_inicio_lo_muestra_con_entrar(client, db):
    assert "/entrar/?next=/documentos/" in client.get("/").content.decode()


def test_el_selector_de_rol_trae_digitalizar(db):
    from nucleo import modulos
    assert ("Digitalizar Documentos", [("documentos:digitalizar", "Digitalizar Documentos: Digitaliza documentos")]) \
        in modulos.opciones_de_rol()


def test_guardar_en_la_red_y_regresar_al_inicio(client, lider, hxh, lin2, red):
    client.force_login(lider)
    r = client.post("/documentos/", _datos(hxh, lin2))
    assert r.status_code == 200 and r.json() == {"ok": True, "siguiente": "/"}
    doc = Documento.objects.get()
    assert doc.en_red and doc.paginas == 2 and doc.subido_por == lider
    esperado = red / "Hora por Hora" / "2026" / "11 Noviembre" / "LIN2 2026-11-20 Turno 1.pdf"
    assert doc.archivo == str(esperado) and esperado.read_bytes().startswith(b"%PDF")
    assert doc.tamano == esperado.stat().st_size
    assert not any((guardar.carpeta_pendientes()).rglob("*.pdf"))  # no quedó copia en la PC
    msg = [str(m) for m in client.get("/").context["messages"]]
    assert msg and "guardado en la red" in msg[0]


def test_mismo_documento_dos_veces_no_se_pisa(client, lider, hxh, lin2, red):
    client.force_login(lider)
    client.post("/documentos/", _datos(hxh, lin2))
    client.post("/documentos/", _datos(hxh, lin2))
    carpeta = red / "Hora por Hora" / "2026" / "11 Noviembre"
    assert sorted(p.name for p in carpeta.iterdir()) == ["LIN2 2026-11-20 Turno 1 (2).pdf",
                                                         "LIN2 2026-11-20 Turno 1.pdf"]


def test_sin_red_se_queda_en_la_pc_y_pasa_despues(client, lider, hxh, lin2, tmp_path):
    Ajustes.objects.update_or_create(pk=1, defaults={"carpeta_red": str(tmp_path / "apagada")})
    client.force_login(lider)
    assert client.post("/documentos/", _datos(hxh, lin2)).json()["ok"]
    doc = Documento.objects.get()
    assert not doc.en_red and doc.archivo.startswith(str(guardar.carpeta_pendientes()))
    msg = [str(m) for m in client.get("/").context["messages"]]
    assert "PC de la plataforma" in msg[0]
    # La red vuelve: al abrir Digitalizar otra vez se pasa sola
    (tmp_path / "apagada").mkdir()
    client.get("/documentos/")
    doc.refresh_from_db()
    assert doc.en_red and doc.archivo.startswith(str(tmp_path / "apagada"))
    assert not any(guardar.carpeta_pendientes().rglob("*.pdf"))


def test_sin_carpeta_configurada_no_se_pierde(client, lider, hxh, lin2):
    client.force_login(lider)
    assert client.post("/documentos/", _datos(hxh, lin2)).json()["ok"]
    doc = Documento.objects.get()
    assert not doc.en_red and open(doc.archivo, "rb").read(4) == b"%PDF"


def test_faltan_datos_o_foto(client, lider, hxh, lin2, red):
    client.force_login(lider)
    r = client.post("/documentos/", {"tipo": "", "fecha": "", "linea": lin2.pk, "turno": "3"})
    assert r.status_code == 400
    errores = " ".join(r.json()["errores"])
    assert "tipo de documento" in errores and "Fecha" in errores and "Turno" in errores and "foto" in errores
    assert not Documento.objects.exists()


def test_fecha_futura_no(client, lider, hxh, lin2, red):
    client.force_login(lider)
    manana = (timezone.localdate() + timedelta(days=1)).isoformat()
    r = client.post("/documentos/", _datos(hxh, lin2, fecha=manana))
    assert r.status_code == 400 and "después de hoy" in " ".join(r.json()["errores"])


def test_archivo_que_no_es_foto(client, lider, hxh, lin2, red):
    client.force_login(lider)
    malo = SimpleUploadedFile("x.jpg", b"MZ\x90\x00 programa", content_type="image/jpeg")
    r = client.post("/documentos/", _datos(hxh, lin2, hojas=[malo]))
    assert r.status_code == 400 and "hoja 1" in r.json()["errores"][0].lower()


def test_tipo_desactivado_no_sale_y_no_se_acepta(client, lider, lin2, red):
    lib = TipoDocumento.objects.get(nombre="Liberaciones")
    lib.activo = False
    lib.save()
    nuevo = TipoDocumento.objects.create(nombre="Checklist / arranque", orden=5)
    client.force_login(lider)
    html = client.get("/documentos/").content.decode()
    assert "Liberaciones" not in html and "Checklist / arranque" in html
    assert client.post("/documentos/", _datos(lib, lin2)).status_code == 400
    assert client.post("/documentos/", _datos(nuevo, lin2)).status_code == 200
    # La diagonal no puede ir en un nombre de carpeta de Windows
    assert Documento.objects.get().archivo.startswith(str(red / "Checklist - arranque"))


def test_ver_pdf_solo_admin(client, lider, admin_user, hxh, lin2, red):
    client.force_login(lider)
    client.post("/documentos/", _datos(hxh, lin2))
    doc = Documento.objects.get()
    assert client.get(f"/documentos/{doc.pk}/pdf/").status_code == 403
    client.force_login(admin_user)
    r = client.get(f"/documentos/{doc.pk}/pdf/")
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert b"".join(r.streaming_content).startswith(b"%PDF")


def test_admin_tipos_carpeta_y_documentos(client, admin_user, lider, hxh, lin2, tmp_path):
    client.force_login(admin_user)
    assert client.get("/admin/documentos/tipodocumento/").status_code == 200
    r = client.get("/admin/documentos/ajustes/")
    assert r.status_code == 302
    assert "Sin carpeta" in client.get(r.url).content.decode()
    # Un documento sin carpeta; al guardar la carpeta en Administración se pasa a la red
    client.force_login(lider)
    client.post("/documentos/", _datos(hxh, lin2))
    client.force_login(admin_user)
    carpeta = tmp_path / "nueva"
    carpeta.mkdir()
    client.post(r.url, {"carpeta_red": str(carpeta)})
    assert Documento.objects.get().en_red
    assert client.get("/admin/documentos/documento/").status_code == 200
