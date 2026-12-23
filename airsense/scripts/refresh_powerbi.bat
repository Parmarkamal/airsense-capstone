@echo off
setlocal
REM AirSense — 1-Click Live + Power BI Data Refresher
REM 1) Pulls latest live telemetry into TimescaleDB (gracefully continues if offline)
REM 2) Exports updated Kimball Star Schema CSVs into data\powerbi\

echo ========================================================
echo   AirSense: Fetching Live Telemetry and Exporting Power BI...
echo ========================================================

cd /d "%~dp0\.."
set "PY_EXE=C:\Users\parma\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

"%PY_EXE%" -c "from common.config import load_settings; from consumer.db import create_db_engine; from dashboard.data_access import refresh_live_telemetry; eng = create_db_engine(load_settings()); print('Live telemetry:', refresh_live_telemetry(eng, timeout_s=6))"
"%PY_EXE%" scripts\export_powerbi_data.py

echo.
echo ========================================================
echo   Export Finished!
echo   Now in Power BI Desktop, click 'Refresh' (Home ribbon).
echo ========================================================
if "%~1"=="" pause
endlocal

