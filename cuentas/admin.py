import copy

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.contrib.auth.models import Group
from django.db.models import CharField, Value
from django.db.models.deletion import Collector, ProtectedError
from django.db.models.functions import Cast, Concat
from django.shortcuts import redirect
from django.template.response import TemplateResponse

from nucleo import modulos

from .models import Acceso, Usuario

admin.site.unregister(Group)


def registros_de(usuario) -> dict:
    """{"Hojas de turno": 12, ...}: lo que el usuario capturó o firmó y que impide borrarlo."""
    try:
        Collector(using="default").collect([usuario])
    except ProtectedError as e:
        conteo = {}
        for o in e.protected_objects:
            nombre = str(o._meta.verbose_name_plural).capitalize()
            conteo[nombre] = conteo.get(nombre, 0) + 1
        return conteo
    return {}


class AccesoForm(forms.ModelForm):
    """Un solo selector "servicio: rol", agrupado por servicio."""

    servicio_rol = forms.ChoiceField(label="Servicio y rol")

    class Meta:
        model = Acceso
        fields = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["servicio_rol"].choices = [("", "—")] + modulos.opciones_de_rol()
        if self.instance.pk:
            self.initial["servicio_rol"] = f"{self.instance.modulo}:{self.instance.rol}"

    def clean(self):
        datos = super().clean()
        valor = datos.get("servicio_rol") or ""
        if ":" in valor:
            self.instance.modulo, self.instance.rol = valor.split(":", 1)
        return datos


class AccesoFormSet(forms.BaseInlineFormSet):
    """Un rol por servicio, salvo en los que permiten varios (Desensamble). Si algo se repite se avisa en vez
    de fallar con error 500."""

    def clean(self):
        super().clean()
        servicios, pares = set(), set()
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or self._should_delete_form(form):
                continue
            valor = form.cleaned_data.get("servicio_rol") or ""
            if ":" not in valor:
                continue
            clave, rol = valor.split(":", 1)
            m = modulos.obtener(clave)
            nombre = getattr(m, "nombre", clave)
            if (clave, rol) in pares:
                raise forms.ValidationError(
                    f"«{nombre}: {m.etiqueta_rol(rol) if m else rol}» está dos veces. Deja solo uno "
                    "(o márcalo para eliminar).")
            if clave in servicios and not getattr(m, "varios_roles", False):
                raise forms.ValidationError(
                    f"{nombre} está dos veces. En {nombre} cada persona tiene un solo rol: "
                    "deja solo uno (o márcalo para eliminar).")
            servicios.add(clave)
            pares.add((clave, rol))

    def save_existing_objects(self, commit=True):
        # La base revisa "sin repetir" renglón por renglón. Si se intercambian roles entre dos renglones
        # (o se cambia uno al valor de otro que se está quitando), el primero chocaría con el segundo antes
        # de que este se guarde. Por eso: primero se quitan los que se van y los que cambian se apartan
        # con un valor temporal; luego Django guarda los valores reales.
        if commit:
            quitar = [f.instance.pk for f in self.initial_forms if f.instance.pk and self._should_delete_form(f)]
            cambian = [f.instance.pk for f in self.initial_forms
                       if f.instance.pk and not self._should_delete_form(f) and f.has_changed()]
            Acceso.objects.filter(pk__in=quitar).delete()
            Acceso.objects.filter(pk__in=cambian).update(modulo=Concat(Value("~"), Cast("id", CharField())))
        return super().save_existing_objects(commit)

    def _should_delete_form(self, form):
        # Un acceso que ya existía y se deja en "—" se quita (igual que marcarlo para eliminar).
        if form in self.initial_forms and not form.cleaned_data.get("servicio_rol"):
            return True
        return super()._should_delete_form(form)


class AccesoInline(admin.TabularInline):
    model = Acceso
    form = AccesoForm
    formset = AccesoFormSet
    extra = 1
    verbose_name = "acceso a un servicio"
    verbose_name_plural = "Sistemas a los que entra (en Desensamble y en Hora x Hora puede tener más de un rol)"


class UsuarioForm(UserChangeForm):
    """La contraseña queda de solo lectura (con liga para cambiarla); el PIN se escribe aquí."""

    nuevo_pin = forms.CharField(
        label="PIN (4 a 6 dígitos)", required=False, max_length=6,
        widget=forms.TextInput(attrs={"autocomplete": "off", "inputmode": "numeric", "size": 8}),
        help_text="Con este PIN entra a la plataforma. Al editar, déjalo vacío para conservar el PIN actual.",
    )

    class Meta:
        model = Usuario
        fields = "__all__"
        labels = {"username": "Usuario (para entrar)", "is_active": "Activo",
                  "is_superuser": "Administrador de la plataforma"}
        help_texts = {
            "is_active": "Desmárcalo para dar de baja al usuario sin borrar su historial.",
            "is_superuser": "Ve y hace todo en todos los servicios, y entra a esta Administración.",
        }

    def clean_username(self):
        nombre = self.cleaned_data["username"].strip()
        otros = Usuario.objects.filter(username__iexact=nombre)
        if self.instance.pk:
            otros = otros.exclude(pk=self.instance.pk)
        if otros.exists():
            # Al entrar no importan mayúsculas: "Ana" y "ana" serían la misma persona
            raise forms.ValidationError(f"Ya existe el usuario «{otros.first().username}» (sin importar mayúsculas).")
        return nombre

    def clean_nuevo_pin(self):
        pin = self.cleaned_data.get("nuevo_pin")
        if pin:
            try:
                Usuario().set_pin(pin)
            except ValueError as e:
                raise forms.ValidationError(str(e))
        return pin


class UsuarioAltaForm(UsuarioForm):
    class Meta(UsuarioForm.Meta):
        fields = ("username", "first_name", "last_name")

    def clean_nuevo_pin(self):
        pin = super().clean_nuevo_pin()
        if not pin:
            raise forms.ValidationError("Escribe un PIN para el usuario nuevo.")
        return pin


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    form = UsuarioForm
    add_form = UsuarioAltaForm
    inlines = [AccesoInline]
    list_display = ("username", "first_name", "last_name", "servicios", "tiene_pin", "admin_plataforma", "is_active",
                    "last_login")
    list_filter = ("is_active", "is_superuser", "accesos__modulo", "lineas")
    search_fields = ("username", "first_name", "last_name")
    fieldsets = (
        (None, {"fields": ("username", "nuevo_pin")}),
        ("Datos", {"fields": ("first_name", "last_name", "lineas")}),
        ("Permisos", {"fields": ("is_active", "is_superuser")}),
        ("Contraseña (opcional, casi nunca se usa)", {"classes": ("collapse",), "fields": ("password",),
         "description": "Solo para quien prefiera entrar con contraseña en lugar de PIN. Lo normal es usar el PIN."}),
    )
    add_fieldsets = ((None, {"fields": ("username", "first_name", "last_name", "nuevo_pin")}),)
    filter_horizontal = ("lineas",)

    @admin.display(description="Tiene PIN", boolean=True)
    def tiene_pin(self, obj):
        return bool(obj.pin_hash)

    @admin.display(description="Administrador", boolean=True, ordering="is_superuser")
    def admin_plataforma(self, obj):
        return obj.is_superuser

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        campo = form.base_fields.get("nuevo_pin")
        if campo and obj is not None:
            campo = form.base_fields["nuevo_pin"] = copy.deepcopy(campo)  # no tocar el campo compartido
            if obj.pin_hash:
                campo.label = "Cambiar PIN"
                campo.help_text = ("✔ Este usuario YA TIENE PIN. Por seguridad no se puede ver; si lo olvidó, "
                                   "escribe aquí uno nuevo y guarda. Déjalo vacío para no cambiarlo.")
            else:
                campo.label = "Poner PIN"
                campo.help_text = "⚠ Este usuario NO TIENE PIN todavía. Escribe uno de 4 a 6 dígitos y guarda."
        return form

    @admin.display(description="Servicios")
    def servicios(self, obj):
        return ", ".join(str(a) for a in obj.accesos.all()) or "—"

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("accesos")

    def save_model(self, request, obj, form, change):
        if form.cleaned_data.get("nuevo_pin"):
            obj.set_pin(form.cleaned_data["nuevo_pin"])
        super().save_model(request, obj, form, change)

    actions = ["desactivar", "activar"]

    @admin.action(description="Desactivar los usuarios seleccionados")
    def desactivar(self, request, queryset):
        n = queryset.exclude(pk=request.user.pk).update(is_active=False)
        self.message_user(request, f"Se desactivaron {n} usuarios. Ya no pueden entrar; su historial se conserva.")

    @admin.action(description="Activar los usuarios seleccionados")
    def activar(self, request, queryset):
        n = queryset.update(is_active=True)
        self.message_user(request, f"Se activaron {n} usuarios.")

    def get_actions(self, request):
        acciones = super().get_actions(request)
        acciones.pop("delete_selected", None)  # se borra uno por uno, desde el botón Eliminar del usuario
        return acciones

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return super().has_delete_permission(request)
        if obj.pk == request.user.pk:
            return False  # nadie se borra a sí mismo
        if obj.is_superuser and not Usuario.objects.filter(is_superuser=True, is_active=True).exclude(pk=obj.pk).exists():
            return False  # siempre queda al menos un administrador
        return super().has_delete_permission(request, obj)

    def delete_view(self, request, object_id, extra_context=None):
        """Si el usuario ya capturó hojas, folios o bitácora, no se borra (se perdería quién hizo qué):
        se ofrece desactivarlo. Si no tiene registros, se borra normal."""
        obj = self.get_object(request, object_id)
        if obj is None or not self.has_delete_permission(request, obj):
            return super().delete_view(request, object_id, extra_context)
        registros = registros_de(obj)
        if not registros:
            return super().delete_view(request, object_id, extra_context)
        if request.method == "POST":
            obj.is_active = False
            obj.save(update_fields=["is_active"])
            self.log_change(request, obj, [{"changed": {"fields": ["Activo"]}}])
            self.message_user(request, f"«{obj}» se desactivó: ya no puede entrar y su historial se conserva.")
            return redirect("admin:cuentas_usuario_changelist")
        contexto = {**self.admin_site.each_context(request), "opts": self.model._meta, "obj": obj,
                    "registros": registros, "title": "No se puede eliminar"}
        return TemplateResponse(request, "admin/cuentas/usuario/desactivar.html", contexto)


# ---------------------------------------------------------------- Usuarios de cada sistema
class _AccesoDeUnServicioForm(AccesoForm):
    """El selector solo trae los roles del sistema de la página."""

    servicio = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        m = modulos.obtener(self.servicio)
        self.fields["servicio_rol"].label = "Rol"
        self.fields["servicio_rol"].choices = [("", "—")] + [(f"{m.clave}:{r}", e) for r, e in m.roles]


class _AccesoDeUnServicioInline(AccesoInline):
    servicio = None
    verbose_name = "rol"

    def get_queryset(self, request):
        return super().get_queryset(request).filter(modulo=self.servicio)  # los otros sistemas no se tocan


class UsuariosDeUnServicioAdmin(UsuarioAdmin):
    """«Usuarios de Hora x Hora», «Usuarios de Desensamble»…: las mismas cuentas de Todos los usuarios, pero
    solo las que tienen acceso a ese sistema, y solo con sus roles de ese sistema. Para dar acceso a alguien que
    ya existe se agrega su rol aquí o en Todos los usuarios; quitárselo no borra a la persona."""

    servicio = None          # clave del módulo, ej. "horaxhora"
    con_lineas = False       # Hora x Hora: las líneas que captura el líder

    def __init__(self, model, admin_site):
        m = modulos.obtener(self.servicio)
        form = type("AccesoForm", (_AccesoDeUnServicioForm,), {"servicio": self.servicio})
        inline = type("RolesInline", (_AccesoDeUnServicioInline,), {
            "servicio": self.servicio, "form": form,
            "verbose_name_plural": f"Rol en {m.nombre}" + (" (puede tener más de uno)" if m.varios_roles else ""),
        })
        self.inlines = [inline]
        datos = ("first_name", "last_name", "lineas") if self.con_lineas else ("first_name", "last_name")
        self.fieldsets = (
            (None, {"fields": ("username", "nuevo_pin")}),
            ("Datos", {"fields": datos}),
            ("Permisos", {"fields": ("is_active",),
                          "description": f"Aquí solo se ve su acceso a {m.nombre}. Lo demás (otros sistemas, "
                                         "administrador) está en Todos los usuarios → Usuarios."}),
        )
        self.list_display = ("username", "first_name", "last_name", "roles_aqui",
                             *(("lineas_txt",) if self.con_lineas else ()), "tiene_pin", "is_active", "last_login")
        self.list_filter = ("is_active", *(("lineas",) if self.con_lineas else ()))
        super().__init__(model, admin_site)

    def get_queryset(self, request):
        qs = super().get_queryset(request).prefetch_related("lineas")
        match = getattr(request, "resolver_match", None)
        if match and match.url_name and match.url_name.endswith("_changelist"):
            # La lista: solo quien tiene acceso a este sistema. (Al abrir uno se busca entre todos: así, al dar
            # de alta a alguien desde aquí, se le puede poner su rol en la siguiente pantalla.)
            qs = qs.filter(accesos__modulo=self.servicio).distinct()
        return qs

    @admin.display(description="Rol")
    def roles_aqui(self, obj):
        m = modulos.obtener(self.servicio)
        return " · ".join(m.etiqueta_rol(a.rol) for a in obj.accesos.all() if a.modulo == self.servicio) or "—"

    @admin.display(description="Líneas")
    def lineas_txt(self, obj):
        return ", ".join(l.codigo for l in obj.lineas.all()) or "—"

    actions = ["quitar_acceso", "desactivar", "activar"]

    @admin.action(description="Quitar el acceso a este sistema (la persona sigue existiendo)")
    def quitar_acceso(self, request, queryset):
        n = Acceso.objects.filter(usuario__in=queryset, modulo=self.servicio).values("usuario").distinct().count()
        Acceso.objects.filter(usuario__in=queryset, modulo=self.servicio).delete()
        self.message_user(request, f"Se quitó el acceso a {n} persona(s). Sus otros sistemas y su historial siguen igual.")

    def has_delete_permission(self, request, obj=None):
        return False  # borrar a una persona se hace en Todos los usuarios; aquí solo se le quita el acceso
