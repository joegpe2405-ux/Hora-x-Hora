"""Envío a un robot personalizado de DingTalk (webhook) con la firma «Additional Signature».

Nunca escribe en pantalla ni en el log la dirección del webhook (lleva el access_token) ni el secreto.
"""
import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request

DOMINIO = "oapi.dingtalk.com"

# Códigos de error de DingTalk que alguien de planta puede corregir solo
_PISTAS = {
    310000: "DingTalk rechazó la firma o la seguridad del robot: revisa que el secreto (SEC…) esté completo y sea "
            "el de este robot, y que la hora de esta PC sea correcta.",
    300001: "El webhook no es válido: vuelve a copiar la Webhook URL completa desde DingTalk.",
    300005: "El webhook no existe (¿se borró el robot?): vuelve a copiar la Webhook URL desde DingTalk.",
    400101: "El webhook no existe (¿se borró el robot?): vuelve a copiar la Webhook URL desde DingTalk.",
    130101: "Se enviaron demasiados mensajes en un minuto; DingTalk pide esperar.",
    410100: "Se enviaron demasiados mensajes en un minuto; DingTalk pide esperar.",
}


class ErrorDingTalk(Exception):
    """El mensaje no llegó. El texto ya viene en español y sin datos secretos."""


def firmar(secreto: str, marca_ms: int | None = None) -> tuple[str, str]:
    """(timestamp, sign) como los pide DingTalk: HMAC-SHA256 de «timestamp\\nsecreto» con el secreto, en base64."""
    marca = str(marca_ms if marca_ms is not None else round(time.time() * 1000))
    firma = hmac.new(secreto.encode("utf-8"), f"{marca}\n{secreto}".encode("utf-8"), hashlib.sha256).digest()
    return marca, base64.b64encode(firma).decode("ascii")


def url_firmada(webhook: str, secreto: str, marca_ms: int | None = None) -> str:
    if not secreto:
        return webhook
    marca, firma = firmar(secreto, marca_ms)
    union = "&" if "?" in webhook else "?"
    return f"{webhook}{union}timestamp={marca}&sign={urllib.parse.quote_plus(firma)}"


def _abridor(proxy: str):
    """Sin proxy escrito: usa el de Windows (Opciones de Internet) o las variables HTTPS_PROXY, como el navegador."""
    if proxy:
        proxy = proxy if "://" in proxy else f"http://{proxy}"
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()


def enviar_markdown(webhook: str, secreto: str, titulo: str, texto: str, proxy: str = "", espera: int = 15) -> str:
    """Manda el mensaje. Regresa la respuesta de DingTalk («ok»); si no llega, lanza ErrorDingTalk."""
    cuerpo = json.dumps({"msgtype": "markdown", "markdown": {"title": titulo, "text": texto}},
                        ensure_ascii=False).encode("utf-8")
    peticion = urllib.request.Request(url_firmada(webhook.strip(), secreto.strip()), data=cuerpo, method="POST",
                                      headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with _abridor(proxy.strip()).open(peticion, timeout=espera) as r:
            respuesta = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise ErrorDingTalk(f"DingTalk respondió con error HTTP {e.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        motivo = getattr(e, "reason", e)
        raise ErrorDingTalk(
            f"Esta PC no pudo conectarse a {DOMINIO} ({motivo}). Si la red de la planta usa proxy, escríbelo en "
            f"el campo «Proxy», o pide a TI que permita la salida a https://{DOMINIO}.") from None
    except ValueError:
        raise ErrorDingTalk("DingTalk contestó algo que no se entiende (¿un proxy o portal de la red en medio?).") \
            from None
    codigo = respuesta.get("errcode")
    if codigo == 0:
        return respuesta.get("errmsg") or "ok"
    pista = _PISTAS.get(codigo, "")
    raise ErrorDingTalk(f"DingTalk no aceptó el mensaje (código {codigo}: {respuesta.get('errmsg', '')}). {pista}"
                        .strip())


# ------------------------------------------------------------------ imágenes (app interna de DingTalk)
# El robot de webhook no puede subir archivos. Una «aplicación interna» de la empresa (Client ID / Client Secret)
# sube la imagen y regresa su media_id; luego la imagen va dentro del mensaje del webhook o la manda el robot de
# la app al grupo (si se configuró el ID del grupo).
API_NUEVA = "api.dingtalk.com"


def _json(peticion, proxy: str, espera: int = 20) -> dict:
    try:
        with _abridor(proxy.strip()).open(peticion, timeout=espera) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            cuerpo = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            cuerpo = {}
        detalle = cuerpo.get("message") or cuerpo.get("errmsg") or ""
        codigo = cuerpo.get("code") or cuerpo.get("errcode") or e.code
        raise ErrorDingTalk(f"DingTalk respondió con error ({codigo}: {detalle})".rstrip(": )") + ").") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        motivo = getattr(e, "reason", e)
        raise ErrorDingTalk(f"Esta PC no pudo conectarse a DingTalk ({motivo}). Revisa el proxy o pide a TI que "
                            f"permita https://{DOMINIO} y https://{API_NUEVA}.") from None
    except ValueError:
        raise ErrorDingTalk("DingTalk contestó algo que no se entiende (¿un proxy o portal de la red en medio?).") \
            from None


def token_app(app_key: str, app_secret: str, proxy: str = "") -> str:
    """Token de la app interna (dura 2 h; se guarda 1 h 55 min en la memoria de la plataforma)."""
    from django.core.cache import cache
    clave = "dingtalk-token-" + hashlib.sha256(f"{app_key}\n{app_secret}".encode()).hexdigest()[:24]
    token = cache.get(clave)
    if token:
        return token
    url = (f"https://{DOMINIO}/gettoken?appkey={urllib.parse.quote(app_key.strip())}"
           f"&appsecret={urllib.parse.quote(app_secret.strip())}")
    r = _json(urllib.request.Request(url, method="GET"), proxy)
    if r.get("errcode") != 0 or not r.get("access_token"):
        if r.get("errcode") == 40089:
            raise ErrorDingTalk("DingTalk no reconoce la app: revisa el Client ID (AppKey) y el Client Secret.")
        raise ErrorDingTalk(f"DingTalk no dio permiso a la app (código {r.get('errcode')}: {r.get('errmsg', '')}).")
    cache.set(clave, r["access_token"], 115 * 60)
    return r["access_token"]


def subir_imagen(token: str, png: bytes, proxy: str = "", nombre: str = "grafica.png") -> str:
    """Sube un PNG a DingTalk y regresa su media_id (sirve solo dentro de DingTalk)."""
    frontera = "----plataforma" + hashlib.sha1(png[:64] + str(time.time()).encode()).hexdigest()
    cuerpo = (f"--{frontera}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\nimage\r\n"
              f"--{frontera}\r\nContent-Disposition: form-data; name=\"media\"; filename=\"{nombre}\"\r\n"
              f"Content-Type: image/png\r\n\r\n").encode("utf-8") + png + f"\r\n--{frontera}--\r\n".encode()
    peticion = urllib.request.Request(
        f"https://{DOMINIO}/media/upload?access_token={urllib.parse.quote(token)}", data=cuerpo, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={frontera}"})
    r = _json(peticion, proxy)
    if r.get("errcode") != 0 or not r.get("media_id"):
        raise ErrorDingTalk(f"DingTalk no aceptó la imagen (código {r.get('errcode')}: {r.get('errmsg', '')}). "
                            "Revisa que la app tenga el permiso básico para subir archivos.")
    return r["media_id"]


def token_app_nuevo(app_key: str, app_secret: str, proxy: str = "") -> str:
    """Token para las APIs nuevas (api.dingtalk.com), con la misma app."""
    from django.core.cache import cache
    clave = "dingtalk-token2-" + hashlib.sha256(f"{app_key}\n{app_secret}".encode()).hexdigest()[:24]
    token = cache.get(clave)
    if token:
        return token
    peticion = urllib.request.Request(
        f"https://{API_NUEVA}/v1.0/oauth2/accessToken", method="POST",
        data=json.dumps({"appKey": app_key.strip(), "appSecret": app_secret.strip()}).encode(),
        headers={"Content-Type": "application/json"})
    r = _json(peticion, proxy)
    if not r.get("accessToken"):
        raise ErrorDingTalk("DingTalk no reconoce la app: revisa el Client ID (AppKey) y el Client Secret.")
    cache.set(clave, r["accessToken"], 115 * 60)
    return r["accessToken"]


def imagen_al_grupo(app_key: str, app_secret: str, robot_code: str, conversacion: str, media_id: str,
                    proxy: str = "") -> str:
    """El robot de la app manda la imagen al grupo (para cuando el webhook no la muestra)."""
    token = token_app_nuevo(app_key, app_secret, proxy)
    cuerpo = {"msgKey": "sampleImageMsg", "msgParam": json.dumps({"photoURL": media_id}),
              "openConversationId": conversacion.strip(), "robotCode": (robot_code or app_key).strip()}
    peticion = urllib.request.Request(
        f"https://{API_NUEVA}/v1.0/robot/groupMessages/send", method="POST", data=json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": token})
    r = _json(peticion, proxy)
    if not r.get("processQueryKey"):
        raise ErrorDingTalk(f"DingTalk no mandó la imagen al grupo ({r.get('message') or r}). Revisa el RobotCode, "
                            "el ID del grupo y que el robot de la app esté agregado al grupo.")
    return "ok"
