"""PDF ligero hecho con las fotos (JPEG) tal cual: cada foto es una hoja. Sin programas extra.

El JPEG va dentro del PDF sin volver a comprimirlo, así que el PDF pesa casi lo mismo que las fotos.
"""

# Marcadores JPEG que traen el tamaño de la imagen (SOF), menos C4/C8/CC que son otra cosa
_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
_ESPACIO = {1: b"/DeviceGray", 3: b"/DeviceRGB"}
ANCHO_HOJA = 612  # puntos = 8.5 pulgadas (carta); el alto sale de la proporción de la foto


class NoEsFoto(ValueError):
    pass


def medidas_jpeg(datos: bytes) -> tuple[int, int, int]:
    """(ancho, alto, componentes) de un JPEG. NoEsFoto si no es un JPEG que el PDF pueda llevar."""
    if datos[:2] != b"\xff\xd8":
        raise NoEsFoto("no es una foto JPEG")
    i, n = 2, len(datos)
    while i + 4 <= n:
        if datos[i] != 0xFF:
            break
        while i < n and datos[i] == 0xFF:
            i += 1
        marca = datos[i]
        i += 1
        if marca == 0x01 or 0xD0 <= marca <= 0xD8:
            continue
        largo = int.from_bytes(datos[i:i + 2], "big")
        if marca in _SOF and i + 8 <= n:
            alto = int.from_bytes(datos[i + 3:i + 5], "big")
            ancho = int.from_bytes(datos[i + 5:i + 7], "big")
            comp = datos[i + 7]
            if ancho < 1 or alto < 1 or comp not in _ESPACIO:
                raise NoEsFoto("la foto viene en un formato que no se puede usar")
            return ancho, alto, comp
        if largo < 2:
            break
        i += largo
    raise NoEsFoto("la foto está incompleta o dañada")


def armar_pdf(fotos: list[bytes], titulo: str = "") -> bytes:
    """Un PDF con una hoja por foto (en ese orden)."""
    if not fotos:
        raise ValueError("sin fotos")
    objetos: list[bytes] = []  # objeto n = objetos[n-1]

    def nuevo(contenido: bytes) -> int:
        objetos.append(contenido)
        return len(objetos)

    catalogo = nuevo(b"")  # se llena al final
    paginas = nuevo(b"")
    hojas = []
    for k, foto in enumerate(fotos):
        ancho, alto, comp = medidas_jpeg(foto)
        img = nuevo(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s "
                    b"/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n"
                    % (ancho, alto, _ESPACIO[comp], len(foto)) + foto + b"\nendstream")
        w = ANCHO_HOJA if ancho <= alto else round(ANCHO_HOJA * ancho / alto)
        h = round(w * alto / ancho)
        dibujo = b"q %d 0 0 %d 0 0 cm /F%d Do Q" % (w, h, k)
        cont = nuevo(b"<< /Length %d >>\nstream\n" % len(dibujo) + dibujo + b"\nendstream")
        hojas.append(nuevo(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] "
                           b"/Resources << /XObject << /F%d %d 0 R >> >> /Contents %d 0 R >>"
                           % (paginas, w, h, k, img, cont)))
    objetos[catalogo - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % paginas
    objetos[paginas - 1] = (b"<< /Type /Pages /Count %d /Kids [%s] >>"
                            % (len(hojas), b" ".join(b"%d 0 R" % h for h in hojas)))
    titulo_pdf = titulo.encode("utf-16-be").hex().upper().encode()
    info = nuevo(b"<< /Title <FEFF%s> /Producer (Plataforma de Planta) >>" % titulo_pdf)

    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posiciones = []
    for num, cuerpo in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % num + cuerpo + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += (b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
               % (len(objetos) + 1, catalogo, info, xref))
    return bytes(salida)
