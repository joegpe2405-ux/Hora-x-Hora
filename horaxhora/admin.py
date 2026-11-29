from django.contrib import admin
from django.db.models import Count, Sum

from catalogo.admin import LineaDeUnSistemaAdmin
from catalogo.models import Linea
from cuentas.admin import UsuariosDeUnServicioAdmin

from .models import (
    Bitacora, BloquePlantilla, CategoriaParo, HojaTurno, LineaHxH, Modelo, ObjetivoOEE, PlantillaTurno,
    RegistroHora, TipoDefecto, UsuarioHxH,
)


class TipoDefectoInline(admin.TabularInline):
    model = TipoDefecto
    extra = 0
    verbose_name_plural = "Tipos de defecto (Hora x Hora)"


@admin.register(LineaHxH)
class LineaHxHAdmin(LineaDeUnSistemaAdmin):
    """Lo que Hora x Hora usa de cada línea. Las líneas se dan de alta en General: plantas y líneas."""
    list_display = ("codigo", "planta", "en_horaxhora", "centro_trabajo", "meta_hora", "meta_45", "meta_30",
                    "ritmo_att_seg", "activa")
    list_editable = ("en_horaxhora",)
    list_filter = ("planta", "en_horaxhora", "activa")
    fields = ("codigo", "planta", "activa", "en_horaxhora", "centro_trabajo", "meta_hora", "meta_45", "meta_30",
              "ritmo_att_seg")
    inlines = [TipoDefectoInline]

    def save_model(self, request, obj, form, change):
        antes = Linea.objects.get(pk=obj.pk) if change else None
        super().save_model(request, obj, form, change)
        if antes:
            from .generacion import actualizar_metas_pendientes
            n = actualizar_metas_pendientes(obj, antes)
            if n:
                self.message_user(request, f"Se aplicó la meta nueva a {n} hora(s) pendientes de las hojas ya generadas.")


@admin.register(UsuarioHxH)
class UsuariosHxHAdmin(UsuariosDeUnServicioAdmin):
    servicio = "horaxhora"
    con_lineas = True  # las líneas que captura cada líder


@admin.register(Modelo)
class ModeloAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activo")
    filter_horizontal = ("lineas",)


@admin.register(CategoriaParo)
class CategoriaParoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "orden", "activa")


class BloqueInline(admin.TabularInline):
    model = BloquePlantilla
    extra = 0


@admin.register(PlantillaTurno)
class PlantillaTurnoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "planta", "linea", "numero")
    list_filter = ("planta",)
    inlines = [BloqueInline]


@admin.register(ObjetivoOEE)
class ObjetivoOEEAdmin(admin.ModelAdmin):
    list_display = ("anio", "mes", "planta", "linea", "porcentaje")
    list_filter = ("planta",)


class RegistroInline(admin.TabularInline):
    """Solo lectura: las correcciones se hacen desde Captura para que queden en la bitácora."""
    model = RegistroHora
    extra = 0
    can_delete = False
    fields = ("hora_inicio", "hora_fin", "minutos", "meta", "modelo", "real", "problema", "capturado_por")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(HojaTurno)
class HojaTurnoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "linea", "turno", "modelo", "estado")
    list_filter = ("linea", "turno", "estado")
    date_hierarchy = "fecha"
    readonly_fields = ("confirmada_lider_por", "confirmada_lider_en", "confirmada_gerente_por", "confirmada_gerente_en")
    inlines = [RegistroInline]

    # Auditoría: una hoja con algo capturado o ya cerrada no se borra (hay que poder mostrarla años después).
    # Solo se pueden borrar hojas vacías, por ejemplo las de una línea que no trabajó.
    def has_delete_permission(self, request, obj=None):
        if obj is not None and tiene_datos(obj):
            return False
        return super().has_delete_permission(request, obj)

    actions = ["borrar_de_prueba"]

    def get_actions(self, request):
        acciones = super().get_actions(request)
        acciones.pop("delete_selected", None)  # el borrado normal se saltaría la regla de arriba
        return acciones

    def has_borrar_prueba_permission(self, request):
        return getattr(request.user, "es_admin", False)

    @admin.action(description="Borrar hojas de prueba (con sus capturas y su archivo de auditoría)",
                  permissions=["borrar_prueba"])
    def borrar_de_prueba(self, request, queryset):
        """Para las hojas que se hicieron de prueba: pide confirmación y un motivo, y deja constancia."""
        from django.contrib.admin import helpers
        from django.template.response import TemplateResponse

        from .archivo import quitar_de_prueba

        motivo = request.POST.get("motivo", "").strip()
        if request.POST.get("confirmar") == "si" and motivo:
            n = quitar_de_prueba(queryset, request.user, motivo)
            self.message_user(request, f"Se borraron {n} hojas de prueba. Queda constancia en Acciones recientes "
                                       f"y en hojas-borradas.txt del archivo de auditoría.")
            return None
        hojas = queryset.select_related("linea", "modelo").annotate(
            real_total=Sum("registros__real"), horas=Count("registros__real")).order_by("fecha", "linea__codigo",
                                                                                         "turno")
        return TemplateResponse(request, "admin/horaxhora/hojaturno/borrar_prueba.html", {
            **self.admin_site.each_context(request), "title": "Borrar hojas de prueba", "hojas": hojas,
            "confirmadas": [h for h in hojas if h.estado == HojaTurno.Estado.CONFIRMADA_GERENTE],
            "falta_motivo": request.POST.get("confirmar") == "si" and not motivo, "motivo": motivo,
            "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME, "opts": self.model._meta,
        })

    def save_model(self, request, obj, form, change):
        """Lo que se cambia aquí también queda en la bitácora de la hoja."""
        antes = HojaTurno.objects.get(pk=obj.pk) if change else None
        super().save_model(request, obj, form, change)
        if antes:
            for campo in form.changed_data:
                Bitacora.objects.create(
                    usuario=request.user, hoja=obj, campo=campo,
                    valor_anterior=_texto(getattr(antes, campo)), valor_nuevo=_texto(getattr(obj, campo)),
                )


def tiene_datos(hoja: HojaTurno) -> bool:
    return hoja.estado != HojaTurno.Estado.ABIERTA or hoja.registros.filter(real__isnull=False).exists()


def _texto(valor) -> str:
    return "" if valor is None else str(valor)


@admin.register(Bitacora)
class BitacoraAdmin(admin.ModelAdmin):
    list_display = ("en", "usuario", "hoja", "registro", "campo", "valor_anterior", "valor_nuevo")
    list_filter = ("usuario",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
