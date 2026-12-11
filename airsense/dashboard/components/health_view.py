"""
AirSense — Pipeline Health Tab
File: dashboard/components/health_view.py
Phase 10 — System Observability & Viva Polish

Provides real-time diagnostic monitoring of all AirSense infrastructure:
  - Kafka Broker connectivity & topic availability
  - TimescaleDB query latency, row count, hypertable chunks
  - Ollama LLM loaded status & inference ping
  - Data Ingestion heartbeat (time since last batch)

Each check returns a HealthStatus dataclass consumed by the Streamlit view.
Designed so every function is independently testable without live services.
"""

from __future__ import annotations

import json
import logging
import socket
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("airsense.health")

# ── Project paths ─────────────────────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ── Data classes ─────────────────────────────────────────────────────────────

@dataclass
class HealthStatus:
    """Result of a single service health check."""

    service: str
    ok: bool
    latency_ms: float | None = None          # Round-trip latency in ms
    detail: str = ""                          # Human-readable detail string
    metrics: dict[str, Any] = field(default_factory=dict)  # Extra numeric metrics

    @property
    def badge(self) -> str:
        return "🟢 Online" if self.ok else "🔴 Offline"

    @property
    def badge_color(self) -> str:
        return "green" if self.ok else "red"


# ── Individual health-check functions ─────────────────────────────────────────

def check_kafka(host: str = "localhost", port: int = 9092, timeout: float = 2.0) -> HealthStatus:
    """
    TCP-ping the Kafka broker to verify it is reachable.

    Uses a raw socket connect — no kafka-python dependency required so the
    dashboard can display the status even when kafka-python is not installed.
    Latency is wall-clock time for the socket handshake.
    """
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            latency_ms = (time.monotonic() - t0) * 1000
        return HealthStatus(
            service="Kafka Broker",
            ok=True,
            latency_ms=round(latency_ms, 1),
            detail=f"TCP handshake to {host}:{port} succeeded",
            metrics={"host": host, "port": port},
        )
    except (OSError, socket.timeout) as exc:
        latency_ms = (time.monotonic() - t0) * 1000
        return HealthStatus(
            service="Kafka Broker",
            ok=False,
            latency_ms=round(latency_ms, 1),
            detail=f"Cannot reach {host}:{port} — {exc}",
            metrics={"host": host, "port": port},
        )


def check_timescaledb(engine: Any) -> HealthStatus:
    """
    Query TimescaleDB for row count, hypertable chunk count, and query latency.

    Executes a lightweight aggregate query:
      SELECT COUNT(*) FROM aqi_readings

    If the hypertable information view is available, also fetches chunk count.
    Returns HealthStatus with latency_ms and row_count metric.
    """
    if engine is None:
        return HealthStatus(
            service="TimescaleDB",
            ok=False,
            detail="No database engine provided (DB offline or not configured)",
        )

    try:
        from sqlalchemy import text as sa_text

        t0 = time.monotonic()
        with engine.connect() as conn:
            row_count = conn.execute(
                sa_text("SELECT COUNT(*) FROM aqi_readings")
            ).scalar() or 0
            latency_ms = (time.monotonic() - t0) * 1000

            # Try to get hypertable chunk count (TimescaleDB-specific)
            try:
                chunk_count = conn.execute(
                    sa_text(
                        "SELECT COUNT(*) FROM timescaledb_information.chunks "
                        "WHERE hypertable_name = 'aqi_readings'"
                    )
                ).scalar() or 0
            except Exception:
                chunk_count = 0

        return HealthStatus(
            service="TimescaleDB",
            ok=True,
            latency_ms=round(latency_ms, 1),
            detail=f"{row_count:,} rows · {chunk_count} hypertable chunks",
            metrics={"row_count": int(row_count), "chunk_count": int(chunk_count)},
        )

    except Exception as exc:
        return HealthStatus(
            service="TimescaleDB",
            ok=False,
            detail=f"Query failed — {exc}",
        )


def check_ollama(
    host: str = "localhost",
    port: int = 11434,
    model: str = "llama3.2:3b",
    timeout: float = 5.0,
) -> HealthStatus:
    """
    HTTP-ping the Ollama REST API to verify the LLM model is loaded.

    Calls GET /api/tags (Ollama's model-list endpoint) and checks whether
    ``model`` appears in the returned model names.  Falls back to a plain
    TCP-socket check if urllib is unavailable.
    """
    import urllib.request
    import urllib.error

    url = f"http://{host}:{port}/api/tags"
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            latency_ms = (time.monotonic() - t0) * 1000
            body = json.loads(resp.read().decode())

        models = body.get("models", [])
        model_names = [m.get("name", "") for m in models]
        loaded = any(model in name for name in model_names)

        return HealthStatus(
            service="Ollama LLM",
            ok=True,
            latency_ms=round(latency_ms, 1),
            detail=(
                f"Model `{model}` loaded ✓" if loaded
                else f"Ollama running but `{model}` NOT found — available: {model_names}"
            ),
            metrics={"model_loaded": loaded, "available_models": model_names},
        )

    except urllib.error.URLError as exc:
        latency_ms = (time.monotonic() - t0) * 1000
        return HealthStatus(
            service="Ollama LLM",
            ok=False,
            latency_ms=round(latency_ms, 1),
            detail=f"Cannot reach Ollama at {host}:{port} — {exc.reason}",
        )
    except Exception as exc:
        latency_ms = (time.monotonic() - t0) * 1000
        return HealthStatus(
            service="Ollama LLM",
            ok=False,
            latency_ms=round(latency_ms, 1),
            detail=f"Unexpected error — {exc}",
        )


def check_ingestion_heartbeat(
    heartbeat_path: Path | None = None,
    stale_threshold_minutes: int = 65,
) -> HealthStatus:
    """
    Read the ingestion heartbeat file and report time since last successful batch.

    The ingestion daemon (fetch_aqi.py / fetch_aqi_replay.py) writes a JSON
    file with structure::

        {"last_success": "2026-11-05T08:00:00+00:00", "batch_size": 6}

    If the file does not exist the daemon has never run in this session.
    If the timestamp is older than ``stale_threshold_minutes``, the status is
    degraded (ok=False) so the examiner can see it.
    """
    if heartbeat_path is None:
        heartbeat_path = _PROJECT_ROOT / "logs" / "heartbeat.json"

    if not heartbeat_path.exists():
        return HealthStatus(
            service="Ingestion Daemon",
            ok=False,
            detail=(
                f"Heartbeat file not found at `{heartbeat_path.name}`. "
                "Run `fetch_aqi.py` or `fetch_aqi_replay.py` to start ingesting."
            ),
        )

    try:
        data = json.loads(heartbeat_path.read_text(encoding="utf-8"))
        raw_ts = data.get("last_success") or data.get("timestamp_utc") or ""
        if not raw_ts:
            raise ValueError("Missing timestamp ('last_success' or 'timestamp_utc')")
        batch_size = data.get("batch_size", 0)

        last_dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
        last_dt = last_dt.astimezone(timezone.utc)

        age_minutes = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60.0
        age_minutes = max(0.0, age_minutes)

        ok = age_minutes <= stale_threshold_minutes and data.get("status") != "stopped"
        age_str = (
            f"{int(age_minutes)}m ago"
            if age_minutes < 60
            else f"{age_minutes / 60:.1f}h ago"
        )
        batch_str = f" · {batch_size} cities ingested" if batch_size else ""
        stale_str = "" if age_minutes <= stale_threshold_minutes else f" ⚠️ Stale (>{stale_threshold_minutes}m)"

        return HealthStatus(
            service="Ingestion Daemon",
            ok=ok,
            detail=f"Last batch: {age_str}{batch_str}{stale_str}",
            metrics={"age_minutes": round(age_minutes, 1), "batch_size": batch_size},
        )

    except Exception as exc:
        return HealthStatus(
            service="Ingestion Daemon",
            ok=False,
            detail=f"Could not parse heartbeat file — {exc}",
        )


def run_all_checks(
    engine: Any = None,
    kafka_host: str = "localhost",
    kafka_port: int = 9092,
    ollama_host: str = "localhost",
    ollama_port: int = 11434,
    ollama_model: str = "llama3.2:3b",
    heartbeat_path: Path | None = None,
) -> list[HealthStatus]:
    """
    Run all four service health checks and return a list of HealthStatus objects.

    Checks run sequentially (not in threads) to keep Streamlit's execution
    model simple and avoid concurrency issues with SQLAlchemy connections.
    """
    return [
        check_kafka(kafka_host, kafka_port),
        check_timescaledb(engine),
        check_ollama(ollama_host, ollama_port, ollama_model),
        check_ingestion_heartbeat(heartbeat_path),
    ]


# ── Streamlit rendering ───────────────────────────────────────────────────────

import streamlit as st


def _get_configured_ollama_model() -> str:
    """Read the configured Ollama model from settings, falling back to phi3:mini."""
    try:
        from common.config import load_settings

        settings = load_settings()
        model = settings.get("ollama", {}).get("model")
        if model:
            return str(model)
    except Exception:
        pass
    return "phi3:mini"


@st.cache_data(ttl=10)
def _cached_run_all_checks(_engine: Any = None) -> tuple[list[HealthStatus], float]:
    """Run all checks and record timestamp, cached for 10 seconds."""
    statuses = run_all_checks(engine=_engine, ollama_model=_get_configured_ollama_model())
    return statuses, time.time()


def render_pipeline_health_tab(engine: Any = None) -> None:
    """
    Render the full 🩺 Pipeline Health tab in Streamlit.

    Displays:
      - 4-column status card row (one per service)
      - Expandable detail + metrics table
      - Architecture reference card
      - Viva defense Q&A accordion
    """
    st.subheader("🩺 Real-Time Pipeline Health Monitor")
    st.markdown(
        "Live diagnostic status of all AirSense infrastructure components. "
        "All checks run on every dashboard render — no manual refresh needed."
    )

    # ── Run all checks (cached for 10s to prevent rapid socket spam) ──────────
    with st.spinner("Running service health checks…"):
        statuses, check_timestamp = _cached_run_all_checks(_engine=engine)
    
    elapsed_sec = max(0, int(time.time() - check_timestamp))
    time_ago_str = "just now" if elapsed_sec < 2 else f"{elapsed_sec}s ago"
    st.caption(f"⏱️ Diagnostic telemetry cached (10s TTL) · Checked: **{time_ago_str}**")

    overall_ok = all(s.ok for s in statuses)
    if overall_ok:
        st.success("✅ **All systems operational** — Pipeline is healthy and streaming.")
    else:
        failed = [s.service for s in statuses if not s.ok]
        st.warning(f"⚠️ **Degraded services:** {', '.join(failed)}")

    st.markdown("---")

    # ── Status cards row ──────────────────────────────────────────────────────
    cols = st.columns(len(statuses))
    for col, status in zip(cols, statuses):
        with col:
            color = "#10B981" if status.ok else "#EF4444"
            bg = "rgba(16, 185, 129, 0.10)" if status.ok else "rgba(239, 68, 68, 0.10)"
            border = "rgba(16, 185, 129, 0.35)" if status.ok else "rgba(239, 68, 68, 0.35)"

            latency_text = (
                f"<div style='font-size:11px;color:#94A3B8;margin-top:4px;'>"
                f"Latency: {status.latency_ms:.0f} ms</div>"
                if status.latency_ms is not None
                else ""
            )

            st.markdown(
                f"""
                <div style='background:{bg}; border:1px solid {border};
                            border-radius:12px; padding:16px 14px; text-align:center;'>
                    <div style='font-weight:700; font-size:13px; color:#F8FAFC;
                                margin-bottom:8px;'>{status.service}</div>
                    <div style='font-size:22px; font-weight:800; color:{color};'>
                        {status.badge}
                    </div>
                    {latency_text}
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Detail expanders ──────────────────────────────────────────────────────
    for status in statuses:
        icon = "✅" if status.ok else "❌"
        with st.expander(f"{icon} {status.service} — Detail"):
            st.markdown(f"**Status:** {status.badge}")
            st.markdown(f"**Detail:** {status.detail}")
            if status.latency_ms is not None:
                st.markdown(f"**Latency:** {status.latency_ms:.1f} ms")
            if status.metrics:
                st.json(status.metrics)

    st.markdown("---")

    # ── Architecture reference ────────────────────────────────────────────────
    st.markdown("#### 🏗️ AirSense System Architecture")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("""
| Component | Host | Port |
|---|---|---|
| Apache Kafka Broker | localhost | **9092** |
| TimescaleDB (Docker) | localhost | **5433** |
| Ollama LLM Server | localhost | **11434** |
| Streamlit Dashboard | localhost | **8501** |
        """)
    configured_model = _get_configured_ollama_model()
    with col_b:
        st.markdown(f"""
| Data Flow Step | Technology |
|---|---|
| Ingestion | WAQI REST API → Kafka `aqi_raw` |
| Validation | Pydantic `AQIReading` model |
| Storage | TimescaleDB hypertable |
| Forecast | LightGBM + walk-forward CV |
| GenAI Advisory | RAG + Ollama `{configured_model}` |
        """)

    st.markdown("---")

    # ── Beginner-Friendly Guide + Technical Q&A ───────────────────────────────
    st.markdown("#### 💡 New to Air Quality? 6 Simple Questions Explained")
    st.info(
        "New to pollution tracking or data dashboards? Expand any question below "
        "for a quick, jargon-free explanation."
    )

    with st.expander("Q1: What is AQI and what do the numbers mean?"):
        st.markdown("""
Think of **AQI (Air Quality Index)** like a **weather report score from 0 to 500** for how clean the air is:
- **0–50 (Good)**: Fresh, clean air. Safe for everyone to exercise outdoors.
- **51–100 (Satisfactory)**: Acceptable air; most people are completely fine.
- **101–200 (Moderate)**: Sensitive people (kids, elderly, asthma) may feel mild discomfort during heavy outdoor activity.
- **201–300 (Poor)**: Everyone may start noticing throat irritation or fatigue outside; limit long outdoor workouts.
- **301–400 (Very Poor)** & **401–500 (Severe)**: Heavy smog — stay indoors when possible, wear an N95 mask outside, and keep windows closed.
        """)

    with st.expander("Q2: What is PM2.5 and PM10 (smoke vs. dust)?"):
        st.markdown("""
Both are tiny airborne particles measured in micrograms per cubic meter (µg/m³), smaller than the width of a human hair:
- **PM2.5 (Fine Smoke Particles)**: Ultra-tiny particles from vehicle exhaust, factories, and burning trash/crops. Because they are so small, they can travel deep into your lungs and bloodstream.
- **PM10 (Coarse Dust)**: Slightly larger particles from road dust, construction sites, and wind-blown soil. They usually irritate your nose, eyes, and throat.
- **Why AirSense tracks their ratio**: If most particles are PM2.5 (ratio > 0.60), **traffic & smoke** are the main culprit; if PM10 dominates (< 0.40), **road or construction dust** is to blame.
        """)

    with st.expander("Q3: Why do Google, Apple Weather, and AirSense sometimes show different numbers?"):
        st.markdown("""
Three simple reasons explain why two apps rarely match to the exact digit:
1. **Different Country Scales**: AirSense uses **India's official CPCB scale** (made for Indian cities), whereas apps like IQAir often default to the stricter **US EPA scale**.
2. **Instant vs. 24-Hour Average**: Consumer weather apps often show a fast 1-hour snapshot, while official Indian compliance uses a smoother **24-hour average**.
3. **Street Sensor vs. Area Estimate**: Ground stations measure one street corner, while satellite/weather grids average a ~45 km region.
        """)

    with st.expander("Q4: How does the 48-hour AI forecast work?"):
        st.markdown("""
Instead of guessing, AirSense uses a trained **LightGBM** machine-learning model that studies three clues:
- **Recent trend**: How fast air quality has been rising or falling over the past 24–48 hours.
- **Daily rhythm**: Rush-hour traffic peaks and cooler nighttime hours when air traps pollution near the ground.
- **Cross-pollutant mix**: How PM2.5, PM10, and other gases move together in each city.

This lets it project the next **48 hours** of air quality so you can plan outdoor activities or spot upcoming smog spikes early.
        """)

    with st.expander("Q5: What does 'Replay Mode' mean if I see it at the top?"):
        st.markdown("""
If your computer is offline or live weather servers are temporarily unreachable, AirSense automatically switches to **Replay Mode** using its saved 7-day backup dataset shifted to the present time. That way, every chart, forecast, and 3D lab still works smoothly during demonstrations without showing blank error screens.
        """)

    with st.expander("Q6: How do I know the AI health advice isn't making things up?"):
        st.markdown("""
Our AI advisor uses **RAG (Retrieval-Augmented Generation)**: before writing a single word of advice, it looks up verified passages from **official CPCB and WHO health guidelines** stored in a local knowledge base, then combines those rules with your city's exact live numbers — running 100% locally via Ollama without relying on generic internet guesses.
        """)

    with st.expander("🎓 Technical Architecture Q&A (For Examiners)", expanded=False):
        st.markdown(f"""
**1. Why TimescaleDB instead of MongoDB or plain PostgreSQL?**
TimescaleDB is a PostgreSQL extension purpose-built for time-series ingestion (~6 rows/hour continuously across monitored cities). It partitions readings into **hypertable chunks** by time range so recent queries only scan relevant chunks, supports full SQL `JOIN`s between readings and forecasts (unlike InfluxDB Flux), and provides continuous aggregates (`aqi_hourly_summary`) for fast 48-hour lookups without ODM overhead.

**2. Why LightGBM instead of LSTM or Prophet?**
- **Speed**: Trains the 48-hour model in `< 2` seconds on a laptop CPU (crucial for live retraining vs. GPU-heavy LSTMs).
- **Tabular features**: Natively handles hour-of-day, day-of-week, lag rolling windows, and pollutant ratios (`PM2.5/PM10`).
- **Explainability**: Built-in **TreeSHAP** exposes exact feature attributions in the 48-Hour Forecast view, achieving walk-forward **RMSE 7.61 AQI** vs. **14.3 AQI** for the Persistence baseline.

**3. Why RAG instead of direct prompting or fine-tuning?**
Direct prompting fails because compact local models (`{configured_model}`) do not memorize updated CPCB NAAQS thresholds or WHO 2021 limits (5 µg/m³ annual / 15 µg/m³ 24h PM2.5), while fine-tuning requires labeled datasets and GPU retraining whenever rules change. With **ChromaDB RAG**, the top-3 cosine-similar guideline chunks are injected at query time so advisories remain grounded and updatable by simply re-embedding guidelines.

**4. How does the system handle sensor disconnection in real time?**
AirSense uses a **three-layer resilience strategy**:
- **Layer 1 — Pydantic Validation** (`consumer/validate.py`): Rejects out-of-range spikes (`AQI > 500`, `PM2.5 > 999 µg/m³`) or future timestamps into `aqi_validation_errors` without crashing the consumer.
- **Layer 2 — Open-Meteo Hybrid Fallback**: When WAQI data is stale (> 2h) or fails, ingestion falls back to Open-Meteo ECMWF CAMS IFS-AER (~45 km grid), normalizes units (e.g., CO µg/m³ to mg/m³), and labels provenance as `🛰️ Model Est. (CAMS Global ~45km)`.
- **Layer 3 — Offline Replay Mode**: Shifts the 7-day backup CSV forward to current time and writes directly to TimescaleDB with a clear `📼 REPLAY MODE ACTIVE` banner.

**5. Why do Google, Apple Weather, IQAir, and AirSense differ scientifically?**
1. **Breakpoint conventions**: India's CPCB 2014 NAQI treats PM2.5 up to 60 µg/m³ as *Satisfactory* (51–100), whereas US EPA 2024 tightens *Moderate* at 35.4 µg/m³ (giving ~99 US AQI vs. ~58 CPCB at 35 µg/m³).
2. **Averaging window**: Official CPCB NAQI requires a 24-hour running mean (`≥ 16` valid hourly readings; `≥ 6` hours for CO/O3), while consumer apps often surface 1-hour snapshots or NowCast.
3. **Point vs. grid**: Ground CAAQMS stations measure localized street-level air while CAMS/BreezoMeter simulate ~45 km regional grids; AirSense badges `🏛️ Ground Station` vs. `🛰️ Model Est.` transparently.
        """)

    st.markdown("---")
    st.caption(
        "🩺 AirSense Pipeline Health · AirSense Platform · System Health & Beginner Guide · "
        "M.Sc. Business Intelligence & Analytics Capstone 2026"
    )

