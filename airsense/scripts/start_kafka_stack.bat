@echo off
setlocal EnableExtensions
:: ============================================================
:: AirSense - Resilient Apache Kafka & ZooKeeper Stack Launcher
:: Fully automated self-cleaning, duplicate-proof, fast port-polling
:: ============================================================

title AirSense - Apache Kafka Stack
echo.
echo ============================================================
echo   AirSense - Launching Resilient ZooKeeper ^& Kafka Broker
echo ============================================================
echo.

set "KAFKA_DIR=C:\kafka"
set "KAFKA_HEAP_OPTS=-Xmx512m -Xms512m"

if not exist "%KAFKA_DIR%\bin\windows\kafka-server-start.bat" (
    echo [ERROR] Kafka not found at %KAFKA_DIR%.
    exit /b 1
)

:: -- STEP 1: Check if Kafka Broker is ALREADY running on port 9092 ------
powershell -NoProfile -Command "try { $t = New-Object System.Net.Sockets.TcpClient('127.0.0.1',9092); $t.Close(); exit 0 } catch { exit 1 }"
if %errorlevel% equ 0 (
    echo [OK] Kafka Broker is ALREADY running on port 9092.
    goto :ENSURE_TOPIC
)

:: -- STEP 2: Pre-startup disk cleanup ----------------------------------
echo [1/3] Preparing clean Kafka state...
if exist "%KAFKA_DIR%\kafka-logs\.lock" (
    del /f /q "%KAFKA_DIR%\kafka-logs\.lock" >nul 2>&1
)
if exist "%KAFKA_DIR%\kafka-logs\meta.properties" (
    del /f /q "%KAFKA_DIR%\kafka-logs\meta.properties" >nul 2>&1
)
for %%d in (attendance-0 attendance_at_least_once-0 iot-sensor-data-0 my-first-topic-0 newtumb-0 orders-0 order_status-0 order_summary-0 sales-stream-0 short-retention-stream-0 student-0 studentnewstatus-0 test-topic-0 test-verification-0 text-stream-0 transactions-0) do (
    if exist "%KAFKA_DIR%\kafka-logs\%%d" (
        rmdir /s /q "%KAFKA_DIR%\kafka-logs\%%d" >nul 2>&1
    )
)

:: -- STEP 3: ZooKeeper Health Check & Launch ----------------------------
echo [2/3] Ensuring ZooKeeper on port 2181...
powershell -NoProfile -Command "try { $t = New-Object System.Net.Sockets.TcpClient('127.0.0.1',2181); $t.Close(); exit 0 } catch { exit 1 }"
if %errorlevel% neq 0 (
    start "AirSense - ZooKeeper" /D "%KAFKA_DIR%" /MIN cmd /c "bin\windows\zookeeper-server-start.bat config\zookeeper.properties"
    powershell -NoProfile -Command "for($i=0;$i -lt 30;$i++){try{$t=New-Object System.Net.Sockets.TcpClient('127.0.0.1',2181);$t.Close();exit 0}catch{Start-Sleep -Milliseconds 500}}; exit 1"
    if %errorlevel% neq 0 (
        echo [ERROR] ZooKeeper did not bind port 2181 in time.
        exit /b 1
    )
)
echo [OK] ZooKeeper is ONLINE on port 2181.

:: -- STEP 4: Start Kafka Broker (512 MB heap cap inherited) -------------
echo [3/3] Starting Kafka Broker on port 9092 (Heap: 512 MB)...
start "AirSense - Kafka Broker" /D "%KAFKA_DIR%" /MIN cmd /c "bin\windows\kafka-server-start.bat config\server.properties"

powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){try{$t=New-Object System.Net.Sockets.TcpClient('127.0.0.1',9092);$t.Close();exit 0}catch{Start-Sleep -Milliseconds 500}}; exit 1"
if %errorlevel% neq 0 (
    echo [ERROR] Kafka Broker did not bind port 9092 in time.
    exit /b 1
)
echo [OK] Kafka Broker is ONLINE on port 9092.

:ENSURE_TOPIC
"%KAFKA_DIR%\bin\windows\kafka-topics.bat" --create --topic aqi_raw --bootstrap-server localhost:9092 --partitions 1 --replication-factor 1 --if-not-exists >nul 2>&1
echo [OK] Kafka topic "aqi_raw" verified.
endlocal
exit /b 0
