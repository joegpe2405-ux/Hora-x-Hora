# Plataforma de Planta

**Una sola aplicación web para el piso de producción.** Captura de producción hora por hora, control de
lotes con falla (desensamble), digitalización de documentos con el celular y reportes automáticos al chat
del equipo. Corre en una PC de la planta o en un servidor, sin internet y sin licencias de terceros.

![Inicio](docs/capturas/01-inicio.png)

---

## Por qué

- **Un solo usuario y PIN para todo.** Cada persona tiene su rol en cada servicio (líder, gerente, auditor,
  calidad, desensamble, consulta). El líder entra en segundos desde una tableta o un celular.
- **Funciona en la red de la planta.** Se abre desde cualquier navegador; el celular entra escaneando un
  código QR. No necesita nube ni conexión a internet.
- **Los datos no se pierden.** Respaldos automáticos por hora, por día y por mes, comprimidos y revisados, con
  copia opcional a una carpeta de red y un botón para restaurar.
- **Lista para auditoría.** Cada cambio queda en bitácora (quién, cuándo, valor anterior y nuevo), y cada hoja
  de turno se archiva sola como documento imprimible.
- **Crece contigo.** Cada servicio es un módulo; agregar uno nuevo toma unas líneas de código y aparece solo en
  el inicio, la barra y la administración.

## Módulos

### ⏱ Hora x Hora: producción por hora

Reemplaza la hoja de papel de producción por hora.

- Captura por hora en tableta o celular: piezas buenas, defectos por tipo, paros por categoría (minutos) y
  problema. La hoja de turno se genera sola con metas por línea y horario por planta.
- Firma del líder al cerrar el turno y revisión del gerente.
- **Tablero en vivo** del turno actual por línea, que se refresca cada minuto.
- Reportes de **Producción**, **OEE** (disponibilidad, desempeño, calidad), **Paros** (Pareto), **Defectos**,
  **Comparativo** entre líneas y **Auditoría** de hojas; todo exporta a Excel.
- Varias plantas, cada una con sus líneas, metas y centros de trabajo.

| Tablero del turno | Producción por día |
|---|---|
| ![Tablero](docs/capturas/02-hxh-tablero.png) | ![Producción](docs/capturas/03-hxh-produccion.png) |

| OEE | Captura desde el celular |
|---|---|
| ![OEE](docs/capturas/04-hxh-oee.png) | ![Captura](docs/capturas/10-hxh-captura-celular.png) |

### ⚙ Desensamble: lotes con falla

Control de folios para producto rechazado, de la detección al resultado final.

- Flujo con etapas y responsables: **Auditor** levanta el folio → **Calidad** valida y decide scrap o
  recuperar por falla y operación → **Desensamble** captura componentes recuperados y a scrap → **Final**.
- Folios de **válvula completa** o de **componentes sueltos (raw)**, con BOM por modelo y números de parte.
- Bandejas por rol, tablero de pendientes, alertas de folios con más de 24 h esperando.
- **Dashboard** con fallas más frecuentes, resultado por modelo y línea, % de recuperación y tiempos por etapa.
- Exporta a Excel, imprime el folio y tiene una pestaña de consulta de solo lectura para auditores.

| Dashboard | Detalle del folio |
|---|---|
| ![Dashboard](docs/capturas/05-desensamble-dashboard.png) | ![Folio](docs/capturas/07-desensamble-folio.png) |

### 📷 Digitalizar Documentos

- Foto con la cámara del celular → se elige tipo de documento, fecha, línea y turno → se guarda como **PDF**
  en la carpeta compartida, ordenado por tipo, año y mes.
- Modo **escaneado** (blanco y negro, recorte automático, archivo ligero) o a color; varias hojas por PDF.
- Si la red no responde, el PDF espera en la PC y se sube solo después.

<img src="docs/capturas/08-digitalizar-celular.png" alt="Digitalizar" width="320">

### 💬 Avisos automáticos (DingTalk)

- Reporte cada hora a uno o varios grupos de chat: folios levantados, validados y cerrados, scrap y
  recuperado, fallas principales, pendientes; y producción por línea contra la meta.
- Gráfica del día como imagen, horario y días configurables, botón de prueba e historial de envíos.

### 🔧 Administración

Usuarios, roles y PIN; plantas y líneas; catálogos de cada servicio (modelos, metas, defectos, paros,
plantillas de turno, fallas, operaciones, BOM); ajustes de seguridad, respaldos y nombre de la plataforma.
Ordenada por sistema, para que cada responsable vea solo lo suyo.

![Administración](docs/capturas/09-administracion.png)

---

## Arquitectura

| | |
|---|---|
| Lenguaje y framework | Python 3.12+, Django 5.2 |
| Base de datos | SQLite en modo WAL (un archivo, varios usuarios a la vez) |
| Servidor web | Waitress (Windows o Linux), puerto 80 u 8020 |
| Red local | Nombre `plataforma.local` (mDNS) y acceso por QR |
| Exportaciones | Excel (openpyxl), PDF e imágenes (Pillow) |
| Licencias | Firma Ed25519 (cryptography), revisada sin internet |
| Pruebas | pytest: 720 pruebas automáticas |

```
nucleo/        inicio, entrar/salir, diseño, ajustes, respaldos y restauración
cuentas/       usuarios, PIN y roles por servicio
catalogo/      plantas, líneas y operaciones, compartidas por todos los servicios
horaxhora/     servicio Hora x Hora
desensamble/   servicio Desensamble
documentos/    servicio Digitalizar Documentos
avisos/        reportes automáticos a chat (DingTalk)
plataforma/    configuración de Django
scripts/       servidor (servir.py) y catálogos de ejemplo
docs/          guía de uso, manual de actualización y capturas
```

## Instalación rápida (Windows)

1. Instala Python 3.12 o más nuevo.
2. Doble clic en **`1 INSTALAR.bat`**: crea la base y el usuario `admin` con PIN `123456` (cámbialo).
3. Doble clic en **`2 ABRIR PLATAFORMA.bat`**: respalda, arranca y abre el navegador.
4. Opcional: **`3 ARRANCAR CON WINDOWS.bat`** para que arranque sola al iniciar sesión.

Para probar sin tocar datos reales: **`4 PROBAR CON DATOS DEMO.bat`** crea una base de ejemplo con usuarios,
una hoja de turno y 40 folios (entra con `admin` / `123456`).

En Linux o macOS:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate && .venv/bin/python manage.py datos_iniciales
.venv/bin/python scripts/servir.py
```

Configuración por variables de entorno (`PLAT_NOMBRE`, `PLAT_DB_PATH`, `PLAT_RESPALDOS`, `PLAT_HOSTS`,
`PLAT_TIME_ZONE`…): ver el inicio de `plataforma/settings.py`.

## Adaptarla a una planta nueva

- **Logo:** reemplaza `nucleo/static/img/logo.jpg` (cuadrado, 400×400).
- **Nombre:** Administración → General: ajustes, o la variable `PLAT_NOMBRE`.
- **Plantas, líneas, metas y horarios:** Administración.
- **Modelos por línea:** `scripts/modelos.csv` → `manage.py cargar_modelos scripts/modelos.csv`.
- **BOM de Desensamble:** `desensamble/datos/BOM_nuevo.csv` → `manage.py cargar_bom`.
- **Operaciones por línea:** `catalogo/datos/operaciones.csv` → `manage.py cargar_operaciones`.
- **Líderes con PIN en lote:** `manage.py cargar_lideres archivo.csv`.

Los catálogos que vienen en el paquete (líneas, modelos, BOM y números de parte) son **ficticios**, solo de ejemplo.

## Licencias

Sin licencia, la plataforma funciona completa **30 días de evaluación**. Con una licencia activada funcionan los
servicios que incluye hasta que vence; luego hay **15 días de gracia** y después queda en **solo consulta** (se ve
y exporta todo, pero no se captura). Los datos nunca se borran.

Las licencias son un texto firmado digitalmente que se revisa sin internet. Se activan en **Licencia** (al pie de
cada página) y se emiten con `scripts/licencias/emitir.py`, que solo funciona en la PC del titular.

- [Cómo emitir licencias](docs/licencias/COMO-EMITIR-LICENCIAS.md) (para quien vende la plataforma)
- [Contrato de licencia de uso](docs/licencias/CONTRATO-DE-LICENCIA.md) (plantilla)

## Documentación

- [Guía de uso y administración](docs/GUIA-DE-USO.md)
- [Manual para actualizar sin perder datos](docs/MANUAL-PARA-ACTUALIZAR.md)

## Pruebas

```bash
.venv/bin/python -m pytest
```

## Licencia

Software propietario. Todos los derechos reservados. Ver [LICENSE](LICENSE) y el
[contrato de licencia](docs/licencias/CONTRATO-DE-LICENCIA.md).
