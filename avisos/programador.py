"""Decide cuándo toca mandar cada reporte y lo manda. Lo llama cada 30 s un hilo de scripts/servir.py (mientras
la plataforma está abierta) o, a mano, `manage.py avisos_dingtalk --revisar`."""
import logging
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from . import dingtalk, grafica, reportes
from .models import EnvioDingTalk, RobotDingTalk

log = logging.getLogger("avisos")

GRACIA = timedelta(minutes=20)   # si la plataforma estuvo cerrada a la hora del envío, todavía lo manda en este rato
REINTENTO = timedelta(minutes=2)  # si falla (red, DingTalk), vuelve a intentar…
MAX_INTENTOS = 5                  # …hasta estas veces por hora
GUARDAR_DIAS = 90                 # el historial de mensajes se borra solo después de esto


def ventana(envio: datetime) -> tuple[datetime, datetime]:
    """La hora completa que reporta un envío: el de las 15:00 (o 15:10) trae de 14:00 a 15:00."""
    hasta = envio.replace(minute=0, second=0, microsecond=0)
    return hasta - timedelta(hours=1), hasta


def inicio_del_dia(robot: RobotDingTalk, hasta: datetime) -> datetime:
    """El último corte del día (a la hora elegida) antes del final de la hora reportada."""
    corte = hasta.replace(hour=robot.inicio_del_dia, minute=0, second=0, microsecond=0)
    if corte >= hasta:
        corte -= timedelta(days=1)
    return timezone.make_aware(corte.replace(tzinfo=None)) if timezone.is_naive(corte) else corte


def envio_pendiente(robot: RobotDingTalk, ahora: datetime, minuto: int | None = None) -> datetime | None:
    """El envío de la hora en curso si ya pasó su minuto, cae en el horario y no ha pasado la gracia."""
    ahora = timezone.localtime(ahora)
    minuto = robot.minuto if minuto is None else minuto
    envio = ahora.replace(minute=minuto, second=0, microsecond=0)
    if ahora < envio:
        envio -= timedelta(hours=1)
    if ahora - envio > GRACIA or not robot.toca(envio):
        return None
    return envio


def armar(robot: RobotDingTalk, reporte: str, envio: datetime, prueba: bool = False) -> reportes.Reporte:
    desde, hasta = ventana(timezone.localtime(envio))
    inicio = inicio_del_dia(robot, hasta)
    rep = reportes.FUNCIONES[reporte](desde, hasta, inicio, prueba=prueba, barras=robot.barras_texto)
    if robot.incluir_grafica and reporte in grafica.FUNCIONES:
        rep.png = grafica.FUNCIONES[reporte](inicio, hasta)
    return rep


def mandar(robot: RobotDingTalk, rep: reportes.Reporte) -> str:
    """Manda el texto y, si hay, la gráfica. Si la gráfica falla, el texto sale de todos modos y la respuesta lo
    dice (así no se pierde el reporte de la hora ni se repite)."""
    texto, aviso, media_id = rep.texto, "", None
    if rep.png:
        try:
            token = dingtalk.token_app(robot.app_key, robot.app_secret, robot.proxy)
            media_id = dingtalk.subir_imagen(token, rep.png, robot.proxy)
            if not robot.conversacion_id:
                texto = f"{texto}\n\n![Gráfica]({media_id})"
        except dingtalk.ErrorDingTalk as e:
            aviso = f" Sin gráfica: {e}"
    respuesta = dingtalk.enviar_markdown(robot.webhook, robot.secreto, rep.titulo, texto, robot.proxy)
    if media_id and robot.conversacion_id:
        try:
            dingtalk.imagen_al_grupo(robot.app_key, robot.app_secret, robot.robot_code, robot.conversacion_id,
                                     media_id, robot.proxy)
        except dingtalk.ErrorDingTalk as e:
            aviso = f" Sin gráfica: {e}"
    if media_id and not aviso:
        respuesta += " (con gráfica)"
    return (respuesta + aviso)[:400]


def _apartar(robot, reporte, envio, ahora) -> EnvioDingTalk | None:
    """Aparta el envío para este intento. None si ya llegó, se agotaron los intentos o hay que esperar."""
    try:
        with transaction.atomic():
            registro = EnvioDingTalk.objects.create(robot=robot, reporte=reporte, programado=envio,
                                                    intentos=1, ultimo_intento=ahora)
            return registro
    except IntegrityError:
        pass
    registro = EnvioDingTalk.objects.get(robot=robot, reporte=reporte, programado=envio)
    if registro.ok or registro.intentos >= MAX_INTENTOS or (
            registro.ultimo_intento and ahora - registro.ultimo_intento < REINTENTO):
        return None
    # Solo uno se lo queda aunque dos procesos revisen a la vez
    if not EnvioDingTalk.objects.filter(pk=registro.pk, intentos=registro.intentos).update(
            intentos=F("intentos") + 1, ultimo_intento=ahora):
        return None
    registro.refresh_from_db()
    return registro


def revisar(ahora: datetime | None = None) -> list[EnvioDingTalk]:
    """Manda lo que toque en este momento. Regresa los registros que intentó."""
    ahora = ahora or timezone.now()
    hechos = []
    for robot in RobotDingTalk.objects.filter(activo=True):
        for reporte in robot.reportes:
            envio = envio_pendiente(robot, ahora, robot.minuto_de(reporte))
            if envio is None:
                continue
            registro = _apartar(robot, reporte, envio, ahora)
            if registro is None:
                continue
            try:
                rep = armar(robot, reporte, envio)
                registro.texto = rep.texto
                if robot.solo_con_movimiento and not rep.hubo_movimiento:
                    registro.ok, registro.respuesta = True, "No se envió: la hora no tuvo movimiento."
                else:
                    registro.ok, registro.respuesta = True, mandar(robot, rep)
            except dingtalk.ErrorDingTalk as e:
                registro.ok, registro.respuesta = False, str(e)[:400]
                log.warning("DingTalk (%s, %s): %s", robot.nombre, reporte, e)
            except Exception as e:  # noqa: BLE001 - un reporte con error no debe detener a los demás
                registro.ok, registro.respuesta = False, f"Error al armar el reporte: {e}"[:400]
                log.exception("Reporte %s para DingTalk", reporte)
            registro.save(update_fields=["ok", "respuesta", "texto"])
            hechos.append(registro)
    if ahora.minute == 0:  # una vez por hora basta
        EnvioDingTalk.objects.filter(programado__lt=ahora - timedelta(days=GUARDAR_DIAS)).delete()
    return hechos


def prueba(robot: RobotDingTalk) -> tuple[bool, str]:
    """Botón «Enviar mensaje de prueba»: cada reporte marcado, de la última hora completa, como prueba. No cuenta
    como el envío de la hora (ese sale a su hora normal)."""
    ok_todos, respuestas = True, []
    for reporte in robot.reportes or ["desensamble"]:
        ahora = timezone.now()
        rep = armar(robot, reporte, timezone.localtime(ahora), prueba=True)
        registro = EnvioDingTalk(robot=robot, reporte="prueba", programado=ahora, intentos=1, ultimo_intento=ahora,
                                 texto=rep.texto)
        try:
            registro.respuesta, registro.ok = mandar(robot, rep), True
        except dingtalk.ErrorDingTalk as e:
            registro.respuesta, registro.ok = str(e)[:400], False
        registro.save()
        ok_todos = ok_todos and registro.ok
        if not registro.ok or len(robot.reportes) == 1:
            respuestas.append(registro.respuesta)
    return ok_todos, " ".join(dict.fromkeys(respuestas)) or "ok"
