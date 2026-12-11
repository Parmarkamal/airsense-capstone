@echo off
setlocal
cd /d "%~dp0"
set "PY_EXE=C:\Users\parma\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"
"%PY_EXE%" scripts\launcher.py start %*
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] AirSense startup failed. Review the message above.
    pause
    exit /b 1
)
endlocal
