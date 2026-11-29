"""Gráfica del reporte como imagen y su envío con la app interna de DingTalk."""
import json
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from django.urls import reverse
from django.utils import timezone

from avisos import dingtalk, grafica, programador
from avisos.models import RobotDingTalk
from avisos.tests.test_dingtalk import SECRETO, WEBHOOK, folios  # noqa: F401 - fixture

pytestmark = pytest.mark.django_db


def local(*a):
    return timezone.make_aware(datetime(*a))


def test_la_grafica_es_un_png_con_los_datos_del_dia(folios):  # noqa: F811
    datos = grafica.datos_desensamble(local(2026, 11, 24, 7), local(2026, 11, 24, 15))
    assert [(f["nombre"], f["scrap"], f["recuperar"]) for f in datos["fallas"]] == [("Golpe", 8, 4), ("Fuga", 6, 5)]
    assert {f["nombre"]: (f["scrap"], f["recuperar"], f["pendiente"]) for f in datos["lineas"]} == {
        "LIN2": (14, 4, 0), "LIN3": (0, 5, 0)}
    png = grafica.desensamble(local(2026, 11, 24, 7), local(2026, 11, 24, 15))
    assert png.startswith(b"\x89PNG") and len(png) < 1_000_000
    assert grafica.desensamble(local(2026, 11, 20, 7), local(2026, 11, 20, 15)) is None  # día sin folios


def _robot(**k):
    return RobotDingTalk.objects.create(nombre="Calidad", webhook=WEBHOOK, secreto=SECRETO, incluir_grafica=True,
                                        app_key="dingabc", app_secret="xyz", **k)


@pytest.fixture
def falso(monkeypatch):
    llamadas = {"texto": [], "subidas": 0, "grupo": []}
    monkeypatch.setattr(dingtalk, "token_app", lambda *a: "TOKENAPP")
    monkeypatch.setattr(dingtalk, "subir_imagen", lambda t, png, p: llamadas.__setitem__(
        "subidas", llamadas["subidas"] + 1) or "@lADPmedia")
    monkeypatch.setattr(dingtalk, "enviar_markdown", lambda w, s, titulo, texto, p: llamadas["texto"].append(texto) or "ok")
    monkeypatch.setattr(dingtalk, "imagen_al_grupo", lambda *a: llamadas["grupo"].append(a) or "ok")
    return llamadas


def test_la_imagen_va_dentro_del_mensaje(folios, falso):  # noqa: F811
    _robot()
    [e] = programador.revisar(local(2026, 11, 24, 15, 0, 20))
    assert e.ok and "con gráfica" in e.respuesta
    assert falso["texto"][0].endswith("![Gráfica](@lADPmedia)") and not falso["grupo"]


def test_con_id_del_grupo_la_manda_el_robot_de_la_app(folios, falso):  # noqa: F811
    _robot(conversacion_id="cidXYZ")
    programador.revisar(local(2026, 11, 24, 15, 0, 20))
    assert "![" not in falso["texto"][0] and falso["grupo"][0][3:5] == ("cidXYZ", "@lADPmedia")


def test_si_la_grafica_falla_el_texto_sale_igual(folios, falso, monkeypatch):  # noqa: F811
    _robot()

    def mal(*a):
        raise dingtalk.ErrorDingTalk("DingTalk no reconoce la app")
    monkeypatch.setattr(dingtalk, "token_app", mal)
    [e] = programador.revisar(local(2026, 11, 24, 15, 0, 20))
    assert e.ok and "Sin gráfica: DingTalk no reconoce la app" in e.respuesta and "![" not in falso["texto"][0]


def test_sin_grafica_no_toca_la_app(folios, falso):  # noqa: F811
    RobotDingTalk.objects.create(nombre="Solo texto", webhook=WEBHOOK, secreto=SECRETO)
    programador.revisar(local(2026, 11, 24, 15, 0, 20))
    assert falso["subidas"] == 0 and len(falso["texto"]) == 1


def test_pedir_grafica_exige_la_app():
    r = RobotDingTalk(nombre="x", webhook=WEBHOOK, secreto=SECRETO, incluir_grafica=True)
    with pytest.raises(Exception) as e:
        r.full_clean()
    assert "app_key" in e.value.message_dict


def test_admin_guarda_el_client_secret_sin_mostrarlo_y_enseña_la_grafica(admin_user, client, folios):  # noqa: F811
    client.force_login(admin_user)
    datos = {"nombre": "Calidad", "activo": "on", "webhook": WEBHOOK, "secreto": SECRETO, "proxy": "",
             "reporte_desensamble": "on", "incluir_grafica": "on", "app_key": "dingabc", "app_secret": "SUPERSECRETO",
             "robot_code": "", "conversacion_id": "", "dias": list("0123456"), "primer_envio": "0",
             "ultimo_envio": "23", "minuto": "0", "minuto_horaxhora": "25", "inicio_del_dia": "0"}
    assert client.post(reverse("admin:avisos_robotdingtalk_add"), datos).status_code == 302
    robot = RobotDingTalk.objects.get()
    client.post(reverse("admin:avisos_robotdingtalk_change", args=[robot.pk]), {**datos, "app_secret": ""})
    robot.refresh_from_db()
    assert robot.app_secret == "SUPERSECRETO"
    assert "SUPERSECRETO" not in client.get(reverse("admin:avisos_robotdingtalk_change", args=[robot.pk])).content.decode()
    html = client.get(reverse("admin:avisos_robot_vista", args=[robot.pk])).content.decode()
    assert "data:image/png;base64," in html or "Sin gráfica" in html


# ---------------------------------------------------------------- las llamadas HTTP de la app
class _Falso(BaseHTTPRequestHandler):
    vistos = []

    def _responder(self, datos, codigo=200):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        type(self).vistos.append(("GET", self.path, b""))
        self._responder({"errcode": 0, "access_token": "TK", "expires_in": 7200})

    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).vistos.append(("POST", self.path, cuerpo, dict(self.headers)))
        if self.path.startswith("/media/upload"):
            self._responder({"errcode": 0, "media_id": "@lADPxyz", "type": "image"})
        elif self.path.startswith("/v1.0/oauth2"):
            self._responder({"accessToken": "TK2", "expireIn": 7200})
        else:
            self._responder({"processQueryKey": "abc"})

    def log_message(self, *a):
        pass


def test_llamadas_http_de_la_app(monkeypatch):
    _Falso.vistos = []
    srv = HTTPServer(("127.0.0.1", 0), _Falso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"127.0.0.1:{srv.server_address[1]}"

    # las URLs son https://oapi.dingtalk.com/...; aquí se redirigen al servidor falso por http
    real = dingtalk._abridor

    def abridor(proxy):
        o = real(proxy)
        abrir = o.open

        def open_(peticion, timeout=None):
            peticion.full_url = peticion.full_url.replace("https://oapi.dingtalk.com", f"http://{base}") \
                .replace("https://api.dingtalk.com", f"http://{base}")
            return abrir(peticion, timeout=timeout)
        o.open = open_
        return o
    monkeypatch.setattr(dingtalk, "_abridor", abridor)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    from django.core.cache import cache
    cache.clear()
    try:
        assert dingtalk.token_app("k", "s") == "TK"
        assert dingtalk.token_app("k", "s") == "TK"  # el segundo sale de la memoria
        assert len([v for v in _Falso.vistos if v[0] == "GET"]) == 1
        assert dingtalk.subir_imagen("TK", b"\x89PNGdatos") == "@lADPxyz"
        sub = next(v for v in _Falso.vistos if v[1].startswith("/media/upload"))
        assert b'name="type"\r\n\r\nimage' in sub[2] and b'name="media"; filename="grafica.png"' in sub[2]
        assert b"\x89PNGdatos" in sub[2]
        assert dingtalk.imagen_al_grupo("k", "s", "", "cid", "@lADPxyz") == "ok"
        env = next(v for v in _Falso.vistos if v[1] == "/v1.0/robot/groupMessages/send")
        cuerpo = json.loads(env[2])
        assert cuerpo["msgKey"] == "sampleImageMsg" and json.loads(cuerpo["msgParam"]) == {"photoURL": "@lADPxyz"}
        assert cuerpo["robotCode"] == "k" and cuerpo["openConversationId"] == "cid"
        assert {k.lower(): v for k, v in env[3].items()}["x-acs-dingtalk-access-token"] == "TK2"
    finally:
        srv.shutdown()


# ---------------------------------------------------------------- la opción de link a la plataforma ya no está
def test_link_a_la_plataforma_ya_no_se_usa(folios, admin_user, client):  # noqa: F811
    r = RobotDingTalk(inicio_del_dia=7, grafica_por_link=True)
    assert "![" not in programador.armar(r, "desensamble", timezone.localtime(local(2026, 11, 24, 15, 0, 30))).texto
    robot = RobotDingTalk.objects.create(nombre="x", webhook=WEBHOOK, secreto=SECRETO)
    client.force_login(admin_user)
    html = client.get(reverse("admin:avisos_robotdingtalk_change", args=[robot.pk])).content.decode()
    assert "grafica_por_link" not in html and "con link de la plataforma" not in html
