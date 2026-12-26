@echo off
setlocal
cd /d "%~dp0"
title Mamoi Bypass Automatico
set "PYTHONPATH="
set "PYTHONHOME="
set "NOX_MODE=local"
set "NOX_OPEN=1"
if exist ".venv\Scripts\python.exe" goto check
echo Preparando Mamoi Bypass. La primera instalacion requiere internet.
where py.exe >nul 2>nul
if not errorlevel 1 (
    py -3.12 -m venv .venv 2>nul
    if not errorlevel 1 goto check
)
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -m venv .venv
    if not errorlevel 1 goto check
)
if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
    "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" -m venv .venv
    if not errorlevel 1 goto check
)
where py.exe >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv
    if not errorlevel 1 goto check
)
python -m venv .venv
if errorlevel 1 (
    echo Instala Python 3.12 de 64 bits con pip y vuelve a abrir INICIAR.cmd.
    goto fail
)
:check
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 (
    echo Se requiere Python 3.12 o posterior. Instala Python 3.12 y extrae la app en otra carpeta.
    goto fail
)
".venv\Scripts\python.exe" -c "import flask,waitress,mutagen,imageio_ffmpeg,numpy" >nul 2>nul
if not errorlevel 1 goto run
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt
if errorlevel 1 goto fail
:run
if /i "%~1"=="pruebas" (
    ".venv\Scripts\python.exe" -m unittest discover -s tests -v
    if errorlevel 1 goto fail
    exit /b 0
)
".venv\Scripts\python.exe" app.py
if not errorlevel 1 exit /b 0
:fail
echo Revisa los mensajes y la seccion de ayuda de LEEME.md.
pause
exit /b 1
