import pytest
from django.test import Client

from conftest import _usuario
from horaxhora import roles


@pytest.fixture
def client(db):
    """Hora x Hora pide usuario y PIN: por defecto las pruebas navegan como un gerente de producción (ve
    Tablero, reportes, Auditoría y hojas). Las pruebas de captura entran como líder con su PIN."""
    c = Client()
    c.force_login(_usuario("gerente_pruebas", roles.GERENTE, "5555"))
    return c


@pytest.fixture
def anonimo(db):
    return Client()
