from django.contrib import admin

from .models import Linea, Operacion, Planta


@admin.register(Planta)
class PlantaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo", "orden", "activa")


class OperacionEnLinea(admin.TabularInline):
    """Normalmente se cargan desde la hoja OPERACIONES (manage.py cargar_operaciones)."""
    model = Operacion
    extra = 0
    fields = ("orden", "codigo", "proceso", "descripcion", "comentario", "activa")
    verbose_name_plural = "operaciones (de la hoja OPERACIONES; las inactivas ya no salen en folios nuevos)"


@admin.register(Linea)
class LineaAdmin(admin.ModelAdmin):
    """Las líneas de la planta, comunes a todos los sistemas: aquí se dan de alta y se activan o desactivan.
    Lo de cada sistema se ajusta en su sección: Hora x Hora → líneas (metas y defectos);
    Desensamble → líneas (operaciones)."""
    list_display = ("codigo", "planta", "nombre", "activa", "en_horaxhora", "en_desensamble")
    list_editable = ("activa", "en_horaxhora", "en_desensamble")
    list_filter = ("planta", "activa", "en_horaxhora", "en_desensamble")
    fields = ("planta", "codigo", "nombre", "activa", "en_horaxhora", "en_desensamble")


class LineaDeUnSistemaAdmin(admin.ModelAdmin):
    """Base para «líneas» dentro de cada sistema: las líneas no se crean ni se borran aquí (eso es en General)."""
    list_filter = ("planta", "activa")
    readonly_fields = ("codigo", "planta", "activa")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
