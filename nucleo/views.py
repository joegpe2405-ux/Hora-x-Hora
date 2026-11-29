from django.contrib.auth import login, logout
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from cuentas.pin import autenticar

from . import modulos


def inicio(request):
    """Página de inicio: una tarjeta por cada servicio que la persona puede abrir."""
    usuario = request.user if request.user.is_authenticated else None
    tarjetas = []
    for m in modulos.visibles_para(request.user):
        propios = usuario.roles_en(m.clave) if usuario else []
        rol = " · ".join(m.etiqueta_rol(r) for r in propios)
        tarjetas.append({"m": m, "rol": rol or ("Administrador" if usuario and usuario.es_admin else None)})
    ocultos = [] if usuario else [m for m in modulos.todos() if not m.publico]
    return render(request, "nucleo/inicio.html", {"tarjetas": tarjetas, "ocultos": ocultos})


def entrar(request):
    destino = request.POST.get("next") or request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = ""
    if request.user.is_authenticated and request.method == "GET" and not destino:
        return redirect("inicio")
    error = None
    if request.method == "POST":
        usuario, error = autenticar(request.POST.get("usuario"), request.POST.get("pin"), request)
        if usuario:
            login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
            return redirect(destino or "inicio")
    return render(request, "nucleo/entrar.html", {
        "error": error, "usuario": request.POST.get("usuario", ""), "next": destino,
    })


def salir(request):
    if request.method == "POST":
        logout(request)
    return redirect("inicio")


def conectar(request):
    """Links para abrir la plataforma desde otra PC o un celular, con QR para escanear."""
    from . import red

    d = red.direcciones()
    try:
        import segno
        qr = segno.make(d["ip"], error="m").svg_inline(scale=6, dark="#312e81", border=2)
    except ImportError:  # falta instalar segno: se muestran solo los links
        qr = ""
    return render(request, "nucleo/conectar.html", {"d": d, "qr": qr})

