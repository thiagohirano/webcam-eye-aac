@echo off
setlocal enabledelayedexpansion

set "DIR=%~dp0"
cd /d "%DIR%"

set "LANG_ARG=%~1"
if "%LANG_ARG%"=="" set "LANG_ARG=en_US"

set "PY_CMD="
for %%P in ("py -3.12" "py -3.11" "py -3.10" "python") do (
    if not defined PY_CMD (
        %%~P -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
        if !ERRORLEVEL!==0 set "PY_CMD=%%~P"
    )
)

if not defined PY_CMD (
    echo [Error] Python 3.10, 3.11, or 3.12 was not found.
    echo Download it from https://www.python.org/downloads/ (check "Add python.exe to PATH"^) and run install.bat again.
    pause
    exit /b 1
)

echo ==^> [1/3] Creating virtual environment (.venv^) using %PY_CMD%...
if not exist "%DIR%.venv\Scripts\python.exe" (
    %PY_CMD% -m venv "%DIR%.venv"
    if errorlevel 1 (
        echo [Error] Failed to create .venv.
        pause
        exit /b 1
    )
)

set "VENV_PY=%DIR%.venv\Scripts\python.exe"

echo ==^> [2/3] Installing Olhar AAC dependencies...
"%VENV_PY%" -m pip install --upgrade pip
"%VENV_PY%" -m pip install .
if errorlevel 1 (
    echo [Error] Failed to install dependencies.
    pause
    exit /b 1
)

echo ==^> [3/3] Downloading offline models (language: %LANG_ARG%^)...
"%VENV_PY%" -m app.download_models --lang "%LANG_ARG%"

echo.
echo Installation complete! Double-click run.bat to launch Olhar AAC.
pause
