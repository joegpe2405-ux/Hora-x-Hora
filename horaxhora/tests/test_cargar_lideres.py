import pytest
from django.core.management import CommandError, call_command

from cuentas.models import Usuario
from horaxhora import roles


def _csv(tmp_path, texto):
    ruta = tmp_path / "lideres.csv"
    ruta.write_text(texto, encoding="utf-8-sig")
    return str(ruta)


def test_crea_lideres_con_pin_y_lineas(db, tmp_path):
    ruta = _csv(tmp_path, "usuario,nombre,apellido,turno,lineas,pin\n"
                          "mario.torres,Mario,Torres,1,TODAS,4821\n"
                          "lucia.mendez,Lucía,Méndez,2,LIN2 LIN3,7310\n")
    call_command("cargar_lideres", ruta)
    mario = Usuario.objects.get(username="mario.torres")
    assert (str(mario), mario.rol_en("horaxhora")) == ("Mario Torres", roles.LIDER)
    assert mario.verificar_pin("4821")
    assert mario.lineas.count() == 7  # TODAS = todas las plantas (6 de la Planta 1 + LIN5 de la Planta 2)
    lucia = Usuario.objects.get(username="lucia.mendez")
    assert sorted(lucia.lineas.values_list("codigo", flat=True)) == ["LIN2", "LIN3"]


def test_es_idempotente_y_actualiza_pin(db, tmp_path):
    encabezado = "usuario;nombre;apellido;turno;lineas;pin\n"  # Excel en español guarda con ';'
    call_command("cargar_lideres", _csv(tmp_path, encabezado + "tania.rodriguez;Tania;Rodríguez;2;TODAS;1111\n"))
    call_command("cargar_lideres", _csv(tmp_path, encabezado + "tania.rodriguez;Tania;Rodríguez;2;EMP1;2222\n"))
    tania = Usuario.objects.get(username="tania.rodriguez")
    assert Usuario.objects.filter(username="tania.rodriguez").count() == 1
    assert tania.verificar_pin("2222") and not tania.verificar_pin("1111")
    assert list(tania.lineas.values_list("codigo", flat=True)) == ["EMP1"]


def test_rechaza_linea_inexistente_o_pin_invalido_sin_guardar_nada(db, tmp_path):
    with pytest.raises(CommandError, match="LIN9"):
        call_command("cargar_lideres", _csv(tmp_path, "usuario,nombre,apellido,turno,lineas,pin\n"
                                                      "a.b,A,B,1,TODAS,1234\n"
                                                      "c.d,C,D,1,LIN9,1234\n"))
    with pytest.raises(CommandError, match="PIN"):
        call_command("cargar_lideres", _csv(tmp_path, "usuario,nombre,apellido,turno,lineas,pin\n"
                                                      "e.f,E,F,1,TODAS,12\n"))
    assert not Usuario.objects.exists()


def test_columna_rol_opcional(db, tmp_path):
    ruta = _csv(tmp_path, "usuario,nombre,apellido,turno,rol,lineas,pin\n"
                          "miguel.moctezuma,Miguel,Moctezuma,,gerente,,5170\n"
                          "mario.torres,Mario,Torres,1,,TODAS,4821\n")
    call_command("cargar_lideres", ruta)
    miguel = Usuario.objects.get(username="miguel.moctezuma")
    assert miguel.rol_en("horaxhora") == roles.GERENTE and miguel.verificar_pin("5170")
    assert miguel.lineas.count() == 0  # el gerente confirma cualquier línea; sin líneas no sale en Captura
    assert Usuario.objects.get(username="mario.torres").rol_en("horaxhora") == roles.LIDER


def test_rol_invalido(db, tmp_path):
    with pytest.raises(CommandError, match="rol"):
        call_command("cargar_lideres", _csv(tmp_path, "usuario,nombre,apellido,rol,lineas,pin\n"
                                                      "x.y,X,Y,jefe,TODAS,1234\n"))
