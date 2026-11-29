"""Orden de las secciones de Administración: primero lo general, luego cada sistema como en el inicio."""
from django.contrib import admin

from django.shortcuts import redirect
from django.utils.html import format_html_join
from django.utils.safestring import mark_safe
from django.urls import reverse

from . import modulos
from .models import Ajustes

_lista_original = admin.site.get_app_list


def _lista_por_sistema(request, app_label=None):
    orden = {"nucleo": -1, "catalogo": 0, "cuentas": 1, "avisos": 2, **{m.clave: 10 + m.orden for m in modulos.todos()}}
    return sorted(_lista_original(request, app_label), key=lambda a: (orden.get(a["app_label"], 999), a["name"]))


admin.site.get_app_list = _lista_por_sistema


@admin.register(Ajustes)
class AjustesAdmin(admin.ModelAdmin):
    """Una sola página con los valores que antes estaban fijos en el programa. Cada cambio queda en el historial."""
    fieldsets = (
        ("General", {"fields": ("nombre_plataforma",)}),
        ("Seguridad del PIN", {"fields": ("pin_intentos", "pin_bloqueo_min")}),
        ("Hora x Hora", {"fields": ("hxh_sesion_lider_min", "hxh_inactividad_min", "hxh_cerrar_al_guardar",
                                    "hxh_gracia_min", "hxh_objetivo_oee"),
                         "description": "Las líneas, metas, modelos, paros, defectos, plantillas de turno y objetivos "
                                        "por mes están en la sección Hora x Hora."}),
        ("Respaldos", {"fields": ("estado_respaldos", "respaldos_carpeta_red", "respaldos_dias", "respaldos_meses",
                                  "respaldos_horas"),
                       "description": "La carpeta de respaldos de esta PC se elige en «2 ABRIR PLATAFORMA.bat». "
                                      "Para regresar a un respaldo: «5 RESTAURAR UN RESPALDO.bat»."}),
        ("Digitalizar Documentos", {"fields": ("docs_max_hojas",),
                                    "description": "La carpeta de la red está en Digitalizar Documentos → Carpeta de la red."}),
        (None, {"fields": ("actualizado",)}),
    )
    readonly_fields = ("actualizado", "estado_respaldos")

    @admin.display(description="últimos respaldos")
    def estado_respaldos(self, obj):
        from datetime import datetime

        from . import respaldos
        renglones = []
        for nombre, carpeta, en_red in (("En esta PC", respaldos.carpeta_local(), False),
                                        ("En la red", respaldos.carpeta_red(), True)):
            if carpeta is None:
                renglones.append((nombre, "sin carpeta de la red: si esta PC se descompone, los respaldos se pierden"))
                continue
            try:
                lista = respaldos.disponibles(carpeta, en_red=en_red)
            except OSError as e:
                renglones.append((nombre, f"no se pudo leer {carpeta} ({e})"))
                continue
            if not lista:
                renglones.append((nombre, f"todavía no hay respaldos en {carpeta}"))
                continue
            ultimo = next((r for r in lista if r.tipo in ("diario", "de la hora")), lista[0])  # los automáticos
            horas = (datetime.now() - ultimo.fecha).total_seconds() / 3600
            alerta = " ⚠ hace más de un día" if horas > 26 else ""
            renglones.append((nombre, f"{len(lista)} respaldos; el último {ultimo.fecha:%d/%m/%Y %H:%M} "
                                      f"({ultimo.tipo}){alerta} — {carpeta}"))
        return format_html_join(mark_safe("<br>"), "<b>{}:</b> {}", renglones)

    change_form_template = "admin/nucleo/ajustes/change_form.html"

    def get_urls(self):
        from django.urls import path
        return [path("respaldar-ahora/", self.admin_site.admin_view(self.respaldar_ahora),
                     name="nucleo_ajustes_respaldar")] + super().get_urls()

    def respaldar_ahora(self, request):
        """Botón «Respaldar y subir a la red ahora»: respaldo revisado de este momento y copia a la red de todo lo
        que allá falte."""
        from django.contrib import messages
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from django.http import HttpResponseNotAllowed
        from django.core.exceptions import PermissionDenied

        from . import respaldos
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_change_permission(request):
            raise PermissionDenied
        try:
            call_command("respaldar", stdout=_Nada(), stderr=_Nada())
        except CommandError as e:
            messages.error(request, f"No se pudo sacar el respaldo: {e}")
            return redirect(reverse("admin:nucleo_ajustes_change", args=[1]))
        if respaldos.carpeta_red() is None:
            messages.warning(request, "Respaldo hecho en esta PC. Para subirlo a la red, primero escribe y guarda la "
                                      "carpeta de la red.")
        else:
            copiados, avisos = respaldos.sincronizar_red()
            if avisos:
                messages.error(request, f"El respaldo quedó en esta PC, pero no se pudo subir a la red: {avisos[0]}")
            else:
                messages.success(request, f"Listo: respaldo de este momento hecho y {copiados} archivo(s) subidos a "
                                          f"{respaldos.carpeta_red()}.")
        return redirect(reverse("admin:nucleo_ajustes_change", args=[1]))

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj = Ajustes.objects.filter(pk=1).first()
        if obj is None:
            obj = Ajustes()
            obj.save()
        return redirect(reverse("admin:nucleo_ajustes_change", args=[obj.pk]))


class _Nada:
    def write(self, *_):
        pass

    def flush(self):
        pass
