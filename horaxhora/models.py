"""Hora x Hora: captura de producción por hora, hojas de turno y sus catálogos propios."""
from datetime import datetime, timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from catalogo.models import Linea, Planta


class Modelo(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    activo = models.BooleanField(default=True)
    lineas = models.ManyToManyField(Linea, blank=True, related_name="modelos")

    class Meta:
        ordering = ["nombre"]
        verbose_name = "modelo"

    def __str__(self):
        return self.nombre


class TipoDefecto(models.Model):
    linea = models.ForeignKey(Linea, on_delete=models.CASCADE, related_name="tipos_defecto")
    nombre = models.CharField(max_length=60)
    orden = models.PositiveSmallIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["linea", "orden"]
        unique_together = [("linea", "nombre")]
        verbose_name = "tipo de defecto"
        verbose_name_plural = "tipos de defecto"

    def __str__(self):
        return self.nombre


class CategoriaParo(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    orden = models.PositiveSmallIntegerField(default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden"]
        verbose_name = "categoría de paro"
        verbose_name_plural = "categorías de paro"

    def __str__(self):
        return self.nombre


class PlantillaTurno(models.Model):
    planta = models.ForeignKey(
        Planta, on_delete=models.CASCADE, null=True, blank=True,
        help_text="Para la plantilla general: la planta a la que aplica.",
    )
    linea = models.ForeignKey(
        Linea, on_delete=models.CASCADE, null=True, blank=True,
        help_text="Vacío = plantilla general para todas las líneas de la planta.",
    )
    numero = models.PositiveSmallIntegerField(choices=[(1, "Turno 1"), (2, "Turno 2")])
    nombre = models.CharField(max_length=60)

    class Meta:
        ordering = ["planta__orden", "linea__codigo", "numero"]
        verbose_name = "plantilla de turno"
        verbose_name_plural = "plantillas de turno"

    def __str__(self):
        return f"{self.nombre} ({self.linea or f'general {self.planta or ''}'.strip()})"


class BloquePlantilla(models.Model):
    plantilla = models.ForeignKey(PlantillaTurno, on_delete=models.CASCADE, related_name="bloques")
    orden = models.PositiveSmallIntegerField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    minutos = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(60)])
    meta_manual = models.PositiveIntegerField(
        null=True, blank=True, help_text="Vacío = se calcula con la meta por hora de la línea.",
    )

    class Meta:
        ordering = ["plantilla", "orden"]
        verbose_name = "bloque"

    def __str__(self):
        return f"{self.hora_inicio:%H:%M}–{self.hora_fin:%H:%M}"


class ObjetivoOEE(models.Model):
    anio = models.PositiveSmallIntegerField("año")
    mes = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(12)])
    planta = models.ForeignKey(
        Planta, on_delete=models.CASCADE, null=True, blank=True,
        help_text="Vacío (y línea vacía) = objetivo de toda la empresa.",
    )
    linea = models.ForeignKey(
        Linea, on_delete=models.CASCADE, null=True, blank=True,
        help_text="Vacío = aplica a toda la planta (o a toda la empresa si la planta también va vacía).",
    )
    porcentaje = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ["-anio", "-mes"]
        # Un objetivo por mes y nivel. Son condicionales porque SQLite trata los vacíos (NULL) como distintos.
        constraints = [
            models.UniqueConstraint(
                fields=["anio", "mes", "linea"], condition=models.Q(linea__isnull=False),
                name="objetivo_unico_por_linea",
                violation_error_message="Ya hay un objetivo de esa línea para ese mes.",
            ),
            models.UniqueConstraint(
                fields=["anio", "mes", "planta"], condition=models.Q(linea__isnull=True, planta__isnull=False),
                name="objetivo_unico_por_planta",
                violation_error_message="Ya hay un objetivo de esa planta para ese mes.",
            ),
            models.UniqueConstraint(
                fields=["anio", "mes"], condition=models.Q(linea__isnull=True, planta__isnull=True),
                name="objetivo_unico_de_empresa",
                violation_error_message="Ya hay un objetivo de toda la empresa para ese mes.",
            ),
        ]
        verbose_name = "objetivo de OEE"
        verbose_name_plural = "objetivos de OEE"

    def clean(self):
        self._planta_de_la_linea()

    def save(self, *args, **kwargs):
        self._planta_de_la_linea()
        super().save(*args, **kwargs)

    def _planta_de_la_linea(self):
        """Un objetivo de línea siempre pertenece a la planta de esa línea."""
        if self.linea_id:
            self.planta_id = Linea.objects.values_list("planta_id", flat=True).get(pk=self.linea_id)

    def __str__(self):
        return f"{self.mes:02d}/{self.anio} {self.linea or self.planta or 'empresa'}: {self.porcentaje}%"


class HojaTurno(models.Model):
    class Estado(models.TextChoices):
        ABIERTA = "abierta", "Abierta"
        CONFIRMADA_LIDER = "confirmada_lider", "Confirmada por líder"
        CONFIRMADA_GERENTE = "confirmada_gerente", "Confirmada por gerente"
        SIN_PRODUCCION = "sin_produccion", "Sin producción"

    linea = models.ForeignKey(Linea, on_delete=models.PROTECT, related_name="hojas")
    fecha = models.DateField("fecha de producción")
    turno = models.PositiveSmallIntegerField(choices=[(1, "Turno 1"), (2, "Turno 2")])
    modelo = models.ForeignKey(Modelo, on_delete=models.PROTECT, null=True, blank=True)
    supervisor = models.CharField(max_length=100, blank=True)
    num_personas = models.PositiveSmallIntegerField("número de personas", null=True, blank=True)
    centro_trabajo = models.CharField("centro de trabajo", max_length=100, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ABIERTA)
    confirmada_lider_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    confirmada_lider_en = models.DateTimeField(null=True, blank=True)
    confirmada_gerente_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    confirmada_gerente_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha", "linea__codigo", "turno"]
        unique_together = [("linea", "fecha", "turno")]
        verbose_name = "hoja de turno"
        verbose_name_plural = "hojas de turno"

    def __str__(self):
        return f"{self.linea} {self.fecha:%d/%m/%Y} T{self.turno}"


class RegistroHora(models.Model):
    hoja = models.ForeignKey(HojaTurno, on_delete=models.CASCADE, related_name="registros")
    orden = models.PositiveSmallIntegerField()
    dia_offset = models.PositiveSmallIntegerField(
        default=0, help_text="1 si el bloque inicia al día siguiente de la fecha de producción."
    )
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    minutos = models.PositiveSmallIntegerField()
    meta = models.PositiveIntegerField()
    modelo = models.ForeignKey(Modelo, on_delete=models.PROTECT, null=True, blank=True)
    real = models.PositiveIntegerField(null=True, blank=True)
    problema = models.TextField(blank=True)
    capturado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    capturado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["hoja", "orden"]
        unique_together = [("hoja", "orden")]
        verbose_name = "registro por hora"
        verbose_name_plural = "registros por hora"

    def __str__(self):
        return f"{self.hora_inicio:%H:%M}–{self.hora_fin:%H:%M}"

    @property
    def inicio_dt(self) -> datetime:
        dia = self.hoja.fecha + timedelta(days=self.dia_offset)
        return timezone.make_aware(datetime.combine(dia, self.hora_inicio))

    @property
    def fin_dt(self) -> datetime:
        inicio = datetime.combine(self.hoja.fecha + timedelta(days=self.dia_offset), self.hora_inicio)
        fin = datetime.combine(inicio.date(), self.hora_fin)
        if fin <= inicio:
            fin += timedelta(days=1)
        return timezone.make_aware(fin)

    @property
    def capturado(self) -> bool:
        return self.real is not None


class DefectoHora(models.Model):
    registro = models.ForeignKey(RegistroHora, on_delete=models.CASCADE, related_name="defectos")
    tipo = models.ForeignKey(TipoDefecto, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("registro", "tipo")]


class ParoHora(models.Model):
    registro = models.ForeignKey(RegistroHora, on_delete=models.CASCADE, related_name="paros")
    categoria = models.ForeignKey(CategoriaParo, on_delete=models.PROTECT)
    minutos = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("registro", "categoria")]


class Bitacora(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    en = models.DateTimeField(auto_now_add=True)
    hoja = models.ForeignKey(HojaTurno, on_delete=models.CASCADE, related_name="bitacora")
    registro = models.ForeignKey(RegistroHora, on_delete=models.CASCADE, null=True, blank=True)
    campo = models.CharField(max_length=100)
    valor_anterior = models.TextField(blank=True)
    valor_nuevo = models.TextField(blank=True)

    class Meta:
        ordering = ["-en"]
        verbose_name = "cambio"
        verbose_name_plural = "bitácora de cambios"


# ---- Para la Administración por sistema (no cambian la base: son otra vista de las mismas tablas)
from cuentas.models import Usuario  # noqa: E402


class LineaHxH(Linea):
    """Las líneas vistas desde Hora x Hora: centro de trabajo, metas y tipos de defecto."""

    class Meta:
        proxy = True
        verbose_name = "línea (metas y defectos)"
        verbose_name_plural = "líneas (metas y defectos)"


class UsuarioHxH(Usuario):
    """Las personas con acceso a Hora x Hora (líderes y gerentes)."""

    class Meta:
        proxy = True
        verbose_name = "usuario de Hora x Hora"
        verbose_name_plural = "usuarios de Hora x Hora"
