from datetime import datetime

import pytest
from django.utils import timezone

from catalogo.models import Linea
from cuentas.models import Usuario
from horaxhora import roles
from horaxhora.models import CategoriaParo, Modelo


@pytest.fixture(autouse=True)
def _hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    from django.core.cache import cache
    cache.clear()


def aware(*args) -> datetime:
    return timezone.make_aware(datetime(*args))


@pytest.fixture
def lin2(db):
    return Linea.objects.get(codigo="LIN2")


@pytest.fixture
def lin3(db):
    return Linea.objects.get(codigo="LIN3")


@pytest.fixture
def norte(db, lin2):
    m = Modelo.objects.create(nombre="Norte CCC")
    m.lineas.add(lin2)
    return m


def _usuario(username, rol, pin, lineas=()):
    """rol: "lider" o "gerente" en Hora x Hora; "admin" = administrador de la plataforma."""
    u = Usuario.objects.create_user(username=username, first_name=username.title(), is_superuser=(rol == "admin"))
    u.set_pin(pin)
    u.save()
    u._pin = pin  # para que las pruebas puedan entrar con su PIN
    u.lineas.set(lineas)
    if rol != "admin":
        u.dar_rol(roles.MODULO, rol)
    return u


@pytest.fixture
def lider(db, lin2):
    return _usuario("laura", roles.LIDER, "4821", [lin2])


@pytest.fixture
def lider_lin3(db, lin3):
    return _usuario("otro", roles.LIDER, "1111", [lin3])


@pytest.fixture
def gerente(db):
    return _usuario("hugo", roles.GERENTE, "9090")


@pytest.fixture
def admin_user(db):
    return _usuario("admin1", "admin", "0000")


@pytest.fixture
def defectos(lin2):
    return {d.nombre: d for d in lin2.tipos_defecto.all()}


@pytest.fixture
def categorias(db):
    return {c.nombre: c for c in CategoriaParo.objects.all()}
