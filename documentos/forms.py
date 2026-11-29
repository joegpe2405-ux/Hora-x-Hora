from django import forms
from django.utils import timezone

from catalogo.models import Linea

from .models import TURNOS, Documento, TipoDocumento

MAX_HOJAS = 30
MAX_FOTO = 8 * 1024 * 1024  # por hoja; ya reducidas en el celular pesan ~200 KB


class LineaPorPlanta(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.codigo


class DocumentoForm(forms.ModelForm):
    tipo = forms.ModelChoiceField(TipoDocumento.objects.filter(activo=True), label="¿Qué tipo de documento es?",
                                  empty_label="Elige…")
    fecha = forms.DateField(label="Fecha del documento", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    linea = LineaPorPlanta(Linea.objects.filter(activa=True, planta__activa=True).select_related("planta"),
                           label="Línea del documento", empty_label="Elige…")
    turno = forms.TypedChoiceField(label="Turno del documento", coerce=int,
                                   choices=[("", "Elige…")] + TURNOS)

    class Meta:
        model = Documento
        fields = ["tipo", "fecha", "linea", "turno"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].initial = timezone.localdate()
        self.fields["fecha"].widget.attrs["max"] = timezone.localdate().isoformat()

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser después de hoy.")
        return fecha

    def lineas_por_planta(self):
        """Para la lista agrupada por planta."""
        grupos = {}
        for linea in self.fields["linea"].queryset:
            grupos.setdefault(linea.planta.nombre, []).append(linea)
        return grupos.items()
