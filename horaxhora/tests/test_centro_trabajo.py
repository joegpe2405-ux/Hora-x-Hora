"""Centro de trabajo fijo por línea (de las hojas físicas: LIN3 = CT1003, LIN4 = CT1004)."""
from datetime import date

from django.urls import reverse

from catalogo.models import Linea
from horaxhora.generacion import obtener_o_generar_hoja

DIA = date(2026, 11, 3)


def test_lineas_traen_su_centro_de_trabajo(db):
    centros = dict(Linea.objects.values_list("codigo", "centro_trabajo"))
    assert (centros["LIN3"], centros["LIN4"], centros["LIN2"], centros["EMP1"]) == ("CT1003", "CT1004", "CT1002", "")


def test_hoja_nueva_toma_el_centro_de_la_linea(db, lin3, lin2):
    assert obtener_o_generar_hoja(lin3, DIA, 1).centro_trabajo == "CT1003"
    assert obtener_o_generar_hoja(lin2, DIA, 1).centro_trabajo == "CT1002"


def test_captura_muestra_el_centro_fijo_sin_campo(client, lider_lin3, lin3):
    reg = obtener_o_generar_hoja(lin3, DIA, 1).registros.get(orden=2)
    client.post(reverse("reportes:entrar"), {"usuario": lider_lin3.username, "pin": "1111"})
    html = client.get(reverse("captura:hora", args=["LIN3", reg.pk])).content.decode()
    assert 'name="centro_trabajo"' not in html and "CT1003" in html


def test_linea_sin_centro_fijo_conserva_el_campo(client, lider, lin2):
    lin2.centro_trabajo = ""  # como EMP1-3 y LIN5, que aún no tienen código
    lin2.save()
    reg = obtener_o_generar_hoja(lin2, DIA, 1).registros.get(orden=2)
    client.post(reverse("reportes:entrar"), {"usuario": lider.username, "pin": "4821"})
    html = client.get(reverse("captura:hora", args=["LIN2", reg.pk])).content.decode()
    assert 'name="centro_trabajo"' in html


def test_centro_fijo_no_se_sobrescribe_desde_captura(client, lider_lin3, lin3):
    hoja = obtener_o_generar_hoja(lin3, DIA, 1)
    reg = hoja.registros.get(orden=2)  # 60 min, meta 270
    client.post(reverse("reportes:entrar"), {"usuario": lider_lin3.username, "pin": "1111"})
    client.post(reverse("captura:hora", args=["LIN3", reg.pk]), {"real": "270", "centro_trabajo": "OTRO"})
    hoja.refresh_from_db()
    reg.refresh_from_db()
    assert reg.real == 270 and hoja.centro_trabajo == "CT1003"



def test_centro_se_ve_en_cada_hora_no_solo_en_la_primera(client, lider_lin3, lin3):
    """Después de la primera hora ya no sale 'Datos del turno', pero el centro sigue arriba."""
    from horaxhora.captura import guardar_registro
    hoja = obtener_o_generar_hoja(lin3, DIA, 1)
    guardar_registro(hoja.registros.get(orden=1), lider_lin3, real=10, defectos={}, paros={}, problema="")
    client.post(reverse("reportes:entrar"), {"usuario": lider_lin3.username, "pin": "1111"})
    html = client.get(reverse("captura:hora", args=["LIN3", hoja.registros.get(orden=3).pk])).content.decode()
    assert "Datos del turno" not in html
    assert "Centro de trabajo" in html and "CT1003" in html
