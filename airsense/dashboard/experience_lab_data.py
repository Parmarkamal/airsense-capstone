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

import difflib
import json
import logging
import os
import re
import socket
import sys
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


def compute_safest_2h_window(forecast_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Find the 2 consecutive forecast hours with the lowest predicted AQI.
    Returns a dict with label (e.g. 'Today 2:00 PM – 4:00 PM'), avg_aqi, and start_hour.
    """
    if not forecast_rows:
        return {
            "label": "Forecast Pending",
            "avg_aqi": None,
            "start_idx": 0,
        }

    if len(forecast_rows) == 1:
        dt = _parse_dt_ist(forecast_rows[0].get("forecast_time")) or datetime.now(IST)
        end_dt = dt + timedelta(hours=2)
        return {
            "label": f"{_format_hour_ist(dt)} – {_format_hour_ist(end_dt)}",
            "avg_aqi": round(_safe_float(forecast_rows[0].get("predicted_aqi"))),
            "start_idx": 0,
        }

    best_idx = 0
    best_avg = float("inf")
    for idx in range(len(forecast_rows) - 1):
        a1 = _safe_float(forecast_rows[idx].get("predicted_aqi"), 9999.0)
        a2 = _safe_float(forecast_rows[idx + 1].get("predicted_aqi"), 9999.0)
        pair_avg = 0.5 * (a1 + a2)
        if pair_avg < best_avg:
            best_avg = pair_avg
            best_idx = idx

    start_dt = _parse_dt_ist(forecast_rows[best_idx].get("forecast_time"))
    if start_dt is None:
        start_dt = datetime.now(IST) + timedelta(hours=best_idx + 1)
    end_dt = start_dt + timedelta(hours=2)

    now_ist = datetime.now(IST).date()
    if start_dt.date() == now_ist:
        day_prefix = "Today"
    elif start_dt.date() == (now_ist + timedelta(days=1)):
        day_prefix = "Tomorrow"
    else:
        day_prefix = start_dt.strftime("%b %d")

    label = f"{day_prefix} {_format_hour_ist(start_dt)} – {_format_hour_ist(end_dt)}"
    return {
        "label": label,
        "avg_aqi": round(best_avg),
        "start_idx": best_idx,
    }


def _synthesize_fallback_forecast(base_aqi: float, now_utc: datetime | None = None) -> list[dict[str, Any]]:
    """Build a realistic 48-hour diurnal AQI curve around base_aqi for offline fallback."""
    import math

    anchor = (now_utc or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    rows: list[dict[str, Any]] = []
    for h in range(1, 49):
        ts = anchor + timedelta(hours=h)
        ist_hour = ts.astimezone(IST).hour
        # Diurnal urban pattern: cleaner mid-afternoon (~14:00), higher late-evening/morning peak
        diurnal = -0.18 * math.sin((ist_hour - 8) * math.pi / 12.0) + 0.08 * math.cos((ist_hour - 22) * math.pi / 12.0)
        pred = max(18.0, min(490.0, base_aqi * (1.0 + diurnal)))
        rows.append(
            {
                "forecast_time": ts.isoformat(),
                "predicted_aqi": round(pred, 1),
                "model_version": "fallback_diurnal_v1",
            }
        )
    return rows


def _build_builtin_snapshot() -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    cities: dict[str, dict[str, Any]] = {}
    for item in _BUILTIN_CITY_DEFAULTS:
        fc = _synthesize_fallback_forecast(item["cpcb_aqi"], now_utc)
        rec = dict(item)
        rec["rolling_cpcb_aqi"] = item["cpcb_aqi"]
        rec["rolling_category"], _ = get_cpcb_category(item["cpcb_aqi"])
        rec["forecast_48h"] = fc
        rec["safest_window"] = compute_safest_2h_window(fc)
        cities[item["city"]] = rec
    return {
        "saved_at": now_utc.isoformat(),
        "source_mode": "offline_snapshot",
        "cities": cities,
    }


def _save_fallback_snapshot(bundle: dict[str, Any]) -> None:
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "source_mode": "cached_db_snapshot",
            "cities": bundle.get("cities", {}),
        }
        FALLBACK_SNAPSHOT_PATH.write_text(
            json.dumps(payload, indent=2, default=str),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Could not write fallback snapshot: %s", exc)


def _load_fallback_snapshot() -> dict[str, Any]:
    if FALLBACK_SNAPSHOT_PATH.exists():
        try:
            data = json.loads(FALLBACK_SNAPSHOT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("cities"):
                data["source_mode"] = "offline_cached_snapshot"
                return data
        except Exception as exc:
            logger.warning("Failed to parse fallback snapshot, using built-in defaults: %s", exc)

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
        for _, row in df_latest.iterrows():
            slug = str(row.get("city") or "").strip().lower()
            if not slug:
                continue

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
                forecast_rows = _synthesize_fallback_forecast(base_aqi)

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
            }

        if not cities:
            return _load_fallback_snapshot()

        bundle = {
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "source_mode": "live_timescaledb",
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
        time_label = "Live Now"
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
        "freshness_label": city_record.get("freshness_label", "Live"),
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
            df = pd.read_sql(
                window_sql,
                conn,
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


def generate_news_bulletin_script(
    city_slug: str | None = None,
    bundle: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build a punchy 55-65 word TV Breaking News anchor script + 3 ticker headlines
    using today's worst monitored city (or chosen city_slug), its live AQI/PM2.5,
    48-hour LightGBM forecast peak, and safest 2-hour outdoor window.
    Polishes via local Ollama (strict 5-second timeout) if running; otherwise
    returns the deterministic broadcast script in <1s.
    """
    import urllib.request

    bundle = bundle or load_experience_lab_bundle_uncached()
    cities_map = bundle.get("cities", {})
    if not cities_map:
        return {
            "city_slug": "delhi",
            "city_name": "Delhi",
            "aqi": 337,
            "category": "Very Poor",
            "color": "#DC2626",
            "pm25": 168.0,
            "peak_aqi": 368,
            "safest_window": "Today 2:00 PM – 4:00 PM",
            "script": (
                "Breaking AirSense Alert from Delhi. Real-time sensors record CPCB AQI at 337, "
                "Very Poor, with PM2.5 surging to 168 micrograms per cubic meter. Our 48-hour "
                "LightGBM model projects a peak near 368. Citizens should wear N95 protection "
                "outdoors and schedule essential errands during the safest 2-hour window, "
                "Today 2:00 PM to 4:00 PM. Stay indoors when possible."
            ),
            "headlines": [
                "BREAKING: DELHI AQI 337 (VERY POOR) · PM2.5 AT 168 µg/m³",
                "LIGHTGBM 48H OUTLOOK: PEAK 368 AQI · SAFEST WINDOW TODAY 2:00 PM – 4:00 PM",
                "CPCB HEALTH ADVISORY: WEAR N95 MASK OUTDOORS & LIMIT VIGOROUS EXERTION",
            ],
            "engine_label": "Deterministic Broadcast Engine",
            "source_mode": bundle.get("source_mode", "offline_snapshot"),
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
    safest_win = (target.get("safest_window") or {}).get("label", "Today 2:00 PM – 4:00 PM")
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

    deterministic_script = (
        f"Breaking AirSense Alert from {city_name}. Live CPCB sensors show AQI at {aqi_val}, "
        f"{cat_name}, led by {prom} with PM2.5 at {pm25_val} micrograms per cubic meter, "
        f"equal to {cigs} cigarettes daily. Our 48-hour LightGBM model warns of a {peak_aqi} "
        f"peak near {peak_time_str}. {mask_guidance}, and plan errands during {safest_win}."
    )

    headlines = [
        f"BREAKING: {city_name.upper()} HITS AQI {aqi_val} ({cat_name.upper()}) · PM2.5 {pm25_val} µg/m³ · {cigs} CIG/DAY EQ.",
        f"LIGHTGBM 48H FORECAST: {city_name.upper()} PEAK {peak_aqi} AQI ({peak_time_str}) · SAFEST WINDOW {safest_win.upper()}",
        f"NATIONAL WATCH: {runner_name.upper()} AT AQI {runner_aqi} · CPCB ADVISORY: {mask_guidance.upper()}",
    ]

    final_script = deterministic_script
    engine_label = "Deterministic Broadcast Engine"

    ollama_up, model_name, base_url = fast_ollama_probe(timeout_sec=0.6)
    if ollama_up and model_name:
        prompt = (
            "Rewrite the following Indian environmental TV breaking news bulletin into a crisp, "
            "urgent 55 to 65 word spoken anchor script. Keep ALL exact numbers (AQI, PM2.5, "
            "forecast peak, safest 2-hour window). No markdown, no stage directions, plain spoken text only:\n\n"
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
                if 35 <= len(words) <= 95 and str(aqi_val) in cand:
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


def extract_city_and_persona(
    question: str,
    cities_map: dict[str, Any],
    fallback_city: str,
    fallback_persona: str,
) -> tuple[str, str, bool, bool]:
    """
    Extract city slug (with fuzzy typo matching) and target audience persona
    from a citizen's free-text question.
    Returns (city_slug, persona, has_outdoor_intent, mentions_asthma).
    """
    q_low = (question or "").lower().strip()
    if not q_low:
        return (fallback_city, fallback_persona, False, "asthma" in (fallback_persona or "").lower())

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
        # Ignore common English words when fuzzy-matching city names
        non_city_words = {
            "today", "should", "outside", "outdoor", "going", "children", "childern",
            "child", "asthma", "senior", "elderly", "scooter", "commute", "advice",
            "morning", "evening", "weather", "school", "breathing", "healthy",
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
    return (resolved_city, resolved_persona, has_outdoor, mentions_asthma)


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
) -> dict[str, Any]:
    """
    Generate a crisp, direct Yes/No/Caution CPCB NAQI guideline advisory tailored
    to the detected city and citizen group (100% offline fallback).
    """
    city_slug = str(city_record.get("city") or "delhi").lower()
    city_name = str(city_record.get("city_display_name") or city_slug.title())
    aqi_val = int(round(_safe_float(city_record.get("cpcb_aqi") or city_record.get("aqi"), 100.0)))
    cat_name, cat_color = get_cpcb_category(aqi_val)
    pm25_val = round(_safe_float(city_record.get("pm25"), 45.0), 1)
    prom = str(city_record.get("prominent_pollutant") or "PM2.5")
    cigs = round(pm25_val / 22.0, 1)
    safest_win = (city_record.get("safest_window") or {}).get("label", "Today 2:00 PM – 4:00 PM")

    p_lower = (persona or "").lower()
    is_child = "child" in p_lower or "kid" in p_lower
    is_asthma = ("asthma" in p_lower or "sensitive" in p_lower) and not (is_child and not mentions_asthma)
    is_commuter = "commuter" in p_lower or "wheeler" in p_lower

    verdict = _cpcb_verdict_prefix(aqi_val, is_child=is_child)

    if is_child:
        tip_1 = (
            f"1) Move outdoor play or sports indoors today and skip early-morning/evening traffic hours — step out briefly only during the safest window ({safest_win})."
            if aqi_val > 100
            else f"1) Outdoor school play is fine; best air quality is expected during {safest_win}."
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
            else f"1) Morning walks are comfortable today; peak freshness is around {safest_win}."
        )
        tip_2 = "2) Stay well hydrated, wear an N95 mask if stepping out in Moderate/Poor air, and monitor for breathlessness."

    outdoor_line = (
        f" In {city_name}, live CPCB AQI is {aqi_val} ({cat_name}), with PM2.5 at {pm25_val} µg/m³ (~{cigs} cigarettes/day eq., prominent {prom})."
    )
    if has_outdoor_intent and aqi_val > 100 and not is_child:
        outdoor_line += f" Defer outdoor exercise until {safest_win}."

    if question and question.strip():
        advisory_text = f"{verdict}{outdoor_line} {tip_1} {tip_2}"
    else:
        advisory_text = f"{verdict}{outdoor_line} {tip_1} {tip_2}"

    return {
        "city_slug": city_slug,
        "city": city_name,
        "aqi": aqi_val,
        "category": cat_name,
        "color": cat_color,
        "pm25": pm25_val,
        "cigarettes_per_day": cigs,
        "safest_window": safest_win,
        "persona": persona,
        "advisory": advisory_text,
        "engine": "CPCB Offline Rule Engine",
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
