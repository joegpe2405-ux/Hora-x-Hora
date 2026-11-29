"""Regla de la planta: producción real = piezas buenas; NG van aparte.
Piezas en total = buenas + NG; FTQ (calidad) = buenas / total. (Hoja física LIN3, docs/LIN3.jpeg)"""
from datetime import date
from decimal import Decimal

from django.urls import reverse

from horaxhora.captura import guardar_registro, validar
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.indicadores import calcular, registros_filtrados

DIA = date(2026, 10, 27)


def _tipos(linea):
    return {t.nombre: t.pk for t in linea.tipos_defecto.all()}


def test_ng_puede_ser_mayor_que_la_produccion_real(db, lin3):
    """6:15-7:00 de LIN3: ninguna pieza buena (material equivocado) y 70 NG en 0°."""
    reg = obtener_o_generar_hoja(lin3, DIA, 1).registros.get(orden=1)
    assert validar(reg, 0, {_tipos(lin3)["0° NG"]: 70}, {}) == {}


def test_ftq_y_total_como_en_la_hoja(db, lin3, admin_user, categorias):
    hoja = obtener_o_generar_hoja(lin3, DIA, 1)
    t = _tipos(lin3)
    operaciones = categorias["Operaciones"].pk
    # 6:15-7:00: 0 buenas, 70 NG en 0°, 45 min de paro "Trasmisiones mezclado"
    guardar_registro(hoja.registros.get(orden=1), admin_user, 0, {t["0° NG"]: 70}, {operaciones: 45},
                     "Trasmisiones mezclado")
    # 7:00-8:00: 78 buenas, 75 NG en 0° y 7 en MOP
    guardar_registro(hoja.registros.get(orden=2), admin_user, 78, {t["0° NG"]: 75, t["MOP NG"]: 7},
                     {operaciones: 42}, "Trasmisiones mezclado")
    i = calcular(registros_filtrados(DIA, DIA, ["LIN3"]))
    assert (i.real, i.buenas, i.ng, i.total) == (78, 78, 152, 230)
    assert i.calidad == Decimal("0.3391")      # FTQ = 78 / 230
    assert i.eficiencia == Decimal("0.1653")   # buenas / meta = 78 / (202 + 270)


def test_captura_real_cero_con_ng_se_guarda(client, lin3, lider_lin3, categorias):
    reg = obtener_o_generar_hoja(lin3, DIA, 1).registros.get(orden=1)
    client.post(reverse("reportes:entrar"), {"usuario": lider_lin3.username, "pin": "1111"})
    r = client.post(reverse("captura:hora", args=["LIN3", reg.pk]), {
        "real": "0", f"defecto_{_tipos(lin3)['0° NG']}": "70",
        f"paro_{categorias['Operaciones'].pk}": "45", "problema": "Trasmisiones mezclado",
    })
    assert "no puede ser mayor" not in r.content.decode()
    reg.refresh_from_db()
    assert reg.real == 0 and reg.defectos.get(tipo__nombre="0° NG").cantidad == 70
