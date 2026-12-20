# AirSense — Real-Time Urban Air Quality Forecasting & Grounded GenAI Health Advisory Platform

[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![Kafka](https://img.shields.io/badge/Apache%20Kafka-3.7-black.svg)](https://kafka.apache.org/)
[![TimescaleDB](https://img.shields.io/badge/TimescaleDB-2.16-00A3E0.svg)](https://www.timescale.com/)
[![LightGBM](https://img.shields.io/badge/LightGBM-4.5-orange.svg)](https://lightgbm.readthedocs.io/)
[![Ollama](https://img.shields.io/badge/Ollama-Llama--3.2--3B-purple.svg)](https://ollama.ai/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.40-FF4B4B.svg)](https://streamlit.io/)
[![Tests](https://img.shields.io/badge/Tests-123%2F123%20Passing-brightgreen.svg)]()

> **Academic Context**: M.Sc. IT (Business Intelligence & Analytics), Semester 3 Capstone Project  
> **Institution**: Centre for Professional Courses (CPC), Gujarat University  
> **Team**: Parmar Kamal (`202527600007`) · Pandya Krushna (`202527600006`) · Jadeja Meetrajsinh (`202527600001`)  
> **Guide**: Ms. Swati Solanki  
> **Architecture**: 100% Local Deployment | ₹0 Cloud Cost | Hardware-Capped Laptop Operation

---

## 🌍 Executive Summary

**AirSense** is an end-to-end distributed data engineering, predictive machine learning, business intelligence, and grounded conversational intelligence platform designed for urban air quality management across six major Indian cities (**Delhi, Ahmedabad, Mumbai, Pune, Bengaluru, Gandhinagar**).

1. **Real-Time Streaming Pipeline**: Apache Kafka streaming engine (`aqi_raw`) ingesting live WAQI and Open-Meteo observations into a TimescaleDB hypertable (`aqi_readings`) with Pydantic v2 validation.
2. **Self-Healing & Offline Resilience**: Automated station freshness monitoring with live Open-Meteo ECMWF CAMS fallback, 48-hour shutdown gap auto-healing, and automatic `Replay-Backup` mode when internet is unavailable.
3. **48-Hour Machine Learning Forecasting**: LightGBM multi-step recursive regressor generating 48-hour AQI projections (`RMSE 7.61` vs. persistence baseline), TreeSHAP explainability, expanding confidence cones, and covariate drift monitoring.
4. **Grounded GenAI Health Advisory**: 100% local RAG pipeline embedding WHO 2021 Air Quality Guidelines and CPCB NAAQS standards into ChromaDB (`all-MiniLM-L6-v2` offline-cached), queried via local Ollama (`llama3.2:3b`) with domain guardrails, medical disclaimers, and instant `ChromaDB Fast Grounded` fallback.
5. **Interactive Analytics, BI & Experience Lab**:
   - **Streamlit Operational Dashboard** (`http://localhost:8501`): Live Telemetry + Policy What-If Simulator, India Folium GIS Map, BI Analytics & CPCB/US-EPA Divergence Lab, 48-Hour Forecast, AI Health Advisor, and Pipeline Health Monitor.
   - **Experience Lab** (`http://localhost:8501/Experience_Lab`): 100% offline 3D Breathing Lungs, Live Smog Reality Lens, and QR "Scan-to-Breathe" Mobile Companion (`http://localhost:8000`).
   - **Power BI Star Schema**: Automated Kimball-style CSV export (`dim_city`, `dim_date`, `dim_time`, `fact_aqi_readings`).

---

## 🏛️ System Architecture

```text
                             [External Ingestion Layer]
                    WAQI API (Live) ────► Open-Meteo API (Live Fallback)
                                      │   └─► 7-Day Replay Backup (Offline Mode)
                                      ▼
                        [Apache Kafka Streaming Engine]
                            Topic: `aqi_raw` (Port 9092)
                                      │
                                      ▼
                        [Pydantic v2 Validation Consumer]
                                      │
                                      ▼
                         [TimescaleDB Time-Series Engine]
                          Hypertable: `aqi_readings` (Port 5433)
                                      │
          ┌───────────────────────────┼───────────────────────────┐
          ▼                           ▼                           ▼
[LightGBM Forecasting]      [ChromaDB + Ollama RAG]      [UI & BI Layer]
 • 48-Hour Multi-Step        • WHO / CPCB Guidelines      • Streamlit Dashboard (8501)
 • RMSE 7.61 vs Baseline     • Offline MiniLM + Llama3.2  • Experience Lab + Mobile (8000)
 • TreeSHAP + Drift Monitor  • Strict Domain Guardrails   • Power BI Star-Schema Export
```

---

## 🚀 Quick Start / 1-Click Startup

### Prerequisites
- Windows 11 (or Linux/macOS with minor script adjustments)
- Python 3.11+
- Docker Desktop (TimescaleDB on port `5433`)
- Local Apache Kafka (`C:\kafka`, port `9092`, ZooKeeper on `2181`)
- Local Ollama running `llama3.2:3b` (port `11434`)

### 1. Clone & Install Dependencies
```bash
git clone https://github.com/Parmarkamal/airsense-capstone.git
cd airsense-capstone/airsense
pip install -r requirements.txt
```

### 2. 1-Click Full End-to-End Startup (Recommended)
From `airsense/`:
```powershell
.\START_AIRSENSE.bat
```
This automatically launches Docker Desktop / TimescaleDB (`5433`), Ollama (`11434`) with model warm-up, ZooKeeper (`2181`) + Kafka (`9092`) with automatic lock recovery, the Kafka consumer, the live ingestion daemon, Power BI CSV export, Mobile Companion (`8000`), and the Streamlit Dashboard (`8501`).

- **Main Dashboard**: `http://localhost:8501`
- **Experience Lab (3D Lungs & QR)**: `http://localhost:8501/Experience_Lab`
- **Mobile Companion**: `http://localhost:8000` (scan QR from Experience Lab)
- **Clean Shutdown**: `.\STOP_AIRSENSE.bat`

### 3. Pre-Viva Check & Automated Tests
```powershell
# 5-point infrastructure + import + pytest check
.\scripts\run_viva_check.bat

# Full automated test suite (123 tests)
python -m pytest tests/ -q
```

### 4. Zero-DB / Zero-Kafka Offline Experience Lab Demo
```powershell
.\LAUNCH_EXPERIENCE_LAB.bat
# Stop cleanly:
.\STOP_EXPERIENCE_LAB.bat
```

---

## 📁 Repository Structure

```text
capstone_project/
├── airsense/
│   ├── START_AIRSENSE.bat / STOP_AIRSENSE.bat         ← 1-Click Full Platform Start/Stop
│   ├── LAUNCH_EXPERIENCE_LAB.bat / STOP_...           ← Instant Offline 3D & QR Demo
│   ├── HOW_TO_RUN_AIRSENSE.md                         ← Detailed Runbook & Troubleshooting
│   ├── common/                                        ← Config loaders, logging & CPCB NAQI math
│   ├── ingestion/                                     ← Hybrid WAQI/Open-Meteo, daemon & offline replay
│   ├── consumer/                                      ← Kafka consumer, Pydantic v2 & SQLAlchemy DB helpers
│   ├── ml/                                            ← LightGBM 48h forecasting engine & production model
│   ├── rag/                                           ← ChromaDB vector store & Ollama Health Advisor
│   ├── dashboard/                                     ← Streamlit Dashboard & 99_Experience_Lab.py
│   ├── mobile_companion/                              ← LAN QR smartphone companion server (Port 8000)
│   ├── scripts/                                       ← Launcher, viva check, Power BI export & batch tools
│   ├── tests/                                         ← 123 Unit & Integration tests (100% passing)
│   ├── report_assets/                                 ← Report & pitch-deck generators, logos, figures
│   ├── report_output/                                 ← Final Capstone Report & 6-Slide Intro Pitch Deck
│   └── config.yaml                                    ← System configuration
└── README.md                                          ← Project Documentation
```

---

## 📝 Latest Release Notes

- **Database & Pandas 3.x Compatibility**: Added native SQLAlchemy Core helpers (`read_sql_df`, `write_df_to_table`) in `airsense/consumer/db.py`, resolving `pandas 3.1.2` + `SQLAlchemy 2.0.36` query/insert failures across the dashboard, Experience Lab, ML forecasting, and Power BI export.
- **Cold-Start & Offline Resilience**: Hardened `scripts/launcher.py` with automatic ZooKeeper session-expiry recovery and Kafka retry, Ollama background warm-up, `HF_HUB_OFFLINE=1` local ChromaDB loading, and automatic `Replay-Backup` fallback in `fetch_aqi.py` when offline.
- **Windows Batch Reliability**: Normalized all `.bat` scripts to `CRLF` and fixed parenthesis parsing in `scripts/run_viva_check.bat` (`Passed: 5 / 5`).
- **Executive Presentation Deliverables**: Added `airsense/report_assets/build_intro_ppt.py` and generated the 6-slide widescreen `AirSense_Intro_Pitch_Deck.pptx` and `AirSense_Intro_Pitch_Deck.pdf` alongside `AirSense_Capstone_Report_Final.docx`/`.pdf` in `airsense/report_output/`.
- **Verified**: `123 / 123` `pytest` tests passing; all 6 dashboard views, Experience Lab, Mobile Companion, Kafka streaming, TimescaleDB, and RAG (`llama3.2:3b`) verified live.
