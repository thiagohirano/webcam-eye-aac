@echo off
setlocal enabledelayedexpansion

set "DIR=%~dp0"
cd /d "%DIR%"

if not exist "%DIR%.venv\Scripts\python.exe" (
    if exist "%DIR%install.bat" (
        echo Ambiente ainda nao configurado. Executando install.bat...
        call "%DIR%install.bat"
    )
)

if not exist "%DIR%logs" mkdir "%DIR%logs"
set "LOG=%DIR%logs\olhar.log"

if exist "%DIR%.venv\Scripts\python.exe" (
    set "PYTHON=%DIR%.venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)

:loop
echo [%date% %time%] Starting Olhar AAC... >> "%LOG%"
"%PYTHON%" -m app.main %* 2>> "%LOG%"
set "RC=%ERRORLEVEL%"
echo [%date% %time%] Olhar AAC exited with code %RC% >> "%LOG%"

if "%RC%"=="0" exit /b 0
if "%RC%"=="130" exit /b 0
if "%RC%"=="-1073741510" exit /b 0

timeout /t 2 /nobreak >nul
goto loop
