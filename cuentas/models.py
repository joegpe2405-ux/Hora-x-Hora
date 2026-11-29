import re

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models


class UsuarioManager(UserManager):
    def con_rol(self, modulo: str, *roles: str):
        """Usuarios activos con alguno de esos roles en ese servicio."""
        return self.filter(is_active=True, accesos__modulo=modulo, accesos__rol__in=roles).distinct()


class Usuario(AbstractUser):
    """Una sola cuenta por persona para toda la plataforma. Entra con usuario + PIN.

    Qué puede hacer en cada servicio lo dicen sus Accesos: un rol por servicio, salvo en los servicios que
    permiten varios (Desensamble), donde puede tener más de uno.
    "Administrador de la plataforma" (is_superuser) ve y hace todo, y entra a Administración.
    """

    pin_hash = models.CharField(max_length=128, blank=True, editable=False)
    lineas = models.ManyToManyField(
        "catalogo.Linea", blank=True, related_name="usuarios", verbose_name="líneas",
        help_text="Líneas en las que trabaja (en Hora x Hora: las que puede capturar un líder).",
    )

    REQUIRED_FIELDS = []  # la plataforma no usa correo
    objects = UsuarioManager()

    class Meta:
        verbose_name = "usuario"
        ordering = ["first_name", "username"]

    def __str__(self):
        return self.get_full_name() or self.username

    # ---- PIN
    def set_pin(self, pin: str) -> None:
        if not re.fullmatch(r"\d{4,6}", pin or ""):
            raise ValueError("El PIN debe tener de 4 a 6 dígitos.")
        self.pin_hash = make_password(pin)

    def verificar_pin(self, pin: str) -> bool:
        return bool(self.pin_hash) and check_password(pin, self.pin_hash)

    # ---- Roles por servicio
    @property
    def es_admin(self) -> bool:
        return self.is_superuser

    def roles_en(self, modulo: str) -> list[str]:
        """Roles de la persona en ese servicio (vacío si no tiene acceso), en el orden en que el servicio
        los declara."""
        if not self.pk:
            return []
        cache = self.__dict__.get("_roles")
        if cache is None:
            cache = {}
            for m, r in self.accesos.values_list("modulo", "rol"):
                cache.setdefault(m, []).append(r)
            self.__dict__["_roles"] = cache
        propios = cache.get(modulo, [])
        from nucleo.modulos import obtener
        m = obtener(modulo)
        orden = [r for r, _ in m.roles] if m else []
        return sorted(propios, key=lambda r: orden.index(r) if r in orden else len(orden))

    def rol_en(self, modulo: str) -> str | None:
        """Rol de la persona en ese servicio (el primero si tiene varios), o None si no tiene acceso."""
        roles = self.roles_en(modulo)
        return roles[0] if roles else None

    def dar_rol(self, modulo: str, rol: str) -> None:
        """Deja a la persona con ese único rol en el servicio."""
        Acceso.objects.filter(usuario=self, modulo=modulo).exclude(rol=rol).delete()
        Acceso.objects.get_or_create(usuario=self, modulo=modulo, rol=rol)
        self.__dict__.pop("_roles", None)

    def agregar_rol(self, modulo: str, rol: str) -> None:
        """Suma un rol en un servicio que permite varios (en los demás, lo reemplaza)."""
        from nucleo.modulos import obtener
        m = obtener(modulo)
        if m is None or not m.varios_roles:
            return self.dar_rol(modulo, rol)
        Acceso.objects.get_or_create(usuario=self, modulo=modulo, rol=rol)
        self.__dict__.pop("_roles", None)

    def quitar_rol(self, modulo: str) -> None:
        Acceso.objects.filter(usuario=self, modulo=modulo).delete()
        self.__dict__.pop("_roles", None)

    def refresh_from_db(self, *args, **kwargs):
        self.__dict__.pop("_roles", None)
        super().refresh_from_db(*args, **kwargs)

    def save(self, *args, **kwargs):
        # Solo el administrador de la plataforma entra al panel de Administración.
        self.is_staff = self.is_superuser
        if not self.password:
            self.set_unusable_password()
        super().save(*args, **kwargs)


class Acceso(models.Model):
    """Rol de una persona en un servicio de la plataforma (puede haber varios en el mismo servicio si el
    servicio lo permite; la Administración lo revisa)."""

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="accesos")
    modulo = models.CharField("servicio", max_length=40)
    rol = models.CharField(max_length=40)

    class Meta:
        verbose_name = "acceso a servicio"
        verbose_name_plural = "accesos a servicios"
        constraints = [models.UniqueConstraint(fields=["usuario", "modulo", "rol"], name="rol_sin_repetir")]
        ordering = ["modulo", "id"]

    def __str__(self):
        from nucleo.modulos import obtener
        m = obtener(self.modulo)
        return f"{m.nombre if m else self.modulo}: {m.etiqueta_rol(self.rol) if m else self.rol}"

    def clean(self):
        from nucleo.modulos import obtener
        m = obtener(self.modulo)
        if m is None:
            raise ValidationError({"modulo": "Ese servicio no existe."})
        if self.rol not in dict(m.roles):
            raise ValidationError({"rol": f"Rol no válido para {m.nombre}."})
