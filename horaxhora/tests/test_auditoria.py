"""Auditoría: las hojas se conservan, se archivan como copia fija y se pueden buscar años después."""
import os
import time
from datetime import date, timedelta

from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from horaxhora.admin import HojaTurnoAdmin
from horaxhora.archivo import archivar, ruta_de
from horaxhora.captura import confirmar_lider, guardar_registro
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.models import Bitacora, HojaTurno


def _hoja_capturada(linea, lider, fecha, real=300):
    hoja = obtener_o_generar_hoja(linea, fecha, 1)
    guardar_registro(hoja.registros.first(), lider, real=real, defectos={}, paros={}, problema="")
    return hoja


def test_archiva_hojas_de_dias_terminados_por_anio_y_mes(tmp_path, lin2, lider):
    vieja = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    hoy = _hoja_capturada(lin2, lider, timezone.localdate())
    obtener_o_generar_hoja(lin2, date(2025, 3, 15), 1)  # vacía: no se archiva

    r = archivar(tmp_path)

    assert r["nuevas"] == 1
    archivo = tmp_path / "2025" / "2025-03" / "2025-03-14 LIN2 Turno 1.html"
    assert archivo == ruta_de(vieja, tmp_path) and archivo.exists()
    html = archivo.read_text(encoding="utf-8")
    assert "14/03/2025" in html and "LIN2" in html and "Historial de cambios" in html
    assert "Laura" in html  # quién capturó
    assert not ruta_de(hoy, tmp_path).exists()  # el turno de hoy todavía no termina
    assert (tmp_path / "LEEME.txt").exists() and (tmp_path / "logo.jpg").exists()


def test_archiva_hoja_sin_produccion(tmp_path, lin2):
    hoja = obtener_o_generar_hoja(lin2, date(2025, 12, 25), 2)
    hoja.estado = HojaTurno.Estado.SIN_PRODUCCION
    hoja.save()
    archivar(tmp_path)
    assert ruta_de(hoja, tmp_path).exists()


def test_no_reescribe_si_no_cambio_y_si_reescribe_al_corregir(tmp_path, lin2, lider):
    hoja = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    archivar(tmp_path)
    archivo = ruta_de(hoja, tmp_path)
    viejo = time.time() - 3600
    os.utime(archivo, (viejo, viejo))
    Bitacora.objects.filter(hoja=hoja).update(en=timezone.now() - timedelta(hours=2))
    hoja.registros.update(capturado_en=timezone.now() - timedelta(hours=2))

    assert archivar(tmp_path)["actualizadas"] == 0

    guardar_registro(hoja.registros.first(), lider, real=250, defectos={}, paros={}, problema="corrección")
    assert archivar(tmp_path)["actualizadas"] == 1
    html = archivo.read_text(encoding="utf-8")
    assert "250" in html and 'class="correccion"' in html


def test_reescribe_al_confirmar(tmp_path, lin2, lider):
    hoja = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    archivar(tmp_path)
    archivo = ruta_de(hoja, tmp_path)
    viejo = time.time() - 3600
    os.utime(archivo, (viejo, viejo))
    Bitacora.objects.filter(hoja=hoja).update(en=timezone.now() - timedelta(hours=2))
    hoja.registros.update(capturado_en=timezone.now() - timedelta(hours=2))
    confirmar_lider(hoja, lider)
    assert archivar(tmp_path)["actualizadas"] == 1
    assert "Confirmada por líder" in archivo.read_text(encoding="utf-8")


def test_hoja_vieja_conserva_columnas_de_defectos_desactivados(lin2, lider, defectos):
    hoja = obtener_o_generar_hoja(lin2, date(2025, 3, 14), 1)
    tipo = next(iter(defectos.values()))
    guardar_registro(hoja.registros.first(), lider, real=300, defectos={tipo.pk: 4}, paros={}, problema="")
    tipo.activo = False
    tipo.save()
    from horaxhora.resumen import columnas
    assert tipo.nombre in columnas(hoja)[0]
    otra = obtener_o_generar_hoja(lin2, date(2025, 3, 15), 1)
    assert tipo.nombre not in columnas(otra)[0]  # en hojas sin ese defecto ya no sale


def test_pantalla_de_auditoria_encuentra_hoja_de_hace_dos_anios(client, lin2, lider):
    fecha = timezone.localdate() - timedelta(days=730)
    _hoja_capturada(lin2, lider, fecha)
    obtener_o_generar_hoja(lin2, fecha, 2)  # vacía
    r = client.get(reverse("reportes:auditoria"), {"desde": fecha.isoformat(), "hasta": fecha.isoformat()})
    assert r.status_code == 200
    assert len(r.context["hojas"]) == 1
    assert reverse("hoja:detalle", args=["LIN2", fecha.isoformat(), 1]) in r.content.decode()
    r = client.get(reverse("reportes:auditoria"),
                   {"desde": fecha.isoformat(), "hasta": fecha.isoformat(), "hojas": "todas"})
    assert len(r.context["hojas"]) == 2


def test_auditoria_cuenta_solo_correcciones_y_exporta_excel(client, lin2, lider):
    fecha = date(2025, 3, 14)
    hoja = _hoja_capturada(lin2, lider, fecha)
    guardar_registro(hoja.registros.first(), lider, real=280, defectos={}, paros={}, problema="")
    filtros = {"desde": fecha.isoformat(), "hasta": fecha.isoformat()}
    r = client.get(reverse("reportes:auditoria"), filtros)
    assert r.context["hojas"][0].cambios == 1  # la primera captura no cuenta, el cambio 300 → 280 sí
    r = client.get(reverse("reportes:auditoria"), {**filtros, "formato": "xlsx"})
    assert r.status_code == 200 and r["Content-Disposition"].endswith('.xlsx"')


def test_detalle_muestra_historial(client, lin2, lider):
    fecha = date(2025, 3, 14)
    _hoja_capturada(lin2, lider, fecha)
    r = client.get(reverse("hoja:detalle", args=["LIN2", fecha.isoformat(), 1]))
    assert "Historial de cambios" in r.content.decode() and len(r.context["historial"]) >= 1


def test_admin_no_borra_hojas_con_capturas_pero_si_vacias(lin2, lider, admin_user):
    request = RequestFactory().get("/")
    request.user = admin_user
    ma = HojaTurnoAdmin(HojaTurno, admin.site)
    con_datos = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    vacia = obtener_o_generar_hoja(lin2, date(2025, 3, 15), 1)
    assert ma.has_delete_permission(request, con_datos) is False
    assert ma.has_delete_permission(request, vacia) is True
    assert "delete_selected" not in ma.get_actions(request)


def test_cambios_desde_admin_quedan_en_bitacora(client, lin2, lider, admin_user):
    hoja = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    client.force_login(admin_user)
    url = reverse("admin:horaxhora_hojaturno_change", args=[hoja.pk])
    form = client.get(url).context["adminform"].form
    datos = {k: ("" if v is None else v) for k, v in form.initial.items() if k in form.fields}
    datos.update({"linea": hoja.linea_id, "fecha": "2025-03-14", "supervisor": "Nuevo Supervisor",
                  "modelo": "", "num_personas": "", "registros-TOTAL_FORMS": hoja.registros.count(),
                  "registros-INITIAL_FORMS": hoja.registros.count()})
    for i, reg in enumerate(hoja.registros.all()):
        datos[f"registros-{i}-id"] = reg.pk
        datos[f"registros-{i}-hoja"] = hoja.pk
    r = client.post(url, datos)
    assert r.status_code == 302, r.context["adminform"].form.errors if r.context else r
    assert Bitacora.objects.filter(hoja=hoja, campo="supervisor", valor_nuevo="Nuevo Supervisor",
                                   usuario=admin_user).exists()


def test_si_otra_persona_vuelve_a_guardar_la_hora_queda_en_bitacora(lin2, lider, admin_user):
    from horaxhora.archivo import historial
    hoja = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    guardar_registro(hoja.registros.first(), admin_user, real=300, defectos={}, paros={}, problema="")
    cambio = [c for c in historial(hoja) if c["campo"] == "Quién capturó la hora"]
    assert len(cambio) == 1 and cambio[0]["usuario"] == admin_user and not cambio[0]["correccion"]


def test_historial_omite_ceros_de_la_primera_captura(lin2, lider, categorias):
    from horaxhora.archivo import historial
    hoja = obtener_o_generar_hoja(lin2, date(2025, 3, 14), 1)
    cat = next(iter(categorias.values()))
    guardar_registro(hoja.registros.first(), lider, real=300, defectos={}, paros={cat.pk: 0}, problema="")
    assert [c["campo"] for c in historial(hoja)] == ["Producción real"]


def _post_accion(client, hojas, **extra):
    return client.post(reverse("admin:horaxhora_hojaturno_changelist"), {
        "action": "borrar_de_prueba", "_selected_action": [h.pk for h in hojas], **extra})


def test_admin_borra_hojas_de_prueba_con_confirmacion_y_constancia(client, settings, tmp_path, lin2, lider,
                                                                   admin_user):
    from django.contrib.admin.models import DELETION, LogEntry
    settings.PLAT_ARCHIVO_HXH = str(tmp_path)
    prueba = _hoja_capturada(lin2, lider, date(2025, 3, 14))
    real = _hoja_capturada(lin2, lider, date(2025, 3, 15))
    archivar(tmp_path)
    assert ruta_de(prueba, tmp_path).exists()
    client.force_login(admin_user)

    r = _post_accion(client, [prueba])  # 1) pide confirmación, no borra
    assert r.status_code == 200 and "Motivo" in r.content.decode()
    r = _post_accion(client, [prueba], confirmar="si", motivo="")  # sin motivo tampoco
    assert HojaTurno.objects.filter(pk=prueba.pk).exists()

    r = _post_accion(client, [prueba], confirmar="si", motivo="pruebas de captura")
    assert r.status_code == 302
    assert not HojaTurno.objects.filter(pk=prueba.pk).exists()
    assert not Bitacora.objects.filter(hoja_id=prueba.pk).exists()
    assert HojaTurno.objects.filter(pk=real.pk).exists()
    assert not ruta_de(prueba, tmp_path).exists() and ruta_de(real, tmp_path).exists()
    log = LogEntry.objects.get(object_id=str(prueba.pk), action_flag=DELETION)
    assert "pruebas de captura" in log.change_message and log.user_id == admin_user.pk
    assert "pruebas de captura" in (tmp_path / "hojas-borradas.txt").read_text(encoding="utf-8")


def test_solo_el_administrador_ve_la_accion_de_borrar_prueba(lin2, lider, admin_user):
    ma = HojaTurnoAdmin(HojaTurno, admin.site)
    req = RequestFactory().get("/")
    req.user = admin_user
    assert "borrar_de_prueba" in ma.get_actions(req)
    lider.is_staff = True
    req.user = lider
    assert "borrar_de_prueba" not in ma.get_actions(req)
