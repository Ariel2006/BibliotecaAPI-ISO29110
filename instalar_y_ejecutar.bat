@echo off
REM ISO-Guia 29110: instala (la primera vez) y ejecuta el sistema en Windows.
REM Requisito: Python 3.10 o superior instalado con la opcion "Add python.exe to PATH".
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Se necesita Python 3.10 o superior. Descarguelo de https://www.python.org/downloads/
  goto error
)
if not exist ".venv\Scripts\python.exe" (
  echo Creando el entorno virtual .venv ...
  %PY% -m venv .venv || goto error
)
call ".venv\Scripts\activate.bat" || goto error
echo Instalando dependencias ...
python -m pip install --disable-pip-version-check -q -r requirements.txt || goto error
echo Preparando la base de datos (contenido, usuarios de prueba y datos de ejemplo) ...
flask --app run.py inicializar || goto error
echo.
echo  Sistema listo en http://127.0.0.1:5000
echo  Usuario del docente: docente@isoguia.local / Docente2026
echo  Para detenerlo presione Ctrl+C en esta ventana.
echo.
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:5000"
flask --app run.py run
goto :eof
:error
echo.
echo Ocurrio un error. Revise el mensaje anterior o el manual tecnico.
pause
