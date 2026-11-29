from datetime import date, time

from django.core.management import call_command

from catalogo.models import Linea
from horaxhora.models import BloquePlantilla
from conftest import aware
from horaxhora.generacion import generar_hojas_del_dia, obtener_o_generar_hoja, ubicar
from horaxhora.models import HojaTurno


def test_genera_12_bloques_con_metas(lin2):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    metas = list(h.registros.order_by("orden").values_list("meta", flat=True))
    assert metas == [263, 350, 263, 350, 175, 350, 350, 350, 350, 350, 263, 263]
    assert h.estado == HojaTurno.Estado.ABIERTA


def test_meta_manual_de_plantilla(lin2):
    BloquePlantilla.objects.filter(plantilla__numero=1, orden=1).update(meta_manual=300)
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    assert h.registros.get(orden=1).meta == 300


def test_idempotente(lin2):
    a = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    assert obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1).pk == a.pk
    assert HojaTurno.objects.count() == 1
    assert a.registros.count() == 12


def test_editar_plantilla_no_altera_hojas_existentes(lin2):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    BloquePlantilla.objects.filter(plantilla__numero=1, orden=1).update(minutos=60)
    assert h.registros.get(orden=1).minutos == 45


def test_fechas_de_bloques_del_turno2_cruzan_medianoche(lin2):
    h = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 2)
    r = h.registros.get(hora_inicio=time(1, 0))
    assert r.inicio_dt == aware(2026, 11, 4, 1, 0)
    assert h.registros.get(hora_inicio=time(23, 0)).fin_dt == aware(2026, 11, 4, 0, 0)


def test_madrugada_pertenece_al_turno2_del_dia_anterior(lin2):
    hoja, reg = ubicar(lin2, aware(2026, 11, 4, 1, 30))
    assert (hoja.fecha, hoja.turno) == (date(2026, 11, 3), 2)
    assert (reg.hora_inicio, reg.hora_fin) == (time(1, 0), time(2, 0))


def test_en_descanso_abre_bloque_que_acaba_de_terminar(lin2):
    _, reg = ubicar(lin2, aware(2026, 11, 3, 8, 5))
    assert reg.hora_inicio == time(7, 0)


def test_entre_turnos_abre_ultimo_bloque_del_turno1(lin2):
    hoja, reg = ubicar(lin2, aware(2026, 11, 3, 18, 0))
    assert (hoja.turno, reg.hora_inicio) == (1, time(17, 0))


def test_antes_del_turno1_abre_ultimo_bloque_del_turno2_anterior(lin2):
    hoja, reg = ubicar(lin2, aware(2026, 11, 4, 6, 0))
    assert (hoja.fecha, hoja.turno, reg.hora_inicio) == (date(2026, 11, 3), 2, time(5, 0))


def test_hereda_modelo_y_encabezado(lin2, norte):
    h1 = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 1)
    h1.modelo = norte
    h1.supervisor = "Paola Ríos"
    h1.num_personas = 5
    h1.save()
    h2 = obtener_o_generar_hoja(lin2, date(2026, 11, 3), 2)
    assert (h2.modelo, h2.supervisor, h2.num_personas) == (norte, "Paola Ríos", 5)
    assert set(h2.registros.values_list("modelo", flat=True)) == {norte.pk}


def test_generar_hojas_del_dia_crea_2_por_linea_activa(db):
    Linea.objects.filter(codigo="EMP3").update(activa=False)
    assert generar_hojas_del_dia(date(2026, 11, 3)) == 12  # 7 líneas (G + LIN5) menos EMP3, x 2 turnos
    assert generar_hojas_del_dia(date(2026, 11, 3)) == 0


def test_comando_generar_hojas(db):
    call_command("generar_hojas", "--fecha", "2026-11-03")
    assert HojaTurno.objects.filter(fecha=date(2026, 11, 3)).count() == 14  # 7 líneas x 2 turnos
