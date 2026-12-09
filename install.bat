@echo off
setlocal enabledelayedexpansion

set "DIR=%~dp0"
cd /d "%DIR%"

set "LANG_ARG=%~1"
if "%LANG_ARG%"=="" set "LANG_ARG=pt_BR"

set "PY_CMD="
for %%P in ("py -3.12" "py -3.11" "py -3.10" "python") do (
    if not defined PY_CMD (
        %%~P -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
        if !ERRORLEVEL!==0 set "PY_CMD=%%~P"
    )
)

if not defined PY_CMD (
    echo [Erro] Python 3.10, 3.11 ou 3.12 nao encontrado.
    echo Baixe em https://www.python.org/downloads/ (marque "Add python.exe to PATH"^) e execute install.bat novamente.
    pause
    exit /b 1
)

echo ==^> [1/3] Criando ambiente virtual (.venv^) usando %PY_CMD%...
if not exist "%DIR%.venv\Scripts\python.exe" (
    %PY_CMD% -m venv "%DIR%.venv"
    if errorlevel 1 (
        echo [Erro] Falha ao criar .venv.
        pause
        exit /b 1
    )
)

set "VENV_PY=%DIR%.venv\Scripts\python.exe"

echo ==^> [2/3] Instalando dependencias do Olhar AAC...
"%VENV_PY%" -m pip install --upgrade pip
"%VENV_PY%" -m pip install .
if errorlevel 1 (
    echo [Erro] Falha ao instalar dependencias.
    pause
    exit /b 1
)

echo ==^> [3/3] Baixando modelos offline (idioma: %LANG_ARG%^)...
"%VENV_PY%" -m app.download_models --lang "%LANG_ARG%"

echo.
echo Instalacao concluida! Clique duas vezes em run.bat para abrir o Olhar AAC.
pause
