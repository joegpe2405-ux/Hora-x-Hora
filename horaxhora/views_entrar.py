"""Entrada a Hora x Hora: usuario + PIN (como Desensamble). Cada quien ve las pestañas de su rol."""
from django.contrib.auth import login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from cuentas.pin import autenticar

from . import permisos


def inicio(request):
    """/horaxhora/: sin sesión pide usuario y PIN; con sesión manda a la primera pestaña de su rol."""
    if not request.user.is_authenticated:
        return redirect("reportes:entrar")
    destino = permisos.inicio_de(request.user)
    if destino is None:
        raise PermissionDenied
    permisos.marcar_sesion_de_captura(request)
    return redirect(destino)


def entrar(request):
    destino = request.POST.get("next") or request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = ""
    if request.user.is_authenticated and request.method == "GET" and permisos.roles_de(request.user):
        return redirect(destino or "reportes:inicio")
    error = None
    if request.method == "POST":
        usuario, error = autenticar(request.POST.get("usuario"), request.POST.get("pin"), request)
        if usuario and not permisos.roles_de(usuario):
            usuario, error = None, "Tu usuario no tiene acceso a Hora x Hora. Pídelo al administrador."
        if usuario:
            login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
            permisos.marcar_sesion_de_captura(request)
            return redirect(destino or "reportes:inicio")
    return render(request, "captura/entrar.html", {
        "error": error, "usuario": request.POST.get("usuario", ""), "next": destino,
    })
