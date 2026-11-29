"""Licencia de uso: qué permite la plataforma según la licencia activada en esta planta.

Reglas (los días se cambian abajo):
- Sin licencia: EVALUACIÓN completa por DIAS_EVALUACION días desde el primer arranque.
- Con licencia válida: los servicios que incluye. Avisa DIAS_AVISO días antes de que venza.
- Vencida: PERIODO DE GRACIA de DIAS_GRACIA días con todo funcionando y un aviso visible.
- Después: SOLO CONSULTA. Se puede entrar, ver, imprimir y exportar a Excel, pero no capturar ni cambiar nada.
  Los datos nunca se borran ni se esconden: son del cliente. Los respaldos siguen corriendo.

Para cambiar quién es el titular, el contacto o la llave pública: ver docs/licencias/COMO-EMITIR-LICENCIAS.md.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.core.cache import cache
from django.db import DatabaseError
from django.utils import timezone

from . import formato_licencia as formato
from .formato_licencia import LicenciaInvalida

# ---------------------------------------------------------------------------------------------------------------
# DATOS DEL TITULAR. Reemplaza estos textos cuando la empresa tenga nombre (también en LICENSE y en el contrato).
TITULAR = "[NOMBRE DEL TITULAR]"
CONTACTO = "[CORREO O TELÉFONO DE CONTACTO]"

# Llave pública con la que se revisan las licencias. La escribe sola scripts/licencias/generar_llaves.py.
# Vacía = esta copia no puede revisar licencias y se queda en evaluación.
LLAVE_PUBLICA = ""
# ---------------------------------------------------------------------------------------------------------------

DIAS_EVALUACION = 30
DIAS_GRACIA = 15
DIAS_AVISO = 30

CLAVE_CACHE = "plataforma-licencia"


@dataclass(frozen=True)
class Estado:
    clave: str                       # evaluacion, activa, por_vencer, gracia, vencida, evaluacion_terminada
    titulo: str                      # para la pantalla, ej. "Licencia activa"
    mensaje: str                     # una o dos líneas para el aviso
    puede_capturar: bool = True
    dias: int | None = None          # días que quedan (o que lleva vencida, en negativo)
    datos: dict | None = None        # lo que trae la licencia, si hay una válida
    modulos: frozenset | None = None  # servicios incluidos; None = todos
    error: str = ""                  # por qué no se aceptó la licencia guardada, si hay una
    hasta: date | None = field(default=None)

    @property
    def avisar(self) -> bool:
        """True si hay que mostrar la franja de aviso arriba de cada pantalla."""
        return self.clave != "activa"

    @property
    def grave(self) -> bool:
        return not self.puede_capturar

    def incluye(self, modulo: str) -> bool:
        return self.modulos is None or modulo in self.modulos

    @property
    def tipo(self) -> str:
        return formato.TIPOS.get((self.datos or {}).get("tipo"), "")


def hoy() -> date:
    return timezone.localdate()


def _registro():
    from .models import Licencia
    return Licencia.objects.get_or_create(pk=1, defaults={"evaluacion_desde": hoy()})[0]


def leer(texto: str) -> dict:
    return formato.leer(texto, LLAVE_PUBLICA)


def _plural(n: int, palabra: str = "día") -> str:
    return f"{n} {palabra}{'' if n == 1 else 's'}"


def calcular(reg, dia: date) -> Estado:
    """El estado de la licencia en ese día (sin caché, para poder probarlo)."""
    datos, error = None, ""
    if reg.texto.strip():
        try:
            datos = leer(reg.texto)
        except LicenciaInvalida as e:
            error = str(e)

    if datos:
        modulos = None if "*" in datos["modulos"] else frozenset(datos["modulos"])
        comun = {"datos": datos, "modulos": modulos, "hasta": datos["vence"]}
        vence = datos["vence"]
        if vence is None:
            return Estado("activa", "Licencia activa", f"Licencia perpetua de {datos['cliente']}.", **comun)
        quedan = (vence - dia).days
        if quedan > DIAS_AVISO:
            return Estado("activa", "Licencia activa", f"Vigente hasta el {vence:%d/%m/%Y}.", dias=quedan, **comun)
        if quedan >= 0:
            cuando = "hoy" if quedan == 0 else f"en {_plural(quedan)}"
            return Estado("por_vencer", "La licencia vence pronto",
                          f"La licencia vence {cuando} ({vence:%d/%m/%Y}). Pide la renovación a {TITULAR}.",
                          dias=quedan, **comun)
        fin_gracia = vence + timedelta(days=DIAS_GRACIA)
        restan = (fin_gracia - dia).days
        if restan >= 0:
            return Estado("gracia", "Licencia vencida: periodo de gracia",
                          f"La licencia venció el {vence:%d/%m/%Y}. Todo sigue funcionando "
                          f"{'solo hoy' if restan == 0 else f'{_plural(restan)} más'}; después la plataforma "
                          f"quedará en solo consulta. Pide la renovación a {TITULAR}.",
                          dias=quedan, **{**comun, "hasta": fin_gracia})
        return Estado("vencida", "Licencia vencida: solo consulta",
                      f"La licencia venció el {vence:%d/%m/%Y}. Puedes ver y exportar todo, pero no capturar "
                      f"ni cambiar datos hasta activar una licencia nueva. Contacto: {CONTACTO}.",
                      puede_capturar=False, dias=quedan, **comun)

    fin = reg.evaluacion_desde + timedelta(days=DIAS_EVALUACION)
    quedan = (fin - dia).days
    if quedan >= 0:
        cuando = "hoy es el último día" if quedan == 0 else f"quedan {_plural(quedan)}"
        return Estado("evaluacion", "Versión de evaluación",
                      f"Versión de evaluación: {cuando}. Para seguir capturando después, activa una licencia.",
                      dias=quedan, error=error, hasta=fin)
    return Estado("evaluacion_terminada", "La evaluación terminó: solo consulta",
                  f"La evaluación terminó el {fin:%d/%m/%Y}. Puedes ver y exportar todo, pero no capturar ni "
                  f"cambiar datos hasta activar una licencia. Contacto: {CONTACTO}.",
                  puede_capturar=False, dias=quedan, error=error, hasta=fin)


def estado() -> Estado:
    """El estado vigente (con caché de un minuto)."""
    est = cache.get(CLAVE_CACHE)
    if est is None:
        try:
            est = calcular(_registro(), hoy())
        except DatabaseError:
            # La tabla aún no existe (p. ej. el respaldo que corre antes de aplicar la actualización): no se
            # bloquea nada.
            return Estado("evaluacion", "Versión de evaluación", "")
        cache.set(CLAVE_CACHE, est, 60)
    return est


def activar(texto: str, usuario=None) -> dict:
    """Revisa y guarda la licencia. Devuelve sus datos o lanza LicenciaInvalida con el motivo."""
    datos = leer(texto)
    if datos["vence"] and datos["vence"] < hoy() - timedelta(days=DIAS_GRACIA):
        raise LicenciaInvalida(f"Esa licencia ya venció el {datos['vence']:%d/%m/%Y}. Pide una nueva.")
    reg = _registro()
    reg.texto = "".join(texto.split())
    reg.activada = timezone.now()
    reg.activada_por = str(usuario or "")
    reg.save()
    cache.delete(CLAVE_CACHE)
    return datos


def quitar() -> None:
    """Quita la licencia activada (vuelve a la evaluación, o a solo consulta si ya terminó)."""
    reg = _registro()
    reg.texto, reg.activada, reg.activada_por = "", None, ""
    reg.save()
    cache.delete(CLAVE_CACHE)
