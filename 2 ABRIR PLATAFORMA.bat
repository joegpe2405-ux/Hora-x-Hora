@echo off
cd /d "%~dp0"
REM Usa el puerto 80 (link sin numero); si esta ocupado, el 8020.
REM Respaldos: en Documentos\Respaldos Plataforma (uno por dia 30 dias, uno por hora 48 horas, y uno por mes 24 meses). Si cambias la carpeta, cambiala igual en "5 RESTAURAR UN RESPALDO.bat":
if not defined PLAT_RESPALDOS set "PLAT_RESPALDOS=%USERPROFILE%\Documents\Respaldos Plataforma"
REM Archivo de auditoria de Hora x Hora: una copia de cada hoja, en una carpeta por mes. Se puede cambiar aqui (por ejemplo a la carpeta de red):
if not defined PLAT_ARCHIVO_HXH set "PLAT_ARCHIVO_HXH=%USERPROFILE%\Documents\Archivo Hora x Hora"
if not exist .venv\Scripts\python.exe (
  echo Primero corre "1 INSTALAR.bat".
  pause
  exit /b 1
)
.venv\Scripts\python -c "import segno, zeroconf, PIL, cryptography" >nul 2>&1 || .venv\Scripts\python -m pip install -q -r requirements.txt
REM Primero el respaldo (revisado) y despues los cambios de la actualizacion (si los hay)
.venv\Scripts\python manage.py respaldar --antes-de-actualizar
if errorlevel 3 (
  echo.
  echo ============================================================
  echo   ALTO: la base de datos parece danada. NO abras la plataforma.
  echo   Usa "5 RESTAURAR UN RESPALDO.bat" o pide ayuda.
  echo ============================================================
  pause
  exit /b 1
)
if errorlevel 1 echo *** No se pudo sacar el respaldo, el error sale arriba. La plataforma abre de todos modos.
.venv\Scripts\python manage.py migrate --noinput >nul
if errorlevel 1 (
  echo.
  echo ============================================================
  echo   La actualizacion no se pudo aplicar, el error sale arriba.
  echo   Tus datos estan a salvo: hay una copia de antes en
  echo   "%PLAT_RESPALDOS%\antes-de-actualizar".
  echo   No abras la plataforma hasta corregirlo.
  echo ============================================================
  pause
  exit /b 1
)
REM Al arrancar con Windows ("auto") no abre el navegador
if /i not "%~1"=="auto" set PLAT_ABRIR_NAVEGADOR=1
.venv\Scripts\python scripts\servir.py
pause
