"""Digitalizar Documentos: fotos de hojas físicas que se guardan como PDF en la carpeta compartida de la red."""
from django.conf import settings
from django.db import models

TURNOS = [(1, "Turno 1"), (2, "Turno 2")]


class TipoDocumento(models.Model):
    """Respuestas de «¿Qué tipo de documento es?». Se cambian en Administración."""
    nombre = models.CharField(max_length=60, unique=True,
                              help_text="Como se ve en la lista. También es el nombre de su carpeta en la red.")
    activo = models.BooleanField(default=True, help_text="Quítale la palomita para que ya no salga en la lista "
                                                         "(los documentos que ya se subieron se conservan).")
    orden = models.PositiveSmallIntegerField(default=0, help_text="Orden en la lista (menor = arriba).")

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name = "tipo de documento"
        verbose_name_plural = "tipos de documento"

    def __str__(self):
        return self.nombre


class Ajustes(models.Model):
    """Un solo renglón: a qué carpeta de la red se mandan los documentos."""
    carpeta_red = models.CharField(
        "carpeta de la red", max_length=300, blank=True,
        help_text=r"Ruta completa de la carpeta compartida, como sale en el Explorador de Windows. "
                  r"Ej. \\SERVIDOR\Calidad\Documentos digitalizados. Mejor así que con letra (Z:\…). "
                  "Vacía = los documentos se quedan en esta PC hasta que la pongas.",
    )

    class Meta:
        verbose_name = "carpeta de la red"
        verbose_name_plural = "carpeta de la red"

    def __str__(self):
        return self.carpeta_red or "(sin carpeta de red)"

    def save(self, *args, **kwargs):
        self.pk = 1  # siempre el mismo renglón
        super().save(*args, **kwargs)

    @classmethod
    def cargar(cls) -> "Ajustes":
        return cls.objects.get_or_create(pk=1)[0]


class Documento(models.Model):
    """Registro de cada documento digitalizado: qué es, quién lo subió y dónde quedó el PDF."""
    tipo = models.ForeignKey(TipoDocumento, on_delete=models.PROTECT, related_name="documentos")
    fecha = models.DateField("fecha del documento")
    linea = models.ForeignKey("catalogo.Linea", on_delete=models.PROTECT, related_name="documentos",
                              verbose_name="línea")
    turno = models.PositiveSmallIntegerField(choices=TURNOS)
    paginas = models.PositiveSmallIntegerField("hojas", default=1)
    tamano = models.PositiveIntegerField("tamaño (bytes)", default=0)
    archivo = models.CharField(max_length=400, help_text="Ruta del PDF dentro de la carpeta de la red.")
    en_red = models.BooleanField("ya está en la red", default=False,
                                 help_text="No = está guardado en esta PC esperando a que la red responda.")
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                   related_name="documentos_subidos")
    subido = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-subido"]
        verbose_name = "documento digitalizado"
        verbose_name_plural = "documentos digitalizados"

    def __str__(self):
        return f"{self.tipo} · {self.linea} · {self.fecha:%d/%m/%Y} · T{self.turno}"


# ---- Para la Administración por sistema (no cambian la base: son otra vista de las mismas tablas)
from cuentas.models import Usuario  # noqa: E402


class UsuarioDocumentos(Usuario):
    """Las personas con acceso a Digitalizar Documentos."""

    class Meta:
        proxy = True
        verbose_name = "usuario de Digitalizar Documentos"
        verbose_name_plural = "usuarios de Digitalizar Documentos"
