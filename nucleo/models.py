"""Ajustes de la plataforma que se cambian desde Administración (sin tocar el código)."""
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator as Max
from django.core.validators import MinValueValidator as Min
from django.db import DatabaseError, models

CLAVE_CACHE = "plataforma-ajustes"


class Ajustes(models.Model):
    """Un solo renglón (pk=1). Cada valor trae el que tenía el programa, así que nada cambia hasta que se edite."""

    # --- General
    nombre_plataforma = models.CharField(
        "nombre de la plataforma", max_length=80, blank=True,
        help_text="Sale arriba en todas las pantallas y en el inicio. Vacío = «Plataforma de Planta».")
    # --- Seguridad del PIN
    pin_intentos = models.PositiveSmallIntegerField(
        "intentos de PIN antes de bloquear", default=5, validators=[Min(3), Max(20)],
        help_text="Después de estos intentos equivocados seguidos, el usuario espera un momento.")
    pin_bloqueo_min = models.PositiveSmallIntegerField(
        "minutos de espera tras el bloqueo", default=1, validators=[Min(1), Max(60)])
    # --- Hora x Hora
    hxh_sesion_lider_min = models.PositiveSmallIntegerField(
        "minutos que dura la sesión del líder", default=10, validators=[Min(2), Max(240)],
        help_text="Solo para quien es únicamente líder de línea (PC compartida de captura).")
    hxh_inactividad_min = models.PositiveSmallIntegerField(
        "minutos sin uso para cerrar la pantalla de captura", default=2, validators=[Min(1), Max(60)])
    hxh_cerrar_al_guardar = models.BooleanField(
        "cerrar la sesión del líder al guardar cada hora", default=True,
        help_text="Recomendado en la PC compartida. Si lo quitas, el líder sigue dentro hasta salir o hasta el tiempo de arriba.")
    hxh_gracia_min = models.PositiveSmallIntegerField(
        "minutos de gracia al empezar cada hora", default=20, validators=[Max(59)],
        help_text="Durante estos minutos de una hora nueva, Captura abre la hora que acaba de terminar.")
    hxh_objetivo_oee = models.DecimalField(
        "objetivo de OEE por omisión (%)", max_digits=5, decimal_places=2, default=Decimal("68"),
        validators=[Min(1), Max(100)],
        help_text="Se usa cuando no hay un objetivo capturado en Hora x Hora → Objetivos de OEE.")
    # --- Respaldos
    respaldos_dias = models.PositiveSmallIntegerField(
        "días que se guardan los respaldos diarios", default=30, validators=[Min(7), Max(365)])
    respaldos_meses = models.PositiveSmallIntegerField(
        "meses que se guardan los respaldos mensuales", default=24, validators=[Min(24), Max(120)],
        help_text="Mínimo 24: las auditorías de cliente piden hasta 2 años.")
    respaldos_horas = models.PositiveSmallIntegerField(
        "horas que se guardan los respaldos de cada hora", default=48, validators=[Min(12), Max(336)],
        help_text="Mientras la plataforma está abierta, saca un respaldo cada hora en que hubo capturas.")
    respaldos_carpeta_red = models.CharField(
        "carpeta de la red para una segunda copia", max_length=255, blank=True,
        help_text="Por ejemplo \\\\servidor\\calidad\\Respaldos Plataforma. Cada respaldo se copia también allá, "
                  "por si esta PC se descompone. Vacío = solo en esta PC.")
    # --- Digitalizar Documentos
    docs_max_hojas = models.PositiveSmallIntegerField(
        "máximo de hojas por documento", default=30, validators=[Min(1), Max(60)])

    actualizado = models.DateTimeField("última modificación", auto_now=True)

    class Meta:
        verbose_name = "ajustes de la plataforma"
        verbose_name_plural = "ajustes de la plataforma"

    def __str__(self):
        return "Ajustes de la plataforma"

    def clean(self):
        ruta = (self.respaldos_carpeta_red or "").strip()
        if ruta:
            self.respaldos_carpeta_red = ruta
            try:
                carpeta = Path(ruta)
                carpeta.mkdir(parents=True, exist_ok=True)
                prueba = carpeta / ".prueba-plataforma"
                prueba.write_text("ok", encoding="utf-8")
                prueba.unlink()
            except OSError as e:
                raise ValidationError({"respaldos_carpeta_red": f"Esta PC no puede escribir en esa carpeta ({e}). "
                                                                "Revisa la ruta o los permisos con TI."}) from e
        if self.hxh_inactividad_min and self.hxh_sesion_lider_min \
                and self.hxh_inactividad_min > self.hxh_sesion_lider_min:
            raise ValidationError({"hxh_inactividad_min": "No puede ser mayor que lo que dura la sesión del líder."})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(CLAVE_CACHE)

    @property
    def nombre(self) -> str:
        return self.nombre_plataforma.strip() or settings.PLATAFORMA_NOMBRE

    @classmethod
    def cargar(cls) -> "Ajustes":
        """Los ajustes vigentes (con caché). Si la tabla aún no existe (p. ej. el respaldo que corre antes de
        aplicar la actualización), devuelve los valores de siempre."""
        ajustes = cache.get(CLAVE_CACHE)
        if ajustes is None:
            try:
                ajustes = cls.objects.filter(pk=1).first() or cls(pk=1)
            except DatabaseError:
                return cls(pk=1)
            cache.set(CLAVE_CACHE, ajustes, 60)
        return ajustes


def ajustes() -> Ajustes:
    return Ajustes.cargar()


class Licencia(models.Model):
    """Un solo renglón (pk=1): la licencia activada en esta planta y desde cuándo corre la evaluación.

    Vive en la base de datos para que pase por los respaldos y no se pierda al actualizar el programa.
    La lógica (revisar la firma, vencimientos, qué se permite) está en nucleo/licencia.py.
    """

    texto = models.TextField("licencia", blank=True)
    evaluacion_desde = models.DateField("inicio de la evaluación")
    activada = models.DateTimeField("activada", null=True, blank=True)
    activada_por = models.CharField("activada por", max_length=150, blank=True)

    class Meta:
        verbose_name = "licencia"
        verbose_name_plural = "licencia"

    def __str__(self):
        return "Licencia de la plataforma"
