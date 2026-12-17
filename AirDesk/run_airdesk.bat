@echo off
setlocal
cd /d "%~dp0"
title AirDesk

if not exist ".venv\Scripts\python.exe" (
    echo [AirDesk] Pershyy zapusk: stvoriuiu v virtualne seredovyshche...
    py -3.11 -m venv .venv
    if errorlevel 1 goto python_error
    echo [AirDesk] Vstanovliuiu zalezhnosti. Tse mozhe tryvaty 2-5 khvylyn...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto install_error
)

".venv\Scripts\python.exe" -c "import sounddevice, vosk" >nul 2>&1
if errorlevel 1 (
    echo [AirDesk] Vstanovliuiu komponenty holosovoho keruvannia...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto install_error
)

".venv\Scripts\python.exe" -m air_desk %*
if errorlevel 1 pause
exit /b 0

:python_error
echo.
echo Python 3.11 ne znaideno. Vstanov Python 3.11 x64 iz python.org
echo i poznach "Add Python to PATH" abo zapusty cherez py launcher.
pause
exit /b 1

:install_error
echo.
echo Ne vdalosia vstanovyty zalezhnosti. Perevir internet i sprobui znovu.
pause
exit /b 1
