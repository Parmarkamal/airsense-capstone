"""
AirSense — 1-Click End-to-End Platform Orchestrator
File: scripts/launcher.py

Usage:
    python scripts/launcher.py start [--no-browser]
    python scripts/launcher.py stop
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
if str(AIRSENSE_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRSENSE_ROOT))

KAFKA_DIR = Path(r"C:\kafka")
DOCKER_DESKTOP_EXE = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")
SW_SHOWMINNOACTIVE = 7
CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

OBSOLETE_KAFKA_TOPICS = (
    "attendance-0",
    "attendance_at_least_once-0",
    "iot-sensor-data-0",
    "my-first-topic-0",
    "newtumb-0",
    "orders-0",
    "order_status-0",
    "order_summary-0",
    "sales-stream-0",
    "short-retention-stream-0",
    "student-0",
    "studentnewstatus-0",
    "test-topic-0",
    "test-verification-0",
    "text-stream-0",
    "transactions-0",
)


def is_port_open(host: str, port: int, timeout: float = 0.8) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for_port(host: str, port: int, timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if is_port_open(host, port, timeout=0.5):
            return True
        time.sleep(0.4)
    return False


def spawn_minimized(
    cmd: list[str],
    *,
    cwd: Path = AIRSENSE_ROOT,
    env: dict[str, str] | None = None,
    no_window: bool = False,
) -> subprocess.Popen[bytes]:
    kwargs: dict[str, object] = {
        "cwd": str(cwd),
        "env": env or os.environ.copy(),
    }
    if os.name == "nt":
        if no_window:
            kwargs["creationflags"] = CREATE_NO_WINDOW
        else:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = SW_SHOWMINNOACTIVE
            kwargs["startupinfo"] = si
            kwargs["creationflags"] = CREATE_NEW_CONSOLE
    return subprocess.Popen(cmd, **kwargs)  # type: ignore[arg-type]


def is_ollama_online() -> bool:
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/tags",
            headers={"User-Agent": "AirSense"},
        )
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_python_pids(script_substr: str) -> list[int]:
    if os.name != "nt":
        return []
    ps = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*"
        + script_substr
        + "*' } | Select-Object -ExpandProperty ProcessId"
    )
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=8,
    )
    pids: list[int] = []
    for line in res.stdout.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return pids


def kill_listeners_on_ports(ports: list[int]) -> None:
    if os.name != "nt":
        return
    port_list = ",".join(str(p) for p in ports)
    ps = (
        f"Get-NetTCPConnection -LocalPort {port_list} -State Listen -ErrorAction SilentlyContinue | "
        "Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 4 } | "
        "ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=10)


def check_db_ready() -> bool:
    try:
        from sqlalchemy import text
        from common.config import load_settings
        from consumer.db import create_db_engine

        eng = create_db_engine(load_settings())
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        eng.dispose()
        return True
    except Exception:
        return False


def ensure_timescaledb() -> bool:
    print("[1/6] Checking Docker & TimescaleDB (Port 5433)...")
    docker_ok = subprocess.run(["docker", "info"], capture_output=True).returncode == 0
    if not docker_ok:
        if DOCKER_DESKTOP_EXE.exists():
            print("      Docker Desktop is stopped. Launching Docker Desktop...")
            subprocess.Popen([str(DOCKER_DESKTOP_EXE)])
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
                    docker_ok = True
                    break
                time.sleep(2)
        if not docker_ok:
            print("[ERROR] Docker Desktop is not running. Open Docker Desktop and retry.")
            return False

    subprocess.run(["docker", "compose", "up", "-d"], cwd=str(AIRSENSE_ROOT), check=False)

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if check_db_ready():
            print("[OK]  TimescaleDB is ONLINE on port 5433.")
            return True
        time.sleep(1)

    print("[ERROR] TimescaleDB on port 5433 did not accept connections in time.")
    return False


def _warmup_ollama_async() -> None:
    """Pre-load the configured LLM into Ollama memory in the background."""
    code = (
        "import json, urllib.request; "
        "from common.config import load_settings; "
        "m = load_settings().get('ollama', {}).get('model', 'llama3.2:3b'); "
        "req = urllib.request.Request('http://127.0.0.1:11434/api/generate', "
        "data=json.dumps({'model': m, 'prompt': 'hi', 'stream': False, 'keep_alive': '60m', 'options': {'num_predict': 1}}).encode(), "
        "headers={'Content-Type': 'application/json'}); "
        "urllib.request.urlopen(req, timeout=45).read()"
    )
    try:
        spawn_minimized([sys.executable, "-c", code], no_window=True)
    except Exception:
        pass


def ensure_ollama() -> None:
    print("[2/6] Checking Ollama Local LLM (Port 11434)...")
    if is_ollama_online():
        print("[OK]  Ollama is ONLINE on port 11434.")
        _warmup_ollama_async()
        return

    ollama_exe = shutil.which("ollama")
    if ollama_exe:
        print("      Starting Ollama server...")
        spawn_minimized([ollama_exe, "serve"], no_window=True)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if is_ollama_online():
                print("[OK]  Ollama is ONLINE on port 11434.")
                _warmup_ollama_async()
                return
            time.sleep(0.5)

    print("[WARN] Ollama offline - AI Health Advisor will use CPCB offline fallback.")


def clean_kafka_locks() -> None:
    kafka_logs = KAFKA_DIR / "kafka-logs"
    for fname in (".lock", "meta.properties"):
        p = kafka_logs / fname
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
    for topic_dir in OBSOLETE_KAFKA_TOPICS:
        p = kafka_logs / topic_dir
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)


def _start_kafka_broker() -> bool:
    print("      Starting Kafka Broker (Port 9092, Heap: 512 MB)...")
    kafka_env = os.environ.copy()
    kafka_env["KAFKA_HEAP_OPTS"] = "-Xmx512m -Xms512m"
    spawn_minimized(
        [
            "cmd",
            "/c",
            r"bin\windows\kafka-server-start.bat",
            r"config\server.properties",
        ],
        cwd=KAFKA_DIR,
        env=kafka_env,
    )
    return wait_for_port("127.0.0.1", 9092, 45)


def ensure_kafka() -> tuple[bool, bool]:
    """Ensure ZooKeeper and Kafka are online. Returns (ok, kafka_was_restarted)."""
    print("[3/6] Checking ZooKeeper (2181) & Kafka Broker (9092)...")
    if not (KAFKA_DIR / "bin" / "windows" / "kafka-server-start.bat").exists():
        print(f"[ERROR] Kafka not found at {KAFKA_DIR}.")
        return False, False

    kafka_was_restarted = False
    if not is_port_open("127.0.0.1", 9092):
        kafka_was_restarted = True
        clean_kafka_locks()
        zk_was_running = is_port_open("127.0.0.1", 2181)
        if not zk_was_running:
            print("      Starting ZooKeeper (Port 2181)...")
            spawn_minimized(
                [
                    "cmd",
                    "/c",
                    r"bin\windows\zookeeper-server-start.bat",
                    r"config\zookeeper.properties",
                ],
                cwd=KAFKA_DIR,
            )
            if not wait_for_port("127.0.0.1", 2181, 25):
                print("[ERROR] ZooKeeper did not bind port 2181 in time.")
                return False, False
        else:
            # ZooKeeper sessionTimeout is 6000ms; wait so any prior /brokers/ids/0 expires cleanly
            time.sleep(6.5)
        print("[OK]  ZooKeeper is ONLINE on port 2181.")

        if not _start_kafka_broker():
            print("[WARN] First Kafka start timed out — cleaning locks and retrying after ZK session expiry...")
            clean_kafka_locks()
            time.sleep(7.0)
            if not _start_kafka_broker():
                print("[ERROR] Kafka Broker did not bind port 9092 in time.")
                return False, False

    print("[OK]  Kafka Broker is ONLINE on port 9092.")

    topics_bat = KAFKA_DIR / "bin" / "windows" / "kafka-topics.bat"
    subprocess.run(
        [
            "cmd",
            "/c",
            str(topics_bat),
            "--create",
            "--topic",
            "aqi_raw",
            "--bootstrap-server",
            "localhost:9092",
            "--partitions",
            "1",
            "--replication-factor",
            "1",
            "--if-not-exists",
        ],
        cwd=str(KAFKA_DIR),
        capture_output=True,
        check=False,
    )
    # Wait until partition 0 has an elected leader so Cycle 1 never times out
    for _ in range(10):
        desc = subprocess.run(
            [
                "cmd",
                "/c",
                str(topics_bat),
                "--describe",
                "--topic",
                "aqi_raw",
                "--bootstrap-server",
                "localhost:9092",
            ],
            cwd=str(KAFKA_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        if "Leader:" in (desc.stdout or "") and "Leader: none" not in (desc.stdout or ""):
            break
        time.sleep(1.0)
    print('[OK]  Kafka topic "aqi_raw" verified.')
    return True, kafka_was_restarted


def ensure_consumer_and_ingestion(force_restart: bool = False) -> None:
    print("[4/6] Ensuring Kafka Consumer (TimescaleDB writer)...")
    consumer_pids = find_python_pids("kafka_consumer.py")
    if consumer_pids and not force_restart:
        print("[OK]  Kafka Consumer is ALREADY running.")
    else:
        for pid in consumer_pids:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, check=False)
        spawn_minimized([sys.executable, str(AIRSENSE_ROOT / "consumer" / "kafka_consumer.py")])
        time.sleep(2.0)
        print("[OK]  Kafka Consumer started.")

    print("[5/6] Ensuring Live Hybrid Ingestion Daemon (WAQI + Open-Meteo)...")
    daemon_pids = find_python_pids("fetch_daemon.py")
    if daemon_pids and not force_restart:
        print("[OK]  Live Ingestion Daemon is ALREADY running.")
    else:
        for pid in daemon_pids:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, check=False)
        spawn_minimized([sys.executable, str(AIRSENSE_ROOT / "ingestion" / "fetch_daemon.py")])
        print("[OK]  Live Ingestion Daemon started (Cycle 1 fetching now, then hourly).")

    # Refresh Power BI star-schema CSVs asynchronously once Cycle 1 lands
    spawn_minimized(
        [
            sys.executable,
            "-c",
            "import time, subprocess, sys; time.sleep(25); subprocess.run([sys.executable, 'scripts/export_powerbi_data.py'], check=False)",
        ],
        no_window=True,
    )


def ensure_web_apps(open_browser: bool) -> bool:
    print("[6/6] Starting Mobile Companion (8000) & Streamlit Dashboard (8501)...")
    kill_listeners_on_ports([8000, 8501])

    spawn_minimized([sys.executable, str(AIRSENSE_ROOT / "mobile_companion" / "server.py")])
    spawn_minimized(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "dashboard/app.py",
            "--server.headless",
            "true",
            "--server.port",
            "8501",
            "--browser.gatherUsageStats",
            "false",
        ]
    )

    if wait_for_port("127.0.0.1", 8501, 25):
        print("[OK]  Streamlit Dashboard is ONLINE on http://localhost:8501")
    else:
        print("[WARN] Streamlit is still warming up on port 8501.")

    if wait_for_port("127.0.0.1", 8000, 5):
        print("[OK]  Mobile Companion is ONLINE on http://localhost:8000")

    print()
    subprocess.run([sys.executable, str(AIRSENSE_ROOT / "scripts" / "check_status.py")], cwd=str(AIRSENSE_ROOT), check=False)
    print()
    print("  Dashboard URL     : http://localhost:8501")
    print("  Experience Lab    : http://localhost:8501/Experience_Lab")
    print("  Mobile Companion  : http://localhost:8000")
    print("  Shutdown Command  : .\\STOP_AIRSENSE.bat")
    print()

    if open_browser:
        webbrowser.open("http://localhost:8501")
    return True


def cmd_start(open_browser: bool) -> int:
    print("=" * 72)
    print("  AirSense - 1-Click Full End-to-End Platform Launcher")
    print("=" * 72)
    if not ensure_timescaledb():
        return 1
    ensure_ollama()
    kafka_ok, kafka_restarted = ensure_kafka()
    if not kafka_ok:
        return 1
    ensure_consumer_and_ingestion(force_restart=kafka_restarted)
    ensure_web_apps(open_browser=open_browser)
    return 0


def cmd_stop() -> int:
    print("=" * 72)
    print("  AirSense - Stopping All Project Services Cleanly")
    print("=" * 72)
    print("[1/4] Stopping Streamlit (8501) & Mobile Companion (8000)...")
    kill_listeners_on_ports([8000, 8501])

    print("[2/4] Stopping Kafka Consumer & Ingestion Daemon...")
    for target in ("kafka_consumer.py", "fetch_daemon.py"):
        for pid in find_python_pids(target):
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, check=False)

    print("[3/4] Stopping Kafka Broker & ZooKeeper...")
    if (KAFKA_DIR / "bin" / "windows" / "kafka-server-stop.bat").exists():
        subprocess.run(["cmd", "/c", str(KAFKA_DIR / "bin" / "windows" / "kafka-server-stop.bat")], capture_output=True, check=False)
    if (KAFKA_DIR / "bin" / "windows" / "zookeeper-server-stop.bat").exists():
        subprocess.run(["cmd", "/c", str(KAFKA_DIR / "bin" / "windows" / "zookeeper-server-stop.bat")], capture_output=True, check=False)
    time.sleep(1.5)
    if os.name == "nt":
        ps = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -like 'java*' -and ($_.CommandLine -like '*kafka.Kafka*' -or $_.CommandLine -like '*QuorumPeerMain*') } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, check=False)

    print("[4/4] Stopping TimescaleDB container (preserving volume)...")
    subprocess.run(["docker", "compose", "stop"], cwd=str(AIRSENSE_ROOT), capture_output=True, check=False)
    print("[OK]  All AirSense services stopped cleanly.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AirSense 1-Click Launcher")
    parser.add_argument("action", choices=["start", "stop"])
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser tab")
    args = parser.parse_args()
    if args.action == "start":
        return cmd_start(open_browser=not args.no_browser)
    return cmd_stop()


if __name__ == "__main__":
    raise SystemExit(main())
