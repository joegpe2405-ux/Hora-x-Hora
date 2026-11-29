from datetime import date

import pytest

from horaxhora.captura import (
    CapturaInvalida, confirmar_gerente, confirmar_lider, guardar_registro, marcar_sin_produccion,
    puede_editar, sin_justificar,
)
from horaxhora.generacion import obtener_o_generar_hoja
from horaxhora.models import Bitacora, HojaTurno, RegistroHora


@pytest.fixture
def hoja(lin2):
    return obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)


@pytest.fixture
def reg45(hoja):
    return hoja.registros.get(orden=1)  # 6:15–7:00, 45 min, meta 263


@pytest.fixture
def reg350(hoja):
    return hoja.registros.get(orden=2)  # 7:00–8:00, meta 350


def test_guarda_valores_defectos_y_paros(reg350, lider, defectos, categorias):
    avisos = guardar_registro(
        reg350, lider, real=340, defectos={defectos["MOP NG"].pk: 3},
        paros={categorias["Mantto"].pk: 5}, problema="Ajuste de banco",
    )
    reg350.refresh_from_db()
    assert avisos == []
    assert (reg350.real, reg350.problema, reg350.capturado_por) == (340, "Ajuste de banco", lider)
    assert reg350.capturado_en is not None
    assert reg350.defectos.get(tipo=defectos["MOP NG"]).cantidad == 3
    assert reg350.paros.get(categoria=categorias["Mantto"]).minutos == 5


def test_ng_mayor_que_real_se_guarda(reg350, lider, defectos):
    """Real = piezas buenas y las NG van aparte: 10 buenas con 11 NG es válido."""
    guardar_registro(reg350, lider, real=10,
                     defectos={defectos["0° NG"].pk: 6, defectos["MOP NG"].pk: 5}, paros={}, problema="")
    assert RegistroHora.objects.get(pk=reg350.pk).real == 10


def test_paros_mayores_que_minutos_del_bloque(reg45, lider, categorias):
    with pytest.raises(CapturaInvalida) as e:
        guardar_registro(reg45, lider, real=100, defectos={},
                         paros={categorias["Mantto"].pk: 30, categorias["IT"].pk: 20}, problema="x")
    assert "paros" in e.value.errores


def test_valores_negativos_son_error(reg350, lider):
    with pytest.raises(CapturaInvalida) as e:
        guardar_registro(reg350, lider, real=-1, defectos={}, paros={}, problema="")
    assert "real" in e.value.errores


def test_faltante_sin_justificar_da_aviso_pero_guarda(reg350, lider):
    avisos = guardar_registro(reg350, lider, real=200, defectos={}, paros={}, problema="")
    assert avisos == ["Faltan 150 piezas: registra el problema y los minutos de paro."]
    reg350.refresh_from_db()
    assert reg350.real == 200
    assert sin_justificar(reg350)


def test_faltante_justificado_no_da_aviso(reg350, lider, categorias):
    avisos = guardar_registro(reg350, lider, real=200, defectos={},
                              paros={categorias["Mantto"].pk: 25}, problema="Falla de energía")
    reg350.refresh_from_db()
    assert avisos == [] and not sin_justificar(reg350)


def test_no_capturado_no_es_sin_justificar(reg350):
    assert sin_justificar(reg350) is False


def test_bitacora_registra_cambio(reg350, lider):
    guardar_registro(reg350, lider, real=200, defectos={}, paros={}, problema="")
    guardar_registro(reg350, lider, real=210, defectos={}, paros={}, problema="")
    cambio = Bitacora.objects.filter(registro=reg350, campo="real").order_by("-pk").first()
    assert (cambio.valor_anterior, cambio.valor_nuevo, cambio.usuario) == ("200", "210", lider)


def test_lider_puede_corregir_tras_su_confirmacion_pero_no_tras_gerente(hoja, reg350, lider, gerente):
    guardar_registro(reg350, lider, real=290, defectos={}, paros={}, problema="x")
    confirmar_lider(hoja, lider)
    assert puede_editar(hoja, lider)
    guardar_registro(reg350, lider, real=300, defectos={}, paros={}, problema="x")
    confirmar_gerente(hoja, gerente)
    assert hoja.estado == HojaTurno.Estado.CONFIRMADA_GERENTE
    assert not puede_editar(hoja, lider)
    with pytest.raises(CapturaInvalida):
        guardar_registro(reg350, lider, real=301, defectos={}, paros={}, problema="x")


def test_admin_puede_editar_hoja_confirmada(hoja, reg350, lider, gerente, admin_user):
    guardar_registro(reg350, lider, real=290, defectos={}, paros={}, problema="x")
    confirmar_lider(hoja, lider)
    confirmar_gerente(hoja, gerente)
    guardar_registro(reg350, admin_user, real=320, defectos={}, paros={}, problema="x")
    assert RegistroHora.objects.get(pk=reg350.pk).real == 320


def test_lider_de_otra_linea_no_puede_editar(hoja, reg350, lider_lin3):
    assert not puede_editar(hoja, lider_lin3)
    with pytest.raises(CapturaInvalida):
        guardar_registro(reg350, lider_lin3, real=300, defectos={}, paros={}, problema="")


def test_gerente_no_edita_valores(hoja, gerente):
    assert not puede_editar(hoja, gerente)


def test_gerente_no_confirma_si_lider_no_ha_confirmado(hoja, gerente):
    with pytest.raises(CapturaInvalida):
        confirmar_gerente(hoja, gerente)


def test_lider_no_puede_confirmar_como_gerente(hoja, reg350, lider):
    guardar_registro(reg350, lider, real=290, defectos={}, paros={}, problema="x")
    confirmar_lider(hoja, lider)
    with pytest.raises(CapturaInvalida):
        confirmar_gerente(hoja, lider)


def test_no_se_marca_sin_produccion_si_hay_capturas(hoja, reg350, lider):
    guardar_registro(reg350, lider, real=300, defectos={}, paros={}, problema="x")
    with pytest.raises(CapturaInvalida):
        marcar_sin_produccion(hoja, lider)


def test_cambio_de_modelo_aplica_a_bloques_siguientes_sin_cambiar_meta(hoja, reg350, lider, norte):
    guardar_registro(reg350, lider, real=350, defectos={}, paros={}, problema="", modelo_id=norte.pk)
    regs = {r.orden: r for r in hoja.registros.all()}
    assert regs[1].modelo is None
    assert regs[2].modelo == norte and regs[3].modelo == norte
    assert regs[2].meta == 350


def test_marcar_sin_produccion(hoja, lider):
    marcar_sin_produccion(hoja, lider)
    hoja.refresh_from_db()
    assert hoja.estado == HojaTurno.Estado.SIN_PRODUCCION
    assert not puede_editar(hoja, lider)


def test_no_se_confirma_turno_sin_horas_capturadas(hoja, lider):
    with pytest.raises(CapturaInvalida, match="Sin producción"):
        confirmar_lider(hoja, lider)
    assert hoja.estado == HojaTurno.Estado.ABIERTA


def test_turno_sin_horas_si_se_puede_marcar_sin_produccion_y_no_confirmar(hoja, lider):
    marcar_sin_produccion(hoja, lider)
    assert hoja.estado == HojaTurno.Estado.SIN_PRODUCCION
