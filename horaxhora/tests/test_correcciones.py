"""Correcciones de la revisión del 19-nov-2026."""
from datetime import date, timedelta

from django.core.cache import cache
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Linea
from horaxhora.models import BloquePlantilla, Modelo
from cuentas.pin import DEMASIADOS, INTENTOS_IP, verificar_pin_con_bloqueo
from horaxhora.captura import guardar_registro
from horaxhora.generacion import actualizar_metas_pendientes, obtener_o_generar_hoja
from horaxhora.models import Bitacora, HojaTurno


# --- 1. Bloqueo de PIN por equipo -----------------------------------------------------------------

def _req():
    return RequestFactory().post("/", REMOTE_ADDR="10.0.0.9")


def test_equipo_bloqueado_no_deja_fuera_a_quien_no_ha_fallado(lider):
    cache.set("pin-ip-10.0.0.9", INTENTOS_IP, 3600)  # otros ya fallaron 30 veces en esta PC
    assert verificar_pin_con_bloqueo(lider, "4821", _req()) is None


def test_equipo_bloqueado_sigue_frenando_pin_al_azar(lider):
    cache.set("pin-ip-10.0.0.9", INTENTOS_IP, 3600)
    for _ in range(3):
        verificar_pin_con_bloqueo(lider, "0000", _req())
    assert verificar_pin_con_bloqueo(lider, "4821", _req()) == DEMASIADOS


def test_bloqueo_por_usuario_sigue_igual(lider):
    for _ in range(5):
        verificar_pin_con_bloqueo(lider, "0000", _req())
    assert verificar_pin_con_bloqueo(lider, "4821", _req()) == DEMASIADOS


# --- 2. Meta nueva en las horas pendientes --------------------------------------------------------

def _cambiar_meta(linea, **valores):
    antes = Linea.objects.get(pk=linea.pk)
    for k, v in valores.items():
        setattr(linea, k, v)
    linea.save()
    return actualizar_metas_pendientes(linea, antes)


def test_meta_nueva_aplica_a_hoja_ya_generada_de_manana(lin2):
    h = obtener_o_generar_hoja(lin2, timezone.localdate() + timedelta(days=1), 1)
    r60 = h.registros.filter(minutos=60).first()
    assert r60.meta == 350
    assert _cambiar_meta(lin2, meta_hora=400) > 0
    r60.refresh_from_db()
    assert r60.meta == 400


def test_meta_nueva_no_cambia_horas_capturadas_ni_pasadas(lin2, lider):
    futura = obtener_o_generar_hoja(lin2, timezone.localdate() + timedelta(days=1), 1)
    capturada = futura.registros.filter(minutos=60).first()
    guardar_registro(capturada, lider, real=350, defectos={}, paros={}, problema="")
    vieja = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1).registros.filter(minutos=60).first()
    _cambiar_meta(lin2, meta_hora=400)
    capturada.refresh_from_db()
    vieja.refresh_from_db()
    assert (capturada.meta, vieja.meta) == (350, 350)


def test_meta_nueva_respeta_meta_manual(lin2):
    BloquePlantilla.objects.filter(plantilla__numero=1, orden=2).update(meta_manual=300)
    h = obtener_o_generar_hoja(lin2, timezone.localdate() + timedelta(days=1), 1)
    _cambiar_meta(lin2, meta_hora=400)
    assert h.registros.get(orden=2).meta == 300


def test_admin_aplica_meta_nueva(client, lin2):
    from cuentas.models import Usuario
    client.force_login(Usuario.objects.create_superuser("jefe", password="x"))
    h = obtener_o_generar_hoja(lin2, timezone.localdate() + timedelta(days=1), 1)
    url = reverse("admin:horaxhora_lineahxh_change", args=[lin2.pk])
    datos = {
        "planta": lin2.planta_id, "codigo": lin2.codigo, "nombre": lin2.nombre, "centro_trabajo": "",
        "activa": "on", "meta_hora": "400", "meta_45": "", "meta_30": "", "ritmo_att_seg": "10.5",
        "tipos_defecto-TOTAL_FORMS": "0", "tipos_defecto-INITIAL_FORMS": "0",
        "operaciones-TOTAL_FORMS": "0", "operaciones-INITIAL_FORMS": "0",
    }
    r = client.post(url, datos)
    assert r.status_code == 302, r.content.decode()[:2000]
    assert h.registros.filter(minutos=60).first().meta == 400


# --- 4. Hojas por URL con cualquier fecha ---------------------------------------------------------

def test_no_crea_hoja_muy_en_el_futuro(client, lin2):
    r = client.get(reverse("hoja:detalle", args=["LIN2", "2099-01-01", 1]))
    assert r.status_code == 404
    assert not HojaTurno.objects.filter(fecha=date(2099, 1, 1)).exists()


def test_imprimir_muy_en_el_futuro_no_crea_hojas(client, lin2):
    r = client.get(reverse("hoja:imprimir", args=["LIN2", "2099-01-01"]))
    assert r.status_code == 404
    assert not HojaTurno.objects.filter(fecha=date(2099, 1, 1)).exists()


# --- 5. Gerente con varias líneas no sale repetido ------------------------------------------------

def test_confirma_quien_esta_en_sesion_sin_lista_de_nombres(client, lin2, gerente):
    client.force_login(gerente)
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    html = client.get(reverse("hoja:detalle", args=["LIN2", h.fecha.isoformat(), 1])).content.decode()
    assert 'name="usuario"' not in html  # ya no se elige el nombre: confirma quien entró


# --- 6 y 7. Modelo inválido y bitácora del modelo -------------------------------------------------

def test_modelo_de_otra_linea_da_mensaje_no_error(client, lin2, lider, defectos, categorias):
    otro = Modelo.objects.create(nombre="Solo LIN3")
    reg = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1).registros.get(orden=2)
    client.post(reverse("reportes:entrar"), {"usuario": lider.username, "pin": "4821"})
    datos = {"real": "350", "problema": "", "modelo": "999999"}
    r = client.post(reverse("captura:hora", args=["LIN2", reg.pk]), datos)
    assert r.status_code == 200 and "no es válido" in r.content.decode()
    datos["modelo"] = str(otro.pk)
    r = client.post(reverse("captura:hora", args=["LIN2", reg.pk]), datos)
    assert "no es válido" in r.content.decode()
    reg.refresh_from_db()
    assert reg.real is None


def test_bitacora_de_modelo_guarda_nombres(lin2, lider, norte):
    reg = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1).registros.get(orden=2)
    guardar_registro(reg, lider, real=350, defectos={}, paros={}, problema="", modelo_id=norte.pk)
    cambio = Bitacora.objects.get(registro=reg, campo="modelo")
    assert cambio.valor_nuevo == "Norte CCC"
