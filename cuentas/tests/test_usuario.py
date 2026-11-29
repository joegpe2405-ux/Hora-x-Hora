import pytest

from cuentas.models import Usuario


def test_pin_se_guarda_hasheado_y_se_verifica(db):
    u = Usuario.objects.create_user(username="laura")
    u.set_pin("4821")
    u.save()
    assert u.pin_hash != "4821"
    assert u.verificar_pin("4821") is True
    assert u.verificar_pin("0000") is False


@pytest.mark.parametrize("pin", ["12a", "123", "1234567", ""])
def test_pin_debe_ser_4_a_6_digitos(db, pin):
    u = Usuario.objects.create_user(username="x")
    with pytest.raises(ValueError):
        u.set_pin(pin)


def test_sin_pin_no_verifica(db):
    u = Usuario.objects.create_user(username="y")
    assert u.verificar_pin("1234") is False


def test_createsuperuser_no_pide_correo(db):
    """El sistema no usa correo: el asistente de instalación no debe pedirlo."""
    from django.core.management import call_command
    assert "email" not in Usuario.REQUIRED_FIELDS
    call_command("createsuperuser", interactive=False, username="admin", verbosity=0)
    assert Usuario.objects.get(username="admin").is_superuser


def test_admin_usuario_no_expone_contrasena_y_guarda_pin(db, client):
    """La contraseña se muestra de solo lectura (con liga para cambiarla) y no se pide al editar."""
    from catalogo.models import Linea
    admin = Usuario.objects.create_superuser("admin", password="prueba-local-123")
    pedro = Usuario.objects.create_user("pedro.lopez")
    client.force_login(admin)
    url = f"/admin/cuentas/usuario/{pedro.pk}/change/"
    html = client.get(url).content.decode()
    assert 'name="password"' not in html and "../password/" in html
    lin2 = Linea.objects.get(codigo="LIN2")
    r = client.post(url, {"username": "pedro.lopez", "first_name": "Pedro", "last_name": "López",
                          "lineas": [lin2.pk], "nuevo_pin": "5678", "is_active": "on",
                          "accesos-TOTAL_FORMS": "1", "accesos-INITIAL_FORMS": "0",
                          "accesos-0-servicio_rol": "horaxhora:lider"})
    assert r.status_code == 302, r.content.decode()[:3000]
    pedro.refresh_from_db()
    assert pedro.verificar_pin("5678") and list(pedro.lineas.all()) == [lin2]
    assert pedro.rol_en("horaxhora") == "lider"


def test_secciones_del_panel_con_acentos():
    from django.apps import apps
    nombres = [apps.get_app_config(a).verbose_name for a in ("catalogo", "cuentas", "horaxhora", "desensamble")]
    assert nombres == ["General: plantas y líneas", "Todos los usuarios", "Hora x Hora", "Desensamble"]


# ---------------------------------------------------------------- servicios en Administración
def _datos_cambio(u, filas, iniciales=0):
    d = {"username": u.username, "first_name": u.first_name, "last_name": "", "nuevo_pin": "", "is_active": "on",
         "accesos-TOTAL_FORMS": str(len(filas)), "accesos-INITIAL_FORMS": str(iniciales),
         "accesos-MIN_NUM_FORMS": "0", "accesos-MAX_NUM_FORMS": "1000"}
    for i, (pk, valor) in enumerate(filas):
        d[f"accesos-{i}-id"] = str(pk or "")
        d[f"accesos-{i}-usuario"] = str(u.pk)
        d[f"accesos-{i}-servicio_rol"] = valor
    return d


@pytest.fixture
def admin_cliente(client, db):
    jefe = Usuario.objects.create_user(username="jefe", is_superuser=True)
    client.force_login(jefe)
    return client


def test_admin_da_dos_servicios(admin_cliente, db):
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/",
                           _datos_cambio(u, [(None, "horaxhora:lider"), (None, "desensamble:auditor")]))
    assert r.status_code == 302
    assert sorted(u.accesos.values_list("modulo", "rol")) == [("desensamble", "auditor"), ("horaxhora", "lider")]


def test_admin_dos_roles_en_hora_x_hora(admin_cliente, db):
    """Como en Desensamble: alguien puede ser líder de línea y gerente (ve Captura y los reportes)."""
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    u.dar_rol("horaxhora", "lider")
    acceso = u.accesos.get()
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", _datos_cambio(
        u, [(acceso.pk, "horaxhora:lider"), (None, "horaxhora:gerente")], iniciales=1))
    assert r.status_code == 302, r.content.decode()[:2000]
    assert Usuario.objects.get(pk=u.pk).roles_en("horaxhora") == ["lider", "gerente"]


def test_admin_mismo_rol_dos_veces_avisa_sin_error_500(admin_cliente, db):
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    u.dar_rol("horaxhora", "lider")
    acceso = u.accesos.get()
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", _datos_cambio(
        u, [(acceso.pk, "horaxhora:lider"), (None, "horaxhora:lider")], iniciales=1))
    assert r.status_code == 200
    assert "dos veces" in r.content.decode()
    assert list(u.accesos.values_list("rol", flat=True)) == ["lider"]


def test_admin_dos_roles_en_desensamble(admin_cliente, db):
    """Ej. un Ingeniero de Calidad que también levanta folios como Auditor."""
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    u.dar_rol("desensamble", "ingeniero")
    acceso = u.accesos.get()
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", _datos_cambio(
        u, [(acceso.pk, "desensamble:ingeniero"), (None, "desensamble:auditor"), (None, "horaxhora:lider")],
        iniciales=1))
    assert r.status_code == 302, r.content.decode()[:2000]
    u = Usuario.objects.get(pk=u.pk)
    assert u.roles_en("desensamble") == ["auditor", "ingeniero"]
    assert u.rol_en("horaxhora") == "lider"
    lista = admin_cliente.get("/admin/cuentas/usuario/").content.decode()
    assert "Desensamble: Auditor" in lista and "Desensamble: Ingeniero de Calidad" in lista


def test_admin_mismo_rol_dos_veces_avisa_sin_error_500(admin_cliente, db):
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", _datos_cambio(
        u, [(None, "desensamble:auditor"), (None, "desensamble:auditor")]))
    assert r.status_code == 200
    assert "está dos veces" in r.content.decode()
    assert not u.accesos.exists()


def test_admin_intercambiar_roles_entre_renglones_no_da_500(admin_cliente, db):
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    u.agregar_rol("desensamble", "auditor")
    u.agregar_rol("desensamble", "ingeniero")
    a, i = u.accesos.order_by("id")
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", _datos_cambio(
        u, [(a.pk, "desensamble:ingeniero"), (i.pk, "desensamble:auditor")], iniciales=2))
    assert r.status_code == 302, r.content.decode()[:2000]
    assert dict(u.accesos.values_list("pk", "rol")) == {a.pk: "ingeniero", i.pk: "auditor"}


def test_admin_cambiar_al_rol_que_se_quita_no_da_500(admin_cliente, db):
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    u.agregar_rol("desensamble", "auditor")
    u.agregar_rol("desensamble", "consulta")
    a, c = u.accesos.order_by("id")
    datos = _datos_cambio(u, [(a.pk, "desensamble:consulta"), (c.pk, "desensamble:consulta")], iniciales=2)
    datos["accesos-1-DELETE"] = "on"
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", datos)
    assert r.status_code == 302, r.content.decode()[:2000]
    assert list(u.accesos.values_list("rol", flat=True)) == ["consulta"]


def test_dar_rol_deja_uno_y_agregar_rol_suma(db):
    u = Usuario.objects.create_user(username="ana")
    u.agregar_rol("desensamble", "auditor")
    u.agregar_rol("desensamble", "ingeniero")
    u.agregar_rol("desensamble", "ingeniero")  # repetido: no duplica
    assert u.roles_en("desensamble") == ["auditor", "ingeniero"]
    u.agregar_rol("horaxhora", "lider")
    u.agregar_rol("horaxhora", "gerente")  # Hora x Hora también permite varios
    assert u.roles_en("horaxhora") == ["lider", "gerente"]
    u.dar_rol("horaxhora", "gerente")  # dar_rol deja uno solo
    assert u.roles_en("horaxhora") == ["gerente"]
    u.dar_rol("desensamble", "consulta")
    assert u.roles_en("desensamble") == ["consulta"]
    u.quitar_rol("desensamble")
    assert u.roles_en("desensamble") == [] and u.rol_en("desensamble") is None


def test_admin_dejar_en_guion_quita_el_servicio(admin_cliente, db):
    u = Usuario.objects.create_user(username="ana", first_name="Ana")
    u.dar_rol("desensamble", "auditor")
    acceso = u.accesos.get()
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", _datos_cambio(
        u, [(acceso.pk, ""), (None, "desensamble:consulta")], iniciales=1))
    assert r.status_code == 302
    assert list(u.accesos.values_list("rol", flat=True)) == ["consulta"]


def test_admin_no_permite_usuario_repetido_con_otras_mayusculas(admin_cliente, db):
    Usuario.objects.create_user(username="Ana")
    u = Usuario.objects.create_user(username="beto", first_name="Beto")
    d = _datos_cambio(u, [])
    d["username"] = "ANA"
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", d)
    assert r.status_code == 200 and "sin importar mayúsculas" in r.content.decode()


def test_eliminar_usuario_sin_registros(admin_cliente, db):
    u = Usuario.objects.create_user(username="temporal")
    r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/delete/", {"post": "yes"})
    assert r.status_code == 302 and not Usuario.objects.filter(pk=u.pk).exists()


def test_eliminar_usuario_con_registros_lo_desactiva(admin_cliente, db):
    u = Usuario.objects.create_user(username="lider1")
    from cuentas import admin as cuentas_admin
    original = cuentas_admin.registros_de
    cuentas_admin.registros_de = lambda usuario: {"Hojas de turno": 3}
    try:
        r = admin_cliente.get(f"/admin/cuentas/usuario/{u.pk}/delete/")
        assert "no se puede eliminar" in r.content.decode().lower()
        r = admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/delete/", {"post": "yes"})
    finally:
        cuentas_admin.registros_de = original
    u.refresh_from_db()
    assert r.status_code == 302 and not u.is_active


def test_nadie_se_borra_a_si_mismo(admin_cliente, db):
    jefe = Usuario.objects.get(username="jefe")
    assert admin_cliente.get(f"/admin/cuentas/usuario/{jefe.pk}/delete/").status_code == 403


def test_accion_desactivar_seleccionados(admin_cliente, db):
    u = Usuario.objects.create_user(username="x1")
    r = admin_cliente.post("/admin/cuentas/usuario/", {"action": "desactivar", "_selected_action": [u.pk]})
    u.refresh_from_db()
    assert r.status_code == 302 and not u.is_active


def test_admin_muestra_si_tiene_pin(admin_cliente, db):
    con = Usuario.objects.create_user(username="con.pin", first_name="Con")
    con.set_pin("4321")
    con.save()
    sin = Usuario.objects.create_user(username="sin.pin", first_name="Sin")
    lista = admin_cliente.get("/admin/cuentas/usuario/").content.decode()
    assert "Tiene PIN" in lista
    assert "YA TIENE PIN" in admin_cliente.get(f"/admin/cuentas/usuario/{con.pk}/change/").content.decode()
    assert "NO TIENE PIN" in admin_cliente.get(f"/admin/cuentas/usuario/{sin.pk}/change/").content.decode()
    # el texto de uno no se queda pegado en el otro
    assert "NO TIENE PIN" not in admin_cliente.get(f"/admin/cuentas/usuario/{con.pk}/change/").content.decode()


def test_admin_pone_pin_y_se_puede_entrar(admin_cliente, client, db):
    u = Usuario.objects.create_user(username="nuevo", first_name="Nuevo")
    d = _datos_cambio(u, [])
    d["nuevo_pin"] = "8642"
    assert admin_cliente.post(f"/admin/cuentas/usuario/{u.pk}/change/", d).status_code == 302
    u.refresh_from_db()
    assert u.verificar_pin("8642")
