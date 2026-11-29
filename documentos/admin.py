from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html

from . import guardar
from cuentas.admin import UsuariosDeUnServicioAdmin

from .models import Ajustes, Documento, TipoDocumento, UsuarioDocumentos


@admin.register(UsuarioDocumentos)
class UsuariosDocumentosAdmin(UsuariosDeUnServicioAdmin):
    servicio = "documentos"


@admin.register(TipoDocumento)
class TipoDocumentoAdmin(admin.ModelAdmin):
    """Las respuestas de «¿Qué tipo de documento es?»."""
    list_display = ("nombre", "orden", "activo", "documentos_subidos")
    list_editable = ("orden", "activo")

    @admin.display(description="documentos subidos")
    def documentos_subidos(self, obj):
        return obj.documentos.count()

    def has_delete_permission(self, request, obj=None):
        # Un tipo con documentos no se borra (se desactiva); sin documentos sí
        return super().has_delete_permission(request, obj) and not (obj and obj.documentos.exists())


@admin.register(Ajustes)
class AjustesAdmin(admin.ModelAdmin):
    fields = ("carpeta_red", "estado")
    readonly_fields = ("estado",)

    def has_add_permission(self, request):
        return not Ajustes.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        from django.shortcuts import redirect
        obj = Ajustes.cargar()
        return redirect(reverse("admin:documentos_ajustes_change", args=[obj.pk]))

    @admin.display(description="estado")
    def estado(self, obj):
        pendientes = Documento.objects.filter(en_red=False).count()
        carpeta = guardar.carpeta_red()
        if carpeta is None:
            texto = "Sin carpeta: los documentos se quedan en esta PC."
        elif carpeta.is_dir():
            texto = "La carpeta se encontró. ✔"
        else:
            texto = "No se encuentra la carpeta desde esta PC (revisa la ruta o que la red esté encendida)."
        if pendientes:
            texto += f" {pendientes} documento(s) esperan en esta PC para pasar a la red."
        return texto

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if Documento.objects.filter(en_red=False).exists():
            pasados, error = guardar.pasar_a_la_red()
            if pasados:
                messages.success(request, f"Se pasaron {pasados} documento(s) a la red.")
            if error:
                messages.warning(request, error)


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = ("subido", "tipo", "fecha", "linea", "turno", "paginas", "peso", "en_red", "subido_por", "abrir")
    list_filter = ("tipo", "linea", "turno", "en_red", "fecha")
    date_hierarchy = "fecha"
    search_fields = ("archivo", "subido_por__username", "subido_por__first_name")
    readonly_fields = ("tipo", "fecha", "linea", "turno", "paginas", "tamano", "archivo", "en_red", "subido_por",
                       "subido", "abrir")
    actions = ["pasar_ahora"]

    def has_add_permission(self, request):
        return False  # se suben desde Digitalizar Documentos

    @admin.display(description="peso")
    def peso(self, obj):
        return f"{obj.tamano / 1024:.0f} KB"

    @admin.display(description="PDF")
    def abrir(self, obj):
        return format_html('<a href="{}" target="_blank">Abrir</a>', reverse("documentos:ver", args=[obj.pk]))

    @admin.action(description="Pasar a la red ahora los que esperan en esta PC")
    def pasar_ahora(self, request, queryset):
        pasados, error = guardar.pasar_a_la_red()
        if error:
            self.message_user(request, error, messages.WARNING)
        else:
            self.message_user(request, f"Listo: {pasados} documento(s) pasaron a la red.", messages.SUCCESS)
