@echo off
cd /d "%~dp0"
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw "%~dp0casino.py"
    exit /b
)
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0casino.py"
    exit /b
)
echo Nie znaleziono pythonw ani pyw. Zainstaluj Pythona z Tcl/Tk.
pause
