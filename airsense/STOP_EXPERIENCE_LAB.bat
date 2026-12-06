@echo off
setlocal EnableExtensions
title Stop AirSense Experience Lab
echo Stopping AirSense Experience Lab servers on ports 8000 and 8501...

powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000,8501 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 4 } | ForEach-Object { Write-Host ('  Terminating PID ' + $_); Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }"

echo [OK] Ports 8000 and 8501 are now free.
endlocal
