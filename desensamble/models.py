"""Desensamble: folios que siguen cada lote desde la validación hasta el resultado de Desensamble.

Los modelos de este servicio son las variantes con su lista de componentes (BOM); las líneas son las
del catálogo común de la plataforma.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum

class Modelo(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "modelo (BOM)"
        verbose_name_plural = "modelos (BOM)"

    def __str__(self):
        return self.nombre


class Componente(models.Model):
    modelo = models.ForeignKey(Modelo, on_delete=models.CASCADE, related_name="componentes")
    nombre = models.CharField(max_length=120)
    no_parte = models.CharField("no. de parte", max_length=60, blank=True)
    orden = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["modelo", "orden", "id"]

    def __str__(self):
        return f"{self.nombre} ({self.no_parte})"


class Falla(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    orden = models.PositiveIntegerField(default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre


class Folio(models.Model):
    class Tipo(models.TextChoices):
        COMPLETA = "COMPLETA", "Válvula completa"
        RAW = "RAW", "Raw (piezas sueltas)"

    class Turno(models.TextChoices):
        DIA = "DIA", "Día"
        NOCHE = "NOCHE", "Noche"

    class Etapa(models.TextChoices):
        # La etapa es lo que el folio está esperando. Validación 1 ocurre al crearlo.
        VALIDACION2 = "V2", "Validación 2"
        DESENSAMBLE = "DES", "Desensamble"
        FINAL = "FIN", "Final"
        CANCELADO = "CAN", "Cancelado"

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    linea = models.ForeignKey("catalogo.Linea", on_delete=models.PROTECT, verbose_name="línea")
    fecha = models.DateField("fecha de producción")
    turno = models.CharField(max_length=6, choices=Turno.choices)
    modelo = models.ForeignKey("Modelo", on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField("cantidad total")
    etapa = models.CharField(max_length=3, choices=Etapa.choices, default=Etapa.VALIDACION2, db_index=True)

    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="folios_creados")
    creado_en = models.DateTimeField(auto_now_add=True)
    obs_v1 = models.TextField("observaciones del auditor", blank=True)

    validado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="folios_validados")
    validado_en = models.DateTimeField(null=True, blank=True)
    obs_v2 = models.TextField("observaciones de calidad", blank=True)

    cerrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="folios_cerrados")
    cerrado_en = models.DateTimeField(null=True, blank=True)
    obs_des = models.TextField("observaciones de desensamble", blank=True)

    cancelado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="folios_cancelados")
    cancelado_en = models.DateTimeField(null=True, blank=True)
    motivo_cancelacion = models.TextField(blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.numero

    @property
    def numero(self) -> str:
        return f"{self.pk:05d}" if self.pk else "—"

    @property
    def es_raw(self) -> bool:
        return self.tipo == self.Tipo.RAW

    def plan(self) -> dict:
        """Piezas que Calidad marcó para scrap y para recuperar.

        Válvula completa: por las fallas. Raw: por la disposición de cada componente (las fallas de un raw son
        su plan de retrabajo, pero no se suman aquí para no contar dos veces las mismas piezas).
        """
        if not self.es_raw:
            return self.plan_fallas()
        tot = {"SCRAP": 0, "RECUPERAR": 0}
        for c in self.componentes.all():
            if c.disposicion in tot:
                tot[c.disposicion] += c.cantidad
        return {"scrap": tot["SCRAP"], "recuperar": tot["RECUPERAR"]}

    def plan_fallas(self) -> dict:
        """Veredicto de las fallas (plan de retrabajo), en válvula completa y en raw."""
        tot = {"SCRAP": 0, "RECUPERAR": 0}
        for f in self.fallas.all():
            if f.estatus in tot:
                tot[f.estatus] += f.cantidad
        return {"scrap": tot["SCRAP"], "recuperar": tot["RECUPERAR"]}

    def resultado(self) -> dict:
        """Componentes que Desensamble mandó a scrap y a recuperación."""
        r = self.componentes.aggregate(s=Sum("scrap"), r=Sum("recuperadas"), c=Sum("cantidad"))
        return {"scrap": r["s"] or 0, "recuperadas": r["r"] or 0, "componentes": r["c"] or 0}

    def pasos(self) -> list[dict]:
        """Los cuatro bloques del proceso, con su estado: hecho, actual o pendiente."""
        E = self.Etapa
        orden = [E.VALIDACION2, E.DESENSAMBLE, E.FINAL]
        if self.etapa == E.CANCELADO:
            # se quedó donde iba cuando lo cancelaron
            i = 2 if self.cerrado_en else 1 if self.validado_en else 0
        else:
            i = orden.index(self.etapa)
        datos = [
            ("Validación 1", "Auditor", self.creado_por, self.creado_en),
            ("Validación 2", "Ing. de Calidad", self.validado_por, self.validado_en),
            ("Desensamble", "Desensamble", self.cerrado_por, self.cerrado_en),
            ("Final", "Datos finales", None, self.cerrado_en),
        ]
        pasos = []
        for n, (nombre, quien, usuario, cuando) in enumerate(datos):
            if self.etapa == E.FINAL or n <= i:
                estado = "hecho"
            elif n == i + 1:
                estado = "cancelado" if self.etapa == E.CANCELADO else "actual"
            else:
                estado = "pendiente"
            pasos.append({"n": n + 1, "nombre": nombre, "quien": quien, "estado": estado,
                          "usuario": usuario if estado == "hecho" else None,
                          "cuando": cuando if estado == "hecho" else None})
        return pasos


class _ConOperacion(models.Model):
    """Renglón de un folio con la operación (de la línea del folio) donde salió esa falla o esa pieza.
    Vacía solo en renglones de antes de que existiera el campo (y en los componentes de válvula completa)."""
    operacion = models.ForeignKey("catalogo.Operacion", on_delete=models.PROTECT, null=True, blank=True,
                                  verbose_name="operación")

    class Meta:
        abstract = True

    def clean(self):
        # Cada línea tiene sus operaciones: no se vale una de otra línea (p. ej. desde Administración)
        if self.operacion_id and self.folio_id and self.operacion.linea_id != self.folio.linea_id:
            raise ValidationError({"operacion": f"La operación «{self.operacion}» no es de la línea {self.folio.linea}."})


class FolioFalla(_ConOperacion):
    class Estatus(models.TextChoices):
        SCRAP = "SCRAP", "Scrap"
        RECUPERAR = "RECUPERAR", "Recuperar"

    folio = models.ForeignKey(Folio, on_delete=models.CASCADE, related_name="fallas")
    falla = models.ForeignKey("Falla", on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField()
    estatus = models.CharField(max_length=10, choices=Estatus.choices)

    class Meta:
        ordering = ["id"]


class FolioComponente(_ConOperacion):
    folio = models.ForeignKey(Folio, on_delete=models.CASCADE, related_name="componentes")
    # PROTECT: un componente que ya está en un folio no se borra del catálogo (se desactiva), así el folio
    # nunca pierde la liga y Calidad puede seguir corrigiéndolo.
    componente = models.ForeignKey("Componente", on_delete=models.PROTECT, null=True, blank=True)
    # Nombre y número de parte se copian: si el catálogo cambia después, el folio conserva lo que se capturó.
    nombre = models.CharField(max_length=120)
    no_parte = models.CharField(max_length=60, blank=True)
    cantidad = models.PositiveIntegerField()
    # Solo en raw: qué decidió Calidad para esas piezas (en válvula completa lo dicen las fallas).
    disposicion = models.CharField("disposición", max_length=10, choices=FolioFalla.Estatus.choices, blank=True)
    scrap = models.PositiveIntegerField(null=True, blank=True)
    recuperadas = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["id"]


# ---- Para la Administración por sistema (no cambian la base: son otra vista de las mismas tablas)
from catalogo.models import Linea  # noqa: E402
from cuentas.models import Usuario  # noqa: E402


class LineaDesensamble(Linea):
    """Las líneas vistas desde Desensamble: sus operaciones (de la hoja OPERACIONES)."""

    class Meta:
        proxy = True
        verbose_name = "línea (operaciones)"
        verbose_name_plural = "líneas (operaciones)"


class UsuarioDesensamble(Usuario):
    """Las personas con acceso a Desensamble."""

    class Meta:
        proxy = True
        verbose_name = "usuario de Desensamble"
        verbose_name_plural = "usuarios de Desensamble"
