# 🌬️ AirSense — Master Startup Guide & End-to-End Runbook
*M.Sc. IT (Business Intelligence & Analytics) | Capstone Project*

This guide gives you the **fastest, zero-mistake way** to launch the entire **AirSense** platform (TimescaleDB, ZooKeeper, Kafka, Consumer, Live Hybrid Ingestion Daemon, Ollama RAG LLM, Power BI CSV export, Mobile Companion, and Streamlit Dashboard) end-to-end.

---

## ⚡ Method 1: 1-Click Full End-to-End Startup (Recommended)

Instead of opening 6 separate PowerShell windows and typing manual commands, run **one command** from `airsense/`:

```powershell
cd C:\STUDY\MSC_BI_Analytics\sem_03\capstone_project\airsense
.\START_AIRSENSE.bat
```
*(Or simply double-click `START_AIRSENSE.bat` in Windows Explorer.)*

### What `START_AIRSENSE.bat` Automates in Order
1. **Docker & TimescaleDB (`localhost:5433`)**: Auto-launches Docker Desktop if stopped, runs `docker compose up -d`, and waits until PostgreSQL accepts `SELECT 1`.
2. **Ollama Local LLM (`localhost:11434`)**: Starts `ollama serve` minimized if it isn't already running (`llama3.2:3b`).
3. **ZooKeeper (`2181`) & Kafka Broker (`9092`)**: Cleans stale Windows lock files, caps JVM heap (`-Xmx512m -Xms512m`), waits for ports `2181` & `9092`, and ensures topic `aqi_raw` exists.
4. **Kafka Consumer (`consumer/kafka_consumer.py`)**: Starts minimized (duplicate-proof) to validate messages via Pydantic v2 and insert into TimescaleDB.
5. **Live Hybrid Ingestion Daemon (`ingestion/fetch_daemon.py`)**: Starts minimized (duplicate-proof), immediately fetches fresh WAQI + Open-Meteo data for all 6 cities (updating **Last Ingestion** live!) and refreshes Power BI star-schema CSVs (`scripts/export_powerbi_data.py`).
6. **Mobile Companion (`8000`) & Streamlit Dashboard (`8501`)**: Starts both minimized, runs `scripts/check_status.py`, and opens **`http://localhost:8501`** automatically.

### Clean Shutdown (1-Click)
When finished, stop all services cleanly (preserving your TimescaleDB volume) with:
```powershell
.\STOP_AIRSENSE.bat
```

---

## 🎯 Method 2: Fast Offline / Experience Lab Modes (No Internet or No Kafka)

| Mode | Command | Best For |
| :--- | :--- | :--- |
| **Experience Lab Only** (Zero DB / Zero Kafka) | `.\LAUNCH_EXPERIENCE_LAB.bat` | Instant 5-second demo of 3D Breathing Lungs, Smog Lens & QR Mobile Companion (`8000` + `8501`). Stop with `.\STOP_EXPERIENCE_LAB.bat`. |
| **Full Offline Replay** (TimescaleDB + 7-Day CSV) | `.\scripts\run_offline_demo.bat` | Full multi-tab dashboard using TimescaleDB + 7-day backup replay with **zero internet**. |

---

## 📌 Architecture Ports & Services Quick Reference

| Component | Technology | Endpoint / Port | Purpose |
| :--- | :--- | :--- | :--- |
| **Storage Engine** | TimescaleDB (Docker) | `localhost:5433` | Time-series hypertable (`aqi_readings`) |
| **Cluster Coordinator** | Apache ZooKeeper | `localhost:2181` | Coordinates Kafka broker state |
| **Streaming Broker** | Apache Kafka (`C:\kafka`) | `localhost:9092` | Real-time event topic (`aqi_raw`) |
| **Stream Consumer** | Python (`kafka_consumer.py`) | Background | Pydantic v2 validation + DB persistence |
| **Live Ingestion** | Python (`fetch_daemon.py`) | Background (hourly) | Hybrid WAQI + Open-Meteo producer |
| **Local GenAI LLM** | Ollama (`llama3.2:3b`) | `localhost:11434` | Grounded RAG Health Advisor + ChromaDB |
| **Mobile Companion** | Python (`server.py`) | `http://localhost:8000` | QR "Scan-to-Breathe" smartphone web app |
| **Main Dashboard** | Streamlit | `http://localhost:8501` | Telemetry, Map, BI, 48h ML Forecast, RAG, Experience Lab |

---

## 🧪 Verification & Health Commands

Check live service ports and run all 122 automated tests anytime from `airsense/`:

```powershell
# Quick port & service readiness check
python scripts/check_status.py

# Pre-viva 5-point diagnostic (services + Python imports + pytest)
.\scripts\run_viva_check.bat

# Full automated test suite (122 tests)
python -m pytest tests/ -q
```

---

## 🎬 Live Streaming Demo Flow (For Presentation / Viva)

1. Run `.\START_AIRSENSE.bat` before entering the room (or live in ~20 seconds).
2. Open **`http://localhost:8501`** — point out the **Total Events Ingested** counter and **Last Ingestion** timestamp in the left sidebar.
3. To trigger an instant live ingestion cycle on demand (instead of waiting for the hourly daemon):
   ```powershell
   .\scripts\run_fetcher.bat
   ```
   This immediately fetches all 6 cities (WAQI + Open-Meteo fallback), streams them through Kafka -> Consumer -> TimescaleDB, and refreshes `data/powerbi/*.csv`.
4. Click **Refresh Dashboard** (or wait for auto-refresh) — the sidebar counter and city cards update live.
5. Switch to **🤖 AI Health Advisor** (grounded in `data/chroma_db/` + `llama3.2:3b`) or **Experience Lab** (`http://localhost:8501/Experience_Lab`) to demonstrate the 3D Lungs and QR Mobile Companion (`http://localhost:8000`).

---

## 🛠️ Manual Terminal-by-Terminal Reference (Only Needed for Debugging)

If you ever want to inspect each service in its own visible PowerShell window, run these in order:

```powershell
# Terminal 1 — TimescaleDB (Docker Desktop must be open)
cd C:\STUDY\MSC_BI_Analytics\sem_03\capstone_project\airsense
docker compose up -d

# Terminal 2 — ZooKeeper
cd C:\kafka
.\bin\windows\zookeeper-server-start.bat .\config\zookeeper.properties

# Terminal 3 — Kafka Broker (with 512 MB heap cap)
cd C:\kafka
$env:KAFKA_HEAP_OPTS = "-Xmx512m -Xms512m"
.\bin\windows\kafka-server-start.bat .\config\server.properties

# Terminal 4 — Kafka Consumer
cd C:\STUDY\MSC_BI_Analytics\sem_03\capstone_project\airsense
python consumer/kafka_consumer.py

# Terminal 5 — Live Ingestion (daemon for continuous, or fetch_aqi.py for 1-shot)
cd C:\STUDY\MSC_BI_Analytics\sem_03\capstone_project\airsense
python ingestion/fetch_daemon.py

# Terminal 6 — Ollama + Mobile Companion + Streamlit Dashboard
ollama serve
cd C:\STUDY\MSC_BI_Analytics\sem_03\capstone_project\airsense
Start-Process python -ArgumentList "mobile_companion/server.py" -WindowStyle Minimized
python -m streamlit run dashboard/app.py
```

---

## 🔧 Troubleshooting Checklist

| Issue | Cause | Fix |
| :--- | :--- | :--- |
| `Last Ingestion` shows an old date | Consumer is running without any producer/fetcher | Run `.\START_AIRSENSE.bat` (starts `fetch_daemon.py`) or run `.\scripts\run_fetcher.bat`. |
| `Docker Daemon: OFFLINE` | Docker Desktop is closed | `START_AIRSENSE.bat` auto-launches Docker Desktop, or open it manually and wait for the green whale icon. |
| `FATAL: password authentication failed on port 5432` | Native Windows Postgres is on `5432` | AirSense uses port **`5433`** in `.env` and `config.yaml`. |
| `Cannot connect to Kafka on 9092` | Stale `.lock` / `meta.properties` or ZooKeeper not up | Run `.\scripts\start_kafka_stack.bat` (auto-cleans stale locks and starts both). |
| `Out of memory / laggy laptop` | Default Kafka JVM heap is too large | `start_kafka_stack.bat` and `START_AIRSENSE.bat` enforce `-Xmx512m -Xms512m`. |
| `Knowledge Base: Not Built` | ChromaDB index missing | Run once: `python rag/build_knowledge_base.py`. |
| `Streamlit` not recognized | Not on global PATH | Always invoke via `python -m streamlit run dashboard/app.py`. |
