
import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Ajustes",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "nombre_plataforma",
                    models.CharField(
                        blank=True,
                        help_text="Sale arriba en todas las pantallas y en el inicio. Vacío = «Plataforma de Planta».",
                        max_length=80,
                        verbose_name="nombre de la plataforma",
                    ),
                ),
                (
                    "pin_intentos",
                    models.PositiveSmallIntegerField(
                        default=5,
                        help_text="Después de estos intentos equivocados seguidos, el usuario espera un momento.",
                        validators=[
                            django.core.validators.MinValueValidator(3),
                            django.core.validators.MaxValueValidator(20),
                        ],
                        verbose_name="intentos de PIN antes de bloquear",
                    ),
                ),
                (
                    "pin_bloqueo_min",
                    models.PositiveSmallIntegerField(
                        default=1,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(60),
                        ],
                        verbose_name="minutos de espera tras el bloqueo",
                    ),
                ),
                (
                    "hxh_sesion_lider_min",
                    models.PositiveSmallIntegerField(
                        default=10,
                        help_text="Solo para quien es únicamente líder de línea (PC compartida de captura).",
                        validators=[
                            django.core.validators.MinValueValidator(2),
                            django.core.validators.MaxValueValidator(240),
                        ],
                        verbose_name="minutos que dura la sesión del líder",
                    ),
                ),
                (
                    "hxh_inactividad_min",
                    models.PositiveSmallIntegerField(
                        default=2,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(60),
                        ],
                        verbose_name="minutos sin uso para cerrar la pantalla de captura",
                    ),
                ),
                (
                    "hxh_cerrar_al_guardar",
                    models.BooleanField(
                        default=True,
                        help_text="Recomendado en la PC compartida. Si lo quitas, el líder sigue dentro hasta salir o hasta el tiempo de arriba.",
                        verbose_name="cerrar la sesión del líder al guardar cada hora",
                    ),
                ),
                (
                    "hxh_gracia_min",
                    models.PositiveSmallIntegerField(
                        default=20,
                        help_text="Durante estos minutos de una hora nueva, Captura abre la hora que acaba de terminar.",
                        validators=[django.core.validators.MaxValueValidator(59)],
                        verbose_name="minutos de gracia al empezar cada hora",
                    ),
                ),
                (
                    "hxh_objetivo_oee",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("68"),
                        help_text="Se usa cuando no hay un objetivo capturado en Hora x Hora → Objetivos de OEE.",
                        max_digits=5,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(100),
                        ],
                        verbose_name="objetivo de OEE por omisión (%)",
                    ),
                ),
                (
                    "respaldos_dias",
                    models.PositiveSmallIntegerField(
                        default=30,
                        validators=[
                            django.core.validators.MinValueValidator(7),
                            django.core.validators.MaxValueValidator(365),
                        ],
                        verbose_name="días que se guardan los respaldos diarios",
                    ),
                ),
                (
                    "respaldos_meses",
                    models.PositiveSmallIntegerField(
                        default=24,
                        help_text="Mínimo 24: las auditorías de cliente piden hasta 2 años.",
                        validators=[
                            django.core.validators.MinValueValidator(24),
                            django.core.validators.MaxValueValidator(120),
                        ],
                        verbose_name="meses que se guardan los respaldos mensuales",
                    ),
                ),
                (
                    "docs_max_hojas",
                    models.PositiveSmallIntegerField(
                        default=30,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(60),
                        ],
                        verbose_name="máximo de hojas por documento",
                    ),
                ),
                (
                    "actualizado",
                    models.DateTimeField(
                        auto_now=True, verbose_name="última modificación"
                    ),
                ),
            ],
            options={
                "verbose_name": "ajustes de la plataforma",
                "verbose_name_plural": "ajustes de la plataforma",
            },
        ),
    ]
