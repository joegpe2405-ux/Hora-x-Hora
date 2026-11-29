from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from . import guardar
from .forms import MAX_FOTO, DocumentoForm
from .models import Documento
from .pdf import NoEsFoto, armar_pdf, medidas_jpeg
from .roles import puede_digitalizar

def _max_hojas() -> int:
    from nucleo.models import ajustes  # Administración → General: ajustes
    return ajustes().docs_max_hojas


ESPERA_RED = 8  # segundos que la persona espera a la red antes de regresar al inicio


@login_required
def digitalizar(request):
    if not puede_digitalizar(request.user):
        raise PermissionDenied  # sin el rol «Digitaliza documentos»
    if request.method != "POST":
        if Documento.objects.filter(en_red=False).exists():
            guardar.pasar_a_la_red_en_segundo_plano()  # reintento de los que se quedaron en la PC
        return render(request, "documentos/digitalizar.html", {"form": DocumentoForm(), "max_hojas": _max_hojas()})

    form = DocumentoForm(request.POST)
    errores = [] if form.is_valid() else [f"{form.fields[c].label}: {e[0]}" if c in form.fields else e[0]
                                          for c, e in form.errors.items()]
    fotos = request.FILES.getlist("hojas")
    if not fotos:
        errores.append("Falta tomar la foto del documento.")
    elif len(fotos) > _max_hojas():
        errores.append(f"Son muchas hojas: el máximo es {_max_hojas()} por documento.")
    datos = []
    for n, foto in enumerate(fotos[:_max_hojas()], start=1):
        if foto.size > MAX_FOTO:
            errores.append(f"La hoja {n} pesa demasiado.")
            continue
        contenido = foto.read()
        try:
            medidas_jpeg(contenido)
        except NoEsFoto as e:
            errores.append(f"La hoja {n}: {e}.")
            continue
        datos.append(contenido)
    if errores:
        return JsonResponse({"ok": False, "errores": errores}, status=400)

    doc = form.save(commit=False)
    doc.subido_por = request.user
    doc.paginas = len(datos)
    titulo = f"{doc.tipo} · {doc.linea.codigo} · {doc.fecha:%d/%m/%Y} · Turno {doc.turno}"
    try:
        guardar.guardar_en_pc(doc, armar_pdf(datos, titulo))
    except OSError:
        return JsonResponse({"ok": False, "errores": [
            "No se pudo guardar el documento en la PC de la plataforma. Avisa al administrador."]}, status=500)
    doc.save()

    terminado = guardar.pasar_a_la_red_en_segundo_plano(esperar=ESPERA_RED)
    doc.refresh_from_db()
    hojas = "1 hoja" if doc.paginas == 1 else f"{doc.paginas} hojas"
    if doc.en_red:
        messages.success(request, f"Documento guardado en la red: {titulo} ({hojas}).")
    else:
        motivo = "" if terminado else " La red está tardando en contestar."
        messages.warning(request, f"Documento guardado en la PC de la plataforma: {titulo} ({hojas}).{motivo} "
                                  "Se pasará solo a la carpeta de la red en cuanto responda.")
    return JsonResponse({"ok": True, "siguiente": reverse("inicio")})


@require_GET
@login_required
def ver(request, pk):
    """Abre el PDF (desde Administración → Documentos digitalizados)."""
    if not request.user.es_admin:
        raise PermissionDenied
    doc = get_object_or_404(Documento, pk=pk)
    try:
        archivo = open(doc.archivo, "rb")
    except OSError:
        raise Http404("No se encontró el archivo (¿la red está apagada o lo movieron?).")
    return FileResponse(archivo, content_type="application/pdf", filename=Path(doc.archivo).name)
