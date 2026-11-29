from django.contrib import admin

from catalogo.admin import LineaDeUnSistemaAdmin, OperacionEnLinea
from cuentas.admin import UsuariosDeUnServicioAdmin

from .models import Componente, Falla, Folio, FolioComponente, FolioFalla, LineaDesensamble, Modelo, UsuarioDesensamble


@admin.register(LineaDesensamble)
class LineaDesensambleAdmin(LineaDeUnSistemaAdmin):
    """Las operaciones de cada línea (normalmente se cargan de la hoja OPERACIONES con cargar_operaciones).
    Las líneas se dan de alta en General: plantas y líneas."""
    list_display = ("codigo", "planta", "en_desensamble", "activa", "operaciones_activas")
    list_editable = ("en_desensamble",)
    list_filter = ("planta", "en_desensamble", "activa")
    fields = ("codigo", "planta", "activa", "en_desensamble")
    inlines = [OperacionEnLinea]

    @admin.display(description="operaciones activas")
    def operaciones_activas(self, obj):
        return obj.operaciones.filter(activa=True).count()


@admin.register(UsuarioDesensamble)
class UsuariosDesensambleAdmin(UsuariosDeUnServicioAdmin):
    servicio = "desensamble"


class ComponenteEnLinea(admin.TabularInline):
    """El BOM se carga del Excel (manage.py cargar_bom). Aquí solo para ajustes puntuales.
    Un componente que ya usa algún folio no se puede borrar: desmarca Activo."""
    model = Componente
    extra = 0
    fields = ("orden", "nombre", "no_parte", "activo")


@admin.register(Modelo)
class ModeloAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activo", "piezas")
    list_editable = ("activo",)
    search_fields = ("nombre",)
    inlines = [ComponenteEnLinea]

    @admin.display(description="Componentes activos")
    def piezas(self, obj):
        return obj.componentes.filter(activo=True).count()


@admin.register(Falla)
class FallaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "orden", "activa")
    list_editable = ("orden", "activa")
    search_fields = ("nombre",)


class _OperacionConLinea:
    """La operación se muestra con su línea (hay códigos que se parecen entre líneas)."""

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        campo = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == "operacion":
            campo.queryset = campo.queryset.select_related("linea")
            campo.label_from_instance = lambda o: f"{o.linea} · {o}{'' if o.activa else ' (inactiva)'}"
        return campo


class FallasEnLinea(_OperacionConLinea, admin.TabularInline):
    model = FolioFalla
    extra = 0
    fields = ("falla", "cantidad", "operacion", "estatus")


class ComponentesEnLinea(_OperacionConLinea, admin.TabularInline):
    model = FolioComponente
    extra = 0
    fields = ("nombre", "no_parte", "cantidad", "operacion", "disposicion", "scrap", "recuperadas")

    def has_add_permission(self, request, obj=None):
        return False  # un renglón sin liga al BOM no se podría corregir después en Validación 2


@admin.register(Folio)
class FolioAdmin(admin.ModelAdmin):
    """Para correcciones excepcionales del administrador. El flujo normal va por la plataforma."""
    list_display = ("numero", "etapa", "tipo", "modelo", "linea", "fecha", "cantidad", "creado_por")
    list_filter = ("etapa", "tipo", "linea")
    search_fields = ("=id",)
    date_hierarchy = "fecha"
    raw_id_fields = ("creado_por", "validado_por", "cerrado_por", "cancelado_por")
    inlines = [FallasEnLinea, ComponentesEnLinea]

    def has_add_permission(self, request):
        return False
