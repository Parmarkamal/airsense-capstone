"""
Generate 9 print-friendly 300-DPI diagrams/charts + crop/frame 3 manual Power BI screenshots
into airsense/report_assets/figures/.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np
import pandas as pd
from PIL import Image, ImageOps

AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
FIG_DIR = AIRSENSE_ROOT / "report_assets" / "figures"
MANUAL_DIR = AIRSENSE_ROOT / "report_assets" / "manual_screenshots"
FIG_DIR.mkdir(parents=True, exist_ok=True)

NAVY = "#1F3864"
BLUE = "#2E5C9A"
TEAL = "#0F766E"
AMBER = "#B45309"
CRIMSON = "#B91C1C"
SLATE = "#334155"
CARD_BLUE = "#EBF3FA"
CARD_TEAL = "#ECFDF5"
CARD_AMBER = "#FFFBEB"
CARD_RED = "#FEF2F2"
CARD_PURPLE = "#F5F3FF"
BORDER = "#94A3B8"

plt.rcParams.update({
    "font.family": "DejaVu Serif",
    "axes.edgecolor": "#64748B",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def box(ax, x, y, w, h, title, subtitle="", fc=CARD_BLUE, ec=BLUE, title_color=NAVY, fontsize=9.2, subsize=7.6):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.006,rounding_size=0.015",
        facecolor=fc, edgecolor=ec, linewidth=1.4, zorder=4,
    )
    ax.add_patch(patch)
    if subtitle:
        lines = subtitle.count("\n") + 1
        title_y = y + h * (0.68 if lines >= 2 else 0.64)
        sub_y = y + h * (0.31 if lines >= 2 else 0.30)
        ax.text(x + w / 2, title_y, title, ha="center", va="center",
                fontsize=fontsize, fontweight="bold", color=title_color, zorder=5)
        ax.text(x + w / 2, sub_y, subtitle, ha="center", va="center",
                fontsize=subsize, color=SLATE, zorder=5, linespacing=1.25)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=fontsize, fontweight="bold", color=title_color, zorder=5)


def arrow(ax, x1, y1, x2, y2, label="", color=SLATE, rad=0.0, lpos=(0, 0.025)):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>,head_length=5.5,head_width=3.5",
        connectionstyle=f"arc3,rad={rad}",
        color=color, linewidth=1.4, zorder=2,
    )
    ax.add_patch(arr)
    if label:
        mx, my = (x1 + x2) / 2 + lpos[0], (y1 + y2) / 2 + lpos[1]
        ax.text(mx, my, label, ha="center", va="center", fontsize=7.4,
                color=color, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.96), zorder=6)


def ortho_arrow(ax, pts: list[tuple[float, float]], label="", lxy=(0.0, 0.0), color=SLATE) -> None:
    """Draw a crisp orthogonal multi-segment polyline ending in an arrowhead."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if len(pts) > 2:
        ax.plot(xs[:-1], ys[:-1], color=color, linewidth=1.4, solid_joinstyle="round", zorder=2)
    arr = FancyArrowPatch(
        pts[-2], pts[-1],
        arrowstyle="-|>,head_length=5.5,head_width=3.5",
        color=color, linewidth=1.4, zorder=2,
    )
    ax.add_patch(arr)
    if label:
        ax.text(lxy[0], lxy[1], label, ha="center", va="center", fontsize=7.3,
                color=color, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.96), zorder=6)


def make_fig_1_1_architecture() -> None:
    fig, ax = plt.subplots(figsize=(11.4, 7.2))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.968, "AirSense End-to-End 5-Layer System Architecture",
            ha="center", va="center", fontsize=13.2, fontweight="bold", color=NAVY)

    bands = [
        (0.79, 0.135, "Layer 1\nIngestion"),
        (0.60, 0.135, "Layer 2\nStreaming &\nValidation"),
        (0.41, 0.135, "Layer 3\nTime-Series\nStorage"),
        (0.22, 0.135, "Layer 4\nIntelligence\n(ML + RAG)"),
        (0.03, 0.135, "Layer 5\nMulti-Channel\nPresentation"),
    ]
    for y, h, lbl in bands:
        ax.add_patch(FancyBboxPatch((0.015, y), 0.97, h, boxstyle="round,pad=0.004,rounding_size=0.01",
                                    fc="#F8FAFC", ec="#CBD5E1", lw=1.0, zorder=1))
        ax.add_patch(FancyBboxPatch((0.022, y + 0.012), 0.125, h - 0.024, boxstyle="round,pad=0.003,rounding_size=0.008",
                                    fc="#E2E8F0", ec="none", zorder=2))
        ax.text(0.084, y + h / 2, lbl, ha="center", va="center", fontsize=8.2,
                fontweight="bold", color=NAVY, zorder=3)

    # Layer 1: Ingestion (y = 0.812..0.903)
    box(ax, 0.17, 0.812, 0.23, 0.091, "WAQI Live API", "6 Indian Cities (Primary)", CARD_BLUE, BLUE)
    box(ax, 0.46, 0.812, 0.23, 0.091, "Open-Meteo API", "GPS Fallback (stale > 2h)", CARD_AMBER, AMBER, AMBER)
    box(ax, 0.74, 0.812, 0.22, 0.091, "Hourly Daemon", "fetch_daemon.py + Replay", CARD_TEAL, TEAL, TEAL)
    ortho_arrow(ax, [(0.40, 0.858), (0.46, 0.858)], label="Failover", lxy=(0.43, 0.885), color=AMBER)
    ortho_arrow(ax, [(0.74, 0.858), (0.69, 0.858)], label="", color=TEAL)

    # Layer 2: Streaming & Validation (y = 0.622..0.713)
    box(ax, 0.17, 0.622, 0.25, 0.091, "Apache Kafka (:9092)", "Topic: aqi_raw | ZK :2181", CARD_PURPLE, "#6D28D9", "#4C1D95")
    box(ax, 0.48, 0.622, 0.23, 0.091, "Pydantic v2 Consumer", "Group: airsense_consumer", CARD_BLUE, BLUE)
    box(ax, 0.76, 0.622, 0.20, 0.091, "Error Quarantine", "aqi_validation_errors", CARD_RED, CRIMSON, CRIMSON)
    # Orthogonal connectors Layer 1 -> Layer 2
    ortho_arrow(ax, [(0.285, 0.812), (0.285, 0.713)], label="JSON Stream", lxy=(0.235, 0.762), color=SLATE)
    ortho_arrow(ax, [(0.575, 0.812), (0.575, 0.765), (0.335, 0.765), (0.335, 0.713)], label="", color=AMBER)
    ortho_arrow(ax, [(0.42, 0.668), (0.48, 0.668)], label="Poll", lxy=(0.45, 0.692), color=SLATE)
    ortho_arrow(ax, [(0.71, 0.668), (0.76, 0.668)], label="Reject", lxy=(0.735, 0.692), color=CRIMSON)

    # Layer 3: Time-Series Storage (y = 0.432..0.523)
    box(ax, 0.17, 0.432, 0.37, 0.091, "TimescaleDB Hypertable (:5433)", "aqi_readings (1-day chunks) | 512 MB cap", CARD_TEAL, TEAL, TEAL)
    box(ax, 0.59, 0.432, 0.37, 0.091, "Forecasts & Continuous Aggregate", "aqi_forecasts (288 rows) | aqi_hourly_avg", CARD_BLUE, BLUE)
    # Orthogonal connector Layer 2 -> Layer 3
    ortho_arrow(ax, [(0.595, 0.622), (0.595, 0.572), (0.355, 0.572), (0.355, 0.523)], label="Validated Rows", lxy=(0.475, 0.572), color=TEAL)

    # Layer 4: Intelligence (ML + RAG) (y = 0.242..0.333)
    box(ax, 0.17, 0.242, 0.24, 0.091, "LightGBM Forecaster", "19 Features | 48h | MLflow", CARD_BLUE, BLUE)
    box(ax, 0.45, 0.242, 0.24, 0.091, "ChromaDB Vector Store", "WHO + CPCB | MiniLM-L6-v2", CARD_TEAL, TEAL, TEAL)
    box(ax, 0.73, 0.242, 0.23, 0.091, "Ollama LLM (:11434)", "llama3.2:3b + Guardrails", CARD_PURPLE, "#6D28D9", "#4C1D95")
    # Orthogonal connectors Layer 3 <-> Layer 4
    ortho_arrow(ax, [(0.26, 0.432), (0.26, 0.333)], label="History", lxy=(0.222, 0.382), color=SLATE)
    ortho_arrow(ax, [(0.34, 0.333), (0.34, 0.382), (0.67, 0.382), (0.67, 0.432)], label="Save 48h", lxy=(0.505, 0.382), color=BLUE)
    ortho_arrow(ax, [(0.69, 0.288), (0.73, 0.288)], label="Top-3", lxy=(0.71, 0.312), color=TEAL)

    # Layer 5: Multi-Channel Presentation (y = 0.052..0.143)
    box(ax, 0.17, 0.052, 0.185, 0.091, "Streamlit (:8501)", "6 Operational Views", CARD_BLUE, BLUE)
    box(ax, 0.375, 0.052, 0.19, 0.091, "Experience Lab", "3D Lungs + Hologram", CARD_TEAL, TEAL, TEAL)
    box(ax, 0.585, 0.052, 0.175, 0.091, "Mobile QR (:8000)", "Token-Locked LAN", CARD_AMBER, AMBER, AMBER)
    box(ax, 0.78, 0.052, 0.18, 0.091, "Power BI Desktop", "Kimball Star Schema", CARD_PURPLE, "#6D28D9", "#4C1D95")

    # Orthogonal connectors down to Layer 5 (clean trunk channels at y=0.192, avoiding boxes)
    ortho_arrow(ax, [(0.26, 0.242), (0.26, 0.143)], label="Forecast", lxy=(0.220, 0.192), color=BLUE)
    # Storage trunk routed along clean vertical channel x=0.43 between LightGBM & ChromaDB
    ortho_arrow(ax, [(0.43, 0.432), (0.43, 0.192), (0.47, 0.192), (0.47, 0.143)], label="Live SQL", lxy=(0.43, 0.382), color=TEAL)
    ortho_arrow(ax, [(0.43, 0.192), (0.31, 0.192), (0.31, 0.143)], label="", color=TEAL)
    # RAG -> Mobile QR & Streamlit
    ortho_arrow(ax, [(0.79, 0.242), (0.79, 0.192), (0.672, 0.192), (0.672, 0.143)], label="RAG", lxy=(0.73, 0.192), color="#6D28D9")
    # Storage -> Power BI routed cleanly along right margin x=0.968 outside Layer 4 box
    ortho_arrow(ax, [(0.91, 0.432), (0.91, 0.382), (0.972, 0.382), (0.972, 0.192), (0.87, 0.192), (0.87, 0.143)], label="Star CSV", lxy=(0.935, 0.192), color=SLATE)

    fig.savefig(FIG_DIR / "fig_1_1_architecture.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_2_1_kafka_pipeline() -> None:
    fig, ax = plt.subplots(figsize=(10.8, 4.5))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.93, "Apache Kafka Publish-Subscribe Streaming Pipeline (Topic: aqi_raw)",
            ha="center", va="center", fontsize=12.5, fontweight="bold", color=NAVY)

    box(ax, 0.03, 0.48, 0.19, 0.27, "Hybrid Producer", "fetch_aqi.py\nWAQI + Open-Meteo", CARD_BLUE, BLUE)
    box(ax, 0.28, 0.43, 0.25, 0.36, "Kafka Broker (:9092)", "Topic: aqi_raw (Partition 0)\nAppend-Only Ordered Log\nOffsets: 0, 1, 2 ... N", CARD_PURPLE, "#6D28D9", "#4C1D95")
    box(ax, 0.60, 0.48, 0.17, 0.27, "Kafka Consumer", "Group:\nairsense_consumer", CARD_TEAL, TEAL, TEAL)
    box(ax, 0.83, 0.59, 0.15, 0.21, "TimescaleDB", "aqi_readings\n(Valid Rows)", CARD_TEAL, TEAL, TEAL)
    box(ax, 0.83, 0.25, 0.15, 0.21, "Quarantine", "aqi_validation\n_errors", CARD_RED, CRIMSON, CRIMSON)
    box(ax, 0.26, 0.08, 0.51, 0.21, "Direct-DB Resilience Fallback",
        "If Kafka broker is offline or times out, fetch_aqi.py writes\nvalidated readings directly into TimescaleDB (no data loss)",
        CARD_AMBER, AMBER, AMBER)

    arrow(ax, 0.22, 0.615, 0.28, 0.615, "JSON", SLATE, lpos=(0, 0.05))
    arrow(ax, 0.53, 0.615, 0.60, 0.615, "Poll", SLATE, lpos=(0, 0.05))
    arrow(ax, 0.77, 0.65, 0.83, 0.69, "Pass", TEAL, lpos=(-0.005, 0.055))
    arrow(ax, 0.77, 0.56, 0.83, 0.36, "Fail", CRIMSON, lpos=(-0.03, -0.02))
    arrow(ax, 0.125, 0.48, 0.26, 0.185, "Offline Bypass", AMBER, rad=0.16, lpos=(-0.02, -0.05))

    fig.savefig(FIG_DIR / "fig_2_1_kafka_pipeline.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_2_2_timescaledb_chunks() -> None:
    fig, ax = plt.subplots(figsize=(10.8, 4.7))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.93, "TimescaleDB Hypertable 1-Day Partitioning & Supporting Schema (Port 5433)",
            ha="center", va="center", fontsize=12.2, fontweight="bold", color=NAVY)

    box(ax, 0.04, 0.65, 0.92, 0.20, "Hypertable: aqi_readings (Logical Single SQL Table)",
        "Indexes: (city, time DESC) & (time DESC)\nColumns: AQI, CPCB_AQI, PM2.5, PM10, NO2, CO, SO2, O3, Metadata",
        CARD_BLUE, BLUE, fontsize=10.2, subsize=8.0)

    chunks = [
        (0.05, "Chunk 1\nDay N-3"),
        (0.28, "Chunk 2\nDay N-2"),
        (0.51, "Chunk 3\nDay N-1"),
        (0.74, "Chunk 4 (Active)\nToday (24h)"),
    ]
    for i, (cx, lbl) in enumerate(chunks):
        fc = CARD_TEAL if i == 3 else "#F1F5F9"
        ec = TEAL if i == 3 else BORDER
        tc = TEAL if i == 3 else SLATE
        box(ax, cx, 0.37, 0.20, 0.17, lbl, "1-Day Chunk", fc, ec, tc, fontsize=8.8, subsize=7.6)
        arrow(ax, cx + 0.10, 0.65, cx + 0.10, 0.54, "", BLUE)

    box(ax, 0.04, 0.07, 0.28, 0.20, "aqi_forecasts", "48-Hour Model Output\nPK: (forecast_time, city)", CARD_PURPLE, "#6D28D9", "#4C1D95")
    box(ax, 0.36, 0.07, 0.28, 0.20, "aqi_validation_errors", "Quarantined Kafka Payloads\nPreserves Stream Uptime", CARD_RED, CRIMSON, CRIMSON)
    box(ax, 0.68, 0.07, 0.28, 0.20, "aqi_hourly_avg", "Continuous Aggregate View\nFeeds Power BI Star Schema", CARD_AMBER, AMBER, AMBER)

    fig.savefig(FIG_DIR / "fig_2_2_timescaledb_chunks.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_2_3_recursive_forecast() -> None:
    fig, ax = plt.subplots(figsize=(10.8, 4.5))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.92, "Recursive 48-Hour Multi-Step Forecasting & Expanding Confidence Bands",
            ha="center", va="center", fontsize=12.2, fontweight="bold", color=NAVY)

    box(ax, 0.03, 0.49, 0.19, 0.26, "History Buffer", "Latest 168h AQI +\nPollutant Lags", CARD_TEAL, TEAL, TEAL)
    box(ax, 0.28, 0.49, 0.19, 0.26, "19 Features", "Calendar, Cyclical,\nLags & Rolling", CARD_BLUE, BLUE)
    box(ax, 0.53, 0.49, 0.20, 0.26, "LightGBM Model", "Predicts 1 Step\nAQI(t + h)", CARD_PURPLE, "#6D28D9", "#4C1D95")
    box(ax, 0.79, 0.49, 0.18, 0.26, "Uncertainty Bands", "σₕ = σ₁ × √h\n±1σ (68%), ±2σ (95%)", CARD_AMBER, AMBER, AMBER)

    box(ax, 0.24, 0.09, 0.53, 0.23, "Recursive Feedback Loop (h = 1 to 48 hours)",
        "Append AQI(t+h) as lag_1h, advance hour +1 & damp pollutant lags\nStore 48 points × 6 cities = 288 rows in aqi_forecasts",
        "#F1F5F9", SLATE, NAVY, fontsize=9.2, subsize=7.8)

    arrow(ax, 0.22, 0.62, 0.28, 0.62, "", SLATE)
    arrow(ax, 0.47, 0.62, 0.53, 0.62, "", SLATE)
    arrow(ax, 0.73, 0.62, 0.79, 0.62, "", AMBER)
    arrow(ax, 0.63, 0.49, 0.63, 0.32, "Feed Back", "#6D28D9", lpos=(0.065, 0))
    arrow(ax, 0.24, 0.205, 0.125, 0.49, "Repeat 48×", BLUE, rad=-0.20, lpos=(-0.055, -0.02))

    fig.savefig(FIG_DIR / "fig_2_3_recursive_forecast.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_2_4_rag_workflow() -> None:
    fig, ax = plt.subplots(figsize=(11.4, 4.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.92, "Grounded RAG Health Advisory Pipeline with Safety Guardrails",
            ha="center", va="center", fontsize=12.4, fontweight="bold", color=NAVY)

    box(ax, 0.02, 0.51, 0.135, 0.25, "User Query", "Question +\nLive City AQI", CARD_BLUE, BLUE, fontsize=8.8)
    box(ax, 0.195, 0.51, 0.145, 0.25, "Domain Guard", "Regex Filter\n(Off-Topic / Rx)", CARD_AMBER, AMBER, AMBER, fontsize=8.8)
    box(ax, 0.395, 0.51, 0.165, 0.25, "ChromaDB Top-3", "all-MiniLM-L6-v2\n384-d Cosine", CARD_TEAL, TEAL, TEAL, fontsize=8.8)
    box(ax, 0.60, 0.51, 0.155, 0.25, "Distance Gate", "Cosine ≤ 0.75\nStrict Grounding", CARD_BLUE, BLUE, fontsize=8.8)
    box(ax, 0.815, 0.51, 0.165, 0.25, "Ollama + Notice", "llama3.2:3b (:11434)\n+ Medical Disclaimer", CARD_PURPLE, "#6D28D9", "#4C1D95", fontsize=8.6)

    box(ax, 0.18, 0.11, 0.175, 0.21, "Polite Refusal", "Blocks stocks, code,\ndosage requests", CARD_RED, CRIMSON, CRIMSON, fontsize=8.8)
    box(ax, 0.57, 0.11, 0.22, 0.21, "CPCB Static Fallback", "Verified guideline text\nif distance > 0.75 or offline", CARD_AMBER, AMBER, AMBER, fontsize=8.8)

    arrow(ax, 0.155, 0.635, 0.195, 0.635, "", SLATE)
    arrow(ax, 0.34, 0.635, 0.395, 0.635, "Pass", TEAL, lpos=(0, 0.055))
    arrow(ax, 0.56, 0.635, 0.60, 0.635, "", SLATE)
    arrow(ax, 0.755, 0.635, 0.815, 0.635, "≤ 0.75", TEAL, lpos=(0, 0.055))
    arrow(ax, 0.267, 0.51, 0.267, 0.32, "Blocked", CRIMSON, lpos=(0.055, 0))
    arrow(ax, 0.677, 0.51, 0.677, 0.32, "> 0.75", AMBER, lpos=(0.048, 0))

    fig.savefig(FIG_DIR / "fig_2_4_rag_workflow.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_4_1_workplan() -> None:
    stages = [
        ("Stage 7: Pytest QA (123 Tests) & Final Report", 11, 3, TEAL),
        ("Stage 6: Experience Lab & Mobile QR Companion", 9.5, 2.5, "#6D28D9"),
        ("Stage 5: Hybrid Fallback, Replay & Power BI Star Schema", 8, 2.5, AMBER),
        ("Stage 4: ChromaDB + Ollama Grounded RAG Advisor", 6.5, 2.5, TEAL),
        ("Stage 3: Feature Engineering, LightGBM & MLflow", 4.5, 2.5, BLUE),
        ("Stage 2: Multi-View Streamlit Dashboard & Folium GIS", 2.5, 2.5, BLUE),
        ("Stage 1: Docker TimescaleDB, Kafka & Pydantic Consumer", 1, 2.0, NAVY),
    ]

    fig, ax = plt.subplots(figsize=(10.2, 4.6))
    for i, (label, start, dur, color) in enumerate(stages):
        ax.barh(i, dur, left=start, height=0.56, color=color, edgecolor="white", linewidth=1.2, alpha=0.92)
        ax.text(start + dur / 2, i, f"W{int(start)}–W{int(start+dur)}", ha="center", va="center",
                color="white", fontsize=8.5, fontweight="bold")

    ax.set_yticks(range(len(stages)))
    ax.set_yticklabels([s[0] for s in stages], fontsize=9.2, color=NAVY, fontweight="bold")
    ax.set_xticks(range(1, 15))
    ax.set_xticklabels([f"W{w}" for w in range(1, 15)], fontsize=8.8)
    ax.set_xlim(0.5, 14.5)
    ax.set_xlabel("Capstone Project Timeline (Weeks 1 to 14)", fontsize=10, fontweight="bold", color=NAVY)
    ax.set_title("AirSense Phase-Wise Engineering Workplan", fontsize=12.5, fontweight="bold", color=NAVY, pad=12)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.savefig(FIG_DIR / "fig_4_1_workplan.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_6_4_hourly_profile() -> None:
    df = pd.read_csv(AIRSENSE_ROOT / "data" / "historical" / "aqi_historical.csv")
    df["time_ist"] = pd.to_datetime(df["time"]) + pd.Timedelta(hours=5, minutes=30)
    df["hour"] = df["time_ist"].dt.hour
    hourly = df.groupby(["city", "hour"])["aqi"].mean().unstack(0)
    overall = df.groupby("hour")["aqi"].mean()

    palette = {
        "delhi": CRIMSON,
        "mumbai": "#D97706",
        "ahmedabad": BLUE,
        "pune": "#7C3AED",
        "gandhinagar": TEAL,
        "bengaluru": "#16A34A",
    }

    fig, ax = plt.subplots(figsize=(10.2, 5.0))
    for city, col in palette.items():
        if city in hourly.columns:
            ax.plot(hourly.index, hourly[city], label=city.title(), color=col, linewidth=2.0, marker="o", markersize=3.5)

    ax.plot(overall.index, overall.values, label="All-City Mean", color="#0F172A",
            linewidth=2.6, linestyle="--")

    peak_h = int(overall.idxmax())
    peak_v = float(overall.max())
    trough_h = int(overall.idxmin())
    trough_v = float(overall.min())
    ax.annotate(f"Peak ~{peak_h:02d}:30 IST ({peak_v:.1f})", xy=(peak_h, peak_v),
                xytext=(peak_h - 4.5, 155),
                arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.2),
                fontsize=8.5, fontweight="bold", color=NAVY,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#CBD5E1"))
    ax.annotate(f"Low ~{trough_h:02d}:30 IST ({trough_v:.1f})", xy=(trough_h, trough_v),
                xytext=(trough_h - 3.5, 84),
                arrowprops=dict(arrowstyle="->", color=SLATE, lw=1.2),
                fontsize=8.5, fontweight="bold", color=SLATE,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#CBD5E1"))

    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 2)], fontsize=8.8)
    ax.set_xlabel("Local Time (IST, UTC+5:30)", fontsize=10, fontweight="bold", color=NAVY)
    ax.set_ylabel("Mean AQI", fontsize=10, fontweight="bold", color=NAVY)
    ax.set_title("Average Hourly AQI Diurnal Profile Across Six Monitored Indian Cities (n = 6,486)",
                 fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax.set_ylim(30, 215)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(ncol=4, loc="upper left", fontsize=8.5, frameon=True, facecolor="white")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.savefig(FIG_DIR / "fig_6_4_hourly_profile.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_7_1_walkforward_comparison() -> None:
    folds = ["Fold 1", "Fold 2", "Fold 3", "Fold 4", "Mean"]
    lgbm_rmse = [7.76, 7.55, 7.65, 7.48, 7.61]
    persist_rmse = [58.47, 60.77, 53.99, 60.85, 58.52]
    seasonal_rmse = [54.80, 56.27, 49.42, 55.63, 54.03]

    x = np.arange(len(folds))
    w = 0.25

    fig, ax = plt.subplots(figsize=(9.8, 4.9))
    b1 = ax.bar(x - w, lgbm_rmse, width=w, label="LightGBM (AirSense)", color=TEAL, edgecolor="white")
    b2 = ax.bar(x, seasonal_rmse, width=w, label="Seasonal 24h Baseline", color=AMBER, edgecolor="white")
    b3 = ax.bar(x + w, persist_rmse, width=w, label="24h Persistence Baseline", color="#94A3B8", edgecolor="white")

    ax.axhline(30.0, color=CRIMSON, linestyle="--", linewidth=1.6, label="Promotion Threshold (RMSE = 30.0)")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"{h:.2f}",
                    ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=SLATE)

    ax.set_xticks(x)
    ax.set_xticklabels(folds, fontsize=9.8, fontweight="bold", color=NAVY)
    ax.set_ylabel("Root Mean Squared Error (AQI Units — Lower is Better)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax.set_title("4-Fold Walk-Forward Validation: LightGBM vs. Persistence & Seasonal Baselines",
                 fontsize=11.8, fontweight="bold", color=NAVY, pad=12)
    ax.set_ylim(0, 78)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper center", ncol=2, fontsize=8.5, frameon=True, facecolor="white")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.savefig(FIG_DIR / "fig_7_1_walkforward_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig_7_3_shap_importance() -> None:
    metrics = json.loads((AIRSENSE_ROOT / "ml" / "production" / "metrics.json").read_text(encoding="utf-8"))
    top_feats = list(reversed(metrics["top_features"]))
    shap_feats = list(reversed(metrics["shap_top_features"]))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.3))

    names1 = [f["feature"] for f in top_feats]
    vals1 = [f["importance"] for f in top_feats]
    bars1 = ax1.barh(names1, vals1, color=BLUE, height=0.58)
    for bar, v in zip(bars1, vals1):
        ax1.text(v + 25, bar.get_y() + bar.get_height() / 2, f"{v:,}",
                 va="center", ha="left", fontsize=8.5, fontweight="bold", color=NAVY)
    ax1.set_xlim(0, max(vals1) * 1.22)
    ax1.set_xlabel("LightGBM Split Count", fontsize=9.5, fontweight="bold", color=NAVY)
    ax1.set_title("Top-5 Feature Split Importance", fontsize=11, fontweight="bold", color=NAVY)
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    names2 = [f["feature"] for f in shap_feats]
    vals2 = [f["shap_importance"] for f in shap_feats]
    bars2 = ax2.barh(names2, vals2, color=TEAL, height=0.58)
    for bar, v in zip(bars2, vals2):
        ax2.text(v + 0.6, bar.get_y() + bar.get_height() / 2, f"{v:.2f}",
                 va="center", ha="left", fontsize=8.5, fontweight="bold", color=TEAL)
    ax2.set_xlim(0, max(vals2) * 1.24)
    ax2.set_xlabel("Mean |SHAP Value| (AQI Impact)", fontsize=9.5, fontweight="bold", color=NAVY)
    ax2.set_title("Top-5 SHAP Attribution", fontsize=11, fontweight="bold", color=NAVY)
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle("Model Interpretability: LightGBM Split Importance & SHAP Attribution (lgbm_v1)",
                 fontsize=12.2, fontweight="bold", color=NAVY, y=1.02)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_7_3_shap_importance.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def crop_manual_powerbi() -> None:
    """Crop Power BI Desktop toolbars/editor panels cleanly so the report canvas fills A4 width."""
    specs = [
        # (src_name, dst_name, crop_box=(left, top, right, bottom))
        ("powerbi_dashboard01.png", "fig_7_6_powerbi_dashboard.png", (44, 6, 1188, 656)),
        ("powerbi_dashboard02.png", "fig_7_7_powerbi_crisis.png", (44, 6, 1188, 662)),
        ("powerbi_star_schema.png", "fig_7_8_powerbi_star_schema.png", (44, 6, 1260, 650)),
    ]
    for src_name, dst_name, box_rect in specs:
        src = MANUAL_DIR / src_name
        if src.exists():
            im = Image.open(src).convert("RGB")
            cropped = im.crop(box_rect)
            framed = ImageOps.expand(cropped, border=4, fill="#CBD5E1")
            framed.save(FIG_DIR / dst_name, dpi=(300, 300))
            print("CROPPED_PBI:", FIG_DIR / dst_name, framed.size)


def cleanup_legacy_figures() -> None:
    for old_name in ("fig_6_3_hourly_profile.png", "fig_7_9_experience_lab.png"):
        p = FIG_DIR / old_name
        if p.exists():
            p.unlink()


def main() -> None:
    cleanup_legacy_figures()
    make_fig_1_1_architecture()
    make_fig_2_1_kafka_pipeline()
    make_fig_2_2_timescaledb_chunks()
    make_fig_2_3_recursive_forecast()
    make_fig_2_4_rag_workflow()
    make_fig_4_1_workplan()
    make_fig_6_4_hourly_profile()
    make_fig_7_1_walkforward_comparison()
    make_fig_7_3_shap_importance()
    crop_manual_powerbi()
    print("ALL_POLISHED_FIGURES_OK")


if __name__ == "__main__":
    main()
