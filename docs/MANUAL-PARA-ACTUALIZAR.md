# Manual para actualizar la Plataforma de Planta

Este manual explica cómo pasar una mejora o una corrección de errores de tu PC al servidor
sin perder datos. Está pensado para hacerse con calma, en unos 15 minutos, entre turnos.

En los ejemplos, la plataforma en el servidor está en `C:\Plataforma`. Si TI la puso en otra carpeta,
usa esa ruta en su lugar.

---

## 1. La idea en una hoja

1. **Prueba la mejora en tu PC** con una copia de los datos reales.
2. **Avisa** que la plataforma estará apagada unos minutos y elige una hora sin captura.
3. **Cierra la plataforma** en el servidor.
4. **Haz un respaldo completo** de la carpeta del servidor.
5. **Copia solo el código nuevo.** La base de datos, el secreto y los respaldos nunca se copian.
6. **Abre "2 ABRIR PLATAFORMA.bat".** Él solo pone al día la base de datos y saca un respaldo.
7. **Revisa** que todo funcione. Si algo falla, **regresa** a la versión anterior (sección 7).

---

## 2. Qué se copia y qué NUNCA se copia

La carpeta de la plataforma tiene dos tipos de cosas: el **programa** (se reemplaza en cada
actualización) y los **datos** (son de ese servidor y nunca se tocan).

| Se copia (programa) | Qué es |
|---|---|
| `catalogo\`, `cuentas\`, `desensamble\`, `horaxhora\`, `nucleo\` | Los servicios y el diseño |
| `plataforma\` | La configuración general |
| `scripts\` (menos `lideres.csv`) | El programa que sirve la página |
| `templates\` | Plantillas generales |
| `manage.py`, `requirements.txt` | Archivos del programa |
| Los `.bat`, `README.md` y `docs\` | Accesos directos y la guía |

| NUNCA se copia (datos del servidor) | Por qué |
|---|---|
| `db.sqlite3`, `db.sqlite3-wal`, `db.sqlite3-shm` | **Es la base de datos.** Si la reemplazas, borras todo lo capturado en el servidor. |
| `secreto.txt` | La clave de las sesiones. Si cambia, todos tienen que volver a entrar. |
| `respaldos\` | Los respaldos del servidor. |
| `.venv\` | Python y sus librerías ya instalados en el servidor. |
| `plataforma.log` | El registro de errores del servidor. |
| `nucleo\static\img\logo.jpg` | Tu logo. Solo cópialo si a propósito cambiaste el logo. |
| `scripts\lideres.csv` | Tiene PIN de líderes. No debe andar copiándose. |
| `__pycache__\`, `.pytest_cache\` | Archivos temporales que Python vuelve a crear solo. |

> **Regla de oro:** si dudas si un archivo es "programa" o "datos", **no lo copies** y pregunta.
> Copiar de menos se arregla en un minuto; reemplazar `db.sqlite3` borra la información del servidor.

---

## 3. Antes de ir al servidor: probar en tu PC

1. Haz la mejora en tu carpeta de trabajo
   (`C:\Plataforma-trabajo`).
2. Corre las pruebas automáticas. Abre una ventana de comandos en esa carpeta y escribe:

   ```
   .venv\Scripts\python -m pytest
   ```

   Al final debe decir algo como `262 passed`. Si dice `failed`, **no actualices** hasta corregirlo.
3. **Prueba con los datos reales** (muy recomendable cuando la mejora cambia la base de datos):
   - Copia el respaldo más reciente del servidor (por ejemplo
     `Documentos\Respaldos Plataforma\plataforma-20261201.sqlite3`) a una carpeta de prueba,
     por ejemplo `C:\PruebaPlataforma\db.sqlite3`.
   - En la ventana de comandos de tu carpeta de trabajo:

     ```
     set PLAT_DB_PATH=C:\PruebaPlataforma\db.sqlite3
     .venv\Scripts\python manage.py migrate
     .venv\Scripts\python scripts\servir.py
     ```

   - Antes de esto cierra la plataforma normal de tu PC, si la tienes abierta, para no confundirte de ventana.
   - Abre el link que muestra la ventana (por ejemplo `http://localhost/`), entra y revisa que se vea bien con
     los datos de verdad. Esta copia es de prueba: lo que hagas ahí no llega al servidor.
   - Al terminar, cierra esa ventana. La próxima vez que abras "2 ABRIR PLATAFORMA.bat" usarás tu base normal.
4. Anota qué cambió en esta versión (una línea basta). Lo vas a poner en `VERSION.txt`.

**¿Cómo sé si la mejora cambia la base de datos?** Si apareció un archivo nuevo dentro de alguna carpeta
`migrations\` (por ejemplo `cuentas\migrations\0003_....py`), sí la cambia. Eso importa para la sección 7.

---

## 4. Llevar la versión nueva al servidor

Copia tu carpeta de trabajo a una memoria USB o a una carpeta compartida, **sin** los datos de tu PC.
La forma más fácil es con este comando (en tu PC, en una ventana de comandos), que copia todo menos
lo de la lista "NUNCA":

```
robocopy "C:\Plataforma-trabajo" "E:\Plataforma nueva" /E /XD .venv respaldos __pycache__ .pytest_cache /XF db.sqlite3* secreto.txt plataforma.log logo.jpg lideres.csv
```

(`E:\` es la USB; cámbialo por la ruta que uses.) Después, en `E:\Plataforma nueva`, crea o edita
`VERSION.txt` con una sola línea, por ejemplo:

```
2026-12-01 · corrige captura de paros
```

Ese texto aparece al pie de cada página, así sabes qué versión está corriendo.

---

## 5. Actualizar en el servidor, paso a paso

### Paso 1. Avisar y elegir la hora
La captura es cada hora. Elige un momento entre turnos o justo después de capturar una hora,
y avisa a líderes y Calidad que la plataforma estará apagada unos 10 minutos.

### Paso 2. Entrar al servidor
Conéctate por **Escritorio remoto (RDP)** con el usuario que te dio TI.

### Paso 3. Cerrar la plataforma
- Busca la **ventana negra** de la plataforma (puede estar minimizada en la barra de tareas si arranca con Windows).
- Haz clic en ella y presiona **Ctrl + C**, o ciérrala con la **X**.
- Comprueba que ya no abre: en el navegador, `http://localhost/` debe dar error.
- Si TI la dejó corriendo como **tarea programada o servicio**, pídeles que la detengan.

> No copies nada con la plataforma abierta. La base de datos podría quedar a medias.

### Paso 4. Respaldo completo (no te lo saltes)
1. En el Explorador, haz clic derecho en `C:\Plataforma` → **Copiar**, y pega en `C:\` .
2. Renombra la copia como `Plataforma - antes de actualizar 2026-12-01` (con la fecha de hoy).
3. Abre la copia y revisa que `db.sqlite3` tenga el **mismo tamaño** que el original.

Esta copia tiene todo: programa, datos, secreto y respaldos. Con ella puedes regresar exactamente
a como estaba (sección 7). Guárdala al menos una semana.

### Paso 5. Copiar el programa nuevo
Copia desde la USB a la carpeta del servidor, **sin tocar los datos**. En una ventana de comandos del servidor:

```
robocopy "E:\Plataforma nueva" "C:\Plataforma" /E /XD .venv respaldos __pycache__ .pytest_cache /XF db.sqlite3* secreto.txt plataforma.log logo.jpg lideres.csv
```

Al final robocopy muestra un resumen con la columna **Errores**: debe estar en **0**.

Si prefieres hacerlo a mano: copia y **reemplaza** solo lo de la tabla "Se copia" de la sección 2.
Cuando Windows pregunte "¿Reemplazar los archivos?", di **Sí**. Si por error te pide reemplazar
`db.sqlite3`, di **No** y revisa qué copiaste.

### Paso 6. Si cambiaron las librerías
Solo si en esta versión cambió `requirements.txt` (se agregó una librería nueva). En la carpeta del servidor:

```
.venv\Scripts\python -m pip install -r requirements.txt
```

Necesita internet. Si el servidor no tiene, pide a TI que lo deje salir a `pypi.org` un momento.
"2 ABRIR PLATAFORMA.bat" también lo intenta solo, pero solo para algunas librerías, así que mejor hazlo tú.

### Paso 7. Abrir la plataforma
Doble clic en **2 ABRIR PLATAFORMA.bat**. Él solo:
1. saca el respaldo del día (antes de tocar nada),
2. pone al día la base de datos (las "migraciones"),
3. arranca la plataforma.

Si la ventana muestra un error en rojo y se detiene, ve a la sección 8 o regresa (sección 7).

### Paso 8. Revisar que todo funcione
Abre `http://localhost/` en el servidor y revisa:

- [ ] Al pie de la página dice la versión nueva (lo que pusiste en `VERSION.txt`).
- [ ] Entras con tu usuario y PIN.
- [ ] Hora x Hora: abre el tablero y la hoja de turno de hoy; los datos de antes siguen ahí.
- [ ] Una tableta de captura abre `/horaxhora/captura/` y un líder entra.
- [ ] Desensamble: se ven los folios y el dashboard.
- [ ] Si la versión cambió el BOM: `.venv\Scripts\python manage.py cargar_bom --revisar` dice "Coincide con el Excel".
- [ ] Si la versión cambió las operaciones: `.venv\Scripts\python manage.py cargar_operaciones --revisar` dice "Coincide con la hoja".
- [ ] Administración → Usuarios abre sin error.
- [ ] Desde un celular, el link de siempre abre.
- [ ] Lo que corregiste o mejoraste funciona.

Si todo está bien, avisa que ya pueden usarla. Si una PC ve la página "vieja", que presione **Ctrl + F5**.

---

## 6. Hoja rápida (para imprimir)

| # | Paso | Listo |
|---|---|---|
| 1 | Pruebas en mi PC: `passed`, sin `failed` | ☐ |
| 2 | Probé con copia de los datos reales (si cambió la base) | ☐ |
| 3 | Copié a USB sin datos (robocopy) y puse `VERSION.txt` | ☐ |
| 4 | Avisé y elegí hora sin captura | ☐ |
| 5 | Cerré la plataforma en el servidor | ☐ |
| 6 | Respaldo completo: `Plataforma - antes de actualizar FECHA` | ☐ |
| 7 | Copié el programa nuevo (robocopy, 0 errores) | ☐ |
| 8 | `pip install` si cambió `requirements.txt` | ☐ |
| 9 | Abrí "2 ABRIR PLATAFORMA.bat" sin errores | ☐ |
| 10 | Revisé la lista del paso 8 | ☐ |

---

## 7. Si algo sale mal: regresar a la versión anterior

1. Cierra la plataforma (Ctrl + C o la X en la ventana negra).
2. Renombra `C:\Plataforma` a `C:\Plataforma - version con falla` (no la borres; sirve para ver qué pasó).
3. Renombra tu respaldo `C:\Plataforma - antes de actualizar FECHA` a `C:\Plataforma`.
4. Abre **2 ABRIR PLATAFORMA.bat** y revisa que todo esté como antes.

**Ojo con lo capturado mientras estuvo la versión nueva.** Al regresar así, también regresa la base de datos
a como estaba antes de actualizar. Si la gente alcanzó a capturar con la versión nueva:

- **Si la mejora NO cambiaba la base de datos** (no había archivos nuevos en `migrations\`): en lugar del paso 3,
  copia **solo el programa** del respaldo (igual que en el paso 5 de la sección 5) y deja el `db.sqlite3`
  actual. Así no se pierde nada.
- **Si SÍ la cambiaba:** regresa todo como dicen los pasos de arriba y vuelvan a capturar lo de ese rato.
  Por eso conviene actualizar justo después de una captura y revisar rápido.

---

## 8. Problemas comunes

| Lo que ves | Qué hacer |
|---|---|
| "Primero corre 1 INSTALAR.bat" | Falta `.venv`. Corre **1 INSTALAR.bat** una vez (no borra datos) y vuelve a abrir. |
| `ModuleNotFoundError: No module named ...` | Falta una librería: haz el paso 6 (`pip install -r requirements.txt`). |
| `no such column` o `no such table` | La base no se puso al día. Corre `.venv\Scripts\python manage.py migrate` y vuelve a abrir. |
| `database is locked` | La plataforma sigue abierta en otra ventana. Ciérrala y vuelve a intentar. |
| La página se ve igual que antes | Revisa la versión al pie. Si es la vieja, el copiado no llegó a `C:\Plataforma`. Si es la nueva, presiona Ctrl + F5. |
| Todos tuvieron que volver a entrar | Se copió o se perdió `secreto.txt`. No pasa nada grave; solo vuelven a entrar. |
| "Server Error (500)" en una página | Mira las últimas líneas de `plataforma.log` en la carpeta del servidor. Si no es claro, regresa (sección 7). |
| El link sale con `:8020` | El puerto 80 estaba ocupado al arrancar. Cierra lo que lo usa o pide ayuda a TI. |

---

## 9. Primera vez en un servidor nuevo (solo una vez)

1. Instala Python 3.12 o más nuevo en el servidor (marca "Add Python to PATH").
2. Copia la carpeta de la plataforma a `C:\Plataforma` **sin** `.venv` (con el robocopy de la sección 4).
3. Si quieres llevarte los datos de tu PC: con la plataforma cerrada en tu PC, copia también `db.sqlite3`
   y `secreto.txt`. Esta es la **única** vez que se copia la base de datos.
4. Doble clic en **1 INSTALAR.bat**.
5. Si otras PCs o celulares no logran entrar, pide a TI abrir en el firewall TCP 80 y 8020, y UDP 5353.
6. **3 ARRANCAR CON WINDOWS.bat** si quieres que arranque sola al iniciar sesión.
7. Pide a TI una IP fija (reserva DHCP) para el servidor.

Los respaldos diarios del servidor quedan en `Documentos\Respaldos Plataforma` del usuario con que se abre.
Conviene que TI copie esa carpeta a otro lugar (por ejemplo, una carpeta de red) por si el servidor falla.
