# Cómo emitir licencias · Manual del titular

Este manual es para quien **vende** la plataforma, no para la planta. Explica cómo crear las licencias,
cómo se activan y qué pasa cuando vencen.

---

## 1. Datos por llenar

Estos textos están como espacios por llenar. Búscalos y reemplázalos:

| Texto | Dónde aparece |
|---|---|
| Titular: ya dice **José Flores**. Si cambia (p. ej. a una empresa), edítalo en: | `LICENSE`, `nucleo/licencia.py` (`TITULAR`), `docs/licencias/CONTRATO-DE-LICENCIA.md` |
| `[CORREO O TELÉFONO DE CONTACTO]` | `LICENSE`, `nucleo/licencia.py` (`CONTACTO`), contrato |
| `[RFC DEL TITULAR]`, `[DOMICILIO DEL TITULAR]` | Contrato |
| `[CIUDAD Y ESTADO]` | Contrato (tribunales y lugar de firma) |
| `[HORARIO DE SOPORTE]`, `[TIEMPO DE RESPUESTA]`, `[DÍAS DE GARANTÍA]`, `[AÑOS DE CONFIDENCIALIDAD]` | Contrato |
| Datos del cliente (`[RAZÓN SOCIAL DEL CLIENTE]`, etc.) | Contrato y su Anexo A, uno por cliente |

Para encontrarlos todos: `git grep -n "\[CORREO O TELÉFONO\|\[RFC DEL TITULAR"`.

---

## 2. Cómo funciona

- Cada licencia es **un renglón de texto firmado** (empieza con `PLAT1.`). Dice para qué cliente y planta es,
  qué servicios incluye y cuándo vence.
- La firma se hace con tu **llave privada**, que solo existe en tu PC. La plataforma trae la **llave pública**,
  con la que comprueba que la licencia la hiciste tú y que nadie le cambió nada. Con la llave pública no se
  pueden crear licencias.
- La plataforma **no necesita internet** para revisar la licencia.
- La licencia activada se guarda en la base de datos de la planta, así que pasa en los respaldos y no se pierde
  al actualizar el programa.

| Situación | Qué pasa en la plataforma |
|---|---|
| Sin licencia, primeros 30 días | **Evaluación**: todo funciona. El administrador ve una franja con los días que quedan. |
| Licencia vigente | Funcionan los servicios que incluye la licencia. Los demás no aparecen. |
| Faltan 30 días o menos para vencer | Todo funciona y el administrador ve el aviso de renovar. |
| Venció hace 15 días o menos | **Periodo de gracia**: todo funciona y el administrador ve el aviso. |
| Venció hace más de 15 días, o terminó la evaluación | **Solo consulta**: se puede entrar, ver, imprimir y exportar a Excel, pero no guardar cambios. Todos ven la franja roja. |

Los días (30, 15 y 30) se cambian al inicio de `nucleo/licencia.py`.

---

## 3. Una sola vez: crear tus llaves

En tu PC, en la carpeta del proyecto:

```
.venv\Scripts\python scripts\licencias\generar_llaves.py
```

- Guarda la llave privada en `C:\Users\<tú>\LicenciasPlataforma\llave_privada.pem`.
- Escribe la llave pública en `nucleo/licencia.py`. **Haz commit de ese cambio**: todas las copias que
  entregues a partir de ahí podrán revisar licencias.

> **Cuida la llave privada.** Respáldala en una USB o en una carpeta cifrada. Si se pierde, ya no puedes emitir
> licencias para las copias instaladas. Si alguien más la obtiene, puede crear licencias falsas. Nunca la mandes
> a un cliente ni la pongas dentro de la carpeta del proyecto (el `.gitignore` ya ignora `*.pem`).

---

## 4. Emitir una licencia

```
.venv\Scripts\python scripts\licencias\emitir.py --cliente "Cliente S.A. de C.V." --planta "Planta Norte" --anual
```

Otros ejemplos:

```
# Piloto de 60 días, solo Hora x Hora
... emitir.py --cliente "Cliente" --tipo piloto --modulos horaxhora

# Perpetua con dos servicios
... emitir.py --cliente "Cliente" --tipo perpetua --modulos horaxhora desensamble

# Con fecha exacta y una nota para tu registro
... emitir.py --cliente "Cliente" --anual --vence 2027-12-31 --notas "Factura A-123, $XX,XXX"
```

Servicios: `horaxhora`, `desensamble`, `documentos`, o `*` para todos (es lo que se usa si no pones
`--modulos`). Los avisos a DingTalk y la administración van siempre incluidos.

El script:

1. Deja el archivo `LIC-2026-0001.lic` en tu carpeta `LicenciasPlataforma`.
2. Anota la licencia en `emitidas.csv` (tu registro de ventas y renovaciones).
3. Muestra el texto para que lo pegues en un correo.

Para **renovar**, emite una licencia nueva con la nueva fecha. Para **agregar un servicio**, emite una nueva
con la lista completa. La nueva reemplaza a la anterior al activarla.

---

## 5. Activarla en la planta

El administrador de la planta entra a la plataforma y va a **Licencia** (al pie de cada página):

- Pega el texto o elige el archivo `.lic` y presiona **Activar licencia**.
- O desde la consola: `manage.py licencia --activar LIC-2026-0001.lic`.

`manage.py licencia` sin nada muestra el estado.

---

## 6. Antes de actualizar una planta que ya usa la plataforma

Una planta que ya trabajaba con una versión **sin** licencias empieza su evaluación de 30 días el día en que
se actualiza. Para que no quede en solo consulta:

1. Crea tus llaves (paso 3) y haz commit de la llave pública **antes** de armar la actualización.
2. Emite su licencia y actívala el mismo día de la actualización.

La actualización necesita una librería nueva (`cryptography`). «2 ABRIR PLATAFORMA.bat» la instala sola si falta; si no
hay internet en el servidor, corre antes `.venv\Scripts\pip install -r requirements.txt` con internet.

---

## 7. Límites que conviene conocer

- El programa se entrega en Python, así que alguien con conocimientos podría modificarlo para saltarse el
  control. El control evita el uso casual sin pagar y deja claras las reglas; la protección legal la dan el
  `LICENSE` y el contrato firmado.
- La licencia no está atada a una PC: si la planta cambia de servidor, restaura su respaldo y la licencia viene
  incluida. Lo que la ata es el contrato (una planta por licencia).
