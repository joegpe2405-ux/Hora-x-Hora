"""Robots de DingTalk (uno por grupo) y el registro de cada mensaje enviado."""
from datetime import datetime
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator as Max
from django.db import models

from .dingtalk import DOMINIO

DIAS = [("0", "lunes"), ("1", "martes"), ("2", "miércoles"), ("3", "jueves"), ("4", "viernes"), ("5", "sábado"),
        ("6", "domingo")]
HORAS = [(h, f"{h:02d}:00") for h in range(24)]

# Reportes que se pueden mandar. Para agregar otro sistema (p. ej. Hora x Hora): su casilla en RobotDingTalk,
# su función en avisos/reportes.py y su renglón aquí.
REPORTES = [("desensamble", "Desensamble"), ("horaxhora", "Hora x Hora")]


class RobotDingTalk(models.Model):
    """Un robot personalizado de un grupo de DingTalk y qué reportes recibe, en qué horario."""

    nombre = models.CharField("grupo", max_length=80,
                              help_text="Para reconocerlo aquí, por ejemplo «Calidad Planta 1».")
    activo = models.BooleanField("enviar reportes a este grupo", default=True,
                                 help_text="Quítalo para dejar de enviar sin borrar la configuración.")
    webhook = models.URLField(
        "webhook", max_length=500,
        help_text=f"La «Webhook URL» que da DingTalk al crear el robot: https://{DOMINIO}/robot/send?access_token=…")
    secreto = models.CharField(
        "secreto (SEC…)", max_length=200, blank=True,
        help_text="El texto que empieza con SEC, de «Additional Signature». No se vuelve a mostrar: para cambiarlo "
                  "escribe el nuevo; si lo dejas vacío se queda el que ya estaba.")
    proxy = models.CharField(
        "proxy", max_length=200, blank=True,
        help_text="Solo si la red de la planta lo pide para salir a internet, por ejemplo proxy.empresa.com:8080. "
                  "Vacío = el mismo que usa Windows.")

    # --- Qué se manda
    reporte_desensamble = models.BooleanField(
        "reporte de Desensamble", default=True,
        help_text="Folios de la hora y del día por etapa, piezas, scrap y recuperado, fallas principales y pendientes.")

    reporte_horaxhora = models.BooleanField(
        "reporte de Hora x Hora", default=False,
        help_text="Cada línea: la hora que terminó (real contra meta, NG, paro y problema) y lo que lleva del día, con "
                  "los paros y defectos principales. Llega como un mensaje aparte.")
    minuto_horaxhora = models.PositiveSmallIntegerField(
        "minuto de envío de Hora x Hora", default=25, validators=[Max(50)],
        help_text="Los líderes capturan la hora dentro de los minutos de gracia (20 por omisión), así que a las "
                  "XX:25 ya está casi todo capturado.")
    barras_texto = models.BooleanField(
        "gráficas de barras dentro del mensaje", default=True,
        help_text="Fallas principales y piezas por línea del día con cuadros de colores (🟧 scrap, 🟦 recuperar, "
                  "⬜ sin veredicto). Se ven en cualquier celular y no necesitan nada más.")

    # Se probó el 25/11/2026 y DingTalk no muestra imágenes de la red de la planta: ya no se usan ni salen en
    # Administración. Se quedan en la base para no borrar columnas.
    grafica_por_link = models.BooleanField(default=False, editable=False)
    direccion_plataforma = models.CharField(max_length=200, blank=True, editable=False)

    # --- Gráfica (imagen): necesita una aplicación interna de DingTalk que suba la imagen
    incluir_grafica = models.BooleanField(
        "mandar también la gráfica (imagen)", default=False,
        help_text="Fallas principales y piezas por línea del día. Necesita los datos de la aplicación interna de abajo.")
    app_key = models.CharField("Client ID (AppKey) de la app interna", max_length=100, blank=True)
    app_secret = models.CharField(
        "Client Secret (AppSecret)", max_length=200, blank=True,
        help_text="No se vuelve a mostrar: para cambiarlo escribe el nuevo; vacío = se queda el que ya estaba.")
    robot_code = models.CharField(
        "RobotCode", max_length=100, blank=True,
        help_text="El del robot de la app. Vacío = el mismo Client ID (normalmente es igual).")
    conversacion_id = models.CharField(
        "ID del grupo (openConversationId)", max_length=200, blank=True,
        help_text="Déjalo vacío: la gráfica va dentro del mensaje. Solo si DingTalk no la muestra así, pon aquí el "
                  "ID del grupo y la gráfica la manda el robot de la app (debe estar agregado al grupo).")

    # --- Cuándo
    dias = models.CharField("días", max_length=7, default="0123456")
    primer_envio = models.PositiveSmallIntegerField(
        "primer envío del día", default=0, choices=HORAS,
        help_text="Cada envío trae la hora que acaba de terminar: el de las 08:00 trae de 07:00 a 08:00.")
    ultimo_envio = models.PositiveSmallIntegerField(
        "último envío del día", default=23, choices=HORAS,
        help_text="Si es menor que el primero, el horario cruza la medianoche (por ejemplo de 07:00 a 02:00).")
    minuto = models.PositiveSmallIntegerField(
        "minuto de envío de Desensamble", default=0, validators=[Max(50)],
        help_text="0 = en punto. Pon 5 o 10 si quieres dar unos minutos para que terminen de capturar la hora.")
    inicio_del_dia = models.PositiveSmallIntegerField(
        "el acumulado «Hoy» empieza a las", default=0, choices=HORAS,
        help_text="Desde qué hora se suman los totales del día. Por ejemplo 07:00 si el día de producción empieza "
                  "con el primer turno.")
    solo_con_movimiento = models.BooleanField(
        "no enviar si en la hora no hubo movimiento", default=False,
        help_text="Si lo marcas, las horas sin folios nuevos, validados, cerrados ni cancelados no mandan mensaje.")

    actualizado = models.DateTimeField("última modificación", auto_now=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "robot de DingTalk"
        verbose_name_plural = "robots de DingTalk"

    def __str__(self):
        return self.nombre

    def clean(self):
        url = (self.webhook or "").strip()
        partes = urlparse(url)
        if url and (partes.scheme != "https" or not partes.hostname or not partes.hostname.endswith("dingtalk.com")
                    or "access_token=" not in partes.query):
            raise ValidationError({"webhook": f"Debe ser la Webhook URL de DingTalk: https://{DOMINIO}/robot/send?"
                                              "access_token=… (cópiala completa)."})
        self.webhook = url
        self.secreto = (self.secreto or "").strip()
        if self.secreto and not self.secreto.startswith("SEC"):
            raise ValidationError({"secreto": "El secreto de «Additional Signature» empieza con SEC."})
        self.app_key, self.robot_code = (self.app_key or "").strip(), (self.robot_code or "").strip()
        self.conversacion_id = (self.conversacion_id or "").strip()
        if self.incluir_grafica and not (self.app_key and self.app_secret):
            raise ValidationError({"app_key": "Para mandar la gráfica hacen falta el Client ID y el Client Secret de "
                                              "la aplicación interna (te los da TI)."})
        self.dias = "".join(sorted(set(self.dias or "")))
        if not self.dias:
            raise ValidationError({"dias": "Elige al menos un día."})

    @property
    def reportes(self) -> list[str]:
        return [clave for clave, _ in REPORTES if getattr(self, f"reporte_{clave}")]

    def minuto_de(self, reporte: str) -> int:
        return self.minuto_horaxhora if reporte == "horaxhora" else self.minuto

    def toca(self, momento: datetime) -> bool:
        """¿Ese envío (hora local) cae en los días y el horario de este robot?"""
        if str(momento.weekday()) not in self.dias:
            return False
        h, a, b = momento.hour, self.primer_envio, self.ultimo_envio
        return a <= h <= b if a <= b else (h >= a or h <= b)

    def describir_horario(self) -> str:
        dias = ", ".join(n for c, n in DIAS if c in self.dias) if self.dias != "0123456" else "todos los días"
        return (f"{dias}, cada hora de {self.primer_envio:02d}:{self.minuto:02d} a "
                f"{self.ultimo_envio:02d}:{self.minuto:02d}")


class EnvioDingTalk(models.Model):
    """Cada mensaje: sirve de historial y para no mandar dos veces la misma hora (aunque se reinicie la PC)."""

    robot = models.ForeignKey(RobotDingTalk, on_delete=models.CASCADE, related_name="envios")
    reporte = models.CharField(max_length=20)
    programado = models.DateTimeField("hora del envío")
    intentos = models.PositiveSmallIntegerField(default=0)
    ultimo_intento = models.DateTimeField("último intento", null=True, blank=True)
    ok = models.BooleanField("llegó", default=False)
    respuesta = models.CharField(max_length=400, blank=True)
    texto = models.TextField("mensaje", blank=True)

    class Meta:
        ordering = ["-programado", "-id"]
        verbose_name = "mensaje enviado"
        verbose_name_plural = "mensajes enviados (historial)"
        constraints = [models.UniqueConstraint(fields=["robot", "reporte", "programado"], name="un_envio_por_hora")]

    def __str__(self):
        from django.utils import timezone
        return f"{self.robot} · {self.reporte} · {timezone.localtime(self.programado):%d/%m %H:%M}"
