"""Crea el par de llaves del titular para firmar licencias. Se corre UNA sola vez, en la PC del titular.

    python scripts/licencias/generar_llaves.py
    python scripts/licencias/generar_llaves.py --carpeta "D:\\Licencias"

- La llave PRIVADA se guarda fuera del proyecto (por omisión en la carpeta personal, LicenciasPlataforma\\).
  Es la que firma licencias: guárdala con respaldo y NUNCA la mandes a un cliente ni la subas a git.
  Si se pierde, ya no puedes emitir licencias para las copias instaladas.
- La llave PÚBLICA se escribe sola en nucleo/licencia.py (LLAVE_PUBLICA). Esa sí va en cada copia.
"""
import argparse
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from nucleo.formato_licencia import generar_llaves  # noqa: E402

CARPETA = Path.home() / "LicenciasPlataforma"
ARCHIVO_LICENCIA = RAIZ / "nucleo" / "licencia.py"


def escribir_publica(publica: str, archivo: Path = ARCHIVO_LICENCIA) -> None:
    texto = archivo.read_text(encoding="utf-8")
    nuevo, n = re.subn(r'^LLAVE_PUBLICA = ".*"$', f'LLAVE_PUBLICA = "{publica}"', texto, count=1, flags=re.M)
    if n != 1:
        raise SystemExit(f"No encontré el renglón LLAVE_PUBLICA en {archivo}.")
    archivo.write_text(nuevo, encoding="utf-8")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--carpeta", type=Path, default=CARPETA, help=f"dónde guardar la llave privada ({CARPETA})")
    p.add_argument("--reemplazar", action="store_true",
                   help="crear otra aunque ya exista una (las licencias ya emitidas dejarán de servir)")
    a = p.parse_args(argv)

    privada = a.carpeta / "llave_privada.pem"
    if privada.exists() and not a.reemplazar:
        print(f"Ya existe una llave privada en {privada}. No se cambió nada.\n"
              "Si de verdad quieres otra, usa --reemplazar (las licencias ya emitidas dejarán de servir).")
        return 1
    if RAIZ in privada.resolve().parents:
        print("La llave privada no puede quedar dentro de la carpeta del proyecto (se copiaría a los clientes).")
        return 1
    pem, publica = generar_llaves()
    a.carpeta.mkdir(parents=True, exist_ok=True)
    privada.write_bytes(pem)
    (a.carpeta / "llave_publica.txt").write_text(publica + "\n", encoding="utf-8")
    escribir_publica(publica)
    print(f"Llave privada: {privada}  (respáldala y no la compartas)")
    print(f"Llave pública: {publica}")
    print(f"Ya quedó escrita en {ARCHIVO_LICENCIA.relative_to(RAIZ)}. Haz commit de ese cambio.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
