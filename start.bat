@echo off
echo === Time Tracker App ===

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo FEHLER: Python nicht gefunden. Bitte Python 3.10+ installieren.
    pause
    exit /b 1
)

cd /d "%~dp0backend"

if not exist ".venv" (
    echo Erstelle virtuelle Umgebung...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo Installiere Abhaengigkeiten...
pip install -r requirements.txt -q

echo.
echo Server startet auf http://localhost:8000
echo Druecke Ctrl+C zum Beenden.
echo.

python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
pause
