from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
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
    ocultos = [] if usuario else [m for m in modulos.contratados() if not m.publico]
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
        qr = segno.make(d["ip"], error="m").svg_inline(scale=6, dark="#1f4e79", border=2)
    except ImportError:  # falta instalar segno: se muestran solo los links
        qr = ""
    return render(request, "nucleo/conectar.html", {"d": d, "qr": qr})



@login_required
def ver_licencia(request):
    """Estado de la licencia y, para el administrador, activar una nueva."""
    from django.contrib import messages
    from django.core.exceptions import PermissionDenied

    from . import licencia

    error = None
    texto = ""
    if request.method == "POST":
        if not request.user.es_admin:
            raise PermissionDenied
        if request.POST.get("accion") == "quitar":
            licencia.quitar()
            messages.success(request, "Se quitó la licencia.")
            return redirect("licencia")
        archivo = request.FILES.get("archivo")
        texto = request.POST.get("texto", "")
        if archivo:
            texto = archivo.read(20_000).decode("utf-8", errors="ignore")
        try:
            datos = licencia.activar(texto, request.user)
        except licencia.LicenciaInvalida as e:
            error = str(e)
        else:
            messages.success(request, f"Licencia {datos['id']} activada para {datos['cliente']}.")
            return redirect("licencia")
    est = licencia.estado()
    incluidos = [m for m in modulos.todos() if est.incluye(m.clave)]
    return render(request, "nucleo/licencia.html", {
        "est": est, "incluidos": incluidos, "error": error, "texto": texto,
        "titular": licencia.TITULAR, "contacto": licencia.CONTACTO,
        "registro": licencia._registro(),
    })
