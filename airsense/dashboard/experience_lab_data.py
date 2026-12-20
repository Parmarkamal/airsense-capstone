"""
AirSense Experience Lab — Read-Only Data, Forecast & Policy Simulation Helper
File: dashboard/experience_lab_data.py

Safely wraps existing AirSense modules (dashboard.data_access, common.cpcb_calculator,
rag.health_advisor) without modifying any existing project files. Provides:
  - Live TimescaleDB readings & rolling CPCB NAQI per city
  - 48-hour LightGBM forecast + Safest 2-Hour Outdoor Window calculation
  - Exact Municipal Policy Simulator math replicated from dashboard/app.py
  - Automatic cached fallback snapshot (assets/fallback_snapshot.json) so the
    Experience Lab works seamlessly even when TimescaleDB is offline.
"""

from __future__ import annotations

import base64
import difflib
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Ensure airsense/ root is in sys.path for clean module imports
AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
if str(AIRSENSE_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRSENSE_ROOT))

import pandas as pd
import streamlit as st

from common.config import load_settings
from common.cpcb_calculator import (
    calculate_cpcb_naqi,
    convert_co_ug_to_mg,
    get_cpcb_category,
)
from consumer.db import create_db_engine
from dashboard.data_access import (
    get_city_forecast,
    get_city_rolling_cpcb_aqi,
    get_latest_readings_all_cities,
)


def _ensure_onnx_guard() -> None:
    """Prevent chromadb unused ONNX runtime crash on Windows."""
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
    if "onnxruntime" not in sys.modules:
        try:
            import onnxruntime  # noqa: F401
        except Exception:
            sys.modules["onnxruntime"] = types.ModuleType("onnxruntime")


def rag_ask_health_advisor(*args, **kwargs) -> dict[str, Any]:
    """Lazy-import wrapper around rag.health_advisor.ask_health_advisor."""
    _ensure_onnx_guard()
    from rag.health_advisor import ask_health_advisor
    return ask_health_advisor(*args, **kwargs)


def is_ollama_running() -> bool:
    """Lazy-import wrapper around rag.health_advisor.is_ollama_running."""
    _ensure_onnx_guard()
    from rag.health_advisor import is_ollama_running as _is_ollama_running
    return _is_ollama_running()


def is_knowledge_base_ready() -> bool:
    """Lazy-import wrapper around rag.health_advisor.is_knowledge_base_ready."""
    _ensure_onnx_guard()
    from rag.health_advisor import is_knowledge_base_ready as _is_kb_ready
    return _is_kb_ready()

logger = logging.getLogger("airsense.experience_lab")

IST = timezone(timedelta(hours=5, minutes=30))
ASSETS_DIR = AIRSENSE_ROOT / "assets"
FALLBACK_SNAPSHOT_PATH = ASSETS_DIR / "fallback_snapshot.json"
DIWALI_SNAPSHOT_PATH = ASSETS_DIR / "diwali_replay_snapshot.json"
MOBILE_ACTIVITY_PATH = ASSETS_DIR / "mobile_activity.json"
MOBILE_SESSION_PATH = ASSETS_DIR / "mobile_session.json"
THREE_JS_PATH = ASSETS_DIR / "three.min.js"
INDIA_GEOJSON_PATH = ASSETS_DIR / "india_states.geojson"


# Built-in baseline Indian city snapshot used only if BOTH TimescaleDB and
# assets/fallback_snapshot.json are unavailable on first cold boot.
_BUILTIN_CITY_DEFAULTS: list[dict[str, Any]] = [
    {
        "city": "delhi",
        "city_display_name": "Delhi",
        "station_id": "DELHI-ITO",
        "lat": 28.6139,
        "lon": 77.2090,
        "aqi": 337.0,
        "cpcb_aqi": 337.0,
        "pm25": 168.0,
        "pm10": 265.0,
        "no2": 64.0,
        "co": 1.85,
        "so2": 18.0,
        "o3": 42.0,
        "prominent_pollutant": "PM2.5",
        "source_type": "fallback",
        "freshness_label": "Offline Snapshot",
    },
    {
        "city": "ahmedabad",
        "city_display_name": "Ahmedabad",
        "station_id": "AHM-MANINAGAR",
        "lat": 23.0225,
        "lon": 72.5714,
        "aqi": 174.0,
        "cpcb_aqi": 174.0,
        "pm25": 82.0,
        "pm10": 154.0,
        "no2": 46.0,
        "co": 1.20,
        "so2": 15.0,
        "o3": 55.0,
        "prominent_pollutant": "PM2.5",
        "source_type": "fallback",
        "freshness_label": "Offline Snapshot",
    },
    {
        "city": "mumbai",
        "city_display_name": "Mumbai",
        "station_id": "MUM-BANDRA",
        "lat": 19.0760,
        "lon": 72.8777,
        "aqi": 138.0,
        "cpcb_aqi": 138.0,
        "pm25": 68.0,
        "pm10": 128.0,
        "no2": 41.0,
        "co": 1.05,
        "so2": 14.0,
        "o3": 48.0,
        "prominent_pollutant": "PM2.5",
        "source_type": "fallback",
        "freshness_label": "Offline Snapshot",
    },
    {
        "city": "pune",
        "city_display_name": "Pune",
        "station_id": "PUN-SHIVAJINAGAR",
        "lat": 18.5204,
        "lon": 73.8567,
        "aqi": 112.0,
        "cpcb_aqi": 112.0,
        "pm25": 54.0,
        "pm10": 106.0,
        "no2": 32.0,
        "co": 0.90,
        "so2": 11.0,
        "o3": 44.0,
        "prominent_pollutant": "PM10",
        "source_type": "fallback",
        "freshness_label": "Offline Snapshot",
    },
    {
        "city": "gandhinagar",
        "city_display_name": "Gandhinagar",
        "station_id": "GNR-SECTOR10",
        "lat": 23.2156,
        "lon": 72.6369,
        "aqi": 94.0,
        "cpcb_aqi": 94.0,
        "pm25": 44.0,
        "pm10": 88.0,
        "no2": 28.0,
        "co": 0.78,
        "so2": 10.0,
        "o3": 39.0,
        "prominent_pollutant": "PM2.5",
        "source_type": "fallback",
        "freshness_label": "Offline Snapshot",
    },
    {
        "city": "bengaluru",
        "city_display_name": "Bengaluru",
        "station_id": "BLR-BTM",
        "lat": 12.9716,
        "lon": 77.5946,
        "aqi": 68.0,
        "cpcb_aqi": 68.0,
        "pm25": 31.0,
        "pm10": 64.0,
        "no2": 24.0,
        "co": 0.65,
        "so2": 8.0,
        "o3": 36.0,
        "prominent_pollutant": "PM10",
        "source_type": "fallback",
        "freshness_label": "Offline Snapshot",
    },
]


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        if pd.isna(val):
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


@st.cache_resource
def get_lab_engine():
    """Return cached SQLAlchemy engine for TimescaleDB."""
    settings = load_settings()
    return create_db_engine(settings)


@st.cache_data(show_spinner=False)
def load_three_js_inline() -> str:
    """Read minified Three.js UMD bundle from local assets for 100% offline use."""
    if not THREE_JS_PATH.exists():
        raise FileNotFoundError(f"Missing offline Three.js asset at {THREE_JS_PATH}")
    return THREE_JS_PATH.read_text(encoding="utf-8")


@st.cache_data(show_spinner=False)
def load_india_geojson_inline() -> str:
    """Read India states GeoJSON from local assets for 100% offline use."""
    if not INDIA_GEOJSON_PATH.exists():
        raise FileNotFoundError(f"Missing offline India GeoJSON at {INDIA_GEOJSON_PATH}")
    return INDIA_GEOJSON_PATH.read_text(encoding="utf-8")


def _parse_dt_ist(raw_ts: Any) -> datetime | None:
    if raw_ts is None:
        return None
    if isinstance(raw_ts, pd.Timestamp):
        dt = raw_ts.to_pydatetime()
    elif isinstance(raw_ts, datetime):
        dt = raw_ts
    elif isinstance(raw_ts, str):
        try:
            dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def _format_hour_ist(dt_ist: datetime) -> str:
    """Format hour like '2:00 PM' without leading zero on Windows."""
    h12 = dt_ist.strftime("%I").lstrip("0") or "12"
    return f"{h12}:{dt_ist.strftime('%M %p')}"


def _format_window_label(start_dt: datetime, end_dt: datetime) -> str:
    """Format safest 2h window with explicit calendar date + day + IST range."""
    date_part = start_dt.strftime("%a, %d %b")
    return f"{date_part} · {_format_hour_ist(start_dt)} – {_format_hour_ist(end_dt)} IST"


def _best_2h_pair(rows: list[dict[str, Any]]) -> tuple[int, float]:
    best_idx = 0
    best_avg = float("inf")
    for idx in range(len(rows) - 1):
        a1 = _safe_float(rows[idx].get("predicted_aqi"), 9999.0)
        a2 = _safe_float(rows[idx + 1].get("predicted_aqi"), 9999.0)
        pair_avg = 0.5 * (a1 + a2)
        if pair_avg < best_avg:
            best_avg = pair_avg
            best_idx = idx
    return (best_idx, best_avg)


def compute_safest_2h_window(forecast_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Find the 2 consecutive forecast hours with the lowest predicted AQI.
    Returns a dict with exact calendar date + time label (e.g. 'Tue, 08 Dec · 1:00 PM – 3:00 PM IST'),
    avg_aqi, date_str, and start_idx.
    """
    if not forecast_rows:
        return {
            "label": "Forecast Pending",
            "avg_aqi": None,
            "date_str": "",
            "start_idx": 0,
        }

    if len(forecast_rows) == 1:
        dt = _parse_dt_ist(forecast_rows[0].get("forecast_time")) or datetime.now(IST)
        end_dt = dt + timedelta(hours=2)
        return {
            "label": _format_window_label(dt, end_dt),
            "avg_aqi": round(_safe_float(forecast_rows[0].get("predicted_aqi"))),
            "date_str": dt.strftime("%a, %d %b"),
            "start_idx": 0,
        }

    best_idx, best_avg = _best_2h_pair(forecast_rows)
    start_dt = _parse_dt_ist(forecast_rows[best_idx].get("forecast_time"))
    if start_dt is None:
        start_dt = datetime.now(IST) + timedelta(hours=best_idx + 1)
    end_dt = start_dt + timedelta(hours=2)

    return {
        "label": _format_window_label(start_dt, end_dt),
        "avg_aqi": round(best_avg),
        "date_str": start_dt.strftime("%a, %d %b"),
        "start_idx": best_idx,
    }


def compute_tomorrow_safest_window(forecast_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Find the safest 2 consecutive forecast hours specifically on tomorrow's IST calendar date.
    """
    tomorrow_date = datetime.now(IST).date() + timedelta(days=1)
    tomorrow_rows: list[dict[str, Any]] = []
    for row in forecast_rows or []:
        dt = _parse_dt_ist(row.get("forecast_time"))
        if dt is not None and dt.date() == tomorrow_date:
            tomorrow_rows.append(row)

    if len(tomorrow_rows) >= 2:
        best_idx, best_avg = _best_2h_pair(tomorrow_rows)
        start_dt = _parse_dt_ist(tomorrow_rows[best_idx].get("forecast_time"))
        end_dt = start_dt + timedelta(hours=2)
        return {
            "label": _format_window_label(start_dt, end_dt),
            "avg_aqi": round(best_avg),
            "date_str": start_dt.strftime("%a, %d %b"),
            "start_idx": best_idx,
        }
    return compute_safest_2h_window(forecast_rows)


# Distinct city diurnal dispersion profiles (trough_hour_ist, trough_drop, peak_hour_ist, peak_rise)
_CITY_DIURNAL_PROFILES: dict[str, tuple[float, float, float, float]] = {
    "bengaluru": (11.5, 0.24, 21.5, 0.14),   # 11:00 AM - 1:00 PM IST plateau breeze
    "gandhinagar": (12.5, 0.22, 22.0, 0.13), # 12:00 PM - 2:00 PM IST solar mixing
    "ahmedabad": (13.5, 0.23, 22.5, 0.16),   # 1:00 PM - 3:00 PM IST midday convective mixing
    "mumbai": (14.5, 0.25, 23.5, 0.15),      # 2:00 PM - 4:00 PM IST coastal sea-breeze
    "delhi": (15.5, 0.22, 23.0, 0.19),       # 3:00 PM - 5:00 PM IST late-afternoon thermal window
    "pune": (16.5, 0.24, 21.0, 0.15),        # 4:00 PM - 6:00 PM IST Deccan afternoon breeze
}


def _synthesize_fallback_forecast(
    base_aqi: float,
    city_slug: str = "delhi",
    now_utc: datetime | None = None,
) -> list[dict[str, Any]]:
    """
    Build a realistic 48-hour diurnal AQI curve with distinct per-city
    meteorological troughs so every city has its own safest 2-hour window.
    """
    import math

    trough_hr, drop_amp, peak_hr, rise_amp = _CITY_DIURNAL_PROFILES.get(
        (city_slug or "").lower(),
        (14.0, 0.21, 22.5, 0.15),
    )

    anchor = (now_utc or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    rows: list[dict[str, Any]] = []
    for h in range(1, 49):
        ts = anchor + timedelta(hours=h)
        ist_hr = float(ts.astimezone(IST).hour)

        # Circular hour distance to trough & peak
        d_trough = min(abs(ist_hr - trough_hr), 24.0 - abs(ist_hr - trough_hr))
        d_peak = min(abs(ist_hr - peak_hr), 24.0 - abs(ist_hr - peak_hr))

        trough_term = -drop_amp * math.exp(-((d_trough / 2.2) ** 2))
        peak_term = rise_amp * math.exp(-((d_peak / 3.0) ** 2))
        morning_rush = 0.09 * math.exp(-(((min(abs(ist_hr - 8.5), 24.0 - abs(ist_hr - 8.5))) / 2.0) ** 2))
        # Slight day-2 variance so 48h progression feels organic
        day_drift = 0.02 * math.sin(h * 0.22)

        pred = max(18.0, min(490.0, base_aqi * (1.0 + trough_term + peak_term + morning_rush + day_drift)))
        rows.append(
            {
                "forecast_time": ts.isoformat(),
                "predicted_aqi": round(pred, 1),
                "model_version": "fallback_diurnal_v2",
            }
        )
    return rows


def _build_builtin_snapshot() -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    cities: dict[str, dict[str, Any]] = {}
    for item in _BUILTIN_CITY_DEFAULTS:
        slug = item["city"]
        fc = _synthesize_fallback_forecast(item["cpcb_aqi"], city_slug=slug, now_utc=now_utc)
        rec = dict(item)
        rec["rolling_cpcb_aqi"] = item["cpcb_aqi"]
        rec["rolling_category"], _ = get_cpcb_category(item["cpcb_aqi"])
        rec["forecast_48h"] = fc
        rec["safest_window"] = compute_safest_2h_window(fc)
        rec["tomorrow_safest_window"] = compute_tomorrow_safest_window(fc)
        cities[slug] = rec
    return {
        "schema_version": "v2_per_city_diurnal",
        "saved_at": now_utc.isoformat(),
        "source_mode": "offline_snapshot",
        "data_status": "offline",
        "last_updated_label": "Offline Demo Snapshot",
        "cities": cities,
    }


def _save_fallback_snapshot(bundle: dict[str, Any]) -> None:
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "v2_per_city_diurnal",
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "source_mode": bundle.get("source_mode", "cached_db_snapshot"),
            "data_status": bundle.get("data_status", "offline"),
            "last_updated_label": bundle.get("last_updated_label", "Offline Demo Snapshot"),
            "cities": bundle.get("cities", {}),
        }
        FALLBACK_SNAPSHOT_PATH.write_text(
            json.dumps(payload, indent=2, default=str),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Could not write fallback snapshot: %s", exc)


def _load_fallback_snapshot() -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    if FALLBACK_SNAPSHOT_PATH.exists():
        try:
            data = json.loads(FALLBACK_SNAPSHOT_PATH.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and data.get("cities")
                and data.get("schema_version") == "v2_per_city_diurnal"
            ):
                # Re-synthesize relative 48h calendar dates cleanly around current IST clock
                for slug, rec in data["cities"].items():
                    base_aqi = _safe_float(rec.get("cpcb_aqi") or rec.get("aqi"), 100.0)
                    fc = _synthesize_fallback_forecast(base_aqi, city_slug=slug, now_utc=now_utc)
                    rec["forecast_48h"] = fc
                    rec["safest_window"] = compute_safest_2h_window(fc)
                    rec["tomorrow_safest_window"] = compute_tomorrow_safest_window(fc)
                    rec["freshness_label"] = "Offline Demo Snapshot"
                data["source_mode"] = "offline_cached_snapshot"
                data["data_status"] = "offline"
                data["last_updated_label"] = "Offline Demo Snapshot"
                return data
        except Exception as exc:
            logger.warning("Failed to parse fallback snapshot, rebuilding v2 defaults: %s", exc)

    snapshot = _build_builtin_snapshot()
    _save_fallback_snapshot(snapshot)
    return snapshot


def _is_db_reachable(timeout_sec: float = 0.8) -> bool:
    """Fast TCP probe to avoid 10s psycopg2 timeout when TimescaleDB is stopped."""
    try:
        settings = load_settings()
        db = settings.get("database", {})
        host = str(db.get("host", "localhost"))
        port = int(db.get("port", 5433))
        with socket.create_connection((host, port), timeout=timeout_sec):
            return True
    except Exception:
        return False


def load_experience_lab_bundle_uncached() -> dict[str, Any]:
    """
    Load live city telemetry, rolling CPCB AQI, and 48-hour LightGBM forecasts
    from TimescaleDB without requiring Streamlit's cache runtime (safe for FastAPI).
    """
    try:
        if not _is_db_reachable():
            return _load_fallback_snapshot()
        settings = load_settings()
        engine = create_db_engine(settings)
        df_latest = get_latest_readings_all_cities(engine)
        if df_latest is None or df_latest.empty:
            return _load_fallback_snapshot()

        cities: dict[str, dict[str, Any]] = {}
        latest_obs_ist: datetime | None = None
        for _, row in df_latest.iterrows():
            slug = str(row.get("city") or "").strip().lower()
            if not slug:
                continue

            obs_ist = _parse_dt_ist(row.get("time"))
            if obs_ist is not None and (latest_obs_ist is None or obs_ist > latest_obs_ist):
                latest_obs_ist = obs_ist

            display_name = str(row.get("city_display_name") or slug.title())
            rolling = get_city_rolling_cpcb_aqi(engine, slug)
            forecast_df = get_city_forecast(engine, slug)

            forecast_rows: list[dict[str, Any]] = []
            if forecast_df is not None and not forecast_df.empty:
                for _, frow in forecast_df.head(48).iterrows():
                    ft = frow.get("forecast_time")
                    ft_str = ft.isoformat() if hasattr(ft, "isoformat") else str(ft)
                    forecast_rows.append(
                        {
                            "forecast_time": ft_str,
                            "predicted_aqi": round(_safe_float(frow.get("predicted_aqi")), 1),
                            "model_version": str(frow.get("model_version") or "lgbm_v1"),
                        }
                    )

            base_aqi = _safe_float(
                row.get("cpcb_aqi") if pd.notna(row.get("cpcb_aqi")) else row.get("aqi"),
                100.0,
            )
            if not forecast_rows:
                forecast_rows = _synthesize_fallback_forecast(base_aqi, city_slug=slug)

            co_val = _safe_float(row.get("co"), 0.0)
            if co_val > 50.0:
                co_val = convert_co_ug_to_mg(co_val) or (co_val / 1000.0)

            pm25_val = _safe_float(row.get("pm25"), 0.0)
            if pm25_val <= 0.0:
                pm25_val = round(base_aqi * 0.58, 1)

            cities[slug] = {
                "city": slug,
                "city_display_name": display_name,
                "station_id": str(row.get("station_id") or slug.upper()),
                "lat": _safe_float(row.get("lat"), 22.0),
                "lon": _safe_float(row.get("lon"), 78.0),
                "time": row.get("time").isoformat() if hasattr(row.get("time"), "isoformat") else str(row.get("time") or ""),
                "aqi": round(_safe_float(row.get("aqi"), base_aqi), 1),
                "cpcb_aqi": round(base_aqi, 1),
                "pm25": round(pm25_val, 1),
                "pm10": round(_safe_float(row.get("pm10"), base_aqi * 0.92), 1),
                "no2": round(_safe_float(row.get("no2"), 35.0), 1),
                "co": round(co_val, 3),
                "so2": round(_safe_float(row.get("so2"), 12.0), 1),
                "o3": round(_safe_float(row.get("o3"), 42.0), 1),
                "prominent_pollutant": str(row.get("prominent_pollutant") or "PM2.5"),
                "source_type": str(row.get("source_type") or "live"),
                "freshness_label": str(row.get("freshness_label") or "Live"),
                "rolling_cpcb_aqi": rolling.get("aqi"),
                "rolling_category": rolling.get("category"),
                "forecast_48h": forecast_rows,
                "safest_window": compute_safest_2h_window(forecast_rows),
                "tomorrow_safest_window": compute_tomorrow_safest_window(forecast_rows),
            }

        if not cities:
            return _load_fallback_snapshot()

        if latest_obs_ist is not None:
            age_hours = max(0.0, (datetime.now(IST) - latest_obs_ist).total_seconds() / 3600.0)
        else:
            age_hours = 999.0

        if age_hours <= 6.0:
            data_status = "live"
            last_updated_label = f"Live DB ({_format_hour_ist(latest_obs_ist)} IST)" if latest_obs_ist else "Live TimescaleDB"
        else:
            data_status = "stale"
            last_updated_label = f"Last DB Sync: {latest_obs_ist.strftime('%d %b %Y')}" if latest_obs_ist else "Stale DB Snapshot"

        bundle = {
            "schema_version": "v2_per_city_diurnal",
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "source_mode": "live_timescaledb" if data_status == "live" else "stale_timescaledb",
            "data_status": data_status,
            "last_updated_label": last_updated_label,
            "cities": cities,
        }
        _save_fallback_snapshot(bundle)
        return bundle
    except Exception as exc:
        logger.warning("TimescaleDB unavailable (%s); loading fallback snapshot.", exc)
        return _load_fallback_snapshot()


@st.cache_data(ttl=60, show_spinner=False)
def load_experience_lab_bundle() -> dict[str, Any]:
    """Streamlit-cached wrapper around load_experience_lab_bundle_uncached()."""
    return load_experience_lab_bundle_uncached()


def simulate_policy_at_hour(
    city_record: dict[str, Any],
    hour_offset: int,
    veh_curb: int,
    dust_curb: int,
    data_status: str = "offline",
) -> dict[str, Any]:
    """
    Compute live or +H hour projected CPCB NAQI, PM2.5, Daily Cigarette Equivalent,
    and Policy impact using the exact decoupled Municipal Policy Simulator math
    from dashboard/app.py:
      - veh_mult  = 1.0 - (veh_curb / 100.0)
      - dust_mult = 1.0 - (dust_curb / 100.0)
      - o3_mult   = max(0.2, 1.0 - 0.85 * (veh_curb / 100.0))
      - calculate_cpcb_naqi(sim_dict, is_indicative=True)
    """
    base_aqi = _safe_float(city_record.get("cpcb_aqi") or city_record.get("aqi"), 100.0)
    p_pm25 = _safe_float(city_record.get("pm25"), 0.0)
    p_pm10 = _safe_float(city_record.get("pm10"), 0.0)
    p_no2 = _safe_float(city_record.get("no2"), 0.0)
    p_so2 = _safe_float(city_record.get("so2"), 0.0)
    p_co = _safe_float(city_record.get("co"), 0.0)
    p_o3 = _safe_float(city_record.get("o3"), 0.0)

    if p_co > 50.0:
        p_co = convert_co_ug_to_mg(p_co) or (p_co / 1000.0)

    forecast_rows = city_record.get("forecast_48h") or []
    hour_offset = max(0, min(48, int(hour_offset)))

    if hour_offset == 0 or not forecast_rows:
        target_base_aqi = base_aqi
        scale = 1.0
        time_label = (
            "Live Now"
            if data_status == "live"
            else ("Stale DB Baseline" if data_status == "stale" else "Cached Snapshot Baseline")
        )
    else:
        idx = min(hour_offset - 1, len(forecast_rows) - 1)
        fc_row = forecast_rows[idx]
        target_base_aqi = max(10.0, _safe_float(fc_row.get("predicted_aqi"), base_aqi))
        scale = target_base_aqi / max(1.0, base_aqi)
        dt_ist = _parse_dt_ist(fc_row.get("forecast_time"))
        if dt_ist is not None:
            now_ist = datetime.now(IST).date()
            day_tag = "Today" if dt_ist.date() == now_ist else ("Tomorrow" if dt_ist.date() == now_ist + timedelta(days=1) else dt_ist.strftime("%b %d"))
            time_label = f"+{hour_offset}h ({day_tag} {_format_hour_ist(dt_ist)} IST)"
        else:
            time_label = f"+{hour_offset}h Forecast"

    hour_pm25 = p_pm25 * scale
    hour_pm10 = p_pm10 * scale
    hour_no2 = p_no2 * scale
    hour_so2 = p_so2 * scale
    hour_co = p_co * scale
    hour_o3 = p_o3 * scale

    veh_mult = 1.0 - (veh_curb / 100.0)
    dust_mult = 1.0 - (dust_curb / 100.0)
    o3_mult = max(0.2, 1.0 - 0.85 * (veh_curb / 100.0))

    sim_dict = {
        "pm25": hour_pm25 * veh_mult if hour_pm25 > 0 else None,
        "pm10": hour_pm10 * dust_mult if hour_pm10 > 0 else None,
        "no2": hour_no2 * veh_mult if hour_no2 > 0 else None,
        "so2": hour_so2 * veh_mult if hour_so2 > 0 else None,
        "co": hour_co * veh_mult if hour_co > 0 else None,
        "o3": hour_o3 * o3_mult if hour_o3 > 0 else None,
    }

    # Exact baseline at hour H (zero policy intervention)
    if veh_curb == 0 and dust_curb == 0 and hour_offset > 0:
        sim_aqi_num = int(round(target_base_aqi))
        sim_prom = str(city_record.get("prominent_pollutant") or "PM2.5")
    else:
        sim_eval = calculate_cpcb_naqi(sim_dict, is_indicative=True)
        if hour_offset > 0 and (veh_curb > 0 or dust_curb > 0):
            # Preserve forecast anchor when policy = 0 and scale proportionally from CPCB sim
            zero_eval = calculate_cpcb_naqi(
                {
                    "pm25": hour_pm25 if hour_pm25 > 0 else None,
                    "pm10": hour_pm10 if hour_pm10 > 0 else None,
                    "no2": hour_no2 if hour_no2 > 0 else None,
                    "so2": hour_so2 if hour_so2 > 0 else None,
                    "co": hour_co if hour_co > 0 else None,
                    "o3": hour_o3 if hour_o3 > 0 else None,
                },
                is_indicative=True,
            )
            zero_aqi = _safe_float(zero_eval.get("aqi"), target_base_aqi)
            raw_sim_aqi = _safe_float(sim_eval.get("aqi"), target_base_aqi)
            sim_aqi_num = int(round(target_base_aqi * (raw_sim_aqi / max(1.0, zero_aqi))))
        else:
            sim_aqi_num = int(round(sim_eval["aqi"])) if sim_eval.get("aqi") is not None else int(round(target_base_aqi))
        sim_prom = sim_eval.get("prominent_pollutant") or str(city_record.get("prominent_pollutant") or "PM2.5")

    sim_aqi_num = max(0, min(500, sim_aqi_num))
    cat_name, cat_color = get_cpcb_category(sim_aqi_num)

    baseline_pm25 = round(hour_pm25, 1)
    simulated_pm25 = round(hour_pm25 * veh_mult, 1)
    base_cigs = round(baseline_pm25 / 22.0, 1)
    sim_cigs = round(simulated_pm25 / 22.0, 1)
    cigs_saved = max(0.0, round(base_cigs - sim_cigs, 1))
    aqi_saved = max(0, int(round(target_base_aqi)) - sim_aqi_num)

    safest = city_record.get("safest_window") or {"label": "Forecast Pending"}

    return {
        "city_slug": city_record.get("city"),
        "city_name": city_record.get("city_display_name", "City"),
        "hour_offset": hour_offset,
        "time_label": time_label,
        "baseline_aqi": int(round(target_base_aqi)),
        "aqi": sim_aqi_num,
        "category": cat_name,
        "color": cat_color,
        "prominent_pollutant": sim_prom,
        "baseline_pm25": baseline_pm25,
        "pm25": simulated_pm25,
        "pm10": round(hour_pm10 * dust_mult, 1),
        "baseline_cigarettes": base_cigs,
        "cigarettes_per_day": sim_cigs,
        "cigarettes_saved": cigs_saved,
        "aqi_saved": aqi_saved,
        "veh_curb": veh_curb,
        "dust_curb": dust_curb,
        "safest_window_label": safest.get("label", "Forecast Pending"),
        "freshness_label": city_record.get("freshness_label", "Offline Demo Snapshot"),
        "data_status": data_status,
    }


def _compute_combined_policy_curve(pollutants: dict[str, float]) -> list[int]:
    """
    Compute exact CPCB NAQI across 0% to 50% (step 5%) combined Vehicle + Dust
    intervention using calculate_cpcb_naqi from common.cpcb_calculator.
    Returns an 11-element list [aqi_0pct, aqi_5pct, ..., aqi_50pct].
    """
    pm25 = max(0.0, _safe_float(pollutants.get("pm25"), 0.0))
    pm10 = max(0.0, _safe_float(pollutants.get("pm10"), 0.0))
    no2 = max(0.0, _safe_float(pollutants.get("no2"), 0.0))
    so2 = max(0.0, _safe_float(pollutants.get("so2"), 0.0))
    co = max(0.0, _safe_float(pollutants.get("co"), 0.0))
    o3 = max(0.0, _safe_float(pollutants.get("o3"), 0.0))
    if co > 50.0:
        co = convert_co_ug_to_mg(co) or (co / 1000.0)

    curve: list[int] = []
    for pct in range(0, 55, 5):
        mult = 1.0 - (pct / 100.0)
        o3_mult = max(0.2, 1.0 - 0.85 * (pct / 100.0))
        sim_dict = {
            "pm25": pm25 * mult if pm25 > 0 else None,
            "pm10": pm10 * mult if pm10 > 0 else None,
            "no2": no2 * mult if no2 > 0 else None,
            "so2": so2 * mult if so2 > 0 else None,
            "co": co * mult if co > 0 else None,
            "o3": o3 * o3_mult if o3 > 0 else None,
        }
        res = calculate_cpcb_naqi(sim_dict, is_indicative=True)
        aqi_val = int(round(res["aqi"])) if res.get("aqi") is not None else 0
        curve.append(max(0, min(500, aqi_val)))
    return curve


def _build_diwali_replay_snapshot() -> dict[str, Any]:
    """
    Generate a realistic 48-hour Diwali Smog Crisis Replay across all project cities
    using real (lat, lon) from config.yaml and CPCB NAQI breakpoints.
    Timeline:
      - Hours 0-11 : Pre-Diwali baseline (Morning -> Afternoon)
      - Hours 12-21: Evening firecracker surge -> Severe peak (420-485 AQI in Delhi)
      - Hours 22-47: Nocturnal inversion lingering -> Daytime dispersion recovery
    """
    import math

    try:
        settings = load_settings()
        cfg_cities = settings.get("waqi", {}).get("cities", [])
    except Exception:
        cfg_cities = []

    if not cfg_cities:
        cfg_cities = [
            {
                "slug": c["city"],
                "display_name": c["city_display_name"],
                "lat": c["lat"],
                "lon": c["lon"],
            }
            for c in _BUILTIN_CITY_DEFAULTS
        ]

    # City-specific Diwali baseline & firecracker surge intensities (PM2.5 µg/m³)
    city_profiles: dict[str, dict[str, float]] = {
        "delhi": {"base_pm25": 76.0, "surge_pm25": 196.0, "dust_ratio": 1.56, "no2_base": 48.0},
        "ahmedabad": {"base_pm25": 54.0, "surge_pm25": 152.0, "dust_ratio": 1.75, "no2_base": 38.0},
        "gandhinagar": {"base_pm25": 42.0, "surge_pm25": 115.0, "dust_ratio": 1.68, "no2_base": 29.0},
        "mumbai": {"base_pm25": 46.0, "surge_pm25": 98.0, "dust_ratio": 1.55, "no2_base": 36.0},
        "pune": {"base_pm25": 38.0, "surge_pm25": 84.0, "dust_ratio": 1.62, "no2_base": 30.0},
        "bengaluru": {"base_pm25": 24.0, "surge_pm25": 56.0, "dust_ratio": 1.58, "no2_base": 22.0},
    }

    # Anchor at 08:00 AM IST on Diwali day
    anchor_ist = datetime(2025, 10, 20, 8, 0, tzinfo=IST)
    frames: list[dict[str, Any]] = []
    history_aqi: dict[str, list[int]] = {str(c["slug"]): [] for c in cfg_cities}

    for hour in range(48):
        ts_ist = anchor_ist + timedelta(hours=hour)
        day_label = "Diwali Day" if hour < 16 else ("Diwali Night" if hour < 24 else "Post-Diwali +1d")
        time_str = _format_hour_ist(ts_ist)

        # Smooth asymmetric Gaussian-like surge peaking at hour 16-18 (midnight-2 AM IST)
        if hour < 10:
            surge_factor = 0.08 * math.sin((hour / 10.0) * math.pi * 0.5)
        elif hour <= 18:
            # Steep firecracker buildup from 6 PM to 2 AM
            x = (hour - 10) / 8.0
            surge_factor = math.pow(math.sin(x * math.pi * 0.5), 1.65)
        else:
            # Lingering nocturnal inversion + gradual dispersion
            decay = math.exp(-((hour - 18) / 14.5))
            diurnal_bump = 0.14 * math.sin(((hour - 18) / 12.0) * math.pi)
            surge_factor = max(0.05, decay + diurnal_bump * 0.4)

        city_payloads: dict[str, dict[str, Any]] = {}
        for idx, c in enumerate(cfg_cities):
            slug = str(c["slug"])
            prof = city_profiles.get(
                slug,
                {"base_pm25": 45.0, "surge_pm25": 110.0, "dust_ratio": 1.6, "no2_base": 32.0},
            )
            # Slight city phase ripple for organic realism
            ripple = 1.0 + 0.06 * math.sin((hour + idx * 1.7) * 0.65)
            pm25 = round(max(12.0, (prof["base_pm25"] + prof["surge_pm25"] * surge_factor) * ripple), 1)
            pm10 = round(pm25 * prof["dust_ratio"] * (1.0 + 0.12 * surge_factor), 1)
            no2 = round(prof["no2_base"] * (1.0 + 0.95 * surge_factor) * ripple, 1)
            so2 = round(11.0 + 38.0 * surge_factor, 1)
            co = round(0.85 + 2.4 * surge_factor, 2)
            o3 = round(34.0 + 22.0 * max(0.0, math.sin((hour - 4) * math.pi / 12.0)), 1)

            pollutants = {
                "pm25": pm25,
                "pm10": pm10,
                "no2": no2,
                "so2": so2,
                "co": co,
                "o3": o3,
            }
            cpcb = calculate_cpcb_naqi(pollutants, is_indicative=True)
            aqi_val = int(round(cpcb["aqi"])) if cpcb.get("aqi") is not None else 100
            cat_name, cat_color = get_cpcb_category(aqi_val)

            prev_hist = history_aqi[slug][-6:]
            baseline_6h = sum(prev_hist) / len(prev_hist) if prev_hist else aqi_val
            spike_delta = int(round(aqi_val - baseline_6h))
            is_anomaly = (aqi_val >= 300 and spike_delta >= 45) or (aqi_val >= 400)
            history_aqi[slug].append(aqi_val)

            city_payloads[slug] = {
                "city": slug,
                "display_name": str(c.get("display_name") or slug.title()),
                "lat": float(c["lat"]),
                "lon": float(c["lon"]),
                "aqi": aqi_val,
                "pm25": pm25,
                "category": cat_name,
                "color": cat_color,
                "is_anomaly": bool(is_anomaly),
                "spike_delta": spike_delta,
                "policy_curve": _compute_combined_policy_curve(pollutants),
            }

        frames.append(
            {
                "hour": hour,
                "timestamp_label": f"Hr +{hour:02d} · {day_label} {time_str} IST",
                "cities": city_payloads,
            }
        )

    return {
        "source_mode": "offline_diwali_replay",
        "window_label": "Diwali Crisis Replay (48h)",
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "frames": frames,
    }


def _save_diwali_snapshot(payload: dict[str, Any]) -> None:
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        DIWALI_SNAPSHOT_PATH.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Could not write Diwali replay snapshot: %s", exc)


def _load_or_build_diwali_snapshot() -> dict[str, Any]:
    if DIWALI_SNAPSHOT_PATH.exists():
        try:
            data = json.loads(DIWALI_SNAPSHOT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and len(data.get("frames", [])) >= 24:
                data["source_mode"] = "offline_diwali_replay"
                return data
        except Exception as exc:
            logger.warning("Failed to read Diwali snapshot (%s); regenerating.", exc)

    snapshot = _build_diwali_replay_snapshot()
    _save_diwali_snapshot(snapshot)
    return snapshot


@st.cache_data(ttl=120, show_spinner=False)
def get_crisis_replay_frames() -> dict[str, Any]:
    """
    Return 48 hourly crisis frames across all monitored Indian cities for the
    3D India Hologram Time-Machine.
    Attempts to query the highest-pollution 48h multi-city window from
    TimescaleDB `aqi_readings`; falls back seamlessly to the cached 48-hour
    Diwali Smog Crisis Replay (`assets/diwali_replay_snapshot.json`).
    """
    if not _is_db_reachable():
        return _load_or_build_diwali_snapshot()

    try:
        from sqlalchemy import text

        engine = get_lab_engine()
        peak_sql = text("""
            SELECT date_trunc('hour', time) AS hr,
                   AVG(COALESCE(cpcb_aqi, aqi)) AS avg_aqi,
                   COUNT(DISTINCT city) AS city_cnt
            FROM aqi_readings
            GROUP BY hr
            HAVING COUNT(DISTINCT city) >= 4
            ORDER BY avg_aqi DESC
            LIMIT 1;
        """)
        with engine.connect() as conn:
            peak_row = conn.execute(peak_sql).fetchone()
            if not peak_row or peak_row[0] is None or float(peak_row[1] or 0.0) < 180.0:
                return _load_or_build_diwali_snapshot()

            peak_hr = peak_row[0]
            window_sql = text("""
                SELECT date_trunc('hour', time) AS hr,
                       city,
                       MAX(city_display_name) AS display_name,
                       AVG(lat) AS lat,
                       AVG(lon) AS lon,
                       AVG(COALESCE(cpcb_aqi, aqi)) AS aqi,
                       AVG(pm25) AS pm25,
                       AVG(pm10) AS pm10,
                       AVG(no2) AS no2,
                       AVG(co) AS co,
                       AVG(so2) AS so2,
                       AVG(o3) AS o3
                FROM aqi_readings
                WHERE time >= :start_t AND time <= :end_t
                GROUP BY hr, city
                ORDER BY hr ASC, city ASC;
            """)
            from consumer.db import read_sql_df

            df = read_sql_df(
                conn,
                window_sql,
                params={
                    "start_t": peak_hr - timedelta(hours=24),
                    "end_t": peak_hr + timedelta(hours=23),
                },
            )

        if df.empty or df["hr"].nunique() < 24:
            return _load_or_build_diwali_snapshot()

        hours_sorted = sorted(df["hr"].unique())[:48]
        frames: list[dict[str, Any]] = []
        history_aqi: dict[str, list[int]] = {}

        for idx, hr_ts in enumerate(hours_sorted):
            sub = df[df["hr"] == hr_ts]
            dt_ist = _parse_dt_ist(hr_ts)
            ts_label = f"Hr +{idx:02d} · {dt_ist.strftime('%b %d')} {_format_hour_ist(dt_ist)} IST" if dt_ist else f"Hr +{idx:02d}"
            city_payloads: dict[str, dict[str, Any]] = {}

            for _, row in sub.iterrows():
                slug = str(row["city"])
                aqi_val = int(round(_safe_float(row.get("aqi"), 100.0)))
                pm25 = round(_safe_float(row.get("pm25"), aqi_val * 0.58), 1)
                cat_name, cat_color = get_cpcb_category(aqi_val)
                prev = history_aqi.get(slug, [])[-6:]
                base_6h = sum(prev) / len(prev) if prev else aqi_val
                spike_delta = int(round(aqi_val - base_6h))
                is_anomaly = (aqi_val >= 300 and spike_delta >= 45) or (aqi_val >= 400)
                history_aqi.setdefault(slug, []).append(aqi_val)

                pollutants = {
                    "pm25": pm25,
                    "pm10": _safe_float(row.get("pm10"), pm25 * 1.6),
                    "no2": _safe_float(row.get("no2"), 35.0),
                    "co": _safe_float(row.get("co"), 1.0),
                    "so2": _safe_float(row.get("so2"), 12.0),
                    "o3": _safe_float(row.get("o3"), 40.0),
                }
                city_payloads[slug] = {
                    "city": slug,
                    "display_name": str(row.get("display_name") or slug.title()),
                    "lat": _safe_float(row.get("lat"), 22.0),
                    "lon": _safe_float(row.get("lon"), 78.0),
                    "aqi": aqi_val,
                    "pm25": pm25,
                    "category": cat_name,
                    "color": cat_color,
                    "is_anomaly": bool(is_anomaly),
                    "spike_delta": spike_delta,
                    "policy_curve": _compute_combined_policy_curve(pollutants),
                }

            frames.append(
                {
                    "hour": idx,
                    "timestamp_label": ts_label,
                    "cities": city_payloads,
                }
            )

        return {
            "source_mode": "live_db_crisis_window",
            "window_label": "Live TimescaleDB Peak 48h Window",
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "frames": frames,
        }
    except Exception as exc:
        logger.warning("DB crisis window query failed (%s); using Diwali replay snapshot.", exc)
        return _load_or_build_diwali_snapshot()


def fast_ollama_probe(timeout_sec: float = 0.6) -> tuple[bool, str | None, str]:
    """
    Fast non-blocking probe of local Ollama without importing chromadb.
    Returns (is_running, model_name, base_url).
    """
    import urllib.request

    try:
        settings = load_settings()
        ol = settings.get("ollama", {})
        base_url = str(ol.get("base_url", "http://localhost:11434")).rstrip("/")
        preferred_model = str(ol.get("model", "phi3:mini"))
    except Exception:
        base_url = "http://localhost:11434"
        preferred_model = "phi3:mini"

    try:
        req = urllib.request.Request(f"{base_url}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                selected = preferred_model if preferred_model in models else (models[0] if models else preferred_model)
                return (True, selected, base_url)
    except Exception:
        pass
    return (False, None, base_url)


def get_lan_ip() -> str:
    """
    Discover local LAN IPv4 address via non-connecting UDP socket trick,
    falling back safely to 127.0.0.1 if offline.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.2)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def generate_qr_data_uri(url: str) -> str:
    """Generate a crisp offline PNG QR code as a base64 data URI using local qrcode."""
    import base64
    from io import BytesIO

    import qrcode

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#F8FAFC")
    buf = BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def synthesize_offline_wav_base64(text: str) -> str | None:
    """
    Render spoken text to a local WAV audio stream using Windows built-in
    System.Speech.Synthesis.SpeechSynthesizer via PowerShell, returning a
    base64 data URI ('data:audio/wav;base64,...') or None on error.
    """
    clean_text = re.sub(r"\s+", " ", (text or "").strip())
    if not clean_text:
        return None

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name

        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$synth.Rate = 0; "
            "$synth.SetOutputToWaveFile($env:AIRSENSE_WAV_OUT); "
            "$synth.Speak($env:AIRSENSE_TTS_TEXT); "
            "$synth.Dispose()"
        )
        env = dict(os.environ)
        env["AIRSENSE_WAV_OUT"] = tmp_path
        env["AIRSENSE_TTS_TEXT"] = clean_text

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=True,
            creationflags=creation_flags,
        )

        wav_bytes = Path(tmp_path).read_bytes()
        if len(wav_bytes) < 512:
            return None
        b64 = base64.b64encode(wav_bytes).decode("ascii")
        return f"data:audio/wav;base64,{b64}"
    except Exception as exc:
        logger.warning("Offline WAV TTS failed: %s", exc)
        return None
    finally:
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass


@st.cache_data(show_spinner=False, max_entries=16)
def synthesize_offline_wav_cached(text: str) -> str | None:
    """Streamlit-cached wrapper around synthesize_offline_wav_base64()."""
    return synthesize_offline_wav_base64(text)


def generate_news_bulletin_script(
    city_slug: str | None = None,
    bundle: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build a punchy 55-65 word TV Breaking News anchor script + 3 ticker headlines
    using today's worst monitored city (or chosen city_slug), its AQI/PM2.5,
    48-hour LightGBM forecast peak, and safest 2-hour outdoor window.
    Respects honest data_status ('live', 'stale', 'offline') so cached/stale
    snapshots are never mislabelled as live sensor readings.
    """
    import urllib.request

    bundle = bundle or load_experience_lab_bundle_uncached()
    cities_map = bundle.get("cities", {})
    data_status = str(bundle.get("data_status") or ("live" if bundle.get("source_mode") == "live_timescaledb" else "offline"))
    last_updated_label = str(bundle.get("last_updated_label") or "Offline Demo Snapshot")

    if not cities_map:
        return {
            "city_slug": "delhi",
            "city_name": "Delhi",
            "aqi": 337,
            "category": "Very Poor",
            "color": "#DC2626",
            "pm25": 168.0,
            "peak_aqi": 368,
            "safest_window": "Tue, 08 Dec · 3:00 PM – 5:00 PM IST",
            "script": (
                "AirSense Briefing from our cached snapshot for Delhi. Latest stored readings show "
                "CPCB AQI at 337, Very Poor, with PM2.5 at 168 micrograms per cubic meter. Our "
                "48-hour LightGBM model projects a peak near 368. Wear N95 protection outdoors and "
                "schedule errands during the safest 2-hour window: 3:00 PM to 5:00 PM IST."
            ),
            "headlines": [
                "DEMO SNAPSHOT: DELHI AQI 337 (VERY POOR) · PM2.5 AT 168 µg/m³",
                "LIGHTGBM 48H OUTLOOK: PEAK 368 AQI · SAFEST WINDOW 3:00 PM – 5:00 PM IST",
                "CPCB HEALTH ADVISORY: WEAR N95 MASK OUTDOORS & LIMIT VIGOROUS EXERTION",
            ],
            "engine_label": "Deterministic Broadcast Engine",
            "source_mode": bundle.get("source_mode", "offline_snapshot"),
            "data_status": data_status,
            "last_updated_label": last_updated_label,
        }

    if city_slug and city_slug in cities_map:
        target = cities_map[city_slug]
    else:
        target = max(
            cities_map.values(),
            key=lambda c: _safe_float(c.get("cpcb_aqi") or c.get("aqi"), 0.0),
        )

    city_name = str(target.get("city_display_name") or target.get("city", "City").title())
    aqi_val = int(round(_safe_float(target.get("cpcb_aqi") or target.get("aqi"), 120.0)))
    cat_name, cat_color = get_cpcb_category(aqi_val)
    pm25_val = round(_safe_float(target.get("pm25"), 65.0), 1)
    prom = str(target.get("prominent_pollutant") or "PM2.5")
    safest_win = (target.get("safest_window") or {}).get("label", "2:00 PM – 4:00 PM IST")
    cigs = round(pm25_val / 22.0, 1)

    fc_rows = target.get("forecast_48h") or []
    if fc_rows:
        peak_row = max(fc_rows, key=lambda r: _safe_float(r.get("predicted_aqi"), 0.0))
        peak_aqi = int(round(_safe_float(peak_row.get("predicted_aqi"), aqi_val)))
        peak_dt = _parse_dt_ist(peak_row.get("forecast_time"))
        peak_time_str = _format_hour_ist(peak_dt) + " IST" if peak_dt else "over the next 48 hours"
    else:
        peak_aqi = int(round(aqi_val * 1.1))
        peak_time_str = "tonight"

    # Second-worst city for ticker diversity
    sorted_cities = sorted(
        cities_map.values(),
        key=lambda c: _safe_float(c.get("cpcb_aqi") or c.get("aqi"), 0.0),
        reverse=True,
    )
    runner_up = sorted_cities[1] if len(sorted_cities) > 1 else target
    runner_name = str(runner_up.get("city_display_name") or "Ahmedabad")
    runner_aqi = int(round(_safe_float(runner_up.get("cpcb_aqi") or runner_up.get("aqi"), 100.0)))

    mask_guidance = (
        "Wear a fitted N95 mask outdoors and avoid heavy exertion"
        if aqi_val > 200
        else "Sensitive groups should limit prolonged outdoor exertion"
        if aqi_val > 100
        else "Conditions are breathable for routine outdoor activity"
    )

    if data_status == "live":
        lead_line = f"Breaking AirSense Alert from {city_name}. Live CPCB sensors show AQI at {aqi_val},"
        ticker_prefix = "BREAKING"
    elif data_status == "stale":
        lead_line = f"AirSense Briefing from our {last_updated_label} sync for {city_name}. Stored sensors show AQI at {aqi_val},"
        ticker_prefix = "STALE DB"
    else:
        lead_line = f"AirSense Briefing from our cached snapshot for {city_name}. Latest stored readings show AQI at {aqi_val},"
        ticker_prefix = "DEMO SNAPSHOT"

    deterministic_script = (
        f"{lead_line} {cat_name}, led by {prom} with PM2.5 at {pm25_val} micrograms per cubic meter, "
        f"equal to {cigs} cigarettes daily. Our 48-hour LightGBM model projects a {peak_aqi} "
        f"peak near {peak_time_str}. {mask_guidance}, and plan errands during {safest_win}."
    )

    headlines = [
        f"{ticker_prefix}: {city_name.upper()} AT AQI {aqi_val} ({cat_name.upper()}) · PM2.5 {pm25_val} µg/m³ · {cigs} CIG/DAY EQ.",
        f"LIGHTGBM 48H FORECAST: {city_name.upper()} PEAK {peak_aqi} AQI ({peak_time_str}) · SAFEST WINDOW {safest_win.upper()}",
        f"NATIONAL WATCH: {runner_name.upper()} AT AQI {runner_aqi} · CPCB ADVISORY: {mask_guidance.upper()}",
    ]

    final_script = deterministic_script
    engine_label = "Deterministic Broadcast Engine"

    ollama_up, model_name, base_url = fast_ollama_probe(timeout_sec=0.6)
    if ollama_up and model_name:
        truth_rule = (
            "Keep the exact opening framing (do NOT claim 'live sensors' if this is a cached snapshot or stale DB)."
            if data_status != "live"
            else "Keep all live sensor numbers exact."
        )
        prompt = (
            "Rewrite the following Indian environmental TV news briefing into a crisp, "
            "55 to 65 word spoken anchor script. Keep ALL exact numbers (AQI, PM2.5, "
            f"forecast peak, safest 2-hour window). {truth_rule} No markdown, no stage directions, plain spoken text only:\n\n"
            f"{deterministic_script}"
        )
        try:
            body = json.dumps(
                {
                    "model": model_name,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.2, "num_predict": 120},
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{base_url}/api/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                cand = (data.get("response") or "").strip().replace("\n", " ")
                words = cand.split()
                false_live = data_status != "live" and "live" in cand.lower()
                if 35 <= len(words) <= 95 and str(aqi_val) in cand and not false_live:
                    final_script = cand
                    engine_label = f"Local Ollama Anchor ({model_name})"
        except Exception as exc:
            logger.info("Ollama broadcast polish skipped (%s); using deterministic script.", exc)

    return {
        "city_slug": str(target.get("city", "delhi")),
        "city_name": city_name,
        "aqi": aqi_val,
        "category": cat_name,
        "color": cat_color,
        "pm25": pm25_val,
        "prominent_pollutant": prom,
        "cigs": cigs,
        "peak_aqi": peak_aqi,
        "peak_time": peak_time_str,
        "safest_window": safest_win,
        "script": final_script,
        "headlines": headlines,
        "engine_label": engine_label,
        "source_mode": bundle.get("source_mode", "offline_snapshot"),
        "data_status": data_status,
        "last_updated_label": last_updated_label,
    }


_CITY_ALIASES: dict[str, str] = {
    "ahmedabad": "ahmedabad",
    "amdavad": "ahmedabad",
    "ahmadabad": "ahmedabad",
    "ahmdabad": "ahmedabad",
    "delhi": "delhi",
    "newdelhi": "delhi",
    "dilli": "delhi",
    "ncr": "delhi",
    "bengaluru": "bengaluru",
    "bangalore": "bengaluru",
    "banglore": "bengaluru",
    "mumbai": "mumbai",
    "bombay": "mumbai",
    "pune": "pune",
    "poona": "pune",
    "gandhinagar": "gandhinagar",
    "gandhinagr": "gandhinagar",
    "kolkata": "kolkata",
    "calcutta": "kolkata",
}

_PERSONA_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "Child / Kids Safety",
        ("child", "childern", "children", "kid", "kids", "baby", "babies", "toddler", "school", "son", "daughter"),
    ),
    (
        "Asthma / Sensitive",
        ("asthma", "inhaler", "breathing", "breathless", "cough", "lungs", "wheeze", "wheezing", "respiratory"),
    ),
    (
        "Senior Citizen",
        ("senior", "elderly", "old", "grandpa", "grandma", "grandfather", "grandmother", "parents", "aged"),
    ),
    (
        "Two-Wheeler Commuter",
        ("bike", "scooter", "wheeler", "commute", "traffic", "drive", "riding", "helmet", "motorcycle"),
    ),
]

_OUTDOOR_KEYWORDS: tuple[str, ...] = (
    "run",
    "jog",
    "walk",
    "play",
    "playing",
    "cricket",
    "football",
    "gym",
    "outside",
    "outdoor",
    "park",
    "exercise",
    "cycle",
)


_TIMING_KEYWORDS: tuple[str, ...] = (
    "best time",
    "when",
    "tomorrow",
    "tomm",
    "tomorow",
    "safest",
    "window",
    "hours",
    "timing",
    "time to",
    "morning",
    "evening",
    "afternoon",
)


def extract_city_and_persona(
    question: str,
    cities_map: dict[str, Any],
    fallback_city: str,
    fallback_persona: str,
) -> tuple[str, str, bool, bool, bool, bool]:
    """
    Extract city slug (with fuzzy typo matching), target audience persona,
    outdoor intent, asthma flag, timing intent, and tomorrow flag from a
    citizen's free-text question.
    """
    q_low = (question or "").lower().strip()
    if not q_low:
        return (
            fallback_city,
            fallback_persona,
            False,
            "asthma" in (fallback_persona or "").lower(),
            False,
            False,
        )

    words = re.findall(r"[a-z]+", q_low)
    resolved_city = fallback_city

    # Build alias lookup scoped to configured/monitored cities + known aliases
    alias_map = dict(_CITY_ALIASES)
    for slug, rec in cities_map.items():
        alias_map[slug.lower()] = slug
        disp = str(rec.get("city_display_name") or "").lower().strip()
        if disp:
            alias_map[disp] = slug

    # Bigram check first (e.g. "new delhi", "two wheeler")
    joined_no_space = q_low.replace(" ", "")
    if "newdelhi" in joined_no_space and "delhi" in cities_map:
        resolved_city = "delhi"
    else:
        alias_keys = list(alias_map.keys())
        non_city_words = {
            "today", "tomorrow", "tomorow", "should", "outside", "outdoor", "going",
            "children", "childern", "child", "asthma", "senior", "elderly", "scooter",
            "commute", "advice", "morning", "evening", "afternoon", "weather", "school",
            "breathing", "healthy", "safest", "window", "hours", "timing",
        }
        matched = False
        for w in words:
            if len(w) < 3 or w in non_city_words:
                continue
            if w in alias_map and alias_map[w] in cities_map:
                resolved_city = alias_map[w]
                matched = True
                break
        if not matched:
            for w in words:
                if len(w) < 5 or w in non_city_words:
                    continue
                close = difflib.get_close_matches(w, alias_keys, n=1, cutoff=0.72)
                if close and alias_map[close[0]] in cities_map:
                    resolved_city = alias_map[close[0]]
                    break

    # Persona detection (check exact substrings first, then fuzzy typo match)
    resolved_persona = fallback_persona
    mentions_asthma = any(k in q_low for k in ("asthma", "inhaler", "wheez"))
    found_persona = False
    for p_name, kws in _PERSONA_RULES:
        if any(re.search(rf"\b{re.escape(kw)}\b", q_low) for kw in kws):
            resolved_persona = p_name
            found_persona = True
            break
    if not found_persona:
        all_p_kws = {kw: p_name for p_name, kws in _PERSONA_RULES for kw in kws if len(kw) >= 4}
        kw_list = list(all_p_kws.keys())
        for w in words:
            if len(w) < 4:
                continue
            close_p = difflib.get_close_matches(w, kw_list, n=1, cutoff=0.75)
            if close_p:
                resolved_persona = all_p_kws[close_p[0]]
                break

    has_outdoor = any(re.search(rf"\b{re.escape(kw)}\b", q_low) for kw in _OUTDOOR_KEYWORDS)
    has_timing = any(kw in q_low for kw in _TIMING_KEYWORDS)
    asks_tomorrow = any(k in q_low for k in ("tomorrow", "tomm", "tomorow"))
    return (resolved_city, resolved_persona, has_outdoor, mentions_asthma, has_timing, asks_tomorrow)


def _cpcb_verdict_prefix(aqi_val: int, is_child: bool = False) -> str:
    if aqi_val <= 50:
        return "✅ YES, it is safe to go outside today."
    if aqi_val <= 100:
        return "✅ MOSTLY SAFE, with light precautions."
    if aqi_val <= 200:
        if is_child:
            return "⚠️ USE CAUTION — limit long or heavy outdoor play today."
        return "⚠️ USE CAUTION — limit long or heavy outdoor exertion today."
    if aqi_val <= 300:
        return "🚫 NO — avoid outdoor physical activity today."
    return "🚨 STAY INDOORS — air is hazardous for this group."


def build_persona_cpcb_advisory(
    city_record: dict[str, Any],
    persona: str,
    question: str = "",
    has_outdoor_intent: bool = False,
    mentions_asthma: bool = False,
    has_timing_intent: bool = False,
    asks_tomorrow: bool = False,
    data_status: str = "offline",
    last_updated_label: str = "Offline Demo Snapshot",
) -> dict[str, Any]:
    """
    Generate a crisp, direct Yes/No/Caution or best-window CPCB NAQI guideline
    advisory tailored to the detected city, citizen group, and data freshness.
    """
    city_slug = str(city_record.get("city") or "delhi").lower()
    city_name = str(city_record.get("city_display_name") or city_slug.title())
    aqi_val = int(round(_safe_float(city_record.get("cpcb_aqi") or city_record.get("aqi"), 100.0)))
    cat_name, cat_color = get_cpcb_category(aqi_val)
    pm25_val = round(_safe_float(city_record.get("pm25"), 45.0), 1)
    prom = str(city_record.get("prominent_pollutant") or "PM2.5")
    cigs = round(pm25_val / 22.0, 1)

    safest_obj = city_record.get("safest_window") or {}
    tom_obj = city_record.get("tomorrow_safest_window") or safest_obj
    chosen_win_obj = tom_obj if asks_tomorrow else safest_obj
    safest_win = chosen_win_obj.get("label") or "2:00 PM – 4:00 PM IST"
    win_aqi = chosen_win_obj.get("avg_aqi") or aqi_val
    win_cat, _ = get_cpcb_category(win_aqi)

    p_lower = (persona or "").lower()
    is_child = "child" in p_lower or "kid" in p_lower
    is_asthma = ("asthma" in p_lower or "sensitive" in p_lower) and not (is_child and not mentions_asthma)
    is_commuter = "commuter" in p_lower or "wheeler" in p_lower

    if data_status == "live":
        freshness_notice = ""
        obs_word = "live CPCB AQI"
    elif data_status == "stale":
        freshness_notice = (
            f"Note: Live database data is stale ({last_updated_label}), so real-time conditions may differ. "
            f"Showing latest synced snapshot for {city_name}: "
        )
        obs_word = "cached CPCB AQI"
    else:
        freshness_notice = (
            f"Note: Live database is currently offline, so I cannot confirm real-time conditions right now. "
            f"Showing our latest cached AirSense snapshot for {city_name}: "
        )
        obs_word = "cached CPCB AQI"

    if has_timing_intent:
        day_phrase = "tomorrow" if asks_tomorrow else "over the next 48 hours"
        verdict = (
            f"🕒 Best outdoor window in {city_name} {day_phrase}: {safest_win} "
            f"(projected AQI ~{win_aqi}, {win_cat})."
        )
    else:
        verdict = _cpcb_verdict_prefix(aqi_val, is_child=is_child)

    if is_child:
        tip_1 = (
            f"1) Move outdoor play or sports indoors and skip early-morning/evening traffic hours — step out briefly only during {safest_win}."
            if max(aqi_val, win_aqi) > 100
            else f"1) Outdoor school play is fine during {safest_win}."
        )
        if mentions_asthma:
            tip_2 = "2) Keep your child's prescribed reliever inhaler handy and use a well-fitted child N95 mask for unavoidable travel."
        else:
            tip_2 = (
                "2) Use a properly fitted child N95 mask only if travel is unavoidable, and keep classroom/bedroom windows closed during peak haze."
                if aqi_val > 100
                else "2) Stay hydrated and avoid busy roadside corridors."
            )
    elif is_commuter:
        tip_1 = (
            f"1) Wear a snug N95/FFP2 respirator beneath a closed-visor helmet (cloth masks do not filter PM2.5) and shift rides toward {safest_win}."
            if aqi_val > 100
            else f"1) Standard helmet visor protection is sufficient; cleanest commute window is {safest_win}."
        )
        tip_2 = "2) Avoid idling behind diesel buses/trucks at signals and rinse eyes/face with clean water after commuting."
    elif is_asthma:
        tip_1 = (
            f"1) Keep your prescribed rescue inhaler accessible, run indoor HEPA filtration or keep windows shut, and restrict essential errands strictly to {safest_win}."
            if aqi_val > 100
            else f"1) Light outdoor walks are acceptable during {safest_win}; keep your routine inhaler on hand."
        )
        tip_2 = "2) Stop outdoor exertion immediately if you notice coughing, wheezing, or chest tightness."
    else:  # Senior Citizen
        tip_1 = (
            f"1) Postpone early-morning walks when cool air traps PM2.5 near the ground; choose indoor stretching or a short stroll only in {safest_win}."
            if aqi_val > 100
            else f"1) Walks are comfortable; peak freshness is during {safest_win}."
        )
        tip_2 = "2) Stay well hydrated, wear an N95 mask if stepping out in Moderate/Poor air, and monitor for breathlessness."

    outdoor_line = (
        f" {city_name} baseline {obs_word} is {aqi_val} ({cat_name}), with PM2.5 at {pm25_val} µg/m³ (~{cigs} cigarettes/day eq., prominent {prom})."
    )
    if has_outdoor_intent and aqi_val > 100 and not is_child and not has_timing_intent:
        outdoor_line += f" Defer outdoor exercise until {safest_win}."

    advisory_text = f"{freshness_notice}{verdict}{outdoor_line} {tip_1} {tip_2}"

    return {
        "city_slug": city_slug,
        "city": city_name,
        "aqi": aqi_val,
        "category": cat_name,
        "color": cat_color,
        "pm25": pm25_val,
        "cigarettes_per_day": cigs,
        "safest_window": safest_win,
        "safest_window_48h": safest_obj.get("label") or safest_win,
        "tomorrow_safest_window": tom_obj.get("label") or safest_win,
        "persona": persona,
        "data_status": data_status,
        "last_updated_label": last_updated_label,
        "advisory": advisory_text,
        "engine": "CPCB Offline Rule Engine",
    }


def get_or_create_mobile_session_token() -> str:
    """Read or create a random 16-char URL-safe session token for mobile QR security."""
    if MOBILE_SESSION_PATH.exists():
        try:
            data = json.loads(MOBILE_SESSION_PATH.read_text(encoding="utf-8"))
            tok = str(data.get("token") or "").strip()
            if len(tok) >= 12:
                return tok
        except Exception:
            pass

    token = secrets.token_urlsafe(12)
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        MOBILE_SESSION_PATH.write_text(
            json.dumps(
                {
                    "token": token,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Could not write mobile_session.json: %s", exc)
    return token


def read_mobile_session_token() -> str | None:
    if not MOBILE_SESSION_PATH.exists():
        return None
    try:
        data = json.loads(MOBILE_SESSION_PATH.read_text(encoding="utf-8"))
        tok = str(data.get("token") or "").strip()
        return tok if len(tok) >= 12 else None
    except Exception:
        return None


def build_synced_current_frame(cities_map: dict[str, Any]) -> dict[str, Any]:
    """
    Build a Tab-2 War Room frame directly from Tab-1's current_cities snapshot
    so Tab 1 and Tab 2 always show identical AQI & PM2.5 numbers in Current Status mode.
    """
    city_payloads: dict[str, dict[str, Any]] = {}
    for slug, rec in (cities_map or {}).items():
        aqi_val = int(round(_safe_float(rec.get("cpcb_aqi") or rec.get("aqi"), 100.0)))
        cat_name, cat_color = get_cpcb_category(aqi_val)
        pm25 = round(_safe_float(rec.get("pm25"), 45.0), 1)
        pollutants = {
            "pm25": pm25,
            "pm10": _safe_float(rec.get("pm10"), pm25 * 1.6),
            "no2": _safe_float(rec.get("no2"), 35.0),
            "co": _safe_float(rec.get("co"), 1.0),
            "so2": _safe_float(rec.get("so2"), 12.0),
            "o3": _safe_float(rec.get("o3"), 40.0),
        }
        city_payloads[slug] = {
            "city": slug,
            "display_name": str(rec.get("city_display_name") or slug.title()),
            "lat": _safe_float(rec.get("lat"), 22.0),
            "lon": _safe_float(rec.get("lon"), 78.0),
            "aqi": aqi_val,
            "pm25": pm25,
            "category": cat_name,
            "color": cat_color,
            "is_anomaly": aqi_val >= 350,
            "spike_delta": 0,
            "policy_curve": _compute_combined_policy_curve(pollutants),
        }
    return {
        "hour": 0,
        "timestamp_label": "Current Status · Synced with Bio-Impact Lab",
        "cities": city_payloads,
    }


def record_mobile_activity(city: str, persona: str, engine: str) -> dict[str, Any]:
    """Persist the latest served mobile advisory event to assets/mobile_activity.json."""
    now_ist = datetime.now(IST)
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "time_ist": _format_hour_ist(now_ist) + " IST",
        "city": city,
        "persona": persona,
        "engine": engine,
    }
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        MOBILE_ACTIVITY_PATH.write_text(json.dumps(entry, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("Could not write mobile_activity.json: %s", exc)
    return entry


def read_mobile_activity() -> dict[str, Any] | None:
    """Read the latest served mobile advisory event from assets/mobile_activity.json."""
    if not MOBILE_ACTIVITY_PATH.exists():
        return None
    try:
        data = json.loads(MOBILE_ACTIVITY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("city"):
            # Compute human age
            ts_str = data.get("timestamp_utc")
            age_label = data.get("time_ist", "recently")
            if ts_str:
                try:
                    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    sec = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
                    if sec < 60:
                        age_label = "just now"
                    elif sec < 3600:
                        age_label = f"{int(sec // 60)}m ago"
                    else:
                        age_label = f"{int(sec // 3600)}h ago"
                except ValueError:
                    pass
            data["age_label"] = age_label
            return data
    except Exception:
        pass
    return None
