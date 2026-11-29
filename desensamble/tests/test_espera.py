"""El tiempo de espera de la bandeja y el tablero se lee «2 días, 17 horas», con espacio después de la coma."""
from datetime import timedelta

from django.utils import timezone, translation

from desensamble.templatetags.desensamble_extras import espera


def _texto(delta):
    with translation.override("es"):
        return espera(timezone.now() - delta).replace("\xa0", " ")


def test_dias_y_horas_con_espacio_despues_de_la_coma():
    assert _texto(timedelta(days=2, hours=17, minutes=5)) == "2 días, 17 horas"


def test_una_sola_unidad_sin_coma():
    assert _texto(timedelta(minutes=12, seconds=30)) == "12 minutos"


def test_sin_fecha_no_muestra_nada():
    assert espera(None) == ""
