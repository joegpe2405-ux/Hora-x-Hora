@echo off
cd /d "%~dp0"
REM Abre la plataforma con la base de PRUEBA (db_demo.sqlite3). Tu base real (db.sqlite3) no se toca.
REM Para regresar a la real: cierra esta ventana y abre "2 ABRIR PLATAFORMA.bat".
if not exist .venv\Scripts\python.exe (
  echo Primero corre "1 INSTALAR.bat".
  pause
  exit /b 1
)
set "PLAT_DB_PATH=%~dp0db_demo.sqlite3"
if not exist db_demo.sqlite3 (
  echo Creando la base demo con datos ficticios...
  .venv\Scripts\python manage.py migrate --noinput >nul
  .venv\Scripts\python manage.py datos_iniciales
  .venv\Scripts\python manage.py cargar_modelos scripts\modelos.csv
  .venv\Scripts\python manage.py cargar_demo
  .venv\Scripts\python manage.py cargar_demo_desensamble
)
echo ============================================================
echo   MODO DEMO: datos ficticios. Lo que captures aqui NO llega
echo   a la base real. Cierra la plataforma normal antes de seguir.
echo   Entra con: admin / 123456   (lider: laura / 1234)
echo ============================================================
echo.
set "PLAT_DB_PATH=%~dp0db_demo.sqlite3"
set "PLAT_RESPALDOS=%~dp0respaldos-demo"
set "PLAT_NOMBRE=Plataforma DEMO"
set PLAT_RESPALDO_AUTO=0
set PLAT_ABRIR_NAVEGADOR=1
.venv\Scripts\python manage.py migrate --noinput >nul
.venv\Scripts\python scripts\servir.py
pause
