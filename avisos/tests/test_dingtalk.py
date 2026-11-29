"""Avisos a DingTalk: firma, envío, horario, que no se repita la hora, reintentos y el contenido del reporte."""
import base64
import hashlib
import hmac
import json
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
from django.urls import reverse
from django.utils import timezone

from avisos import dingtalk, programador
from avisos.models import EnvioDingTalk, RobotDingTalk
from catalogo.models import Linea
from cuentas.models import Usuario
from desensamble.models import Falla, Folio, FolioComponente, FolioFalla, Modelo

SECRETO = "SECabc123"
WEBHOOK = "https://oapi.dingtalk.com/robot/send?access_token=TOKENSECRETO"


def local(*args):
    return timezone.make_aware(datetime(*args))


# ---------------------------------------------------------------- firma y envío
def test_la_firma_es_la_que_pide_dingtalk():
    marca, firma = dingtalk.firmar(SECRETO, 1700000000000)
    esperada = base64.b64encode(hmac.new(SECRETO.encode(), f"1700000000000\n{SECRETO}".encode(),
                                         hashlib.sha256).digest()).decode()
    assert (marca, firma) == ("1700000000000", esperada)
    url = dingtalk.url_firmada(WEBHOOK, SECRETO, 1700000000000)
    q = parse_qs(urlparse(url).query)
    assert q["access_token"] == ["TOKENSECRETO"] and q["timestamp"] == ["1700000000000"] and q["sign"] == [esperada]
    assert dingtalk.url_firmada(WEBHOOK, "") == WEBHOOK  # sin secreto (robot con IP o palabras clave)


class _DingTalkFalso(BaseHTTPRequestHandler):
    respuesta = {"errcode": 0, "errmsg": "ok"}
    recibidos = []

    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).recibidos.append((self.path, json.loads(cuerpo)))
        datos = json.dumps(type(self).respuesta).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(datos)

    def log_message(self, *a):
        pass


@pytest.fixture
def servidor():
    _DingTalkFalso.recibidos = []
    _DingTalkFalso.respuesta = {"errcode": 0, "errmsg": "ok"}
    srv = HTTPServer(("127.0.0.1", 0), _DingTalkFalso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/robot/send?access_token=TOKENSECRETO", _DingTalkFalso
    srv.shutdown()


def test_manda_markdown_firmado(servidor, monkeypatch):
    url, h = servidor
    for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    assert dingtalk.enviar_markdown(url, SECRETO, "Título", "**hola** ñ") == "ok"
    ruta, cuerpo = h.recibidos[0]
    assert cuerpo == {"msgtype": "markdown", "markdown": {"title": "Título", "text": "**hola** ñ"}}
    assert {"access_token", "timestamp", "sign"} <= set(parse_qs(urlparse(ruta).query))


def test_errores_en_espanol_y_sin_el_token(servidor, monkeypatch):
    url, h = servidor
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    h.respuesta = {"errcode": 310000, "errmsg": "sign not match"}
    with pytest.raises(dingtalk.ErrorDingTalk) as e:
        dingtalk.enviar_markdown(url, SECRETO, "t", "x")
    assert "secreto" in str(e.value) and "TOKENSECRETO" not in str(e.value) and SECRETO not in str(e.value)
    # sin red: dice qué hacer y tampoco enseña el token
    with pytest.raises(dingtalk.ErrorDingTalk) as e:
        dingtalk.enviar_markdown("http://127.0.0.1:1/robot/send?access_token=TOKENSECRETO", SECRETO, "t", "x",
                                 espera=2)
    assert "oapi.dingtalk.com" in str(e.value) and "proxy" in str(e.value).lower()
    assert "TOKENSECRETO" not in str(e.value)


# ---------------------------------------------------------------- configuración
@pytest.mark.django_db
def test_valida_webhook_y_secreto():
    r = RobotDingTalk(nombre="x", webhook="https://otro.com/robot/send?access_token=1", secreto=SECRETO)
    with pytest.raises(Exception) as e:
        r.full_clean()
    assert "webhook" in e.value.message_dict
    r = RobotDingTalk(nombre="x", webhook=WEBHOOK, secreto="abc")
    with pytest.raises(Exception) as e:
        r.full_clean()
    assert "secreto" in e.value.message_dict
    RobotDingTalk(nombre="x", webhook=WEBHOOK, secreto=f"  {SECRETO} ").full_clean()


@pytest.mark.django_db
def test_admin_no_muestra_el_secreto_y_lo_conserva(admin_user, client):
    client.force_login(admin_user)
    datos = {"nombre": "Calidad", "activo": "on", "webhook": WEBHOOK, "secreto": SECRETO, "proxy": "",
             "reporte_desensamble": "on", "dias": list("012345"), "primer_envio": "7", "ultimo_envio": "19",
             "minuto": "0", "minuto_horaxhora": "25", "inicio_del_dia": "7"}
    r = client.post(reverse("admin:avisos_robotdingtalk_add"), datos)
    assert r.status_code == 302, r.content.decode()[:3000]
    robot = RobotDingTalk.objects.get()
    assert robot.secreto == SECRETO and robot.dias == "012345"
    html = client.get(reverse("admin:avisos_robotdingtalk_change", args=[robot.pk])).content.decode()
    assert SECRETO not in html and "Enviar mensaje de prueba" in html
    # guardar sin escribir el secreto: se queda el que estaba
    client.post(reverse("admin:avisos_robotdingtalk_change", args=[robot.pk]), {**datos, "secreto": "", "minuto": "5"})
    robot.refresh_from_db()
    assert robot.secreto == SECRETO and robot.minuto == 5
    assert client.get(reverse("admin:avisos_robot_vista", args=[robot.pk])).status_code == 200
    assert "General: avisos a DingTalk" in client.get(reverse("admin:index")).content.decode()


@pytest.mark.django_db
def test_boton_de_prueba(admin_user, client, monkeypatch):
    robot = RobotDingTalk.objects.create(nombre="Calidad", webhook=WEBHOOK, secreto=SECRETO)
    enviados = []
    monkeypatch.setattr(dingtalk, "enviar_markdown", lambda *a, **k: enviados.append(a) or "ok")
    client.force_login(admin_user)
    r = client.post(reverse("admin:avisos_robot_prueba", args=[robot.pk]), follow=True)
    assert "sí sale a DingTalk" in r.content.decode()
    assert "PRUEBA" in enviados[0][3]
    assert EnvioDingTalk.objects.get().reporte == "prueba"

    def falla(*a, **k):
        raise dingtalk.ErrorDingTalk("Esta PC no pudo conectarse a oapi.dingtalk.com (timed out).")
    monkeypatch.setattr(dingtalk, "enviar_markdown", falla)
    r = client.post(reverse("admin:avisos_robot_prueba", args=[robot.pk]), follow=True)
    assert "no llegó" in r.content.decode() and "timed out" in r.content.decode()


# ---------------------------------------------------------------- horario
@pytest.mark.django_db
def test_horario_y_dias():
    r = RobotDingTalk(primer_envio=7, ultimo_envio=19, dias="01234", minuto=10)
    assert programador.envio_pendiente(r, local(2026, 11, 24, 15, 9)) is None  # 15:09: el de 14:10 ya pasó
    assert programador.envio_pendiente(r, local(2026, 11, 24, 15, 12)) == local(2026, 11, 24, 15, 10)
    assert programador.envio_pendiente(r, local(2026, 11, 24, 15, 31)) is None       # pasó la gracia
    assert programador.envio_pendiente(r, local(2026, 11, 24, 6, 15)) is None        # antes del horario
    assert programador.envio_pendiente(r, local(2026, 11, 24, 19, 15)) is not None
    assert programador.envio_pendiente(r, local(2026, 11, 24, 20, 15)) is None
    assert programador.envio_pendiente(r, local(2026, 11, 28, 15, 12)) is None       # sábado
    # cruza la medianoche: de 22:00 a 02:00
    r = RobotDingTalk(primer_envio=22, ultimo_envio=2, dias="0123456", minuto=0)
    assert programador.envio_pendiente(r, local(2026, 11, 24, 1, 5)) is not None
    assert programador.envio_pendiente(r, local(2026, 11, 24, 23, 5)) is not None
    assert programador.envio_pendiente(r, local(2026, 11, 24, 12, 5)) is None


def test_ventana_y_corte_del_dia():
    envio = timezone.localtime(local(2026, 11, 24, 15, 10))
    assert programador.ventana(envio) == (local(2026, 11, 24, 14), local(2026, 11, 24, 15))
    r = RobotDingTalk(inicio_del_dia=7)
    assert programador.inicio_del_dia(r, timezone.localtime(local(2026, 11, 24, 15))) == local(2026, 11, 24, 7)
    assert programador.inicio_del_dia(r, timezone.localtime(local(2026, 11, 24, 3))) == local(2026, 11, 23, 7)
    assert programador.inicio_del_dia(r, timezone.localtime(local(2026, 11, 24, 7))) == local(2026, 11, 23, 7)
    r = RobotDingTalk(inicio_del_dia=0)
    assert programador.inicio_del_dia(r, timezone.localtime(local(2026, 11, 25, 0))) == local(2026, 11, 24, 0)


@pytest.mark.django_db
def test_una_vez_por_hora_reintenta_y_se_detiene(monkeypatch):
    robot = RobotDingTalk.objects.create(nombre="Calidad", webhook=WEBHOOK, secreto=SECRETO)
    RobotDingTalk.objects.create(nombre="Apagado", webhook=WEBHOOK, secreto=SECRETO, activo=False)
    llamadas, falla = [], {"si": False}

    def enviar(*a, **k):
        llamadas.append(a)
        if falla["si"]:
            raise dingtalk.ErrorDingTalk("sin red")
        return "ok"
    monkeypatch.setattr(dingtalk, "enviar_markdown", enviar)

    t = local(2026, 11, 24, 15, 0, 20)
    assert len(programador.revisar(t)) == 1
    programador.revisar(t + timedelta(seconds=30))
    programador.revisar(t + timedelta(minutes=5))
    assert len(llamadas) == 1  # la misma hora no se repite (ni el robot apagado manda)
    e = EnvioDingTalk.objects.get()
    assert e.ok and e.robot == robot and "Desensamble · 14:00 a 15:00" in e.texto

    # la hora siguiente falla: reintenta cada 2 min, máximo 5 veces
    falla["si"] = True
    t = local(2026, 11, 24, 16, 0, 5)
    for minuto in range(0, 20):
        programador.revisar(t + timedelta(minutes=minuto))
    e = EnvioDingTalk.objects.get(programado=local(2026, 11, 24, 16))
    assert not e.ok and e.intentos == programador.MAX_INTENTOS and e.respuesta == "sin red"
    assert len(llamadas) == 1 + programador.MAX_INTENTOS
    # si se arregla a tiempo, el reintento llega
    falla["si"] = False
    programador.revisar(local(2026, 11, 24, 17, 0, 5))
    assert EnvioDingTalk.objects.get(programado=local(2026, 11, 24, 17)).ok


@pytest.mark.django_db
def test_sin_movimiento_no_manda_si_asi_se_pidio(monkeypatch):
    RobotDingTalk.objects.create(nombre="Calidad", webhook=WEBHOOK, secreto=SECRETO, solo_con_movimiento=True)
    llamadas = []
    monkeypatch.setattr(dingtalk, "enviar_markdown", lambda *a, **k: llamadas.append(a) or "ok")
    [e] = programador.revisar(local(2026, 11, 24, 15, 0, 20))
    assert e.ok and "no tuvo movimiento" in e.respuesta and not llamadas


# ---------------------------------------------------------------- contenido
@pytest.fixture
def folios(db):
    u = Usuario.objects.create_user(username="aurora")
    modelo = Modelo.objects.get(nombre="KX20")
    lin2, lin3 = Linea.objects.get(codigo="LIN2"), Linea.objects.get(codigo="LIN3")
    fuga = Falla.objects.get_or_create(nombre="Fuga")[0]
    golpe = Falla.objects.get_or_create(nombre="Golpe")[0]

    def folio(linea, cantidad, creado, etapa="V2", validado=None, cerrado=None, cancelado=None, fallas=(), comp=()):
        f = Folio.objects.create(tipo="COMPLETA", linea=linea, fecha=creado.date(), turno="DIA", modelo=modelo,
                                 cantidad=cantidad, etapa=etapa, creado_por=u)
        Folio.objects.filter(pk=f.pk).update(creado_en=creado, validado_en=validado, cerrado_en=cerrado,
                                             cancelado_en=cancelado)
        for falla, n, est in fallas:
            FolioFalla.objects.create(folio=f, falla=falla, cantidad=n, estatus=est)
        for n, s, r in comp:
            FolioComponente.objects.create(folio=f, nombre="Cuerpo", cantidad=n, scrap=s, recuperadas=r)
        return f

    folio(lin2, 10, local(2026, 11, 24, 14, 20), fallas=[(fuga, 6, "SCRAP"), (golpe, 4, "RECUPERAR")])
    folio(lin3, 5, local(2026, 11, 24, 14, 50), etapa="DES", validado=local(2026, 11, 24, 14, 55),
          fallas=[(fuga, 5, "RECUPERAR")])
    folio(lin2, 8, local(2026, 11, 24, 9, 0), etapa="FIN", validado=local(2026, 11, 24, 10),
          cerrado=local(2026, 11, 24, 14, 30), fallas=[(golpe, 8, "SCRAP")], comp=[(8, 3, 5)])
    folio(lin2, 99, local(2026, 11, 24, 14, 10), etapa="CAN", cancelado=local(2026, 11, 24, 14, 40))
    folio(lin3, 7, local(2026, 11, 22, 8, 0))  # viejo: en V2 desde hace días
    folio(lin3, 3, local(2026, 11, 24, 15, 5))  # de la hora siguiente: no cuenta


@pytest.mark.django_db
def test_reporte_de_desensamble(folios, monkeypatch):
    # «más de 24 h esperando» se mide contra la hora actual: se fija para que la prueba no dependa del día
    monkeypatch.setattr(timezone, "now", lambda: local(2026, 11, 24, 15, 0, 30))
    r = RobotDingTalk(inicio_del_dia=7, barras_texto=False)
    rep = programador.armar(r, "desensamble", timezone.localtime(local(2026, 11, 24, 15, 0, 30)))
    t = rep.texto
    print(t)
    assert rep.titulo == "Desensamble 14:00 a 15:00" and rep.hubo_movimiento
    assert "- Folios levantados: 2 (15 piezas)" in t          # el cancelado no cuenta
    assert "- Validados por Calidad: 1" in t
    assert "- Cerrados en Desensamble: 1 · scrap 3 · recuperadas 5" in t
    assert "- Cancelados: 1" in t
    assert "**Hoy desde las 07:00**" in t
    assert "- Folios: 3 (23 piezas) · cerrados 1" in t
    assert "- Piezas por línea: LIN2 18 · LIN3 5" in t
    assert "- Calidad marcó: scrap 8 · recuperar 5" in t       # validados hoy: el de LIN3 (5 rec) y el cerrado (8 scrap)
    assert "- Desensamble: scrap 3 · recuperadas 5 (62% recuperado)" in t
    assert "- Fallas principales: Fuga 11 · Golpe 12" not in t and "Golpe 12 · Fuga 11" in t
    assert "- En Validación 2: 3 · en Desensamble: 1" in t
    assert "⚠️ 1 con más de 24 h" in t
    assert "TOKEN" not in t


@pytest.mark.django_db
def test_hora_sin_movimiento():
    rep = programador.armar(RobotDingTalk(), "desensamble", timezone.localtime(local(2026, 11, 24, 4, 0)))
    assert not rep.hubo_movimiento and "- Sin movimiento" in rep.texto


@pytest.mark.django_db
def test_reporte_con_barras_de_cuadros(folios):
    r = RobotDingTalk(inicio_del_dia=7)  # barras dentro del mensaje: así viene por omisión
    t = programador.armar(r, "desensamble", timezone.localtime(local(2026, 11, 24, 15, 0, 30))).texto
    assert "- Piezas por línea:" not in t and "- Fallas principales:" not in t   # no se repite en texto
    assert "**Fallas principales hoy** (🟧 scrap · 🟦 recuperar)" in t
    assert "- 🟧🟧🟧🟧🟧🟧🟧🟦🟦🟦 12 · Golpe" in t                # 8 scrap + 4 recuperar = 10 cuadros
    assert "- 🟧🟧🟧🟧🟧🟦🟦🟦🟦 11 · Fuga" in t
    assert "**Piezas por línea hoy** (🟧 scrap · 🟦 recuperar)" in t           # sin veredicto no aparece: no hay
    assert "- 🟧🟧🟧🟧🟧🟧🟧🟧🟦🟦 18 · LIN2" in t and "- 🟦🟦🟦 5 · LIN3" in t
    assert t.index("Piezas por línea hoy") < t.index("**Pendientes ahora**")
