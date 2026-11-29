"""Catálogo común a todos los servicios: plantas y líneas."""
from decimal import Decimal

from django.db import models


class Planta(models.Model):
    codigo = models.CharField("código", max_length=10, unique=True, help_text="Ej. P1, P2")
    nombre = models.CharField(max_length=60, help_text="Ej. Planta 1")
    activa = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=0, help_text="Orden en el switch y en los reportes.")

    class Meta:
        ordering = ["orden", "codigo"]
        verbose_name = "planta"

    def __str__(self):
        return self.nombre


class Linea(models.Model):
    planta = models.ForeignKey(Planta, on_delete=models.PROTECT, related_name="lineas")
    codigo = models.CharField(max_length=20, unique=True, help_text="Único entre todas las plantas.")
    nombre = models.CharField(max_length=100, blank=True)
    activa = models.BooleanField(default=True, help_text="Desmárcala y la línea deja de salir en todos los sistemas.")
    # --- En qué sistemas sale (una línea activa puede usarse en uno y no en otro)
    en_horaxhora = models.BooleanField(
        "sale en Hora x Hora", default=True,
        help_text="Captura, tablero, reportes y hojas de turno. Las hojas que ya tiene se conservan.")
    en_desensamble = models.BooleanField(
        "sale en Desensamble", default=True,
        help_text="Lista de líneas al levantar un folio. Los folios que ya la usan se conservan.")
    # --- Datos que usa Hora x Hora
    centro_trabajo = models.CharField(
        "centro de trabajo", max_length=100, blank=True,
        help_text="Código fijo de la línea, como en su hoja física (ej. CT1003). "
                  "Se llena solo en cada hoja. Vacío = el líder lo escribe al capturar.",
    )
    meta_hora = models.PositiveIntegerField("meta por hora (60 min)", default=350)
    meta_45 = models.PositiveIntegerField(
        "meta bloque de 45 min", null=True, blank=True,
        help_text="Como en la tabla de la hoja física. Vacío = se calcula de la meta por hora.",
    )
    meta_30 = models.PositiveIntegerField(
        "meta bloque de 30 min", null=True, blank=True,
        help_text="Como en la tabla de la hoja física. Vacío = se calcula de la meta por hora.",
    )
    ritmo_att_seg = models.DecimalField(
        "ritmo ATT (seg)", max_digits=6, decimal_places=2, default=Decimal("10.5"),
        help_text="Solo informativo; la meta sale de 'meta por hora'.",
    )

    class Meta:
        ordering = ["planta__orden", "codigo"]
        verbose_name = "línea"

    def __str__(self):
        return self.codigo



class Operacion(models.Model):
    """Operaciones de cada línea, tal como vienen en la hoja OPERACIONES de la base de datos de planta.

    Cambian según la línea: en un folio solo se puede elegir una operación de la línea del folio.
    Se cargan con `manage.py cargar_operaciones`; lo que sale de la hoja y ya usa algún folio se desactiva
    (no se borra) para no perder el historial.
    """
    linea = models.ForeignKey(Linea, on_delete=models.PROTECT, related_name="operaciones", verbose_name="línea")
    codigo = models.CharField("operación", max_length=30, help_text="Como en la hoja: OP 2010, 4010, 2130-A…")
    proceso = models.CharField(max_length=60)
    descripcion = models.CharField("descripción", max_length=120, blank=True)
    comentario = models.CharField(max_length=300, blank=True, help_text="Nota de la hoja (se muestra al elegirla).")
    orden = models.PositiveIntegerField(default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["linea__planta__orden", "linea__codigo", "orden", "id"]
        verbose_name = "operación"
        verbose_name_plural = "operaciones"
        constraints = [models.UniqueConstraint(fields=["linea", "codigo"], name="operacion_unica_por_linea")]

    def __str__(self):
        # La descripción de la hoja si la trae (OP 60 - Calibración 0°); si no, operación - proceso
        return self.descripcion or f"{self.codigo} - {self.proceso}"
