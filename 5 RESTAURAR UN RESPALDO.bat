@echo off
cd /d "%~dp0"
REM Regresa la base a un respaldo. Antes guarda la base actual (se puede deshacer).
REM Debe ser la misma carpeta de respaldos que en "2 ABRIR PLATAFORMA.bat":
if not defined PLAT_RESPALDOS set "PLAT_RESPALDOS=%USERPROFILE%\Documents\Respaldos Plataforma"
echo ============================================================
echo   RESTAURAR UN RESPALDO
echo   1. Cierra primero la ventana negra de la plataforma.
echo   2. Escoge el respaldo por numero (el mas nuevo sale arriba).
echo   Lo capturado despues de ese respaldo deja de verse, pero
echo   la base de antes queda guardada en "antes-de-restaurar".
echo ============================================================
echo.
.venv\Scripts\python manage.py restaurar
pause
