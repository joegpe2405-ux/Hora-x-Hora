# Plataforma de Planta · Guía de uso y administración

Una sola página para los servicios de la planta:

- **Hora x Hora**: captura de producción por hora, hojas de turno, tablero y reportes de OEE, paros y defectos.
- **Desensamble**: folios de lotes con falla (auditor → Calidad → Desensamble → final), tablero y dashboard.
- **Digitalizar Documentos**: foto con el celular → PDF ordenado en la carpeta de red.
- **Avisos a DingTalk**: reporte automático cada hora a grupos de chat.

Un solo usuario y PIN para todo. Cada persona tiene un rol en cada servicio
(por ejemplo, líder en Hora x Hora y consulta en Desensamble). En **Desensamble** y en **Hora x Hora** una
persona puede tener más de un rol (por ejemplo Auditor e Ingeniero de Calidad): se agregan dos renglones del
mismo servicio y ve las pantallas de los dos. El **administrador de la plataforma** ve y hace todo, y es quien
da los roles en **Administración → Usuarios**.

**Administración** está ordenada por sistema: *General* (plantas y líneas: aquí se dan de alta y se activan),
*Todos los usuarios*, y luego una sección por sistema con lo suyo. Hora x Hora: líneas (metas y defectos), modelos,
paros, plantillas, objetivos y sus usuarios. Desensamble: líneas (operaciones), modelos (BOM), fallas y sus usuarios.
Digitalizar Documentos: tipos, carpeta de la red y sus usuarios. En «Usuarios de …» solo salen quienes tienen acceso
a ese sistema y solo se editan sus roles de ese sistema; «Quitar el acceso» no borra a la persona.

Hora x Hora pide usuario y PIN para entrar, y cada rol ve sus pestañas:

| Rol | Ve |
|---|---|
| Líder de línea | Solo **Captura**, con sus líneas (las que tiene marcadas en Administración → Usuarios), y la hoja de turno de esas líneas para confirmarla |
| Gerente de producción | Tablero, Producción, OEE, Paros, Defectos, Comparativo, **Auditoría** y las hojas de todas las líneas |
| Administrador | Todo |

## Instalar (una vez)

Necesitas Python 3.12 o más nuevo.

1. Doble clic en **1 INSTALAR.bat**. Crea la base y el usuario `admin` con PIN `123456` (cámbialo).
2. **2 ABRIR PLATAFORMA.bat** respalda la base, arranca y abre el navegador.

Si en otra PC los celulares no logran entrar, pide a TI abrir en el firewall de Windows TCP 80 y 8020, y UDP 5353.

## Uso diario

- Abre **2 ABRIR PLATAFORMA.bat** y deja la ventana abierta. La ventana muestra los links.
- Usa el puerto **80**, así el link no lleva número: `http://IP-DE-ESTA-PC/`. Si el 80 está ocupado, usa el 8020.
- En la plataforma, **📱 Abrir en celular** muestra el link y un código QR para escanear.
- `http://plataforma.local/` también funciona en iPhone, Windows y la mayoría de los Android recientes.
  Si un celular no lo abre, usa el link con la IP.
- Para que el link nunca cambie, pide a TI una **reserva de IP (DHCP)** para esta PC. Si además te dan un
  nombre en el DNS (por ejemplo `plataforma`), funciona en todos los equipos sin escribir la IP.
- Hora x Hora → **Producción**: piezas buenas por día contra la meta, por línea y planta (exporta a Excel).
- Tabletas de captura: `/horaxhora/`. El líder escribe su usuario y su PIN, y
  entra directo a sus líneas (si tiene una sola, directo a la hora actual). Su sesión se cierra sola al guardar
  la hora, al confirmar el turno o tras 2 minutos sin uso. Para confirmar un turno se firma otra vez con el PIN.
- **3 ARRANCAR CON WINDOWS.bat**: la plataforma arranca sola (minimizada) al iniciar sesión en Windows.
  No pide permisos de administrador. Para quitarlo, se abre otra vez.
- Respaldos: ver «Respaldos y cómo restaurar» abajo.
- Auditoría de Hora x Hora: las hojas con datos nunca se borran. Hora x Hora → **Auditoría** busca cualquier hoja
  por fecha, línea y turno, con quién capturó, quién confirmó y su historial de cambios (y exporta la lista a Excel).
  Además, cada hoja de un día terminado se guarda sola como archivo en `Documentos\Archivo Hora x Hora\AAAA\AAAA-MM\`
  (se abre con el navegador y se imprime). Para guardarlo en la carpeta de red, cambia `PLAT_ARCHIVO_HXH` en
  "2 ABRIR PLATAFORMA.bat".

## Respaldos y cómo restaurar

Todo (Desensamble, Hora x Hora, usuarios, ajustes) vive en un solo archivo, `db.sqlite3`. Varios celulares y PCs
pueden guardar a la vez: cada guardado espera su turno (hasta 20 s) y queda escrito en disco al terminar.

- En `Documentos\Respaldos Plataforma`: uno por día (30 días), uno por mes en `mensuales` (2 años) y, mientras la
  plataforma está abierta, uno por cada hora en que hubo capturas en `por-hora` (48 horas). Cada respaldo se revisa
  al sacarlo; si sale dañado no se borra ningún respaldo viejo y la ventana lo avisa.
- Cada respaldo se guarda comprimido (`….sqlite3.zip`, unas 10 veces más chico). «5 RESTAURAR UN RESPALDO.bat» los descomprime solo; para abrir uno a mano: clic derecho → Extraer todo.
- Al abrir la plataforma después de una actualización se guarda además una copia en `antes-de-actualizar` (las
  10 últimas). Si la actualización falla, la plataforma no abre y tus datos se quedan como estaban.
- **Copia fuera de esta PC**: en Administración → General: ajustes → Respaldos, escribe una carpeta de la red (de
  otra computadora) y guarda. Desde ahí cada respaldo se copia solo también allá, y el botón **Respaldar y subir a
  la red ahora** saca un respaldo de ese momento y sube todo lo que allá falte. Ahí mismo se ve cuándo fue el último.
  En la red queda así: `<carpeta>\Plataforma de Planta\` con `diarios`, `por-hora`, `mensuales`,
  `antes-de-actualizar` y un `LEEME.txt` que explica cómo restaurar (también si esta PC se descompone).
- **5 RESTAURAR UN RESPALDO.bat**: cierra la ventana de la plataforma, abre este archivo, escoge el respaldo por
  número (dice cuántos folios trae y la hora del último) y escribe SI. La base de antes queda en
  `antes-de-restaurar`, así que se puede deshacer. Después abre «2 ABRIR PLATAFORMA.bat».
- Los comandos de datos ficticios (`cargar_demo`, `cargar_demo_desensamble`) solo corren en `db_demo.sqlite3`, y
  `preparar_lanzamiento` ya no borra la base real sin `--borrar-datos-reales`.

## Reporte cada hora a DingTalk

Mientras la plataforma está abierta, manda a un grupo de DingTalk un reporte corto de Desensamble de la hora que
acaba de terminar: folios levantados, validados, cerrados (scrap y recuperadas) y cancelados; el acumulado del día
(piezas por línea, lo que Calidad marcó, el resultado de Desensamble y las 3 fallas principales) y los pendientes.

1. En DingTalk: grupo → Configuración → Bots → Agregar robot → **Custom** (webhook). En seguridad marca
   **Additional Signature** y copia el secreto (SEC…). Al terminar copia la **Webhook URL**.
2. En la plataforma: **Administración → General: avisos a DingTalk → Robots de DingTalk → Agregar**. Pega la URL y el
   secreto, elige días y horario y guarda. El secreto no se vuelve a mostrar (para cambiarlo, escribe el nuevo).
3. Botón **Enviar mensaje de prueba** (arriba a la derecha): si llega, esta PC sí sale a DingTalk. Si no, el aviso dice
   por qué (secreto, URL, o la red/proxy de la planta: hay un campo «Proxy» por si TI lo pide).
   **Ver cómo se ve el reporte** lo muestra sin enviarlo.

- Cada envío trae la hora anterior (el de las 15:00 trae de 14:00 a 15:00). «Minuto de envío» lo atrasa unos minutos.
- Para dejar de enviar: quita «enviar reportes a este grupo». Se pueden tener varios grupos, cada uno con su horario.
- Historial en «Mensajes enviados». Si la plataforma estuvo cerrada a la hora del envío, lo manda al abrir si no han
  pasado 20 minutos; si DingTalk o la red fallan, reintenta cada 2 minutos (hasta 5 veces).
- A mano: `.venv\Scripts\python manage.py avisos_dingtalk --ver` (muestra el reporte), `--prueba`, `--revisar`.
- **Hora x Hora** (casilla «reporte de Hora x Hora»): mensaje aparte, a su propio minuto (25 por omisión, después de
  los minutos de gracia de captura). Por línea: la hora que terminó (real / meta, NG, paro y problema, o «sin
  capturar») y lo que lleva del día (total, paros y defectos principales, avance contra la meta).
- **Barras con texto** (casilla «gráficas de barras dentro del mensaje»): cuadros de colores en el mismo mensaje.
- Para agregar otro sistema: su función en `avisos/reportes.py`, su casilla en `RobotDingTalk` y en `REPORTES`.
- **Gráfica (imagen)**: el robot de webhook no puede subir imágenes. Hace falta una «aplicación interna» de DingTalk
  (open-dev.dingtalk.com, con la función de Robot y permiso para subir archivos y mandar mensajes de robot a grupos).
  Su Client ID y Client Secret van en el robot, sección «Gráfica (imagen)». La plataforma dibuja la gráfica del día
  (fallas principales y piezas por línea, scrap / recuperar / sin veredicto), la sube y la pone dentro del mensaje.
  Si DingTalk no la muestra así, se llena «ID del grupo» y la manda el robot de la app. Si la gráfica falla, el texto
  sale de todos modos. Usa Pillow (se instala solo al abrir «2 ABRIR PLATAFORMA»).

## Probar con datos ficticios

- **4 PROBAR CON DATOS DEMO.bat** abre la plataforma con `db_demo.sqlite3`. Si no existe, la crea sola con catálogos de
  ejemplo (modelos por línea, centros de trabajo, metas, BOM), usuarios de prueba, una hoja de turno y 40 folios. Tu base real
  `db.sqlite3` no se toca.
- Entra con `admin` / `123456`; líderes `laura` / `1234` (LIN2-4), `paola` / `2345` (EMP y LIN5); gerente
  `gerente` / `9999`; Desensamble `auditor1`, `calidad1`, `desensamble1` / `1234`.
- Para volver a la real, cierra esa ventana y abre **2 ABRIR PLATAFORMA.bat**. Si la normal ya estaba abierta,
  la demo se abre en el puerto 8020.

## BOM de Desensamble (componentes de cada modelo)

- El BOM sale de `desensamble\datos\BOM_nuevo.csv`: es tu **Excel de BOM guardado como CSV**, tal cual (el que viene es de ejemplo). Cada
  renglón es un componente del modelo, en ese orden. Lo que diga el Excel se pone igual: `#N/D`, `#¡REF!` o vacío.
- Para cambiarlo: corrige el Excel, haz **Guardar como → CSV UTF-8 (delimitado por comas)**, reemplaza ese archivo y
  corre en la carpeta de la plataforma: `.venv\Scripts\python manage.py cargar_bom`.
- Para solo revisar si la plataforma coincide con el archivo: `.venv\Scripts\python manage.py cargar_bom --revisar`
- Si el archivo trae un error (renglón sin componente, número de parte guardado como número o como 1.01E+12), no se
  cambia nada y te dice qué renglón corregir.
- Lo que sale del BOM y ya está en algún folio no se borra: se desactiva, y ese folio conserva sus piezas.

## Operaciones de cada línea

- La **Operación** va en cada falla y es obligatoria, en **válvula completa** y en **raw**
  (Falla | Operación | Veredicto | Piezas). Las piezas de raw ya no llevan operación
  (Componente | No. de parte | Disposición | Cantidad). La cantidad va al final en todas las etapas. Solo salen las
  operaciones de la línea del folio; si se cambia la línea, se vuelven a elegir. Llega a la Validación 2 (Calidad la
  puede corregir renglón por renglón), a Desensamble, al detalle y al Excel (hoja Fallas). En el celular cada
  renglón se ve como tarjeta.
- Salen de `catalogo\datos\operaciones.csv`: la hoja **OPERACIONES** de tu base de datos de planta guardada como
  CSV, tal cual (la que viene es de ejemplo). Una línea con bloque de excepciones usa solo sus operaciones; una línea sin bloque (en el ejemplo, LIN5) usa la
  lista general (APLICA A = TODAS). La nota de la hoja (p. ej. OP 2045 y OP 3025) se muestra al elegirla.
- Para cambiarlas: corrige la hoja, **Guardar como → CSV UTF-8**, reemplaza ese archivo y corre
  `.venv\Scripts\python manage.py cargar_operaciones` (o `--revisar` para solo comparar). Si la hoja trae algo que no
  se entiende (línea que no existe, la misma operación dos veces con datos distintos), no cambia nada.
- Una operación que sale de la hoja y ya está en algún folio no se borra: se desactiva y el folio la conserva.
- También se ven en Administración → Líneas (cada línea con sus operaciones).

## Folios raw: disposición por pieza

- Un folio **raw** lleva también su **Plan de retrabajo (fallas)**, con las mismas celdas que válvula completa
  (Falla | Operación | Veredicto | Piezas) y las mismas reglas: al menos una falla, cada una con su operación de la
  línea, su veredicto y sus piezas. Se ve en Validación 2, Desensamble, el detalle, el Excel (hoja Fallas) y la
  gráfica de fallas más frecuentes. La cantidad total y el plan scrap/recuperar de un raw siguen saliendo de sus
  piezas (no se suman las fallas, para no contar dos veces).
- En **raw** cada componente con cantidad lleva su **disposición** (Scrap o Recuperar), como el veredicto de las fallas
  en válvula completa. El auditor la elige, Calidad la puede corregir en la Validación 2 y Desensamble la ve junto a
  cada pieza. Cuenta en el dashboard y sale en el Excel.

## PIN de cada persona

- El PIN lo asigna el administrador en **Administración → Usuarios** (de 4 a 6 números). Cada persona entra
  directo con él; la plataforma no le pide cambiarlo.
- La columna **Tiene PIN** dice quién ya tiene. Si alguien lo olvida, se le escribe uno nuevo y se guarda.

## Cómo está hecha

Django 5.2 + SQLite + Waitress. Carpetas:

| Carpeta | Qué tiene |
|---|---|
| `nucleo/` | inicio, entrar/salir, diseño (marca de agua, barra, animaciones), respaldos, importación |
| `cuentas/` | usuarios, PIN y roles por servicio (`Acceso`) |
| `catalogo/` | plantas y líneas, compartidas por todos los servicios |
| `horaxhora/` | el servicio Hora x Hora |
| `desensamble/` | el servicio Desensamble |
| `documentos/` | Digitalizar Documentos (foto → PDF a la red) |
| `avisos/` | reportes automáticos a DingTalk |

Pruebas: `.venv\Scripts\python -m pytest`

## Agregar un servicio nuevo

1. `.venv\Scripts\python manage.py startapp miservicio`
2. En `miservicio/apps.py` declara el servicio:

   ```python
   from nucleo.modulos import Modulo

   class MiservicioConfig(AppConfig):
       name = "miservicio"
       modulo = Modulo(
           clave="miservicio", nombre="Mi servicio", icono="★",
           descripcion="Una línea para la tarjeta del inicio.",
           url="miservicio:inicio",
           roles=(("operador", "Operador"), ("consulta", "Consulta")),
       )
   ```
3. Agrégalo a `INSTALLED_APPS` en `plataforma/settings.py` y a `plataforma/urls.py`
   (`path("miservicio/", include("miservicio.urls"))`).
4. Sus plantillas extienden `base.html` para tener el mismo diseño. Para saber el rol de alguien:
   `request.user.rol_en("miservicio")` (el administrador de la plataforma siempre puede todo:
   `request.user.es_admin`). Si una persona puede tener varios roles en el servicio, pon
   `varios_roles=True` en su `Modulo` y usa `request.user.roles_en("miservicio")`.

Con eso aparece solo en el inicio, en la barra de servicios y en el selector de roles de Administración.
Usa `catalogo.Linea` y `catalogo.Planta` en lugar de crear sus propias líneas.

## Digitalizar Documentos

- Tarjeta **📷 Digitalizar Documentos** en el inicio. La abre quien tiene el rol **Digitaliza documentos** (y el
  administrador). El rol se da en Administración → Usuarios de Digitalizar
  Documentos.
- Se contesta: **tipo de documento**, **fecha**, **línea** y **turno**, y se toma la foto con la cámara del celular
  (o se elige de la galería). Si son varias hojas, se toma una foto de cada una; cada hoja se puede girar o quitar.
- **Escaneado** (por omisión) pasa la foto a blanco y negro, recorta la mesa alrededor de la hoja y la deja ligera;
  **A color** la deja como salió. Todo se junta en un **PDF** (unos 100 a 250 KB por hoja) y regresa al inicio.
- Se guarda así en la carpeta de la red: `Tipo\Año\Mes\LÍNEA AAAA-MM-DD Turno N.pdf`
  (ej. `Hora por Hora\2026\11 Noviembre\LIN2 2026-11-23 Turno 1.pdf`). Si ya existe, se agrega `(2)`, nunca se pisa.
- **Administración → Carpeta de la red**: la ruta completa, mejor como `\\SERVIDOR\Carpeta\…` que con letra (`Z:\`).
  La cuenta de Windows con la que corre la plataforma debe poder escribir ahí. Ahí mismo dice si la carpeta se encuentra.
- **Administración → Tipos de documento**: las respuestas de «¿Qué tipo de documento es?» (agregar, cambiar orden,
  desactivar). Cada tipo es su propia carpeta en la red.
- **Administración → Documentos digitalizados**: quién subió qué y cuándo, con link para abrir el PDF.
- Si la red no responde (o aún no hay carpeta), el PDF se guarda en `documentos_pendientes\` de esta PC y se pasa solo
  a la red después: al subir otro documento, al abrir Digitalizar, al guardar la carpeta en Administración o con la
  acción «Pasar a la red ahora». La copia de la PC se borra solo cuando la de la red quedó completa.
- La cámara se abre con la app normal del celular: funciona con el link `http://` de siempre, sin permisos extra.
