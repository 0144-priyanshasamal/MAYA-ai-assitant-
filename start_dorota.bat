@echo off
cd /d "%~dp0"

REM Start Dorota server only if port 8000 is not already listening
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul
if errorlevel 1 (
    start "Dorota Server" /min "%~dp0.venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000
    timeout /t 2 /nobreak >nul
)

REM Launch Dorota as a standalone desktop app window (no address bar)
where msedge.exe >nul 2>&1
if not errorlevel 1 (
    start "" msedge.exe --app=http://127.0.0.1:8000/
    exit /b 0
)

where chrome.exe >nul 2>&1
if not errorlevel 1 (
    start "" chrome.exe --app=http://127.0.0.1:8000/
    exit /b 0
)

start "" "http://127.0.0.1:8000/"
