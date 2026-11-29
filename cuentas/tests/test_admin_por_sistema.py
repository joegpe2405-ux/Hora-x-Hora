"""Administración ordenada por sistema: cada uno con sus líneas, catálogos y usuarios."""
import pytest

from cuentas.models import Usuario


@pytest.fixture
def jefe(client, db):
    u = Usuario.objects.create_superuser("jefe", password="x")
    client.force_login(u)
    return u


def test_cada_sistema_tiene_su_seccion(client, jefe):
    html = client.get("/admin/").content.decode()
    for texto in ("General: plantas y líneas", "Todos los usuarios", "Hora x Hora", "Desensamble",
                  "Digitalizar Documentos", "Usuarios de Hora x Hora", "Usuarios de Desensamble",
                  "Usuarios de Digitalizar Documentos", "Líneas (metas y defectos)", "Líneas (operaciones)"):
        assert texto in html, texto


def test_usuarios_de_un_sistema_solo_lista_a_los_suyos(client, jefe, lider):
    ana = Usuario.objects.create_user("ana", first_name="Ana")
    ana.dar_rol("desensamble", "auditor")
    html = client.get("/admin/horaxhora/usuariohxh/").content.decode()
    assert "laura" in html and "ana" not in html and "Líder de línea" in html and "LIN2" in html
    html = client.get("/admin/desensamble/usuariodesensamble/").content.decode()
    assert "ana" in html and "laura" not in html


def test_editar_desde_un_sistema_solo_toca_ese_sistema(client, jefe, lider):
    lider.agregar_rol("desensamble", "consulta")
    html = client.get(f"/admin/horaxhora/usuariohxh/{lider.pk}/change/").content.decode()
    assert "horaxhora:gerente" in html and "desensamble:consulta" not in html  # solo roles de Hora x Hora
    acceso = lider.accesos.get(modulo="horaxhora")
    datos = {"username": "laura", "first_name": "Laura", "last_name": "", "nuevo_pin": "", "is_active": "on",
             "lineas": [l.pk for l in lider.lineas.all()],
             "accesos-TOTAL_FORMS": "2", "accesos-INITIAL_FORMS": "1", "accesos-MIN_NUM_FORMS": "0",
             "accesos-MAX_NUM_FORMS": "1000", "accesos-0-id": str(acceso.pk), "accesos-0-usuario": str(lider.pk),
             "accesos-0-servicio_rol": "horaxhora:lider", "accesos-1-id": "", "accesos-1-usuario": str(lider.pk),
             "accesos-1-servicio_rol": "horaxhora:gerente"}
    r = client.post(f"/admin/horaxhora/usuariohxh/{lider.pk}/change/", datos)
    assert r.status_code == 302, r.content.decode()[:3000]
    u = Usuario.objects.get(pk=lider.pk)
    assert u.roles_en("horaxhora") == ["lider", "gerente"] and u.roles_en("desensamble") == ["consulta"]


def test_alta_desde_digitalizar_y_quitar_acceso(client, jefe):
    r = client.post("/admin/documentos/usuariodocumentos/add/",
                    {"username": "rosa", "first_name": "Rosa", "last_name": "", "nuevo_pin": "2468",
                     "accesos-TOTAL_FORMS": "0", "accesos-INITIAL_FORMS": "0"})
    assert r.status_code == 302, r.content.decode()[:3000]
    rosa = Usuario.objects.get(username="rosa")
    assert client.get(f"/admin/documentos/usuariodocumentos/{rosa.pk}/change/").status_code == 200
    rosa.agregar_rol("documentos", "digitalizar")
    client.post("/admin/documentos/usuariodocumentos/", {"action": "quitar_acceso", "_selected_action": [rosa.pk]})
    assert Usuario.objects.get(pk=rosa.pk).roles_en("documentos") == []
    assert Usuario.objects.filter(username="rosa", is_active=True).exists()  # la persona sigue


def test_persona_solo_con_digitalizar_solo_ve_eso(client, db):
    u = Usuario.objects.create_user("rosa")
    u.set_pin("2468")
    u.save()
    u.agregar_rol("documentos", "digitalizar")
    client.force_login(u)
    html = client.get("/").content.decode()
    assert "/documentos/" in html and "/horaxhora/" not in html.split("<main")[1] and "/desensamble/" not in html
    assert client.get("/horaxhora/tablero/").status_code == 403
    assert client.get("/desensamble/").status_code == 403


def test_lineas_de_cada_sistema_no_se_crean_ni_borran_ahi(client, jefe, lin2):
    assert client.get("/admin/horaxhora/lineahxh/add/").status_code == 403
    assert client.get(f"/admin/desensamble/lineadesensamble/{lin2.pk}/delete/").status_code == 403
    html = client.get("/admin/catalogo/linea/add/").content.decode()
    assert 'name="codigo"' in html and 'name="meta_hora"' not in html
    html = client.get(f"/admin/horaxhora/lineahxh/{lin2.pk}/change/").content.decode()
    assert 'name="meta_hora"' in html and "tipos_defecto" in html


def test_secciones_en_orden_general_y_luego_cada_sistema(client, jefe):
    html = client.get("/admin/").content.decode()
    pos = [html.index(t) for t in ("General: plantas y líneas", "Todos los usuarios", "Usuarios de Hora x Hora",
                                   "Usuarios de Desensamble", "Usuarios de Digitalizar Documentos")]
    assert pos == sorted(pos)


# ---------------------------------------------------------------- qué líneas salen en cada sistema
def test_linea_fuera_de_hora_x_hora_no_sale_en_captura_ni_tablero(client, db, admin_user, lin2):
    from horaxhora.generacion import generar_hojas_del_dia
    from horaxhora.models import HojaTurno
    from django.utils import timezone
    lin2.en_horaxhora = False
    lin2.save()
    client.force_login(admin_user)
    assert "LIN2" not in client.get("/horaxhora/captura/").content.decode()
    assert ">LIN2<" not in client.get("/horaxhora/tablero/").content.decode()
    assert client.get("/horaxhora/captura/LIN2/").status_code == 404
    dia = timezone.localdate()
    HojaTurno.objects.filter(fecha=dia).delete()
    generar_hojas_del_dia(dia)
    assert not HojaTurno.objects.filter(linea=lin2, fecha=dia).exists()
    assert HojaTurno.objects.filter(fecha=dia).exists()


def test_linea_fuera_de_desensamble_no_sale_al_levantar_folio(client, db, admin_user, lin2):
    client.force_login(admin_user)
    assert ">LIN2<" in client.get("/desensamble/nuevo/").content.decode()
    lin2.en_desensamble = False
    lin2.save()
    html = client.get("/desensamble/nuevo/").content.decode()
    assert ">LIN2<" not in html and ">LIN3<" in html
    # Hora x Hora no se entera
    assert "LIN2" in client.get("/horaxhora/captura/").content.decode()


def test_casillas_en_cada_seccion(client, jefe, lin2):
    assert 'name="form-0-en_horaxhora"' in client.get("/admin/horaxhora/lineahxh/").content.decode()
    assert 'name="form-0-en_desensamble"' in client.get("/admin/desensamble/lineadesensamble/").content.decode()
    html = client.get("/admin/catalogo/linea/").content.decode()
    assert 'name="form-0-en_horaxhora"' in html and 'name="form-0-en_desensamble"' in html
