"""Emite (firma) una licencia para un cliente. Se corre en la PC del titular, que tiene la llave privada.

    python scripts/licencias/emitir.py --cliente "Cliente S.A. de C.V." --planta "Planta Norte" --anual
    python scripts/licencias/emitir.py --cliente "Cliente" --tipo piloto --dias 60 --modulos horaxhora
    python scripts/licencias/emitir.py --cliente "Cliente" --tipo perpetua --modulos horaxhora desensamble

Deja el archivo LIC-AAAA-NNNN.lic en la carpeta de licencias y anota cada una en emitidas.csv (tu registro de
ventas). Al cliente se le manda el .lic o el texto: en la plataforma, Licencia → Activar.

Servicios: horaxhora, desensamble, documentos, o * para todos (por omisión).
"""
import argparse
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from nucleo.formato_licencia import TIPOS, LicenciaInvalida, firmar  # noqa: E402

CARPETA = Path.home() / "LicenciasPlataforma"
SERVICIOS = ("horaxhora", "desensamble", "documentos")


def siguiente_id(registro: Path, hoy: date) -> str:
    prefijo = f"LIC-{hoy.year}-"
    usados = []
    if registro.exists():
        with registro.open(encoding="utf-8", newline="") as f:
            usados = [int(r["id"][len(prefijo):]) for r in csv.DictReader(f) if r["id"].startswith(prefijo)]
    return f"{prefijo}{max(usados, default=0) + 1:04d}"


def emitir(cliente: str, planta: str, tipo: str, modulos: list, vence: date | None, carpeta: Path,
           hoy: date | None = None, notas: str = "") -> tuple[str, Path]:
    hoy = hoy or date.today()
    privada = carpeta / "llave_privada.pem"
    if not privada.exists():
        raise SystemExit(f"No encontré la llave privada en {privada}. Corre primero generar_llaves.py.")
    registro = carpeta / "emitidas.csv"
    lic_id = siguiente_id(registro, hoy)
    datos = {"id": lic_id, "cliente": cliente, "planta": planta, "tipo": tipo, "modulos": modulos,
             "emitida": hoy.isoformat(), "vence": vence.isoformat() if vence else None}
    texto = firmar(datos, privada.read_bytes())
    archivo = carpeta / f"{lic_id}.lic"
    archivo.write_text(texto + "\n", encoding="utf-8")
    nuevo = not registro.exists()
    with registro.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(["id", "cliente", "planta", "tipo", "modulos", "emitida", "vence", "notas"])
        w.writerow([lic_id, cliente, planta, tipo, " ".join(modulos), datos["emitida"], datos["vence"] or "", notas])
    return texto, archivo


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cliente", required=True, help="razón social del cliente")
    p.add_argument("--planta", default="", help="planta o sitio donde se instala")
    p.add_argument("--tipo", choices=TIPOS, default="anual")
    p.add_argument("--anual", action="store_const", const="anual", dest="tipo", help="igual que --tipo anual")
    p.add_argument("--modulos", nargs="+", default=["*"], help="servicios incluidos (por omisión todos)")
    p.add_argument("--dias", type=int, help="días de vigencia (anual: 365; piloto: 60)")
    p.add_argument("--vence", type=date.fromisoformat, help="fecha exacta de vencimiento, AAAA-MM-DD")
    p.add_argument("--notas", default="", help="se anota en emitidas.csv (precio, factura, etc.)")
    p.add_argument("--carpeta", type=Path, default=CARPETA, help=f"carpeta de la llave y las licencias ({CARPETA})")
    a = p.parse_args(argv)

    otros = [m for m in a.modulos if m != "*" and m not in SERVICIOS]
    if otros:
        p.error(f"servicio desconocido: {', '.join(otros)}. Usa: {', '.join(SERVICIOS)} o *")
    hoy = date.today()
    if a.tipo == "perpetua":
        vence = None
    else:
        vence = a.vence or hoy + timedelta(days=a.dias or (60 if a.tipo == "piloto" else 365))
    try:
        texto, archivo = emitir(a.cliente, a.planta, a.tipo, a.modulos, vence, a.carpeta, hoy, a.notas)
    except LicenciaInvalida as e:
        p.error(str(e))
    print(f"Licencia guardada en {archivo}")
    print(f"Vence: {vence:%d/%m/%Y}" if vence else "Perpetua (no vence)")
    print("\nTexto para el cliente:\n")
    print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
