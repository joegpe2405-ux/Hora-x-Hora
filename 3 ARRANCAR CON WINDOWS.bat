@echo off
REM Hace que la plataforma arranque sola al iniciar sesion en esta PC (no pide permisos de administrador).
REM Si ya estaba activado, lo desactiva.
set "INICIO=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LANZADOR=%INICIO%\Plataforma de Planta.vbs"
if exist "%LANZADOR%" (
  del "%LANZADOR%"
  echo Listo: la plataforma YA NO arranca sola. Para usarla abre "2 ABRIR PLATAFORMA.bat".
  pause
  exit /b 0
)
> "%LANZADOR%" echo Set s = CreateObject("WScript.Shell")
>> "%LANZADOR%" echo s.CurrentDirectory = "%~dp0"
>> "%LANZADOR%" echo s.Run """%~dp02 ABRIR PLATAFORMA.bat"" auto", 7, False
echo Listo: la plataforma arrancara sola (minimizada) cada vez que inicies sesion en Windows.
echo Para quitarlo, vuelve a abrir este archivo.
echo.
echo Nota: arranca al iniciar sesion. Si la PC se reinicia y nadie entra a Windows, no arranca.
pause
