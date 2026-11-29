@echo off
cd /d "%~dp0"
echo Instalando la Plataforma de Planta...
if not exist .venv\Scripts\python.exe python -m venv .venv || goto error
.venv\Scripts\python -m pip install -q -r requirements.txt || goto error
.venv\Scripts\python manage.py migrate || goto error
.venv\Scripts\python manage.py datos_iniciales || goto error
echo.
echo Listo.
echo Despues abre "2 ABRIR PLATAFORMA.bat".
pause
exit /b 0
:error
echo.
echo Algo fallo. Revisa que Python 3.12 o mas nuevo este instalado y que haya internet para la primera instalacion.
pause
exit /b 1
