"""Administración → General: avisos a DingTalk."""
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from . import programador
from .models import DIAS, REPORTES, EnvioDingTalk, RobotDingTalk


class RobotForm(forms.ModelForm):
    dias = forms.MultipleChoiceField(label="días", choices=DIAS, widget=forms.CheckboxSelectMultiple,
                                     initial=[c for c, _ in DIAS])
    webhook = forms.URLField(label="webhook", max_length=500, assume_scheme="https",
                             widget=forms.URLInput(attrs={"size": 90}),
                             help_text=RobotDingTalk._meta.get_field("webhook").help_text)
    secreto = forms.CharField(
        label="secreto (SEC…)", required=False, max_length=200,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password", "size": 70}),
        help_text=RobotDingTalk._meta.get_field("secreto").help_text)

    class Meta:
        model = RobotDingTalk
        fields = "__all__"

    app_secret = forms.CharField(
        label="Client Secret (AppSecret)", required=False, max_length=200,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password", "size": 70}),
        help_text=RobotDingTalk._meta.get_field("app_secret").help_text)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["dias"] = list(self.instance.dias)
            for campo in ("secreto", "app_secret"):
                if getattr(self.instance, campo):
                    self.fields[campo].widget.attrs["placeholder"] = "•••••••• (guardado; escribe uno nuevo para cambiarlo)"

    def clean_app_secret(self):
        nuevo = (self.cleaned_data.get("app_secret") or "").strip()
        return nuevo or (self.instance.app_secret if self.instance.pk else "")

    def clean_dias(self):
        return "".join(sorted(self.cleaned_data["dias"]))

    def clean_secreto(self):
        nuevo = (self.cleaned_data.get("secreto") or "").strip()
        return nuevo or (self.instance.secreto if self.instance.pk else "")


@admin.register(RobotDingTalk)
class RobotAdmin(admin.ModelAdmin):
    form = RobotForm
    list_display = ("nombre", "activo", "horario", "reportes_que_recibe", "ultimo_mensaje")
    list_editable = ("activo",)
    fieldsets = (
        (None, {"fields": ("nombre", "activo")}),
        ("Conexión con DingTalk", {
            "fields": ("webhook", "secreto", "proxy"),
            "description": "En DingTalk: grupo → Configuración → Bots → Agregar robot → Custom (webhook). En "
                           "seguridad marca «Additional Signature» y copia el secreto (SEC…); al terminar copia la "
                           "Webhook URL. Pégalos aquí, guarda y usa «Enviar mensaje de prueba» (arriba)."}),
        ("Qué se manda", {"fields": ("reporte_desensamble", "reporte_horaxhora", "barras_texto",
                                     "solo_con_movimiento")}),
        ("Gráfica subida a DingTalk (solo si TI te da una aplicación interna)", {
            "classes": ("collapse",),
            "fields": ("incluir_grafica", "app_key", "app_secret", "robot_code", "conversacion_id"),
            "description": "Necesita una «aplicación interna» de DingTalk (open-dev.dingtalk.com, con permiso de "
                           "desarrollador) con la función de Robot y su Client ID y Client Secret. Si no los tienes, "
                           "deja todo esto vacío."}),
        ("Cuándo", {"fields": ("dias", "primer_envio", "ultimo_envio", "minuto", "minuto_horaxhora", "inicio_del_dia"),
                    "description": "Solo se envía mientras la plataforma está abierta (la ventana de «2 ABRIR "
                                   "PLATAFORMA»). Si estuvo cerrada a la hora del envío, lo manda al abrir si no han "
                                   "pasado 20 minutos."}),
        ("Últimos mensajes", {"fields": ("historial", "actualizado")}),
    )
    readonly_fields = ("historial", "actualizado")
    change_form_template = "admin/avisos/robotdingtalk/change_form.html"

    @admin.display(description="horario")
    def horario(self, obj):
        return obj.describir_horario()

    @admin.display(description="reportes")
    def reportes_que_recibe(self, obj):
        nombres = dict(REPORTES)
        return ", ".join(nombres[r] for r in obj.reportes) or "ninguno"

    @admin.display(description="último mensaje")
    def ultimo_mensaje(self, obj):
        e = obj.envios.exclude(reporte="prueba").first()
        if not e:
            return "—"
        return format_html("{} {}", "✅" if e.ok else "❌", f"{timezone.localtime(e.programado):%d/%m %H:%M}")

    @admin.display(description="historial")
    def historial(self, obj):
        if not obj or not obj.pk:
            return "Todavía no se ha enviado nada."
        envios = list(obj.envios.all()[:8])
        if not envios:
            return "Todavía no se ha enviado nada."
        renglones = [("✅" if e.ok else "❌", f"{timezone.localtime(e.programado):%d/%m/%Y %H:%M}",
                      "prueba" if e.reporte == "prueba" else dict(REPORTES).get(e.reporte, e.reporte), e.respuesta) for e in envios]
        return format_html_join(mark_safe("<br>"), "{} {} · {} · {}", renglones)

    # --- Botones «Enviar mensaje de prueba» y «Ver cómo se ve el reporte»
    def get_urls(self):
        return [
            path("<int:pk>/prueba/", self.admin_site.admin_view(self.enviar_prueba), name="avisos_robot_prueba"),
            path("<int:pk>/vista/", self.admin_site.admin_view(self.vista_previa), name="avisos_robot_vista"),
        ] + super().get_urls()

    def enviar_prueba(self, request, pk):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_change_permission(request):
            raise PermissionDenied
        robot = get_object_or_404(RobotDingTalk, pk=pk)
        ok, respuesta = programador.prueba(robot)
        if ok:
            messages.success(request, f"Listo: el mensaje de prueba llegó al grupo «{robot.nombre}». Esta PC sí "
                                      "sale a DingTalk.")
        else:
            messages.error(request, f"El mensaje de prueba no llegó. {respuesta}")
        return redirect(reverse("admin:avisos_robotdingtalk_change", args=[pk]))

    def vista_previa(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        robot = get_object_or_404(RobotDingTalk, pk=pk)
        envio = timezone.localtime(timezone.now())
        import base64
        reportes = [programador.armar(robot, r, envio) for r in robot.reportes]
        for r in reportes:
            r.png_b64 = base64.b64encode(r.png).decode() if r.png else None
        return TemplateResponse(request, "admin/avisos/robotdingtalk/vista.html", {
            "grafica_pedida": robot.incluir_grafica, "pillow": __import__("avisos.grafica").grafica.disponible(),
            **self.admin_site.each_context(request), "title": f"Así se ve el reporte · {robot.nombre}",
            "robot": robot, "reportes": reportes, "opts": self.model._meta})


@admin.register(EnvioDingTalk)
class EnvioAdmin(admin.ModelAdmin):
    list_display = ("programado_local", "robot", "reporte", "ok", "intentos", "respuesta")
    list_filter = ("robot", "reporte", "ok")
    readonly_fields = [f.name for f in EnvioDingTalk._meta.fields]
    date_hierarchy = "programado"

    @admin.display(description="hora del envío", ordering="programado")
    def programado_local(self, obj):
        return f"{timezone.localtime(obj.programado):%d/%m/%Y %H:%M}"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
