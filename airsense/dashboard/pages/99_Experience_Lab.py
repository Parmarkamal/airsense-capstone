"""
AirSense Experience Lab — Phase 1: Bio-Impact 3D Lungs & Live Smog Reality Lens
File: dashboard/pages/99_Experience_Lab.py

100% Offline, Zero-Chart Interactive Experience:
  - Left Panel : Interactive 3D Breathing Lungs (Three.js r149, inline UMD bundle)
  - Right Panel: Live Smog Reality Lens (Webcam getUserMedia + Animated Indian Skyline)
"""

from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

# Ensure airsense/ root is in sys.path regardless of launch CWD
AIRSENSE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(AIRSENSE_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRSENSE_ROOT))

from dashboard.experience_lab_data import (  # noqa: E402
    build_synced_current_frame,
    generate_news_bulletin_script,
    generate_qr_data_uri,
    get_candidate_lan_ips,
    get_crisis_replay_frames,
    get_lan_ip,
    get_or_create_mobile_session_token,
    load_experience_lab_bundle,
    load_india_geojson_inline,
    load_three_js_inline,
    read_mobile_activity,
    simulate_policy_at_hour,
    synthesize_offline_wav_cached,
)

# ── Page Configuration ────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AirSense Experience Lab",
    page_icon="🫁",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Dark Sci-Fi Styling (100% Offline System Fonts) ───────────────────────────
st.markdown(
    """
<style>
    .stApp {
        background: radial-gradient(circle at 15% 10%, #0F172A 0%, #07090F 55%, #03050A 100%);
        color: #F8FAFC;
        font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    }
    .block-container {
        padding-top: 2.65rem !important;
        padding-bottom: 0.75rem !important;
        max-width: 1460px;
    }
    header[data-testid="stHeader"] {
        background: transparent;
    }
    .lab-hero {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px 18px;
        margin-bottom: 10px;
        border-radius: 14px;
        background: linear-gradient(135deg, rgba(15, 23, 42, 0.94), rgba(10, 15, 30, 0.96));
        border: 1px solid rgba(56, 189, 248, 0.25);
        box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45);
    }
    .lab-title {
        font-size: 1.32rem;
        font-weight: 800;
        letter-spacing: 0.02em;
        color: #F8FAFC;
        margin: 0;
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .lab-badge {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        padding: 3px 10px;
        border-radius: 999px;
        background: rgba(56, 189, 248, 0.14);
        border: 1px solid rgba(56, 189, 248, 0.4);
        color: #38BDF8;
    }
    .lab-sub {
        font-size: 0.80rem;
        color: #94A3B8;
        margin-top: 2px;
    }
    .source-pill {
        font-size: 0.74rem;
        font-weight: 600;
        padding: 5px 12px;
        border-radius: 999px;
        background: rgba(16, 185, 129, 0.12);
        border: 1px solid rgba(16, 185, 129, 0.35);
        color: #34D399;
        white-space: nowrap;
    }
    .source-pill.offline {
        background: rgba(245, 158, 11, 0.12);
        border-color: rgba(245, 158, 11, 0.38);
        color: #FBBF24;
    }
    div[data-testid="stButton"] > button {
        border-radius: 999px !important;
        font-weight: 600 !important;
        font-size: 0.76rem !important;
        padding: 0.38rem 0.55rem !important;
        white-space: nowrap !important;
        transition: all 0.18s ease !important;
    }
    div[data-testid="stButton"] > button[kind="primary"] {
        background: linear-gradient(135deg, #0284C7, #2563EB) !important;
        border: 1px solid rgba(56, 189, 248, 0.65) !important;
        color: #FFFFFF !important;
        box-shadow: 0 0 18px rgba(56, 189, 248, 0.30) !important;
    }
    div[data-testid="stButton"] > button[kind="secondary"] {
        background: rgba(15, 23, 42, 0.85) !important;
        border: 1px solid rgba(148, 163, 184, 0.25) !important;
        color: #CBD5E1 !important;
    }
    .coming-card {
        margin-top: 20px;
        padding: 42px 28px;
        border-radius: 16px;
        text-align: center;
        background: linear-gradient(145deg, rgba(15, 23, 42, 0.9), rgba(7, 9, 15, 0.96));
        border: 1px dashed rgba(56, 189, 248, 0.35);
    }
</style>
""",
    unsafe_allow_html=True,
)


def _build_experience_html(three_js_code: str, state_payload: dict) -> str:
    """Build the 100% offline, self-contained Three.js + Smog Reality Lens HTML bundle."""
    state_json = json.dumps(state_payload)

    # Note: Escape any accidental '</script>' sequence inside inline JS defensively
    safe_three_js = three_js_code.replace("</script>", "<\\/script>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 640px;
    overflow: hidden;
    background: #060911;
    color: #F8FAFC;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    user-select: none;
  }}
  .lab-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
    width: 100%;
    height: 640px;
    padding: 4px 2px;
  }}
  .panel {{
    position: relative;
    border-radius: 16px;
    overflow: hidden;
    background: radial-gradient(circle at 50% 42%, #111C33 0%, #070B14 70%, #04060B 100%);
    border: 1px solid rgba(56, 189, 248, 0.22);
    box-shadow: inset 0 0 40px rgba(2, 132, 199, 0.08), 0 12px 32px rgba(0, 0, 0, 0.55);
  }}
  .panel-header {{
    position: absolute;
    top: 14px;
    left: 16px;
    right: 16px;
    z-index: 20;
    display: flex;
    align-items: center;
    justify-content: space-between;
    pointer-events: none;
  }}
  .panel-title-wrap {{
    display: flex;
    flex-direction: column;
    gap: 2px;
    background: rgba(7, 11, 20, 0.74);
    backdrop-filter: blur(8px);
    padding: 7px 12px;
    border-radius: 10px;
    border: 1px solid rgba(148, 163, 184, 0.18);
  }}
  .panel-title {{
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: #F1F5F9;
    text-transform: uppercase;
  }}
  .panel-sub {{
    font-size: 11px;
    color: #94A3B8;
  }}
  .drag-hint {{
    font-size: 10.5px;
    font-weight: 600;
    color: #7DD3FC;
    background: rgba(14, 116, 144, 0.22);
    border: 1px solid rgba(56, 189, 248, 0.35);
    padding: 5px 10px;
    border-radius: 999px;
    backdrop-filter: blur(6px);
  }}
  #lungs-mount {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    cursor: grab;
  }}
  #lungs-mount:active {{ cursor: grabbing; }}

  /* Bottom HUD inside Left Panel — ONLY 3 punchy stats */
  .lungs-hud {{
    position: absolute;
    left: 14px;
    right: 14px;
    bottom: 14px;
    z-index: 20;
    display: grid;
    grid-template-columns: 1fr 1fr 1.25fr;
    gap: 10px;
    pointer-events: none;
  }}
  .hud-card {{
    background: rgba(7, 11, 20, 0.84);
    backdrop-filter: blur(10px);
    border-radius: 12px;
    padding: 10px 12px;
    border: 1px solid rgba(148, 163, 184, 0.22);
    display: flex;
    flex-direction: column;
    justify-content: center;
  }}
  .hud-label {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: #94A3B8;
    margin-bottom: 3px;
  }}
  .hud-value {{
    font-size: 16px;
    font-weight: 800;
    color: #F8FAFC;
    line-height: 1.15;
  }}
  .hud-aqi-badge {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }}
  .aqi-dot {{
    width: 10px;
    height: 10px;
    border-radius: 50%;
    flex-shrink: 0;
  }}
  .hud-window-pill {{
    background: linear-gradient(135deg, rgba(6, 78, 59, 0.88), rgba(4, 120, 87, 0.65));
    border: 1px solid rgba(52, 211, 153, 0.55);
  }}
  .hud-window-pill .hud-label {{
    color: #A7F3D0;
  }}
  .hud-window-pill .hud-value {{
    font-size: 13px;
    color: #ECFDF5;
  }}

  /* Right Panel: Live Smog Reality Lens */
  .lens-controls {{
    pointer-events: auto;
    display: flex;
    align-items: center;
    gap: 6px;
    background: rgba(7, 11, 20, 0.82);
    padding: 4px;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.24);
    backdrop-filter: blur(8px);
  }}
  .mode-btn {{
    border: none;
    outline: none;
    cursor: pointer;
    padding: 6px 11px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    white-space: nowrap;
    color: #94A3B8;
    background: transparent;
    transition: all 0.16s ease;
  }}
  .mode-btn.active {{
    background: linear-gradient(135deg, #0284C7, #2563EB);
    color: #FFFFFF;
    box-shadow: 0 0 12px rgba(56, 189, 248, 0.35);
  }}
  #webcam-video {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    transform: scaleX(-1);
    display: none;
    z-index: 1;
  }}
  #skyline-canvas {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    z-index: 2;
  }}
  #smog-overlay-canvas {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    z-index: 6;
    pointer-events: none;
  }}
  #haze-veil {{
    position: absolute;
    inset: 0;
    z-index: 5;
    pointer-events: none;
    transition: backdrop-filter 0.25s ease, background 0.25s ease;
  }}
  .lens-footer {{
    position: absolute;
    left: 14px;
    right: 14px;
    bottom: 14px;
    z-index: 20;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    pointer-events: none;
  }}
  .lens-telemetry {{
    background: rgba(7, 11, 20, 0.84);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 12px;
    padding: 9px 14px;
    display: flex;
    align-items: center;
    gap: 14px;
    font-size: 12px;
  }}
  .lens-metric-k {{
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94A3B8;
    display: block;
  }}
  .lens-metric-v {{
    font-size: 14px;
    font-weight: 800;
    color: #F8FAFC;
  }}
  .policy-saved-badge {{
    background: linear-gradient(135deg, rgba(6, 78, 59, 0.94), rgba(16, 185, 129, 0.35));
    border: 1px solid rgba(52, 211, 153, 0.65);
    color: #D1FAE5;
    padding: 9px 14px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 700;
    box-shadow: 0 4px 18px rgba(16, 185, 129, 0.22);
    backdrop-filter: blur(10px);
    display: none;
  }}
  .webcam-status {{
    position: absolute;
    top: 66px;
    right: 16px;
    z-index: 22;
    background: rgba(127, 29, 29, 0.88);
    border: 1px solid rgba(248, 113, 113, 0.6);
    color: #FECACA;
    font-size: 11px;
    padding: 6px 11px;
    border-radius: 8px;
    display: none;
    max-width: 280px;
  }}
</style>
</head>
<body>
<div class="lab-grid">
  <!-- LEFT PANEL: Interactive 3D Breathing Lungs -->
  <div class="panel" id="left-panel">
    <div class="panel-header">
      <div class="panel-title-wrap">
        <div class="panel-title">🫁 Bio-Impact 3D Lungs</div>
        <div class="panel-sub" id="lungs-subtitle"></div>
      </div>
      <div class="drag-hint">Drag to Rotate · Scroll to Zoom</div>
    </div>

    <div id="lungs-mount"></div>

    <div class="lungs-hud">
      <div class="hud-card">
        <div class="hud-label" id="hud-aqi-type">CPCB NAQI</div>
        <div class="hud-value hud-aqi-badge">
          <span class="aqi-dot" id="hud-aqi-dot"></span>
          <span id="hud-aqi-val"></span>
        </div>
      </div>
      <div class="hud-card">
        <div class="hud-label">Daily Cigarette Eq.</div>
        <div class="hud-value" id="hud-cigs-val"></div>
      </div>
      <div class="hud-card hud-window-pill">
        <div class="hud-label">🌿 Safest 2-Hour Window</div>
        <div class="hud-value" id="hud-window-val"></div>
      </div>
    </div>
  </div>

  <!-- RIGHT PANEL: Live Smog Reality Lens -->
  <div class="panel" id="right-panel">
    <div class="panel-header">
      <div class="panel-title-wrap">
        <div class="panel-title">🌆 Live Smog Reality Lens</div>
        <div class="panel-sub" id="lens-subtitle"></div>
      </div>
      <div class="lens-controls">
        <button type="button" class="mode-btn active" id="btn-skyline">🏙️ City Skyline</button>
        <button type="button" class="mode-btn" id="btn-webcam">📷 Live Webcam</button>
      </div>
    </div>

    <div class="webcam-status" id="webcam-status"></div>
    <video id="webcam-video" autoplay playsinline muted></video>
    <canvas id="skyline-canvas"></canvas>
    <div id="haze-veil"></div>
    <canvas id="smog-overlay-canvas"></canvas>

    <div class="lens-footer">
      <div class="lens-telemetry">
        <div>
          <span class="lens-metric-k">PM2.5 Load</span>
          <span class="lens-metric-v" id="lens-pm25"></span>
        </div>
        <div>
          <span class="lens-metric-k">Visibility</span>
          <span class="lens-metric-v" id="lens-vis"></span>
        </div>
        <div>
          <span class="lens-metric-k">Haze Opacity</span>
          <span class="lens-metric-v" id="lens-haze"></span>
        </div>
      </div>
      <div class="policy-saved-badge" id="policy-saved-badge"></div>
    </div>
  </div>
</div>

<script>{safe_three_js}</script>
<script>
(function() {{
  const LAB = {state_json};

  // Populate HUD & telemetry text safely
  document.getElementById("lungs-subtitle").textContent =
    LAB.city_name + " · " + LAB.time_label + " · Prominent: " + LAB.prominent_pollutant;
  const baseAqiTitle =
    LAB.data_status === "live"
      ? "Live CPCB AQI"
      : (LAB.data_status === "stale" ? "Stale DB AQI" : "Cached CPCB AQI");
  document.getElementById("hud-aqi-type").textContent =
    LAB.hour_offset === 0 ? baseAqiTitle : "Projected +" + LAB.hour_offset + "h AQI";
  document.getElementById("hud-aqi-dot").style.background = LAB.color;
  document.getElementById("hud-aqi-dot").style.boxShadow = "0 0 10px " + LAB.color;
  document.getElementById("hud-aqi-val").textContent = LAB.aqi + " · " + LAB.category;
  document.getElementById("hud-cigs-val").textContent = LAB.cigarettes_per_day.toFixed(1) + " Cigarettes / Day";
  document.getElementById("hud-window-val").textContent = LAB.safest_window_label;

  // Smog calibration metrics
  const pm25 = Math.max(0, LAB.pm25);
  const aqi = Math.max(0, LAB.aqi);
  const smogNorm = Math.min(1, Math.max(0.04, pm25 / 210.0));
  const visKm = Math.max(0.35, 14.0 - Math.min(13.2, (pm25 / 190.0) * 13.2));
  const hazePct = Math.round(smogNorm * 88);

  document.getElementById("lens-subtitle").textContent =
    LAB.city_name + " Atmospheric Optical Filter · " + LAB.time_label;
  document.getElementById("lens-pm25").textContent = pm25.toFixed(1) + " µg/m³";
  document.getElementById("lens-vis").textContent = visKm.toFixed(1) + " km";
  document.getElementById("lens-haze").textContent = hazePct + "%";

  const savedBadge = document.getElementById("policy-saved-badge");
  if (LAB.veh_curb > 0 || LAB.dust_curb > 0) {{
    savedBadge.style.display = "block";
    savedBadge.textContent =
      "🛡️ Policy Saved You: -" + LAB.cigarettes_saved.toFixed(1) + " Cigarettes/Day";
  }}

  // ═══════════════════════════════════════════════════════════════════════════
  // 1. THREE.JS r149 — PROCEDURAL 3D BREATHING LUNGS + PM2.5 MICRO-PARTICLES
  // ═══════════════════════════════════════════════════════════════════════════
  const mount = document.getElementById("lungs-mount");
  const w0 = mount.clientWidth || 640;
  const h0 = mount.clientHeight || 640;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, w0 / h0, 0.1, 100);
  camera.position.set(0, 0.10, 7.6);

  const renderer = new THREE.WebGLRenderer({{ antialias: true, alpha: true }});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(w0, h0);
  if ("sRGBEncoding" in THREE) {{
    renderer.outputEncoding = THREE.sRGBEncoding;
  }}
  mount.appendChild(renderer.domElement);

  // Studio bio-luminescent lighting (calibrated so polluted soot-grey stays dark)
  const isPolluted = aqi > 200;
  const isSevere = aqi > 300;
  scene.add(new THREE.AmbientLight(0x94a3b8, isSevere ? 0.52 : (isPolluted ? 0.60 : 0.78)));
  const keyLight = new THREE.DirectionalLight(0xe0f2fe, isSevere ? 0.45 : (isPolluted ? 0.65 : 1.15));
  keyLight.position.set(3.5, 4.5, 5.0);
  scene.add(keyLight);

  const rimLight = new THREE.PointLight(isSevere ? 0xdc2626 : (aqi > 100 ? 0xf59e0b : 0x38bdf8), isSevere ? 1.15 : 1.65, 18);
  rimLight.position.set(-4.0, 2.0, -3.5);
  scene.add(rimLight);

  const alertLight = new THREE.PointLight(isSevere ? 0xb91c1c : 0xf48fb1, isSevere ? 0.85 : 0.70, 14);
  alertLight.position.set(0.0, -2.5, 3.0);
  scene.add(alertLight);

  // Unmistakable AQI-based lung tissue color interpolation:
  // <=100: bright healthy luminous pink (#f48fb1)
  // 101-200: dull dusty peach/amber (#c98a6b)
  // 201-300: murky grey-brown (#6e5d56)
  // 301+: dark polluted soot-grey (#3a3538)
  function computeLungPalette(aqiVal) {{
    const cHealthy = new THREE.Color(0xf48fb1);
    const cMod     = new THREE.Color(0xc98a6b);
    const cPoor    = new THREE.Color(0x6e5d56);
    const cSevere  = new THREE.Color(0x3a3538);

    const eHealthy = new THREE.Color(0x831843);
    const eMod     = new THREE.Color(0x7c2d12);
    const ePoor    = new THREE.Color(0x3b1812);
    const eSevere  = new THREE.Color(0x2a1014);

    const base = new THREE.Color();
    const emissive = new THREE.Color();
    let eIntensity = 0.22;

    if (aqiVal <= 100) {{
      const t = Math.max(0, Math.min(1, aqiVal / 100)) * 0.25;
      base.copy(cHealthy).lerp(cMod, t);
      emissive.copy(eHealthy).lerp(eMod, t);
      eIntensity = 0.24;
    }} else if (aqiVal <= 200) {{
      const t = (aqiVal - 100) / 100;
      base.copy(cHealthy).lerp(cMod, 0.25 + 0.75 * t);
      emissive.copy(eHealthy).lerp(eMod, 0.25 + 0.75 * t);
      eIntensity = 0.22;
    }} else if (aqiVal <= 300) {{
      const t = (aqiVal - 200) / 100;
      base.copy(cMod).lerp(cPoor, t);
      emissive.copy(eMod).lerp(ePoor, t);
      eIntensity = 0.18;
    }} else {{
      const t = Math.min(1, (aqiVal - 300) / 100);
      base.copy(cPoor).lerp(cSevere, t);
      emissive.copy(ePoor).lerp(eSevere, t);
      eIntensity = 0.16;
    }}
    return {{ base, emissive, eIntensity }};
  }}

  const palette = computeLungPalette(aqi);

  // Root anatomical group (rotated by user drag)
  const bioGroup = new THREE.Group();
  bioGroup.scale.setScalar(0.84);
  bioGroup.position.set(0, 0.05, 0);
  scene.add(bioGroup);

  const lungMat = new THREE.MeshPhongMaterial({{
    color: palette.base,
    emissive: palette.emissive,
    emissiveIntensity: palette.eIntensity,
    shininess: isSevere ? 10 : (isPolluted ? 18 : 52),
    specular: new THREE.Color(isSevere ? 0x1c1917 : (isPolluted ? 0x57534e : 0xfbcfe8)),
    transparent: true,
    opacity: isSevere ? 0.94 : 0.88,
  }});

  const wireMat = new THREE.MeshBasicMaterial({{
    color: isSevere ? 0xef4444 : (aqi > 200 ? 0xfb923c : (aqi > 100 ? 0xfbbf24 : 0x7dd3fc)),
    wireframe: true,
    transparent: true,
    opacity: isSevere ? 0.14 : (aqi > 100 ? 0.12 : 0.10),
  }});

  const airwayColor = isSevere ? 0xf87171 : (aqi > 200 ? 0xfb923c : (aqi > 100 ? 0xfbbf24 : 0x7dd3fc));
  const airwayEmissive = isSevere ? 0xdc2626 : (aqi > 200 ? 0xea580c : (aqi > 100 ? 0xd97706 : 0x0284c7));
  const airwayMat = new THREE.MeshPhongMaterial({{
    color: airwayColor,
    emissive: airwayEmissive,
    emissiveIntensity: isSevere ? 0.72 : 0.42,
    shininess: 60,
    transparent: true,
    opacity: 0.92,
  }});

  // Procedural anatomical lung lobe builder (deformed high-res sphere)
  function createLungLobe(sideSign) {{
    // sideSign: -1 = Anatomical Right (viewer left), +1 = Anatomical Left (viewer right, cardiac notch)
    const geo = new THREE.SphereGeometry(1.0, 44, 36);
    const pos = geo.attributes.position;
    const v = new THREE.Vector3();

    for (let i = 0; i < pos.count; i++) {{
      v.fromBufferAttribute(pos, i);
      // Taper toward apex (+y), broaden toward base (-y)
      const yn = v.y; // -1 .. 1
      const taper = 1.0 - 0.38 * Math.max(0, yn);
      const baseFlare = 1.0 + 0.18 * Math.max(0, -yn);
      v.x *= 0.86 * taper * baseFlare;
      v.y *= 1.48;
      v.z *= 0.78 * taper * baseFlare;

      // Flatten diaphragmatic base
      if (v.y < -1.05) {{
        v.y = -1.05 + (v.y + 1.05) * 0.24;
      }}

      // Medial indentation (hilum & cardiac notch on left lung)
      const innerFace = v.x * (-sideSign); // positive on medial side
      if (innerFace > 0.15) {{
        const indent = sideSign > 0 && v.y < 0.25 ? 0.42 : 0.22;
        v.x += sideSign * innerFace * indent;
      }}

      // Subtle oblique lobe fissure groove
      const fissure = Math.exp(-Math.pow((v.y + 0.15 - v.z * 0.35) * 4.5, 2));
      v.x *= 1.0 - 0.055 * fissure;
      v.z *= 1.0 - 0.055 * fissure;

      // Gentle lateral curvature
      v.x += sideSign * 0.12 * (1.0 - yn * yn);

      pos.setXYZ(i, v.x, v.y, v.z);
    }}
    geo.computeVertexNormals();

    const group = new THREE.Group();
    const solid = new THREE.Mesh(geo, lungMat);
    const shell = new THREE.Mesh(geo, wireMat);
    shell.scale.setScalar(1.015);
    group.add(solid);
    group.add(shell);
    group.position.set(sideSign * 0.96, -0.22, 0);
    group.rotation.z = -sideSign * 0.08;
    return group;
  }}

  const lungsPair = new THREE.Group();
  const rightLung = createLungLobe(-1);
  const leftLung = createLungLobe(1);
  lungsPair.add(rightLung);
  lungsPair.add(leftLung);
  bioGroup.add(lungsPair);

  // Trachea + Cartilage Rings + Bronchial Tree
  const airwayGroup = new THREE.Group();
  const tracheaGeo = new THREE.CylinderGeometry(0.16, 0.18, 1.55, 24);
  const trachea = new THREE.Mesh(tracheaGeo, airwayMat);
  trachea.position.set(0, 1.45, 0);
  airwayGroup.add(trachea);

  for (let r = 0; r < 7; r++) {{
    const ringGeo = new THREE.TorusGeometry(0.185, 0.024, 10, 24);
    const ring = new THREE.Mesh(ringGeo, airwayMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.set(0, 0.92 + r * 0.17, 0);
    airwayGroup.add(ring);
  }}

  function addBranch(startVec, endVec, rStart, rEnd) {{
    const dir = new THREE.Vector3().subVectors(endVec, startVec);
    const len = dir.length();
    const geo = new THREE.CylinderGeometry(rEnd, rStart, len, 14);
    const mesh = new THREE.Mesh(geo, airwayMat);
    mesh.position.copy(startVec).addScaledVector(dir, 0.5);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
    airwayGroup.add(mesh);
  }}

  const carina = new THREE.Vector3(0, 0.72, 0);
  [-1, 1].forEach((s) => {{
    const primaryEnd = new THREE.Vector3(s * 0.85, 0.18, 0.02);
    addBranch(carina, primaryEnd, 0.14, 0.095);
    addBranch(primaryEnd, new THREE.Vector3(s * 1.18, 0.68, -0.04), 0.085, 0.04);
    addBranch(primaryEnd, new THREE.Vector3(s * 1.32, -0.25, 0.12), 0.085, 0.045);
    addBranch(primaryEnd, new THREE.Vector3(s * 0.92, -0.78, -0.06), 0.08, 0.04);
  }});
  bioGroup.add(airwayGroup);

  // Soft radial particle sprite generated offline via HTML5 Canvas
  function createGlowSprite() {{
    const c = document.createElement("canvas");
    c.width = 64;
    c.height = 64;
    const g = c.getContext("2d");
    const grad = g.createRadialGradient(32, 32, 2, 32, 32, 30);
    grad.addColorStop(0.0, "rgba(255,255,255,1.0)");
    grad.addColorStop(0.35, "rgba(255,220,160,0.85)");
    grad.addColorStop(1.0, "rgba(255,80,40,0.0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, 64, 64);
    const tex = new THREE.CanvasTexture(c);
    return tex;
  }}

  // Dynamic PM2.5 particle cloud flowing down trachea into lungs & swirling around
  const particleCount = aqi <= 100 ? 36 : (aqi <= 200 ? 190 : (aqi <= 300 ? 380 : 620));
  const pPositions = new Float32Array(particleCount * 3);
  const pPhases = new Float32Array(particleCount);
  const pSides = new Float32Array(particleCount);
  const pRadii = new Float32Array(particleCount);

  for (let i = 0; i < particleCount; i++) {{
    pPhases[i] = Math.random();
    pSides[i] = Math.random() < 0.5 ? -1 : 1;
    pRadii[i] = 0.22 + Math.random() * 1.15;
    pPositions[i * 3] = 0;
    pPositions[i * 3 + 1] = 2.0;
    pPositions[i * 3 + 2] = 0;
  }}

  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.Float32BufferAttribute(pPositions, 3));

  const particleColor =
    aqi > 300 ? 0xff5a36 : (aqi > 200 ? 0xfb923c : (aqi > 100 ? 0xfbbf24 : 0xbae6fd));

  const pMat = new THREE.PointsMaterial({{
    size: aqi <= 100 ? 0.08 : (aqi <= 200 ? 0.11 : 0.145),
    map: createGlowSprite(),
    color: particleColor,
    transparent: true,
    opacity: aqi <= 100 ? 0.42 : Math.min(0.96, 0.58 + smogNorm * 0.38),
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  }});

  const pmParticles = new THREE.Points(pGeo, pMat);
  bioGroup.add(pmParticles);

  // Smooth mouse/touch drag rotation + wheel zoom
  let isDragging = false;
  let prevX = 0;
  let prevY = 0;
  let targetRotY = 0.18;
  let targetRotX = 0.06;
  let targetZoom = 7.6;

  mount.addEventListener("pointerdown", (e) => {{
    isDragging = true;
    prevX = e.clientX;
    prevY = e.clientY;
  }});
  window.addEventListener("pointerup", () => {{ isDragging = false; }});
  window.addEventListener("pointermove", (e) => {{
    if (!isDragging) return;
    const dx = e.clientX - prevX;
    const dy = e.clientY - prevY;
    prevX = e.clientX;
    prevY = e.clientY;
    targetRotY += dx * 0.0085;
    targetRotX = Math.max(-0.85, Math.min(0.85, targetRotX + dy * 0.0065));
  }});
  mount.addEventListener("wheel", (e) => {{
    e.preventDefault();
    targetZoom = Math.max(4.0, Math.min(9.2, targetZoom + e.deltaY * 0.0035));
  }}, {{ passive: false }});

  // ═══════════════════════════════════════════════════════════════════════════
  // 2. RIGHT PANEL — LIVE SMOG REALITY LENS (CITY SKYLINE + WEBCAM + HAZE)
  // ═══════════════════════════════════════════════════════════════════════════
  const skyCanvas = document.getElementById("skyline-canvas");
  const skyCtx = skyCanvas.getContext("2d");
  const smogCanvas = document.getElementById("smog-overlay-canvas");
  const smogCtx = smogCanvas.getContext("2d");
  const hazeVeil = document.getElementById("haze-veil");
  const webcamVideo = document.getElementById("webcam-video");
  const webcamStatus = document.getElementById("webcam-status");
  const btnSkyline = document.getElementById("btn-skyline");
  const btnWebcam = document.getElementById("btn-webcam");

  let lensMode = "skyline";
  let webcamStream = null;

  // Calibrate CSS multi-layer haze veil directly to PM2.5
  const blurPx = (smogNorm * 4.2).toFixed(2);
  const veilAlpha = (0.06 + smogNorm * 0.44).toFixed(3);
  const veilTint = aqi > 220 ? "115, 78, 52" : (aqi > 100 ? "148, 118, 76" : "120, 145, 170");
  hazeVeil.style.backdropFilter = "blur(" + blurPx + "px)";
  hazeVeil.style.webkitBackdropFilter = "blur(" + blurPx + "px)";
  hazeVeil.style.background =
    "linear-gradient(180deg, rgba(" + veilTint + "," + (veilAlpha * 0.72).toFixed(3) + ") 0%, rgba(" + veilTint + "," + veilAlpha + ") 100%)";

  function stopWebcamTracks() {{
    if (webcamStream) {{
      try {{
        webcamStream.getTracks().forEach((t) => t.stop());
      }} catch (e) {{}}
      webcamStream = null;
    }}
    webcamVideo.srcObject = null;
    webcamVideo.style.display = "none";
    skyCanvas.style.display = "block";
    lensMode = "skyline";
    btnSkyline.classList.add("active");
    btnWebcam.classList.remove("active");
    btnWebcam.textContent = "📷 Live Webcam";
  }}

  btnSkyline.addEventListener("click", () => {{
    webcamStatus.style.display = "none";
    stopWebcamTracks();
  }});

  btnWebcam.addEventListener("click", async () => {{
    if (lensMode === "webcam") {{
      webcamStatus.style.display = "none";
      stopWebcamTracks();
      return;
    }}
    btnWebcam.classList.add("active");
    btnSkyline.classList.remove("active");
    webcamStatus.style.display = "none";
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
      webcamStatus.textContent = "Webcam API unavailable in this browser context. Showing City Skyline.";
      webcamStatus.style.display = "block";
      stopWebcamTracks();
      return;
    }}
    try {{
      webcamStream = await navigator.mediaDevices.getUserMedia({{ video: {{ facingMode: "user" }}, audio: false }});
      webcamVideo.srcObject = webcamStream;
      webcamVideo.style.display = "block";
      skyCanvas.style.display = "none";
      lensMode = "webcam";
      btnWebcam.textContent = "⏹ Stop Camera";
    }} catch (err) {{
      webcamStatus.textContent = "Camera blocked or not detected (" + (err.name || "PermissionDenied") + "). Using City Skyline.";
      webcamStatus.style.display = "block";
      stopWebcamTracks();
    }}
  }});

  document.addEventListener("visibilitychange", () => {{
    if (document.hidden) stopWebcamTracks();
  }});
  window.addEventListener("pagehide", stopWebcamTracks);
  window.addEventListener("beforeunload", stopWebcamTracks);

  // Procedural Indian Urban Skyline geometry
  const buildings = [];
  function initSkyline(w) {{
    buildings.length = 0;
    let x = -10;
    let idx = 0;
    while (x < w + 40) {{
      const bw = 28 + ((idx * 17) % 42);
      const bh = 95 + ((idx * 53) % 195);
      const layer = idx % 2; // 0 = far, 1 = near
      const windows = [];
      for (let wy = 16; wy < bh - 16; wy += 16) {{
        for (let wx = 6; wx < bw - 8; wx += 10) {{
          if (((wx * 7 + wy * 13 + idx) % 5) !== 0) {{
            windows.push({{ wx, wy, warm: ((wx + idx) % 3) !== 0 }});
          }}
        }}
      }}
      buildings.push({{ x, bw, bh, layer, windows, hasSpire: idx % 5 === 2 }});
      x += bw - 4;
      idx++;
    }}
  }}

  // Floating atmospheric smog particles for Right Panel
  const smogMotes = [];
  for (let i = 0; i < Math.round(45 + smogNorm * 220); i++) {{
    smogMotes.push({{
      x: Math.random(),
      y: Math.random(),
      r: 1.2 + Math.random() * (2.2 + smogNorm * 3.5),
      vx: (0.00025 + Math.random() * 0.0007) * (1 + smogNorm * 1.4),
      vy: (Math.random() - 0.5) * 0.00025,
      a: 0.14 + Math.random() * (0.28 + smogNorm * 0.42),
    }});
  }}

  function resizeAll() {{
    const lw = mount.clientWidth || 500;
    const lh = mount.clientHeight || 640;
    camera.aspect = lw / lh;
    camera.updateProjectionMatrix();
    renderer.setSize(lw, lh);

    const rp = document.getElementById("right-panel");
    const rw = rp.clientWidth || 500;
    const rh = rp.clientHeight || 640;
    skyCanvas.width = rw;
    skyCanvas.height = rh;
    smogCanvas.width = rw;
    smogCanvas.height = rh;
    initSkyline(rw);
  }}
  resizeAll();
  window.addEventListener("resize", resizeAll);

  function drawSkyline(tSec) {{
    if (lensMode !== "skyline") return;
    const w = skyCanvas.width;
    const h = skyCanvas.height;

    // Sky gradient shifts from crisp indigo-cyan to murky smog-brown
    const skyGrad = skyCtx.createLinearGradient(0, 0, 0, h);
    if (aqi <= 100) {{
      skyGrad.addColorStop(0, "#081226");
      skyGrad.addColorStop(0.55, "#0f2744");
      skyGrad.addColorStop(1, "#1e3a5f");
    }} else if (aqi <= 220) {{
      skyGrad.addColorStop(0, "#141824");
      skyGrad.addColorStop(0.55, "#2b251c");
      skyGrad.addColorStop(1, "#453420");
    }} else {{
      skyGrad.addColorStop(0, "#171314");
      skyGrad.addColorStop(0.55, "#2e2018");
      skyGrad.addColorStop(1, "#4a2c1d");
    }}
    skyCtx.fillStyle = skyGrad;
    skyCtx.fillRect(0, 0, w, h);

    // Stars fade out proportionally with smog
    const starVis = Math.max(0, 1.0 - smogNorm * 1.35);
    if (starVis > 0.02) {{
      for (let s = 0; s < 48; s++) {{
        const sx = ((s * 137.5) % w);
        const sy = ((s * 73.1) % (h * 0.45));
        const twinkle = 0.45 + 0.55 * Math.sin(tSec * 1.8 + s);
        skyCtx.fillStyle = "rgba(226, 232, 240," + (starVis * twinkle * 0.75).toFixed(3) + ")";
        skyCtx.fillRect(sx, sy, 2, 2);
      }}
    }}

    // Diffused Sun / Moon halo
    const sunX = w * 0.74;
    const sunY = h * 0.25;
    const haloR = 54 + smogNorm * 90;
    const halo = skyCtx.createRadialGradient(sunX, sunY, 6, sunX, sunY, haloR);
    halo.addColorStop(0, aqi > 200 ? "rgba(251, 146, 60, 0.85)" : "rgba(254, 240, 138, 0.92)");
    halo.addColorStop(0.4, "rgba(245, 158, 11," + (0.28 + smogNorm * 0.25).toFixed(2) + ")");
    halo.addColorStop(1, "rgba(245, 158, 11, 0)");
    skyCtx.fillStyle = halo;
    skyCtx.beginPath();
    skyCtx.arc(sunX, sunY, haloR, 0, Math.PI * 2);
    skyCtx.fill();

    // Far skyline buildings + India Gate inspired central monument
    const groundY = h - 78;
    buildings.filter((b) => b.layer === 0).forEach((b) => {{
      skyCtx.fillStyle = "#0b1322";
      skyCtx.fillRect(b.x, groundY - b.bh, b.bw, b.bh);
      b.windows.forEach((win) => {{
        skyCtx.fillStyle = win.warm
          ? "rgba(251, 191, 36, 0.30)"
          : "rgba(56, 189, 248, 0.24)";
        skyCtx.fillRect(b.x + win.wx, groundY - b.bh + win.wy, 4, 6);
      }});
    }});

    // Iconic Arch Monument silhouette in midground
    const archX = w * 0.46;
    const archW = 68;
    const archH = 116;
    skyCtx.fillStyle = "#111827";
    skyCtx.fillRect(archX - archW / 2, groundY - archH, archW, archH);
    skyCtx.fillStyle = "#0f172a";
    skyCtx.beginPath();
    skyCtx.arc(archX, groundY - 46, 17, Math.PI, 0);
    skyCtx.lineTo(archX + 17, groundY);
    skyCtx.lineTo(archX - 17, groundY);
    skyCtx.closePath();
    skyCtx.fill();

    // Near skyline buildings
    buildings.filter((b) => b.layer === 1).forEach((b) => {{
      skyCtx.fillStyle = "#060b14";
      skyCtx.fillRect(b.x, groundY - b.bh * 0.82, b.bw, b.bh * 0.82);
      if (b.hasSpire) {{
        skyCtx.fillRect(b.x + b.bw * 0.48, groundY - b.bh * 0.82 - 22, 3, 22);
      }}
      b.windows.forEach((win) => {{
        if (win.wy < b.bh * 0.78) {{
          skyCtx.fillStyle = win.warm
            ? "rgba(253, 224, 71, 0.42)"
            : "rgba(125, 211, 252, 0.34)";
          skyCtx.fillRect(b.x + win.wx, groundY - b.bh * 0.82 + win.wy, 4, 6);
        }}
      }});
    }});

    // Boulevard & subtle moving traffic light streaks
    skyCtx.fillStyle = "#04070d";
    skyCtx.fillRect(0, groundY, w, h - groundY);
    for (let c = 0; c < 8; c++) {{
      const cx = ((tSec * (45 + c * 9) + c * 95) % (w + 60)) - 30;
      const cy = groundY + 14 + (c % 2) * 10;
      skyCtx.fillStyle = c % 2 === 0 ? "rgba(253, 224, 71, 0.7)" : "rgba(248, 113, 113, 0.65)";
      skyCtx.fillRect(cx, cy, 14, 2.5);
    }}
  }}

  function drawSmogOverlay(tSec) {{
    const w = smogCanvas.width;
    const h = smogCanvas.height;
    smogCtx.clearRect(0, 0, w, h);

    // Horizon dense smog bank
    const bankGrad = smogCtx.createLinearGradient(0, h * 0.25, 0, h);
    const r = aqi > 220 ? 130 : (aqi > 100 ? 156 : 120);
    const g = aqi > 220 ? 85 : (aqi > 100 ? 124 : 150);
    const b = aqi > 220 ? 55 : (aqi > 100 ? 84 : 180);
    bankGrad.addColorStop(0, "rgba(" + r + "," + g + "," + b + ",0)");
    bankGrad.addColorStop(0.55, "rgba(" + r + "," + g + "," + b + "," + (smogNorm * 0.32).toFixed(3) + ")");
    bankGrad.addColorStop(1, "rgba(" + r + "," + g + "," + b + "," + (smogNorm * 0.58).toFixed(3) + ")");
    smogCtx.fillStyle = bankGrad;
    smogCtx.fillRect(0, 0, w, h);

    // Floating haze wisps + PM2.5 motes
    for (let i = 0; i < smogMotes.length; i++) {{
      const m = smogMotes[i];
      m.x += m.vx;
      m.y += m.vy + Math.sin(tSec + i) * 0.00008;
      if (m.x > 1.05) m.x = -0.05;
      if (m.y > 1.05) m.y = -0.05;
      if (m.y < -0.05) m.y = 1.05;

      const px = m.x * w;
      const py = m.y * h;
      smogCtx.beginPath();
      smogCtx.arc(px, py, m.r, 0, Math.PI * 2);
      smogCtx.fillStyle = "rgba(226, 210, 185," + m.a.toFixed(3) + ")";
      smogCtx.fill();
    }}
  }}

  // ═══════════════════════════════════════════════════════════════════════════
  // 3. UNIFIED 60FPS ANIMATION LOOP
  // ═══════════════════════════════════════════════════════════════════════════
  const clock = new THREE.Clock();
  const breathSpeed = 1.55 + smogNorm * 0.95; // faster shallow breathing in severe smog

  function animate() {{
    requestAnimationFrame(animate);
    const t = clock.getElapsedTime();

    // Smooth camera / rotation damping
    if (!isDragging) {{
      targetRotY += 0.0022;
    }}
    bioGroup.rotation.y += (targetRotY - bioGroup.rotation.y) * 0.08;
    bioGroup.rotation.x += (targetRotX - bioGroup.rotation.x) * 0.08;
    camera.position.z += (targetZoom - camera.position.z) * 0.08;

    // Breathing lung expansion & contraction
    const inhale = 0.5 + 0.5 * Math.sin(t * breathSpeed);
    const sx = 1.0 + inhale * 0.085;
    const sy = 1.0 + inhale * 0.055;
    const sz = 1.0 + inhale * 0.095;
    lungsPair.scale.set(sx, sy, sz);

    // Severe AQI subtle pulsing crimson stress glow along the airways & bronchi
    if (isSevere) {{
      airwayMat.emissiveIntensity = 0.58 + 0.42 * (0.5 + 0.5 * Math.sin(t * 4.2));
    }} else if (aqi > 200) {{
      airwayMat.emissiveIntensity = 0.48 + 0.16 * Math.sin(t * 2.6);
    }}

    // Animate PM2.5 particles flowing down trachea into left & right lobes
    const posArr = pGeo.attributes.position.array;
    const flowRate = 0.16 + smogNorm * 0.24;
    for (let i = 0; i < particleCount; i++) {{
      pPhases[i] = (pPhases[i] + flowRate * 0.016) % 1.0;
      const ph = pPhases[i];
      const side = pSides[i];
      const rad = pRadii[i];

      let px, py, pz;
      if (ph < 0.30) {{
        // Trachea descent
        const k = ph / 0.30;
        py = 2.15 - k * 1.43;
        const swirl = t * 2.5 + i;
        px = Math.cos(swirl) * 0.07;
        pz = Math.sin(swirl) * 0.07;
      }} else if (ph < 0.52) {{
        // Primary bronchi split
        const k = (ph - 0.30) / 0.22;
        py = 0.72 - k * 0.58;
        px = side * k * 0.92;
        pz = Math.sin(i + t) * 0.10;
      }} else {{
        // Alveolar dispersion inside lung volume
        const k = (ph - 0.52) / 0.48;
        const angle = i * 1.7 + t * 0.85;
        px = side * (0.95 + Math.cos(angle) * 0.55 * rad * k);
        py = 0.14 - k * 1.18 + Math.sin(angle * 1.3) * 0.32;
        pz = Math.sin(angle) * 0.52 * rad * k;
      }}
      posArr[i * 3] = px;
      posArr[i * 3 + 1] = py;
      posArr[i * 3 + 2] = pz;
    }}
    pGeo.attributes.position.needsUpdate = true;

    renderer.render(scene, camera);
    drawSkyline(t);
    drawSmogOverlay(t);
  }}
  animate();
}})();
</script>
</body>
</html>
"""


def _build_hologram_html(
    three_js_code: str,
    geojson_str: str,
    crisis_bundle: dict,
    current_frame: dict,
) -> str:
    """Build 100% offline 3D India Pollution Hologram (Synced Current Status + Diwali Replay)."""
    safe_three_js = three_js_code.replace("</script>", "<\\/script>")
    # Validate/minify GeoJSON safely for inline script embedding
    safe_geojson = json.dumps(json.loads(geojson_str), separators=(",", ":"))
    safe_crisis = json.dumps(crisis_bundle, separators=(",", ":"))
    safe_current = json.dumps(current_frame, separators=(",", ":"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 660px;
    overflow: hidden;
    background: #04070E;
    color: #F8FAFC;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    user-select: none;
  }}
  #warroom-wrap {{
    position: relative;
    width: 100%;
    height: 660px;
    border-radius: 16px;
    overflow: hidden;
    background: radial-gradient(circle at 50% 44%, #0D1B35 0%, #050914 68%, #020409 100%);
    border: 1px solid rgba(34, 211, 238, 0.25);
    box-shadow: inset 0 0 60px rgba(6, 182, 212, 0.10), 0 14px 36px rgba(0, 0, 0, 0.65);
  }}
  #holo-mount {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    cursor: grab;
  }}
  #holo-mount:active {{ cursor: grabbing; }}

  /* Top HUD Row */
  .hud-top {{
    position: absolute;
    top: 14px;
    left: 16px;
    right: 16px;
    z-index: 20;
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    pointer-events: none;
  }}
  .warroom-card {{
    background: rgba(6, 11, 22, 0.84);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(34, 211, 238, 0.28);
    border-radius: 12px;
    padding: 10px 15px;
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.45);
  }}
  .warroom-kicker {{
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    color: #22D3EE;
    margin-bottom: 3px;
  }}
  .warroom-ts {{
    font-size: 15px;
    font-weight: 800;
    color: #F8FAFC;
  }}
  .warroom-sub {{
    font-size: 11.5px;
    color: #94A3B8;
    margin-top: 3px;
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .avg-pill {{
    padding: 2px 8px;
    border-radius: 999px;
    font-weight: 700;
    font-size: 11px;
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(148, 163, 184, 0.35);
    color: #E2E8F0;
  }}

  /* Top-Right Live Anomaly Alert Banner */
  .anomaly-banner {{
    display: none;
    align-items: center;
    gap: 9px;
    padding: 10px 16px;
    border-radius: 12px;
    background: linear-gradient(135deg, rgba(127, 29, 29, 0.92), rgba(220, 38, 38, 0.72));
    border: 1px solid rgba(252, 165, 165, 0.75);
    color: #FEF2F2;
    font-size: 12.5px;
    font-weight: 800;
    letter-spacing: 0.03em;
    box-shadow: 0 0 24px rgba(239, 68, 68, 0.55);
    animation: pulseAlert 1.05s infinite alternate;
  }}
  .anomaly-banner.active {{ display: inline-flex; }}
  @keyframes pulseAlert {{
    from {{ box-shadow: 0 0 12px rgba(239, 68, 68, 0.45); transform: scale(1); }}
    to   {{ box-shadow: 0 0 28px rgba(248, 113, 113, 0.85); transform: scale(1.015); }}
  }}

  /* Floating Glass Hover Tooltip */
  #city-tooltip {{
    position: absolute;
    z-index: 30;
    display: none;
    pointer-events: none;
    padding: 8px 13px;
    border-radius: 10px;
    background: rgba(6, 11, 22, 0.92);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(34, 211, 238, 0.55);
    box-shadow: 0 8px 26px rgba(0, 0, 0, 0.6);
    font-size: 12px;
    font-weight: 700;
    color: #F8FAFC;
    white-space: nowrap;
  }}

  /* Bottom Controls HUD */
  .hud-bottom {{
    position: absolute;
    left: 16px;
    right: 16px;
    bottom: 14px;
    z-index: 20;
    display: grid;
    grid-template-columns: 1.35fr 1fr;
    gap: 12px;
    pointer-events: none;
  }}
  .hud-panel {{
    pointer-events: auto;
    background: rgba(6, 11, 22, 0.88);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(34, 211, 238, 0.25);
    border-radius: 14px;
    padding: 11px 16px;
    display: flex;
    align-items: center;
    gap: 14px;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.55);
  }}
  .play-btn {{
    border: 1px solid rgba(34, 211, 238, 0.65);
    background: linear-gradient(135deg, #0284C7, #0891B2);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 12px;
    padding: 8px 14px;
    border-radius: 999px;
    cursor: pointer;
    white-space: nowrap;
    box-shadow: 0 0 16px rgba(34, 211, 238, 0.35);
    transition: transform 0.12s ease, box-shadow 0.15s ease;
  }}
  .play-btn:hover {{ transform: translateY(-1px); }}
  .play-btn.playing {{
    background: linear-gradient(135deg, #DC2626, #EA580C);
    border-color: rgba(252, 165, 165, 0.75);
    box-shadow: 0 0 18px rgba(239, 68, 68, 0.45);
  }}
  .scrubber-wrap {{
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .scrubber-labels {{
    display: flex;
    justify-content: space-between;
    font-size: 10.5px;
    font-weight: 700;
    color: #94A3B8;
  }}
  .scrubber-labels strong {{ color: #E2E8F0; }}
  input[type="range"].holo-range {{
    -webkit-appearance: none;
    appearance: none;
    width: 100%;
    height: 6px;
    border-radius: 999px;
    background: rgba(51, 65, 85, 0.85);
    outline: none;
    cursor: pointer;
  }}
  input[type="range"].holo-range::-webkit-slider-thumb {{
    -webkit-appearance: none;
    appearance: none;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: #22D3EE;
    border: 2px solid #F8FAFC;
    box-shadow: 0 0 10px rgba(34, 211, 238, 0.85);
    cursor: pointer;
  }}
  .policy-impact-badge {{
    padding: 7px 12px;
    border-radius: 10px;
    font-size: 11.5px;
    font-weight: 800;
    white-space: nowrap;
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(148, 163, 184, 0.3);
    color: #94A3B8;
  }}
  .policy-impact-badge.active {{
    background: linear-gradient(135deg, rgba(6, 78, 59, 0.92), rgba(16, 185, 129, 0.35));
    border-color: rgba(52, 211, 153, 0.72);
    color: #D1FAE5;
    box-shadow: 0 0 16px rgba(16, 185, 129, 0.25);
  }}
  #city-labels-layer {{
    position: absolute;
    inset: 0;
    pointer-events: none;
    z-index: 16;
    overflow: hidden;
  }}
  .city-tag {{
    position: absolute;
    transform: translate(-50%, -100%);
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border-radius: 999px;
    background: rgba(6, 11, 22, 0.86);
    border: 1px solid rgba(34, 211, 238, 0.42);
    color: #F8FAFC;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.04em;
    white-space: nowrap;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.55);
  }}
  .city-tag-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex-shrink: 0;
  }}
  .holo-mode-switch {{
    pointer-events: auto;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    margin-top: 7px;
    padding: 4px;
    border-radius: 999px;
    background: rgba(15, 23, 42, 0.88);
    border: 1px solid rgba(34, 211, 238, 0.28);
  }}
  .holo-mode-btn {{
    border: none;
    outline: none;
    cursor: pointer;
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    color: #94A3B8;
    background: transparent;
    white-space: nowrap;
    transition: all 0.14s ease;
  }}
  .holo-mode-btn.active {{
    background: linear-gradient(135deg, #0284C7, #2563EB);
    color: #FFFFFF;
    box-shadow: 0 0 12px rgba(56, 189, 248, 0.38);
  }}
  .drag-chip {{
    position: absolute;
    top: 66px;
    right: 16px;
    z-index: 15;
    font-size: 10.5px;
    font-weight: 600;
    color: #7DD3FC;
    background: rgba(6, 11, 22, 0.70);
    border: 1px solid rgba(34, 211, 238, 0.28);
    padding: 4px 10px;
    border-radius: 999px;
    pointer-events: none;
  }}
</style>
</head>
<body>
<div id="warroom-wrap">
  <div id="holo-mount"></div>

  <div class="hud-top">
    <div class="warroom-card">
      <div class="warroom-kicker">3D INDIA HOLOGRAM · WAR ROOM</div>
      <div class="warroom-ts" id="hud-timestamp"></div>
      <div class="warroom-sub">
        <span id="hud-window-name"></span>
        <span class="avg-pill" id="hud-avg-aqi"></span>
      </div>
      <div class="holo-mode-switch">
        <button type="button" class="holo-mode-btn active" id="btn-mode-current">📍 Current Status</button>
        <button type="button" class="holo-mode-btn" id="btn-mode-diwali">🎆 Diwali Crisis Replay (48h)</button>
      </div>
    </div>

    <div class="anomaly-banner" id="anomaly-banner">
      <span>⚠</span>
      <span id="anomaly-text"></span>
    </div>
  </div>

  <div class="drag-chip">Drag to Orbit · Scroll to Zoom · Hover Pillars</div>
  <div id="city-labels-layer"></div>
  <div id="city-tooltip"></div>

  <div class="hud-bottom">
    <div class="hud-panel">
      <button type="button" class="play-btn" id="btn-play">▶ Play Diwali Crisis (10x)</button>
      <div class="scrubber-wrap">
        <div class="scrubber-labels">
          <span>Hour 0</span>
          <strong id="scrub-hour-label">Hr +00 / 47</strong>
          <span>Hour 48</span>
        </div>
        <input type="range" class="holo-range" id="time-scrubber" min="0" max="47" step="1" value="0" />
      </div>
    </div>

    <div class="hud-panel">
      <div class="scrubber-wrap">
        <div class="scrubber-labels">
          <span>🛡️ Deploy Policy Relief</span>
          <strong id="policy-pct-label">0%</strong>
        </div>
        <input type="range" class="holo-range" id="policy-slider" min="0" max="50" step="1" value="0" />
      </div>
      <div class="policy-impact-badge" id="policy-impact-badge">Policy Impact: 0 Avg AQI</div>
    </div>
  </div>
</div>

<script>{safe_three_js}</script>
<script>
(function() {{
  const INDIA_GEO = {safe_geojson};
  const CRISIS = {safe_crisis};
  const CURRENT_FRAME = {safe_current};
  const FRAMES = CRISIS.frames || [];
  if (!FRAMES.length && !CURRENT_FRAME.cities) return;

  // ═══════════════════════════════════════════════════════════════════════════
  // 1. SHARED GEOGRAPHIC PROJECTION (Centered on India lon=82.0, lat=22.5)
  // ═══════════════════════════════════════════════════════════════════════════
  const MAP_CENTER_LON = 82.0;
  const MAP_CENTER_LAT = 22.5;
  const COS_LAT = Math.cos(MAP_CENTER_LAT * Math.PI / 180.0);
  const MAP_SCALE = 0.28;
  const SLAB_DEPTH = 0.26;

  function project(lon, lat) {{
    return {{
      x: (lon - MAP_CENTER_LON) * COS_LAT * MAP_SCALE,
      z: -(lat - MAP_CENTER_LAT) * MAP_SCALE,
    }};
  }}

  function cpcbColorHex(aqi) {{
    if (aqi <= 50) return 0x059669;
    if (aqi <= 100) return 0x65a30d;
    if (aqi <= 200) return 0xd97706;
    if (aqi <= 300) return 0xea580c;
    if (aqi <= 400) return 0xdc2626;
    return 0xff1e42;
  }}

  function cpcbCategoryText(aqi) {{
    if (aqi <= 50) return "Good";
    if (aqi <= 100) return "Satisfactory";
    if (aqi <= 200) return "Moderate";
    if (aqi <= 300) return "Poor";
    if (aqi <= 400) return "Very Poor";
    return "Severe";
  }}

  function evalPolicyCurve(curve, pct) {{
    if (!curve || !curve.length) return 100;
    const exact = Math.max(0, Math.min(50, pct)) / 5.0;
    const lo = Math.floor(exact);
    const hi = Math.min(curve.length - 1, lo + 1);
    const frac = exact - lo;
    return Math.round(curve[lo] * (1.0 - frac) + curve[hi] * frac);
  }}

  // ═══════════════════════════════════════════════════════════════════════════
  // 2. THREE.JS r149 WAR ROOM SCENE + EXTRUDED INDIA SLAB
  // ═══════════════════════════════════════════════════════════════════════════
  const mount = document.getElementById("holo-mount");
  const w0 = mount.clientWidth || 960;
  const h0 = mount.clientHeight || 660;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, w0 / h0, 0.1, 140);
  camera.position.set(0.0, 8.2, 8.4);
  camera.lookAt(0, 0.25, 0.0);

  const renderer = new THREE.WebGLRenderer({{ antialias: true, alpha: true }});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(w0, h0);
  if ("sRGBEncoding" in THREE) {{
    renderer.outputEncoding = THREE.sRGBEncoding;
  }}
  mount.appendChild(renderer.domElement);

  // Sci-fi studio lights
  scene.add(new THREE.AmbientLight(0x94a3b8, 0.72));
  const keyLight = new THREE.DirectionalLight(0xe0f2fe, 1.15);
  keyLight.position.set(5, 10, 7);
  scene.add(keyLight);
  const cyanRim = new THREE.PointLight(0x22d3ee, 1.5, 28);
  cyanRim.position.set(-6, 4, -5);
  scene.add(cyanRim);

  // Pivot group rotated by user drag (0.0 = straight North-Up standard map orientation)
  const worldPivot = new THREE.Group();
  worldPivot.rotation.y = 0.0;
  scene.add(worldPivot);

  // Subtle holographic grid floor & radar rings beneath India slab
  const grid = new THREE.GridHelper(16, 28, 0x0e7490, 0x0f172a);
  grid.position.y = -0.04;
  grid.material.transparent = true;
  grid.material.opacity = 0.42;
  worldPivot.add(grid);

  [4.8, 6.6].forEach((rad) => {{
    const rGeo = new THREE.RingGeometry(rad, rad + 0.03, 72);
    const rMat = new THREE.MeshBasicMaterial({{
      color: 0x0891b2,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.24,
    }});
    const rMesh = new THREE.Mesh(rGeo, rMat);
    rMesh.rotation.x = -Math.PI / 2;
    rMesh.position.y = -0.02;
    worldPivot.add(rMesh);
  }});

  // Build 3D extruded India states & glowing cyan borders
  const slabMat = new THREE.MeshPhongMaterial({{
    color: 0x0f172a,
    emissive: 0x061326,
    emissiveIntensity: 0.65,
    specular: 0x1e293b,
    shininess: 28,
  }});
  const borderMat = new THREE.LineBasicMaterial({{
    color: 0x22d3ee,
    transparent: true,
    opacity: 0.68,
  }});

  const mapGroup = new THREE.Group();
  worldPivot.add(mapGroup);

  function addStatePolygon(rings) {{
    if (!rings || !rings.length || rings[0].length < 3) return;
    const outer = rings[0];
    const shape = new THREE.Shape();
    outer.forEach((coord, idx) => {{
      const p = project(coord[0], coord[1]);
      // Shape (sx, sy) under rotation.x = -PI/2 maps to (sx, depth, -sy) => sy = -p.z
      if (idx === 0) shape.moveTo(p.x, -p.z);
      else shape.lineTo(p.x, -p.z);
    }});

    for (let h = 1; h < rings.length; h++) {{
      if (rings[h].length < 3) continue;
      const hole = new THREE.Path();
      rings[h].forEach((coord, idx) => {{
        const p = project(coord[0], coord[1]);
        if (idx === 0) hole.moveTo(p.x, -p.z);
        else hole.lineTo(p.x, -p.z);
      }});
      shape.holes.push(hole);
    }}

    const extGeo = new THREE.ExtrudeGeometry(shape, {{
      depth: SLAB_DEPTH,
      bevelEnabled: false,
      curveSegments: 1,
    }});
    const mesh = new THREE.Mesh(extGeo, slabMat);
    mesh.rotation.x = -Math.PI / 2;
    mapGroup.add(mesh);

    // Top glowing cyan border line
    const linePts = [];
    outer.forEach((coord) => {{
      const p = project(coord[0], coord[1]);
      linePts.push(new THREE.Vector3(p.x, SLAB_DEPTH + 0.012, p.z));
    }});
    const lineGeo = new THREE.BufferGeometry().setFromPoints(linePts);
    mapGroup.add(new THREE.Line(lineGeo, borderMat));
  }}

  (INDIA_GEO.features || []).forEach((feat) => {{
    const g = feat.geometry;
    if (!g) return;
    if (g.type === "Polygon") {{
      addStatePolygon(g.coordinates);
    }} else if (g.type === "MultiPolygon") {{
      g.coordinates.forEach((poly) => addStatePolygon(poly));
    }}
  }});

  // ═══════════════════════════════════════════════════════════════════════════
  // 3. GLOWING 3D CITY POLLUTION PILLARS + SHOCKWAVE RING
  // ═══════════════════════════════════════════════════════════════════════════
  const pillarEntries = [];
  const rayTargets = [];
  const firstCities = (CURRENT_FRAME && CURRENT_FRAME.cities && Object.keys(CURRENT_FRAME.cities).length)
    ? CURRENT_FRAME.cities
    : (FRAMES[0] ? FRAMES[0].cities : {{}});

  Object.keys(firstCities).forEach((slug) => {{
    const c = firstCities[slug];
    const pos = project(c.lon, c.lat);

    const group = new THREE.Group();
    group.position.set(pos.x, SLAB_DEPTH + 0.015, pos.z);
    worldPivot.add(group);

    // Pillar tower (unit height cylinder anchored at base y=0)
    const towerGeo = new THREE.CylinderGeometry(0.11, 0.16, 1.0, 20);
    towerGeo.translate(0, 0.5, 0);
    const towerMat = new THREE.MeshPhongMaterial({{
      color: 0x22d3ee,
      emissive: 0x22d3ee,
      emissiveIntensity: 0.65,
      transparent: true,
      opacity: 0.90,
      shininess: 70,
    }});
    const tower = new THREE.Mesh(towerGeo, towerMat);
    group.add(tower);

    // Glowing cap beacon orb
    const orbGeo = new THREE.SphereGeometry(0.13, 16, 16);
    const orbMat = new THREE.MeshBasicMaterial({{ color: 0xffffff }});
    const orb = new THREE.Mesh(orbGeo, orbMat);
    group.add(orb);

    // Pulsing base halo ring
    const ringGeo = new THREE.RingGeometry(0.20, 0.29, 32);
    const ringMat = new THREE.MeshBasicMaterial({{
      color: 0x22d3ee,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.75,
    }});
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.01;
    group.add(ring);

    // Invisible wider hit-collider for effortless mouse hover tooltip
    const hitGeo = new THREE.CylinderGeometry(0.36, 0.36, 3.8, 12);
    hitGeo.translate(0, 1.9, 0);
    const hitMat = new THREE.MeshBasicMaterial({{ visible: false }});
    const hitMesh = new THREE.Mesh(hitGeo, hitMat);
    hitMesh.userData = {{ slug: slug }};
    group.add(hitMesh);
    rayTargets.push(hitMesh);

    // Floating crisp city name + AQI label tag
    const labelsLayer = document.getElementById("city-labels-layer");
    const tagEl = document.createElement("div");
    tagEl.className = "city-tag";
    const tagDot = document.createElement("span");
    tagDot.className = "city-tag-dot";
    const tagText = document.createElement("span");
    tagText.textContent = (c.display_name || slug).toUpperCase() + " " + c.aqi;
    tagEl.appendChild(tagDot);
    tagEl.appendChild(tagText);
    labelsLayer.appendChild(tagEl);

    pillarEntries.push({{
      slug,
      displayName: c.display_name || slug,
      tower,
      towerMat,
      orb,
      orbMat,
      ring,
      ringMat,
      tagEl,
      tagDot,
      tagText,
      currentHeight: 0.5,
      targetHeight: 0.5,
      currentColor: new THREE.Color(0x22d3ee),
      targetColor: new THREE.Color(0x22d3ee),
      displayAqi: c.aqi,
      displayPm25: c.pm25,
      displayCategory: c.category,
      isSevere: false,
    }});
  }});

  // Cyan Policy Relief Shockwave Ring
  const shockGeo = new THREE.RingGeometry(0.35, 0.58, 64);
  const shockMat = new THREE.MeshBasicMaterial({{
    color: 0x22d3ee,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.0,
  }});
  const shockwaveRing = new THREE.Mesh(shockGeo, shockMat);
  shockwaveRing.rotation.x = -Math.PI / 2;
  shockwaveRing.position.set(0, SLAB_DEPTH + 0.06, 0);
  worldPivot.add(shockwaveRing);

  let shockProgress = 1.0; // >= 1.0 means idle
  function triggerShockwave() {{
    shockProgress = 0.0;
    shockwaveRing.scale.setScalar(1.0);
    shockMat.opacity = 0.92;
  }}

  // ═══════════════════════════════════════════════════════════════════════════
  // 4. IN-CANVAS STATE, PLAYBACK & POLICY MATH (ZERO STREAMLIT RERUNS)
  // ═══════════════════════════════════════════════════════════════════════════
  let holoMode = "current"; // "current" (synced with Tab 1) or "diwali" (48h replay)
  let currentHour = 0;
  let policyPct = 0;
  let isPlaying = false;
  let playAccumulator = 0;

  const elTimestamp = document.getElementById("hud-timestamp");
  const elWindowName = document.getElementById("hud-window-name");
  const elAvgAqi = document.getElementById("hud-avg-aqi");
  const elAnomalyBanner = document.getElementById("anomaly-banner");
  const elAnomalyText = document.getElementById("anomaly-text");
  const elBtnPlay = document.getElementById("btn-play");
  const elBtnModeCurrent = document.getElementById("btn-mode-current");
  const elBtnModeDiwali = document.getElementById("btn-mode-diwali");
  const elScrubber = document.getElementById("time-scrubber");
  const elScrubLabel = document.getElementById("scrub-hour-label");
  const elPolicySlider = document.getElementById("policy-slider");
  const elPolicyPctLabel = document.getElementById("policy-pct-label");
  const elPolicyBadge = document.getElementById("policy-impact-badge");
  const elTooltip = document.getElementById("city-tooltip");

  function setHoloMode(mode) {{
    holoMode = mode === "diwali" ? "diwali" : "current";
    if (holoMode === "current") {{
      isPlaying = false;
      elBtnPlay.classList.remove("playing");
      elBtnPlay.textContent = "▶ Play Diwali Crisis (10x)";
      elBtnModeCurrent.classList.add("active");
      elBtnModeDiwali.classList.remove("active");
      elScrubber.disabled = true;
      elScrubber.style.opacity = "0.45";
      elWindowName.textContent = "Synced with Tab 1 Telemetry";
    }} else {{
      elBtnModeDiwali.classList.add("active");
      elBtnModeCurrent.classList.remove("active");
      elScrubber.disabled = false;
      elScrubber.style.opacity = "1.0";
      elWindowName.textContent = CRISIS.window_label || "Diwali Crisis Replay (48h)";
    }}
    syncFrameState();
  }}

  function syncFrameState() {{
    const frame = holoMode === "current"
      ? CURRENT_FRAME
      : (FRAMES[currentHour] || FRAMES[0] || CURRENT_FRAME);
    elTimestamp.textContent = frame.timestamp_label;
    elScrubber.value = String(currentHour);
    elScrubLabel.textContent = holoMode === "current"
      ? "Synced (Tab 1)"
      : ("Hr +" + String(currentHour).padStart(2, "0") + " / " + Math.max(0, FRAMES.length - 1));
    elPolicyPctLabel.textContent = policyPct + "%";

    let sumRaw = 0;
    let sumAdj = 0;
    let count = 0;
    let topAnomaly = null;

    pillarEntries.forEach((p) => {{
      const cityData = (frame.cities || {{}})[p.slug];
      if (!cityData) return;
      const rawAqi = cityData.aqi;
      const adjAqi = policyPct > 0 ? evalPolicyCurve(cityData.policy_curve, policyPct) : rawAqi;
      const pm25Adj = Math.round(cityData.pm25 * (1.0 - policyPct / 100.0) * 10) / 10;

      p.displayAqi = adjAqi;
      p.displayPm25 = pm25Adj;
      p.displayCategory = cpcbCategoryText(adjAqi);
      p.isSevere = adjAqi >= 380;

      // Height scaled cleanly from 0.25 (AQI 20) to 3.45 (AQI 500)
      p.targetHeight = Math.max(0.24, Math.min(3.55, 0.22 + (adjAqi / 500.0) * 3.3));
      p.targetColor.setHex(cpcbColorHex(adjAqi));

      sumRaw += rawAqi;
      sumAdj += adjAqi;
      count += 1;

      if (holoMode === "diwali" && cityData.is_anomaly && adjAqi >= 280) {{
        if (!topAnomaly || adjAqi > topAnomaly.aqi) {{
          topAnomaly = {{
            name: (cityData.display_name || p.displayName).toUpperCase(),
            aqi: adjAqi,
            delta: cityData.spike_delta || 0,
          }};
        }}
      }}
    }});

    const avgRaw = count ? Math.round(sumRaw / count) : 0;
    const avgAdj = count ? Math.round(sumAdj / count) : 0;
    const savedAvg = Math.max(0, avgRaw - avgAdj);

    elAvgAqi.textContent = "Avg AQI: " + avgAdj + " · " + cpcbCategoryText(avgAdj);

    if (policyPct > 0) {{
      elPolicyBadge.classList.add("active");
      elPolicyBadge.textContent = "Policy Impact: -" + savedAvg + " Avg AQI";
    }} else {{
      elPolicyBadge.classList.remove("active");
      elPolicyBadge.textContent = "Policy Impact: 0 Avg AQI";
    }}

    if (topAnomaly) {{
      elAnomalyBanner.classList.add("active");
      const deltaStr = topAnomaly.delta >= 0 ? "+" + topAnomaly.delta : String(topAnomaly.delta);
      elAnomalyText.textContent =
        "ANOMALY ALERT · " + topAnomaly.name + " AQI " + topAnomaly.aqi + " (" + deltaStr + " spike)";
    }} else {{
      elAnomalyBanner.classList.remove("active");
    }}
  }}

  elBtnModeCurrent.addEventListener("click", () => setHoloMode("current"));
  elBtnModeDiwali.addEventListener("click", () => setHoloMode("diwali"));

  elBtnPlay.addEventListener("click", () => {{
    if (holoMode !== "diwali") {{
      holoMode = "diwali";
      elBtnModeDiwali.classList.add("active");
      elBtnModeCurrent.classList.remove("active");
      elScrubber.disabled = false;
      elScrubber.style.opacity = "1.0";
      elWindowName.textContent = CRISIS.window_label || "Diwali Crisis Replay (48h)";
      currentHour = 0;
    }}
    isPlaying = !isPlaying;
    if (isPlaying) {{
      if (currentHour >= FRAMES.length - 1) currentHour = 0;
      elBtnPlay.classList.add("playing");
      elBtnPlay.textContent = "⏸ Pause Replay";
    }} else {{
      elBtnPlay.classList.remove("playing");
      elBtnPlay.textContent = "▶ Play Diwali Crisis (10x)";
    }}
    syncFrameState();
  }});

  elScrubber.addEventListener("input", (e) => {{
    if (holoMode !== "diwali") setHoloMode("diwali");
    currentHour = parseInt(e.target.value, 10) || 0;
    syncFrameState();
  }});

  elPolicySlider.addEventListener("input", (e) => {{
    policyPct = parseInt(e.target.value, 10) || 0;
    triggerShockwave();
    syncFrameState();
  }});

  setHoloMode("current");

  // ═══════════════════════════════════════════════════════════════════════════
  // 5. CUSTOM POINTER-DRAG ORBIT, ZOOM & RAYCAST HOVER TOOLTIP (NO OrbitControls)
  // ═══════════════════════════════════════════════════════════════════════════
  let isDragging = false;
  let prevX = 0;
  let prevY = 0;
  let targetRotY = 0.0;
  let targetPitch = 0.0;
  let targetCamDist = 11.8;

  const raycaster = new THREE.Raycaster();
  const pointerNDC = new THREE.Vector2(-99, -99);
  let hoveredSlug = null;

  mount.addEventListener("pointerdown", (e) => {{
    isDragging = true;
    prevX = e.clientX;
    prevY = e.clientY;
  }});
  window.addEventListener("pointerup", () => {{ isDragging = false; }});
  mount.addEventListener("pointerleave", () => {{
    hoveredSlug = null;
    elTooltip.style.display = "none";
  }});
  mount.addEventListener("pointermove", (e) => {{
    const rect = mount.getBoundingClientRect();
    pointerNDC.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    pointerNDC.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

    if (isDragging) {{
      const dx = e.clientX - prevX;
      const dy = e.clientY - prevY;
      prevX = e.clientX;
      prevY = e.clientY;
      targetRotY += dx * 0.0075;
      targetPitch = Math.max(-0.35, Math.min(0.45, targetPitch + dy * 0.005));
    }}

    // Update tooltip position near cursor
    elTooltip.style.left = Math.min(rect.width - 230, Math.max(12, e.clientX - rect.left + 14)) + "px";
    elTooltip.style.top = Math.max(60, e.clientY - rect.top - 36) + "px";
  }});
  mount.addEventListener("wheel", (e) => {{
    e.preventDefault();
    targetCamDist = Math.max(6.8, Math.min(16.5, targetCamDist + e.deltaY * 0.0045));
  }}, {{ passive: false }});

  function onResize() {{
    const nw = mount.clientWidth || 960;
    const nh = mount.clientHeight || 660;
    camera.aspect = nw / nh;
    camera.updateProjectionMatrix();
    renderer.setSize(nw, nh);
  }}
  window.addEventListener("resize", onResize);

  // ═══════════════════════════════════════════════════════════════════════════
  // 6. 60 FPS ANIMATION LOOP
  // ═══════════════════════════════════════════════════════════════════════════
  const clock = new THREE.Clock();
  const baseCamDir = new THREE.Vector3(0.0, 8.2, 8.4).normalize();
  const _projVec = new THREE.Vector3();

  function animate() {{
    requestAnimationFrame(animate);
    const dt = Math.min(0.1, clock.getDelta());
    const elapsed = clock.elapsedTime;

    // 10x Crisis Replay Playback (~3 hours per second)
    if (holoMode === "diwali" && isPlaying && FRAMES.length > 0) {{
      playAccumulator += dt;
      if (playAccumulator >= 0.34) {{
        playAccumulator = 0;
        currentHour = (currentHour + 1) % FRAMES.length;
        syncFrameState();
      }}
    }}

    // Smooth camera orbit & zoom
    worldPivot.rotation.y += (targetRotY - worldPivot.rotation.y) * 0.10;
    worldPivot.rotation.x += (targetPitch - worldPivot.rotation.x) * 0.10;
    const targetCamPos = baseCamDir.clone().multiplyScalar(targetCamDist);
    camera.position.lerp(targetCamPos, 0.10);
    camera.lookAt(0, 0.25, 0.0);

    // Smoothly animate every city pillar height, color, and pulsing ring
    const mw = mount.clientWidth || 960;
    const mh = mount.clientHeight || 660;
    const placedLabels = [];

    pillarEntries.forEach((p, idx) => {{
      p.currentHeight += (p.targetHeight - p.currentHeight) * 0.16;
      p.tower.scale.y = p.currentHeight;
      p.orb.position.y = p.currentHeight + 0.06;

      p.currentColor.lerp(p.targetColor, 0.16);
      p.towerMat.color.copy(p.currentColor);
      p.towerMat.emissive.copy(p.currentColor);
      p.orbMat.color.copy(p.currentColor).lerp(new THREE.Color(0xffffff), 0.38);
      p.ringMat.color.copy(p.currentColor);

      const pulseFreq = p.isSevere ? 5.2 : 2.2;
      const pulse = 1.0 + (p.isSevere ? 0.45 : 0.22) * (0.5 + 0.5 * Math.sin(elapsed * pulseFreq + idx));
      p.ring.scale.setScalar(pulse);
      p.ringMat.opacity = p.isSevere ? 0.88 : 0.55;
      p.towerMat.emissiveIntensity = p.isSevere
        ? 0.72 + 0.32 * Math.sin(elapsed * 6.0 + idx)
        : 0.62;

      // Project floating city label above pillar with 2D overlap avoidance
      p.orb.getWorldPosition(_projVec);
      _projVec.y += 0.24;
      _projVec.project(camera);
      let lx = (_projVec.x * 0.5 + 0.5) * mw;
      let ly = (-_projVec.y * 0.5 + 0.5) * mh - 6;

      // Deterministic slight horizontal separation for twin pairs (Ahmedabad/Gandhinagar, Mumbai/Pune)
      if (p.slug === "gandhinagar") lx += 44;
      if (p.slug === "ahmedabad") lx -= 40;
      if (p.slug === "pune") {{ lx += 34; ly += 14; }}
      if (p.slug === "mumbai") lx -= 34;

      // Collision-avoidance nudge against already-placed labels
      for (let k = 0; k < placedLabels.length; k++) {{
        const prev = placedLabels[k];
        if (Math.abs(lx - prev.x) < 105 && Math.abs(ly - prev.y) < 22) {{
          ly = prev.y - 23;
        }}
      }}
      lx = Math.max(64, Math.min(mw - 64, lx));
      ly = Math.max(84, Math.min(mh - 74, ly));
      placedLabels.push({{ x: lx, y: ly }});

      p.tagEl.style.left = lx.toFixed(1) + "px";
      p.tagEl.style.top = ly.toFixed(1) + "px";
      p.tagText.textContent = p.displayName.toUpperCase() + " · " + p.displayAqi;
      const hexStr = "#" + p.targetColor.getHexString();
      p.tagDot.style.background = hexStr;
      p.tagDot.style.boxShadow = "0 0 6px " + hexStr;
    }});

    // Expanding Cyan Policy Shockwave Ring
    if (shockProgress < 1.0) {{
      shockProgress = Math.min(1.0, shockProgress + dt * 1.45);
      const scale = 1.0 + shockProgress * 14.5;
      shockwaveRing.scale.setScalar(scale);
      shockMat.opacity = (1.0 - shockProgress) * 0.88;
    }} else {{
      shockMat.opacity = 0.0;
    }}

    // Raycast hover tooltip
    raycaster.setFromCamera(pointerNDC, camera);
    const hits = raycaster.intersectObjects(rayTargets, false);
    if (hits.length > 0) {{
      const slug = hits[0].object.userData.slug;
      hoveredSlug = slug;
      const entry = pillarEntries.find((e) => e.slug === slug);
      if (entry) {{
        elTooltip.style.display = "block";
        elTooltip.textContent =
          entry.displayName +
          " | AQI " +
          entry.displayAqi +
          " | PM2.5 " +
          entry.displayPm25.toFixed(1) +
          " µg/m³ | " +
          entry.displayCategory;
      }}
    }} else if (hoveredSlug !== null) {{
      hoveredSlug = null;
      elTooltip.style.display = "none";
    }}

    renderer.render(scene, camera);
  }}
  animate();
}})();
</script>
</body>
</html>
"""


def _is_mobile_server_running(port: int = 8000) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.35):
            return True
    except Exception:
        return False


def _ensure_mobile_server_running(port: int = 8000) -> bool:
    if _is_mobile_server_running(port):
        return True
    server_script = AIRSENSE_ROOT / "mobile_companion" / "server.py"
    if not server_script.exists():
        return False
    creation_flags = 0
    if os.name == "nt":
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    try:
        subprocess.Popen(
            [sys.executable, str(server_script)],
            cwd=str(AIRSENSE_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creation_flags,
        )
        for _ in range(16):
            time.sleep(0.18)
            if _is_mobile_server_running(port):
                return True
    except Exception:
        return False
    return _is_mobile_server_running(port)


def _build_tv_studio_html(bulletin: dict) -> str:
    """Build 100% offline 30-Sec Live AI TV Breaking News Studio HTML (height=600)."""
    bulletin_json = json.dumps(bulletin)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 600px;
    overflow: hidden;
    background: #04070E;
    color: #F8FAFC;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    user-select: none;
  }}
  .studio {{
    position: relative;
    width: 100%;
    height: 600px;
    border-radius: 16px;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    background: radial-gradient(circle at 22% 18%, #172554 0%, #070B16 58%, #03050B 100%);
    border: 1px solid rgba(56, 189, 248, 0.28);
    box-shadow: inset 0 0 50px rgba(37, 99, 235, 0.14), 0 12px 32px rgba(0, 0, 0, 0.6);
  }}
  .studio-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 13px 16px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    background: rgba(6, 10, 20, 0.72);
  }}
  .live-badge {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 5px 12px;
    border-radius: 999px;
    background: linear-gradient(135deg, #991B1B, #DC2626);
    border: 1px solid rgba(252, 165, 165, 0.65);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.08em;
    color: #FFFFFF;
    box-shadow: 0 0 18px rgba(220, 38, 38, 0.48);
  }}
  .live-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #FEF2F2;
    animation: blinkLive 1s infinite alternate;
  }}
  @keyframes blinkLive {{
    from {{ opacity: 0.35; transform: scale(0.85); }}
    to   {{ opacity: 1.0; transform: scale(1.15); }}
  }}
  .engine-chip {{
    font-size: 10.5px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 999px;
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #7DD3FC;
  }}

  .studio-body {{
    flex: 1;
    padding: 14px 16px 10px 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    overflow: hidden;
  }}

  /* Neon Audio Equalizer */
  .eq-stage {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 10px 14px;
    border-radius: 12px;
    background: rgba(6, 11, 22, 0.80);
    border: 1px solid rgba(56, 189, 248, 0.22);
  }}
  .eq-bars {{
    display: flex;
    align-items: flex-end;
    gap: 4px;
    height: 36px;
    flex: 1;
  }}
  .eq-bar {{
    flex: 1;
    min-width: 4px;
    height: 6px;
    border-radius: 999px;
    background: linear-gradient(180deg, #38BDF8 0%, #2563EB 100%);
    box-shadow: 0 0 8px rgba(56, 189, 248, 0.45);
    transition: height 0.09s ease;
  }}
  .eq-status {{
    font-size: 11px;
    font-weight: 700;
    color: #94A3B8;
    white-space: nowrap;
  }}
  .eq-status.speaking {{ color: #34D399; }}

  /* Dynamic Lower-Third City AQI Card */
  .lower-third {{
    display: grid;
    grid-template-columns: 1.15fr 0.95fr 1.1fr;
    gap: 12px;
    padding: 12px 14px;
    min-height: 84px;
    align-items: start;
    flex-shrink: 0;
    border-radius: 12px;
    background: linear-gradient(135deg, rgba(15, 23, 42, 0.95), rgba(30, 41, 59, 0.72));
    border-left: 5px solid #EF4444;
    border-top: 1px solid rgba(148, 163, 184, 0.22);
    border-right: 1px solid rgba(148, 163, 184, 0.22);
    border-bottom: 1px solid rgba(148, 163, 184, 0.22);
  }}
  .lt-k {{
    font-size: 9.5px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: #94A3B8;
    margin-bottom: 4px;
    line-height: 1.2;
  }}
  .lt-v {{
    font-size: 14.5px;
    font-weight: 800;
    color: #F8FAFC;
    line-height: 1.28;
  }}
  .lt-sub {{
    font-size: 11px;
    color: #CBD5E1;
    margin-top: 4px;
    line-height: 1.3;
  }}

  /* Teleprompter Script Box */
  .teleprompter {{
    flex: 1 1 auto;
    min-height: 150px;
    padding: 13px 16px;
    border-radius: 12px;
    background: rgba(4, 7, 14, 0.88);
    border: 1px solid rgba(148, 163, 184, 0.22);
    overflow-y: auto;
    line-height: 1.58;
    font-size: 14px;
    color: #CBD5E1;
  }}
  .tele-label {{
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #38BDF8;
    margin-bottom: 6px;
  }}
  .tele-word {{
    transition: color 0.08s ease, background 0.08s ease;
    border-radius: 4px;
    padding: 0 2px;
  }}
  .tele-word.spoken {{
    color: #FFFFFF;
  }}
  .tele-word.active {{
    background: rgba(56, 189, 248, 0.28);
    color: #7DD3FC;
    font-weight: 700;
  }}

  /* Studio Controls Row */
  .controls-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .btn-group {{
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .tv-btn {{
    border: none;
    outline: none;
    cursor: pointer;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 800;
    padding: 7px 11px;
    white-space: nowrap;
    transition: transform 0.12s ease;
  }}
  .tv-btn:active {{ transform: scale(0.97); }}
  .tv-play {{
    background: linear-gradient(135deg, #0284C7, #2563EB);
    color: #FFFFFF;
    border: 1px solid rgba(56, 189, 248, 0.65);
    box-shadow: 0 0 16px rgba(37, 99, 235, 0.35);
  }}
  .tv-stop {{
    background: rgba(127, 29, 29, 0.72);
    color: #FECACA;
    border: 1px solid rgba(248, 113, 113, 0.55);
  }}
  .tv-speed {{
    background: rgba(15, 23, 42, 0.9);
    color: #E2E8F0;
    border: 1px solid rgba(148, 163, 184, 0.35);
  }}
  .timer-pill {{
    font-size: 11px;
    font-weight: 700;
    color: #94A3B8;
    white-space: nowrap;
  }}

  /* Scrolling Breaking News Ticker */
  .ticker-wrap {{
    height: 42px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    background: linear-gradient(90deg, #991B1B 0%, #DC2626 100%);
    border-top: 1px solid rgba(252, 165, 165, 0.55);
    overflow: hidden;
  }}
  .ticker-tag {{
    background: #450A0A;
    color: #FEF2F2;
    font-size: 10.5px;
    font-weight: 900;
    letter-spacing: 0.08em;
    padding: 0 12px;
    height: 100%;
    display: flex;
    align-items: center;
    white-space: nowrap;
    z-index: 2;
    border-right: 1px solid rgba(254, 202, 202, 0.35);
  }}
  .ticker-track {{
    flex: 1;
    overflow: hidden;
    white-space: nowrap;
  }}
  .ticker-scroll {{
    display: inline-block;
    padding-left: 100%;
    font-size: 12px;
    font-weight: 700;
    color: #FFFFFF;
    animation: tickerMove 26s linear infinite;
  }}
  @keyframes tickerMove {{
    0%   {{ transform: translateX(0); }}
    100% {{ transform: translateX(-100%); }}
  }}
</style>
</head>
<body>
<div class="studio">
  <div class="studio-top">
    <div class="live-badge"><span class="live-dot"></span><span id="tv-live-label">LIVE · AIRSENSE NEWS</span></div>
    <div class="engine-chip" id="tv-engine"></div>
  </div>

  <div class="studio-body">
    <div class="eq-stage">
      <div class="eq-bars" id="eq-bars"></div>
      <div class="eq-status" id="eq-status">STANDBY · READY FOR BROADCAST</div>
    </div>

    <div class="lower-third" id="lower-third">
      <div>
        <div class="lt-k" id="lt-hub-k">Focus Hub · CPCB Live</div>
        <div class="lt-v" id="lt-city-aqi"></div>
        <div class="lt-sub" id="lt-pm"></div>
      </div>
      <div>
        <div class="lt-k">48h LightGBM Peak</div>
        <div class="lt-v" id="lt-peak"></div>
        <div class="lt-sub" id="lt-peak-time"></div>
      </div>
      <div>
        <div class="lt-k">Safest 2-Hour Window</div>
        <div class="lt-v" style="font-size:13.5px; color:#34D399;" id="lt-win"></div>
        <div class="lt-sub" id="lt-cigs"></div>
      </div>
    </div>

    <div class="teleprompter">
      <div class="tele-label">ANCHOR TELEPROMPTER · 30-SEC BRIEFING</div>
      <div id="tele-words"></div>
    </div>

    <div class="controls-bar">
      <div class="btn-group">
        <button type="button" class="tv-btn tv-play" id="btn-tv-play">▶ Play Live 30-Sec Broadcast</button>
        <button type="button" class="tv-btn tv-stop" id="btn-tv-stop">⏹ Stop</button>
        <button type="button" class="tv-btn tv-speed" id="btn-tv-speed">Speed: 1.0x</button>
      </div>
      <div class="timer-pill" id="tv-timer">00:00 / 00:30</div>
    </div>
  </div>

  <div class="ticker-wrap">
    <div class="ticker-tag" id="ticker-tag">AIRSENSE BRIEFING</div>
    <div class="ticker-track">
      <div class="ticker-scroll" id="ticker-text"></div>
    </div>
  </div>
</div>

<audio id="bulletinAudio" preload="auto"></audio>
<script>
(function() {{
  const B = {bulletin_json};
  const audioEl = document.getElementById("bulletinAudio");
  const hasWavAudio = Boolean(B.audio_wav_uri && B.audio_wav_uri.startsWith("data:audio/wav;base64,"));
  if (hasWavAudio) {{
    audioEl.src = B.audio_wav_uri;
  }}

  const statusLabelEl = document.getElementById("tv-live-label");
  const hubK = document.getElementById("lt-hub-k");
  const tickerTag = document.getElementById("ticker-tag");
  if (B.data_status === "live") {{
    statusLabelEl.textContent = "LIVE · AIRSENSE NEWS";
    hubK.textContent = "Focus Hub · CPCB Live";
    tickerTag.textContent = "BREAKING AIRSENSE ALERT";
  }} else if (B.data_status === "stale") {{
    statusLabelEl.textContent = "STALE DB BRIEFING · " + (B.last_updated_label || "CACHED");
    hubK.textContent = "Focus Hub · Stale DB Sync";
    tickerTag.textContent = "STALE DB BRIEFING";
  }} else {{
    statusLabelEl.textContent = "DEMO BRIEFING · OFFLINE SNAPSHOT";
    hubK.textContent = "Focus Hub · Cached Snapshot";
    tickerTag.textContent = "DEMO BRIEFING · OFFLINE";
  }}

  document.getElementById("tv-engine").textContent = B.engine_label || "Broadcast Engine";
  document.getElementById("lower-third").style.borderLeftColor = B.color || "#EF4444";
  document.getElementById("lt-city-aqi").textContent =
    (B.city_name || "City") + " · " + B.aqi + " (" + B.category + ")";
  document.getElementById("lt-pm").textContent =
    "PM2.5: " + B.pm25 + " µg/m³ · " + (B.prominent_pollutant || "PM2.5");
  document.getElementById("lt-peak").textContent = "AQI " + B.peak_aqi;
  document.getElementById("lt-peak-time").textContent = "Window: " + (B.peak_time || "Next 48h");
  document.getElementById("lt-win").textContent = B.safest_window || "2:00 PM – 4:00 PM IST";
  document.getElementById("lt-cigs").textContent = (B.cigs || 0) + " Cigarettes / Day Eq.";
  document.getElementById("ticker-text").textContent = (B.headlines || []).join("   •   ");

  // Populate teleprompter word tokens
  const words = (B.script || "").trim().split(/\\s+/);
  const teleContainer = document.getElementById("tele-words");
  const wordSpans = words.map((w, idx) => {{
    const sp = document.createElement("span");
    sp.className = "tele-word";
    sp.textContent = w + (idx < words.length - 1 ? " " : "");
    teleContainer.appendChild(sp);
    return sp;
  }});

  // Create 24 equalizer bars
  const eqWrap = document.getElementById("eq-bars");
  const eqBars = [];
  for (let i = 0; i < 24; i++) {{
    const bar = document.createElement("div");
    bar.className = "eq-bar";
    eqWrap.appendChild(bar);
    eqBars.push(bar);
  }}

  const btnPlay = document.getElementById("btn-tv-play");
  const btnStop = document.getElementById("btn-tv-stop");
  const btnSpeed = document.getElementById("btn-tv-speed");
  const eqStatus = document.getElementById("eq-status");
  const timerEl = document.getElementById("tv-timer");

  let speechRate = 1.0;
  let isBroadcasting = false;
  let wordIdx = 0;
  let startTimeMs = 0;
  let wordTimer = null;
  let eqTimer = null;

  function highlightWord(idx) {{
    wordSpans.forEach((sp, i) => {{
      sp.classList.remove("active", "spoken");
      if (i < idx) sp.classList.add("spoken");
      else if (i === idx) sp.classList.add("active");
    }});
  }}

  function fmtSec(s) {{
    const n = Math.max(0, Math.floor(s || 0));
    const mm = String(Math.floor(n / 60)).padStart(2, "0");
    const ss = String(n % 60).padStart(2, "0");
    return mm + ":" + ss;
  }}

  function resetBroadcastUI() {{
    isBroadcasting = false;
    if (wordTimer) {{ clearInterval(wordTimer); wordTimer = null; }}
    if (eqTimer) {{ clearInterval(eqTimer); eqTimer = null; }}
    eqStatus.textContent = "STANDBY · READY FOR BROADCAST";
    eqStatus.classList.remove("speaking");
    eqBars.forEach((b, i) => {{
      b.style.height = (5 + (i % 3) * 3) + "px";
    }});
    wordSpans.forEach((sp) => sp.classList.remove("active", "spoken"));
    const totalSec = (hasWavAudio && isFinite(audioEl.duration) && audioEl.duration > 0)
      ? audioEl.duration : 30;
    timerEl.textContent = "00:00 / " + fmtSec(totalSec);
  }}

  function stopBroadcast() {{
    if (hasWavAudio) {{
      try {{
        audioEl.pause();
        audioEl.currentTime = 0;
      }} catch (e) {{}}
    }}
    if ("speechSynthesis" in window) {{
      try {{ window.speechSynthesis.cancel(); }} catch (e) {{}}
    }}
    resetBroadcastUI();
  }}

  audioEl.addEventListener("loadedmetadata", () => {{
    if (!isBroadcasting && isFinite(audioEl.duration) && audioEl.duration > 0) {{
      timerEl.textContent = "00:00 / " + fmtSec(audioEl.duration);
    }}
  }});

  audioEl.addEventListener("ended", () => {{
    if (isBroadcasting) stopBroadcast();
  }});

  function startVisualEqualizer(useAudioProgress) {{
    eqTimer = setInterval(() => {{
      const t = Date.now() * 0.008;
      eqBars.forEach((b, i) => {{
        const h = 8 + Math.abs(Math.sin(t + i * 0.55) * Math.cos(t * 0.6 + i)) * 28;
        b.style.height = Math.round(h) + "px";
      }});
      if (useAudioProgress && hasWavAudio && isFinite(audioEl.duration) && audioEl.duration > 0) {{
        const cur = audioEl.currentTime;
        const dur = audioEl.duration;
        timerEl.textContent = fmtSec(cur) + " / " + fmtSec(dur);
        const prog = Math.min(0.999, Math.max(0, cur / dur));
        const targetIdx = Math.min(wordSpans.length - 1, Math.floor(prog * wordSpans.length));
        wordIdx = targetIdx;
        highlightWord(targetIdx);
      }} else {{
        const sec = Math.min(30, Math.floor((Date.now() - startTimeMs) / 1000));
        timerEl.textContent = fmtSec(sec) + " / 00:30";
      }}
    }}, 80);
  }}

  function startBroadcast() {{
    stopBroadcast();
    isBroadcasting = true;
    wordIdx = 0;
    startTimeMs = Date.now();
    eqStatus.textContent = "ON AIR · SPEAKING";
    eqStatus.classList.add("speaking");
    highlightWord(0);

    if (hasWavAudio) {{
      audioEl.playbackRate = speechRate;
      audioEl.currentTime = 0;
      startVisualEqualizer(true);
      const playPromise = audioEl.play();
      if (playPromise && typeof playPromise.catch === "function") {{
        playPromise.catch(() => {{
          // Autoplay blocked in headless mode without gesture: keep visual captions progressing
          const stepMs = Math.round(380 / speechRate);
          wordTimer = setInterval(() => {{
            if (!isBroadcasting) return;
            wordIdx += 1;
            if (wordIdx >= wordSpans.length) {{ stopBroadcast(); return; }}
            highlightWord(wordIdx);
          }}, stepMs);
        }});
      }}
      return;
    }}

    // Fallback: Web Speech API + synchronized caption stepper if WAV unavailable
    startVisualEqualizer(false);
    const stepMs = Math.round(380 / speechRate);
    wordTimer = setInterval(() => {{
      if (!isBroadcasting) return;
      wordIdx += 1;
      if (wordIdx >= wordSpans.length) {{
        stopBroadcast();
        return;
      }}
      highlightWord(wordIdx);
    }}, stepMs);

    if ("speechSynthesis" in window) {{
      try {{
        const utter = new SpeechSynthesisUtterance(B.script || "");
        utter.rate = speechRate;
        utter.pitch = 1.0;
        utter.lang = "en-IN";
        utter.onend = () => {{ if (isBroadcasting) stopBroadcast(); }};
        window.speechSynthesis.speak(utter);
      }} catch (e) {{}}
    }}
  }}

  btnPlay.addEventListener("click", startBroadcast);
  btnStop.addEventListener("click", stopBroadcast);
  btnSpeed.addEventListener("click", () => {{
    speechRate = speechRate === 1.0 ? 1.15 : 1.0;
    btnSpeed.textContent = "Speed: " + speechRate.toFixed(2).replace(/\\.00$/, ".0") + "x";
    if (hasWavAudio) {{
      audioEl.playbackRate = speechRate;
    }} else if (isBroadcasting) {{
      startBroadcast();
    }}
  }});
}})();
</script>
</body>
</html>
"""


def main() -> None:
    if "exp_lab_mode" not in st.session_state:
        st.session_state.exp_lab_mode = 0

    active_mode = st.session_state.exp_lab_mode
    bundle = load_experience_lab_bundle()
    data_status = str(bundle.get("data_status") or "offline")
    last_updated_label = str(bundle.get("last_updated_label") or "Offline Demo Snapshot")
    crisis_bundle = get_crisis_replay_frames() if active_mode == 1 else None

    # Honest data-freshness top status pill across all 3 tabs
    if data_status == "live":
        pill_cls = "source-pill"
        pill_text = "🟢 Live TimescaleDB"
    elif data_status == "stale":
        pill_cls = "source-pill offline"
        pill_text = f"🟡 Stale DB ({last_updated_label.replace('Last DB Sync: ', '')})"
    else:
        pill_cls = "source-pill offline"
        pill_text = "🟡 Offline Demo Snapshot"

    # ── Top Sci-Fi Header ─────────────────────────────────────────────────────
    if active_mode == 1:
        phase_badge = "3D WAR ROOM"
        sub_text = "100% Offline GeoJSON 3D India Pollution Hologram (Synced Current Status + Diwali Replay)"
    elif active_mode == 0:
        phase_badge = "BIO-IMPACT ENGINE"
        sub_text = "Real-Time Bio-Impact Visualization &amp; Atmospheric Smog Reality Engine"
    elif active_mode == 2:
        phase_badge = "BROADCAST &amp; MOBILE"
        sub_text = "30-Sec Offline WAV AI TV Anchor &amp; Secured Scan-to-Breathe Citizen Companion"
    else:
        phase_badge = "EXPERIENCE LAB"
        sub_text = "Interactive Environmental Showcase"

    st.markdown(
        f"""
        <div class="lab-hero">
            <div>
                <div class="lab-title">
                    AirSense Experience Lab
                    <span class="lab-badge">{phase_badge}</span>
                </div>
                <div class="lab-sub">{sub_text}</div>
            </div>
            <div class="{pill_cls}">{pill_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── 3 Mode Selector Pills ─────────────────────────────────────────────────
    m_col1, m_col2, m_col3 = st.columns(3)
    with m_col1:
        if st.button(
            "🫁 Bio-Impact & Smog Lens",
            type="primary" if active_mode == 0 else "secondary",
            use_container_width=True,
            key="mode_pill_1",
        ):
            st.session_state.exp_lab_mode = 0
            st.rerun()
    with m_col2:
        if st.button(
            "🌏 3D India Hologram",
            type="primary" if active_mode == 1 else "secondary",
            use_container_width=True,
            key="mode_pill_2",
        ):
            st.session_state.exp_lab_mode = 1
            st.rerun()
    with m_col3:
        if st.button(
            "📺 Live TV Bulletin & Phone QR",
            type="primary" if active_mode == 2 else "secondary",
            use_container_width=True,
            key="mode_pill_3",
        ):
            st.session_state.exp_lab_mode = 2
            st.rerun()

    # ── Active Mode Routing ───────────────────────────────────────────────────
    if active_mode == 0:
        cities_map = (bundle or {}).get("cities", {})
        if not cities_map:
            st.error("Unable to load city telemetry or fallback snapshot.")
            return

        city_slugs = sorted(
            cities_map.keys(),
            key=lambda s: cities_map[s].get("city_display_name", s),
        )
        slug_by_label = {
            cities_map[s].get("city_display_name", s.title()): s for s in city_slugs
        }
        labels = list(slug_by_label.keys())
        default_idx = labels.index("Delhi") if "Delhi" in labels else 0

        c1, c2, c3, c4 = st.columns([1.15, 1.0, 1.0, 1.35])
        with c1:
            selected_label = st.selectbox(
                "City Hub",
                options=labels,
                index=default_idx,
                key="exp_city_select",
            )
        with c2:
            veh_curb = st.slider(
                "🚗 Vehicle Curb (%)",
                min_value=0,
                max_value=50,
                value=0,
                step=5,
                key="exp_veh_curb",
            )
        with c3:
            dust_curb = st.slider(
                "🏗️ Dust & Construction Curb (%)",
                min_value=0,
                max_value=50,
                value=0,
                step=5,
                key="exp_dust_curb",
            )
        with c4:
            hour_offset = st.slider(
                "🔮 48-Hour Forecast Time Slider",
                min_value=0,
                max_value=48,
                value=0,
                step=1,
                format="+%dh",
                key="exp_forecast_hour",
            )

        selected_slug = slug_by_label[selected_label]
        city_record = cities_map[selected_slug]
        sim_state = simulate_policy_at_hour(
            city_record=city_record,
            hour_offset=hour_offset,
            veh_curb=veh_curb,
            dust_curb=dust_curb,
            data_status=data_status,
        )

        three_js_inline = load_three_js_inline()
        html_bundle = _build_experience_html(three_js_inline, sim_state)
        components.html(html_bundle, height=640, scrolling=False)

    elif active_mode == 1:
        three_js_inline = load_three_js_inline()
        india_geojson_inline = load_india_geojson_inline()
        current_frame = build_synced_current_frame((bundle or {}).get("cities", {}))
        holo_html = _build_hologram_html(
            three_js_inline,
            india_geojson_inline,
            crisis_bundle,
            current_frame,
        )
        components.html(holo_html, height=660, scrolling=False)

    else:
        bundle_p3 = bundle
        cities_p3 = bundle_p3.get("cities", {})
        city_opts = ["Worst City Auto"] + sorted(
            [cities_p3[s].get("city_display_name", s.title()) for s in cities_p3.keys()]
        )
        slug_lookup = {
            cities_p3[s].get("city_display_name", s.title()): s for s in cities_p3.keys()
        }

        col_tv, col_qr = st.columns([1.18, 0.82], gap="large")

        # ── LEFT COLUMN: 30-Sec Live AI TV Breaking News Studio ───────────────
        with col_tv:
            t_c1, t_c2 = st.columns([1.15, 0.85])
            with t_c1:
                focus_choice = st.selectbox(
                    "Broadcast City Focus",
                    options=city_opts,
                    index=0,
                    key="tv_city_focus",
                    label_visibility="collapsed",
                )
            with t_c2:
                refresh_tv = st.button(
                    "🔄 Refresh Bulletin From Live Data",
                    use_container_width=True,
                    key="btn_refresh_tv",
                )

            focus_slug = None if focus_choice == "Worst City Auto" else slug_lookup.get(focus_choice)
            cache_key = f"tv_bulletin_{focus_slug or 'auto'}"
            if refresh_tv or cache_key not in st.session_state:
                bulletin_obj = generate_news_bulletin_script(focus_slug, bundle=bundle_p3)
                bulletin_obj["audio_wav_uri"] = synthesize_offline_wav_cached(bulletin_obj["script"])
                st.session_state[cache_key] = bulletin_obj
            elif "audio_wav_uri" not in st.session_state[cache_key]:
                st.session_state[cache_key]["audio_wav_uri"] = synthesize_offline_wav_cached(
                    st.session_state[cache_key]["script"]
                )

            tv_html = _build_tv_studio_html(st.session_state[cache_key])
            components.html(tv_html, height=600, scrolling=False)

        # ── RIGHT COLUMN: Scan-to-Breathe Teacher Phone QR & Live Preview ────
        with col_qr:
            session_token = get_or_create_mobile_session_token()
            server_live = _ensure_mobile_server_running(8000)
            candidate_ips = get_candidate_lan_ips()
            lan_ip = candidate_ips[0] if candidate_ips else get_lan_ip()

            hdr_l, hdr_r = st.columns([1.3, 0.7])
            with hdr_l:
                if server_live:
                    st.markdown(
                        "<span style='display:inline-block;padding:5px 12px;border-radius:999px;"
                        "background:rgba(16,185,129,0.14);border:1px solid rgba(52,211,153,0.45);"
                        "color:#34D399;font-size:12px;font-weight:700;'>● Mobile Server Live (Port 8000)</span>",
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        "<span style='display:inline-block;padding:5px 12px;border-radius:999px;"
                        "background:rgba(245,158,11,0.14);border:1px solid rgba(251,191,36,0.45);"
                        "color:#FBBF24;font-size:12px;font-weight:700;'>○ Mobile Server Offline</span>",
                        unsafe_allow_html=True,
                    )
            with hdr_r:
                if not server_live:
                    if st.button("▶ Start Server", key="btn_start_mobile", use_container_width=True):
                        _ensure_mobile_server_running(8000)
                        st.rerun()
                else:
                    st.button("🔄 Refresh Ping", key="btn_ping_refresh", use_container_width=True)

            with st.expander("🌐 Network Adapter / Cloudflared URL (Optional)", expanded=False):
                selected_lan_ip = st.selectbox(
                    "Detected LAN / Hotspot IPv4 Address",
                    options=candidate_ips or [lan_ip],
                    index=0,
                    key="mobile_lan_ip_select",
                    help="Pick your Wi-Fi or Windows Mobile Hotspot IP (192.168.x.x) if multiple adapters are active.",
                )
                custom_tunnel_url = st.text_input(
                    "Or paste HTTPS tunnel URL (leave blank for local LAN QR)",
                    value="",
                    placeholder="https://your-tunnel.trycloudflare.com",
                    key="mobile_tunnel_url",
                ).strip()
                st.caption(
                    "If college/home Wi-Fi has AP Isolation enabled, turn on Windows Mobile Hotspot "
                    "(or Phone Hotspot) and connect both devices — zero firewall/router blocks."
                )

            default_mobile_url = f"http://{selected_lan_ip}:8000/?token={session_token}"
            base_custom = custom_tunnel_url.rstrip("/")
            qr_target_url = f"{base_custom}/?token={session_token}" if base_custom else default_mobile_url
            preview_url = f"http://127.0.0.1:8000/?token={session_token}"
            qr_uri = generate_qr_data_uri(qr_target_url)
            qr_b64 = qr_uri.split(",", 1)[1]
            qr_bytes = base64.b64decode(qr_b64)

            activity = read_mobile_activity()
            if activity:
                act_text = (
                    f"📡 <b>Last Citizen Advisory Served:</b> {activity.get('persona')} · "
                    f"{activity.get('city')} ({activity.get('age_label', activity.get('time_ist', 'just now'))})"
                )
            else:
                act_text = "📡 <b>Citizen Shield Ready:</b> Scan QR or open Mobile Preview to log live advisories."

            st.markdown(
                f'<div style="background:rgba(15,23,42,0.88); border:1px solid rgba(56,189,248,0.28); '
                f'border-radius:14px 14px 0 0; padding:12px 16px 6px 16px; text-align:center; margin-top:6px;">'
                f'<div style="font-size:13px; font-weight:800; color:#F8FAFC; margin-bottom:2px;">'
                f'📱 Scan-to-Breathe Citizen Companion</div>'
                f'<div style="font-size:11px; color:#94A3B8;">Point any phone camera on LAN to '
                f'<code style="color:#38BDF8;">{qr_target_url}</code></div></div>',
                unsafe_allow_html=True,
            )
            q_pad_l, q_center, q_pad_r = st.columns([1.0, 1.35, 1.0])
            with q_center:
                st.image(BytesIO(qr_bytes), width=184)

            st.markdown(
                f'<div style="background:rgba(6,78,59,0.35); border:1px solid rgba(52,211,153,0.42); '
                f'border-radius:10px; padding:9px 12px; font-size:11.5px; color:#D1FAE5; margin-top:4px;">'
                f'{act_text}</div>',
                unsafe_allow_html=True,
            )

            preview_on = st.toggle(
                "📱 Preview Mobile App on Laptop",
                value=False,
                key="toggle_mobile_preview",
            )
            if preview_on:
                st.markdown(
                    f"""
                    <div style="max-width:340px; margin:6px auto 0 auto; padding:10px; border-radius:26px;
                                background:#020617; border:3px solid #334155; box-shadow:0 14px 34px rgba(0,0,0,0.65);">
                        <div style="width:64px; height:5px; border-radius:999px; background:#334155; margin:0 auto 8px auto;"></div>
                        <iframe src="{preview_url}"
                                style="width:100%; height:440px; border:none; border-radius:16px; background:#060911;"></iframe>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


if __name__ == "__main__":
    main()
