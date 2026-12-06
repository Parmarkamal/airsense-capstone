@echo off
setlocal EnableExtensions
title AirSense Experience Lab Launcher
cd /d "%~dp0"

set "PY_EXE=C:\Users\parma\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\python.exe"
if not exist "%PY_EXE%" (
    set "PY_EXE=python"
)

echo ============================================================
echo   AirSense Experience Lab — 100%% Offline Demo Launcher
echo ============================================================
echo [1/4] Clearing ports 8000 and 8501 if already in use...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000,8501 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 4 } | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }"

echo [2/4] Starting Mobile Companion Server (Port 8000)...
start "AirSense Mobile Companion (Port 8000)" /MIN cmd /c "cd /d "%~dp0" && "%PY_EXE%" mobile_companion\server.py"

echo [3/4] Starting AirSense Streamlit Server (Port 8501)...
start "AirSense Experience Lab (Port 8501)" /MIN cmd /c "cd /d "%~dp0" && "%PY_EXE%" -m streamlit run dashboard\app.py --server.headless true --server.port 8501 --browser.gatherUsageStats false"

echo [4/4] Waiting for Streamlit on http://localhost:8501 ...
"%PY_EXE%" -c "import socket, time, sys; [sys.exit(0) if (lambda s: (s.settimeout(0.3), r := s.connect_ex(('127.0.0.1', 8501)), s.close(), r == 0)[-1])(socket.socket()) else time.sleep(0.4) for _ in range(50)]"

echo Opening AirSense Experience Lab in default browser...
start "" "http://localhost:8501/Experience_Lab"
echo.
echo [READY] Both servers are running minimized.
echo         Run STOP_EXPERIENCE_LAB.bat when finished to shut them down cleanly.
endlocal
