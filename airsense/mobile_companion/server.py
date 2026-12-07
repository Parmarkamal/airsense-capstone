"""
AirSense Mobile Companion Server (Port 8000)
File: mobile_companion/server.py

100% Offline, LAN-ready mobile web companion for "Scan-to-Breathe" QR demos:
  - GET  /            : Dark-mode smartphone web app (city selector, 3 persona cards, custom Q&A)
  - POST /api/advise  : Calls Ollama RAG (6s strict timeout) when running, else CPCB Offline Rule Engine
  - GET  /api/health  : Health & data source status
  - GET  /api/recent  : Latest served citizen advisory from assets/mobile_activity.json
"""

import json
import re
import secrets
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from pathlib import Path
from typing import Any

# Ensure airsense/ root is in sys.path regardless of launch CWD
AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
if str(AIRSENSE_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRSENSE_ROOT))

from common.cpcb_calculator import get_cpcb_category  # noqa: E402
from dashboard.experience_lab_data import (  # noqa: E402
    build_persona_cpcb_advisory,
    extract_city_and_persona,
    fast_ollama_probe,
    get_or_create_mobile_session_token,
    load_experience_lab_bundle_uncached,
    rag_ask_health_advisor,
    read_mobile_activity,
    record_mobile_activity,
)

# Startup session token (persisted to assets/mobile_session.json)
_STARTUP_TOKEN = get_or_create_mobile_session_token()
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = {}
_RATE_MAX_REQUESTS = 20
_RATE_WINDOW_SECONDS = 60.0
_MAX_QUESTION_LEN = 250


def _check_rate_limit(client_ip: str) -> bool:
    """Return True if client_ip is within 20 req / 60s, False if rate-limited."""
    now = time.monotonic()
    key = client_ip or "unknown"
    with _RATE_LOCK:
        dq = _RATE_BUCKETS.setdefault(key, deque())
        while dq and (now - dq[0]) > _RATE_WINDOW_SECONDS:
            dq.popleft()
        if len(dq) >= _RATE_MAX_REQUESTS:
            return False
        dq.append(now)
        return True


def _is_valid_token(candidate: str | None) -> bool:
    expected = get_or_create_mobile_session_token() or _STARTUP_TOKEN
    if not candidate or not expected:
        return False
    return secrets.compare_digest(str(candidate).strip(), expected)


def _sanitize_question(raw_q: str) -> tuple[str, bool]:
    """Strip HTML tags and control characters, cap at 250 characters."""
    text = re.sub(r"<[^>]*>", "", raw_q or "")
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    was_truncated = len(text) > _MAX_QUESTION_LEN
    return (text[:_MAX_QUESTION_LEN], was_truncated)


def _render_locked_html() -> str:
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>AirSense Companion — Access Locked</title>
<style>
  body { margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center;
         background:#060911; color:#F8FAFC; font-family:system-ui,-apple-system,sans-serif; padding:24px; }
  .box { max-width:380px; text-align:center; padding:28px 22px; border-radius:16px;
         background:#0F172A; border:1px solid rgba(248,113,113,0.45); }
  h2 { font-size:18px; margin-bottom:8px; color:#FCA5A5; }
  p { font-size:13.5px; color:#CBD5E1; line-height:1.5; }
</style></head>
<body><div class="box">
  <h2>🔒 Access Locked</h2>
  <p>Please scan the live AirSense QR code.</p>
</div></body></html>"""


def _compute_advisory_payload(city_slug: str, persona: str, question: str = "") -> dict[str, Any]:
    clean_q, was_truncated = _sanitize_question(question)
    bundle = load_experience_lab_bundle_uncached()
    cities_map = bundle.get("cities", {})
    data_status = str(bundle.get("data_status") or "offline")
    last_updated_label = str(bundle.get("last_updated_label") or "Offline Demo Snapshot")

    fallback_slug = (city_slug or "").strip().lower()
    if fallback_slug not in cities_map:
        fallback_slug = "delhi" if "delhi" in cities_map else next(iter(cities_map.keys()))

    (
        resolved_slug,
        resolved_persona,
        has_outdoor,
        mentions_asthma,
        has_timing,
        asks_tomorrow,
    ) = extract_city_and_persona(
        question=clean_q,
        cities_map=cities_map,
        fallback_city=fallback_slug,
        fallback_persona=persona,
    )

    city_rec = cities_map[resolved_slug]
    offline_res = build_persona_cpcb_advisory(
        city_rec,
        persona=resolved_persona,
        question=clean_q,
        has_outdoor_intent=has_outdoor,
        mentions_asthma=mentions_asthma,
        has_timing_intent=has_timing,
        asks_tomorrow=asks_tomorrow,
        data_status=data_status,
        last_updated_label=last_updated_label,
    )
    offline_res["question_truncated"] = was_truncated

    ollama_up, model_name, _ = fast_ollama_probe(timeout_sec=0.5)
    if ollama_up:
        city_name = offline_res["city"]
        aqi_val = offline_res["aqi"]
        cat_name = offline_res["category"]
        pm25_val = offline_res["pm25"]
        safest = offline_res["safest_window"]
        status_note = (
            "Data source is LIVE TimescaleDB."
            if data_status == "live"
            else f"Data source is {last_updated_label} (NOT live)."
        )
        live_ctx = (
            f"City: {city_name}, CPCB AQI: {aqi_val} ({cat_name}), "
            f"PM2.5: {pm25_val} ug/m3, Safest 2-Hour Window: {safest}, "
            f"Target Audience: {resolved_persona}. {status_note}"
        )
        if clean_q:
            prompt_q = (
                f"Citizen group: {resolved_persona}. City: {city_name} (CPCB AQI {aqi_val}, {cat_name}, "
                f"PM2.5 {pm25_val} ug/m3, safest 2-hour window {safest}). {status_note} "
                f"User question: \"{clean_q}\". "
                f"Start with a clear YES / CAUTION / NO / STAY INDOORS or exact best-window verdict and give 2 short practical tips for {resolved_persona} in {city_name}."
            )
        else:
            prompt_q = (
                f"Give concise CPCB air quality health and outdoor safety advice for {resolved_persona} "
                f"in {city_name} (AQI {aqi_val}, {cat_name}, safest window {safest}). {status_note}"
            )

        def _call_rag():
            return rag_ask_health_advisor(
                question=prompt_q,
                live_aqi_context=live_ctx,
                model=model_name,
                current_aqi=float(aqi_val),
                city=city_name,
            )

        pool = ThreadPoolExecutor(max_workers=1)
        try:
            fut = pool.submit(_call_rag)
            rag_res = fut.result(timeout=15.0)
            ans = (rag_res or {}).get("answer", "")
            ans_low = ans.lower()
            is_child_mismatch = (
                "child" in resolved_persona.lower()
                and not mentions_asthma
                and ("inhaler" in ans_low or "asthma" in ans_low)
            )
            is_wrong_city = (
                city_name.lower() != "delhi"
                and "delhi" in ans_low
                and city_name.lower() not in ans_low
            )
            if rag_res and rag_res.get("llm_called") and ans and not is_child_mismatch and not is_wrong_city:
                if data_status != "live" and "offline" not in ans_low and "cached" not in ans_low and "stale" not in ans_low:
                    prefix = (
                        f"Note: Live database is currently offline, so I cannot confirm real-time conditions right now. "
                        f"Showing our latest cached AirSense snapshot for {city_name}:\n\n"
                        if data_status == "offline"
                        else f"Note: Live database data is stale ({last_updated_label}). Showing latest synced snapshot for {city_name}:\n\n"
                    )
                    ans = prefix + ans
                offline_res["advisory"] = ans
                offline_res["engine"] = f"Local Ollama RAG ({rag_res.get('model_used', model_name)})"
        except (FuturesTimeoutError, Exception):
            pass
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    activity = record_mobile_activity(
        city=offline_res["city"],
        persona=resolved_persona,
        engine=offline_res["engine"],
    )
    offline_res["recorded_at"] = activity.get("time_ist")
    return offline_res


def _render_mobile_html(session_token: str) -> str:
    bundle = load_experience_lab_bundle_uncached()
    cities_map = bundle.get("cities", {})
    data_status = str(bundle.get("data_status") or "offline")
    last_updated_label = str(bundle.get("last_updated_label") or "Offline Demo Snapshot")
    pill_label = "Live TimescaleDB" if data_status == "live" else last_updated_label

    city_cards: dict[str, dict[str, Any]] = {}
    for slug, rec in cities_map.items():
        aqi_val = int(round(float(rec.get("cpcb_aqi") or rec.get("aqi") or 100)))
        cat_name, cat_color = get_cpcb_category(aqi_val)
        pm25_val = round(float(rec.get("pm25") or 45.0), 1)
        safest = (rec.get("safest_window") or {}).get("label", "2:00 PM – 4:00 PM IST")
        city_cards[slug] = {
            "slug": slug,
            "name": rec.get("city_display_name") or slug.title(),
            "aqi": aqi_val,
            "category": cat_name,
            "color": cat_color,
            "pm25": pm25_val,
            "cigs": round(pm25_val / 22.0, 1),
            "safest": safest,
        }

    cities_json = json.dumps(city_cards)
    token_json = json.dumps(session_token)
    ordered_slugs = sorted(city_cards.keys(), key=lambda s: city_cards[s]["name"])
    default_slug = "delhi" if "delhi" in city_cards else (ordered_slugs[0] if ordered_slugs else "delhi")
    options_html = "\n".join(
        f'<option value="{s}" {"selected" if s == default_slug else ""}>{city_cards[s]["name"]} (AQI {city_cards[s]["aqi"]})</option>'
        for s in ordered_slugs
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
<title>AirSense Citizen Companion</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    min-height: 100vh;
    background: radial-gradient(circle at 20% 0%, #0F172A 0%, #060911 65%, #030509 100%);
    color: #F8FAFC;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    padding: 16px 14px 28px 14px;
  }}
  .app {{
    max-width: 440px;
    margin: 0 auto;
    display: flex;
    flex-direction: column;
    gap: 13px;
  }}
  .topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 14px;
    border-radius: 14px;
    background: rgba(15, 23, 42, 0.90);
    border: 1px solid rgba(56, 189, 248, 0.25);
  }}
  .brand {{
    font-size: 16px;
    font-weight: 800;
    letter-spacing: 0.02em;
  }}
  .brand span {{ color: #38BDF8; }}
  .live-pill {{
    font-size: 10.5px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 999px;
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid rgba(52, 211, 153, 0.45);
    color: #34D399;
  }}
  .card {{
    background: rgba(15, 23, 42, 0.86);
    border: 1px solid rgba(148, 163, 184, 0.20);
    border-radius: 14px;
    padding: 13px 14px;
  }}
  label {{
    display: block;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94A3B8;
    margin-bottom: 6px;
  }}
  select, input[type="text"] {{
    width: 100%;
    padding: 11px 12px;
    border-radius: 10px;
    background: #070B14;
    border: 1px solid rgba(56, 189, 248, 0.32);
    color: #F8FAFC;
    font-size: 14px;
    font-weight: 600;
    outline: none;
  }}
  .aqi-banner {{
    margin-top: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 12px;
    border-radius: 12px;
    background: rgba(7, 11, 20, 0.85);
    border: 1px solid rgba(148, 163, 184, 0.22);
  }}
  .aqi-badge {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 18px;
    font-weight: 800;
  }}
  .aqi-dot {{
    width: 12px;
    height: 12px;
    border-radius: 50%;
  }}
  .aqi-meta {{
    text-align: right;
    font-size: 11.5px;
    color: #CBD5E1;
    line-height: 1.35;
  }}
  .persona-grid {{
    display: grid;
    grid-template-columns: 1fr;
    gap: 9px;
  }}
  .persona-btn {{
    width: 100%;
    text-align: left;
    padding: 13px 14px;
    border-radius: 13px;
    border: 1px solid rgba(56, 189, 248, 0.28);
    background: linear-gradient(135deg, rgba(15, 23, 42, 0.95), rgba(14, 30, 56, 0.92));
    color: #F8FAFC;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: space-between;
    transition: transform 0.12s ease, border-color 0.15s ease;
  }}
  .persona-btn:active {{ transform: scale(0.985); }}
  .persona-btn.active {{
    border-color: #38BDF8;
    background: linear-gradient(135deg, #0369A1, #1D4ED8);
    box-shadow: 0 0 18px rgba(56, 189, 248, 0.35);
  }}
  .p-title {{ font-size: 14.5px; font-weight: 800; }}
  .p-sub {{ font-size: 11px; color: #CBD5E1; margin-top: 2px; }}
  .ask-row {{
    display: flex;
    gap: 8px;
    margin-top: 4px;
  }}
  .ask-btn {{
    padding: 11px 14px;
    border-radius: 10px;
    border: none;
    background: linear-gradient(135deg, #0284C7, #2563EB);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 12.5px;
    white-space: nowrap;
    cursor: pointer;
  }}
  .advisory-card {{
    display: none;
    border-radius: 14px;
    padding: 14px;
    background: linear-gradient(145deg, rgba(6, 78, 59, 0.42), rgba(15, 23, 42, 0.95));
    border: 1px solid rgba(52, 211, 153, 0.48);
  }}
  .advisory-card.visible {{ display: block; }}
  .adv-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
    gap: 8px;
  }}
  .adv-title {{
    font-size: 12px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #6EE7B7;
  }}
  .adv-engine {{
    font-size: 10px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 999px;
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(52, 211, 153, 0.45);
    color: #A7F3D0;
  }}
  .adv-body {{
    font-size: 13.5px;
    line-height: 1.5;
    color: #F1F5F9;
  }}
  .adv-win {{
    margin-top: 10px;
    padding: 8px 10px;
    border-radius: 10px;
    background: rgba(4, 120, 87, 0.35);
    border: 1px solid rgba(52, 211, 153, 0.4);
    font-size: 12px;
    font-weight: 700;
    color: #ECFDF5;
  }}
</style>
</head>
<body>
<div class="app">
  <div class="topbar">
    <div class="brand">Air<span>Sense</span> Mobile</div>
    <div class="live-pill">{pill_label}</div>
  </div>

  <div class="card">
    <label for="city-select">Select Monitored City</label>
    <select id="city-select">{options_html}</select>
    <div class="aqi-banner">
      <div class="aqi-badge">
        <span class="aqi-dot" id="m-aqi-dot"></span>
        <span id="m-aqi-val"></span>
      </div>
      <div class="aqi-meta" id="m-aqi-meta"></div>
    </div>
  </div>

  <div class="card">
    <label>1-Tap Citizen Persona Advisory</label>
    <div class="persona-grid">
      <button type="button" class="persona-btn" data-persona="Two-Wheeler Commuter">
        <div>
          <div class="p-title">🏍️ Two-Wheeler Commuter</div>
          <div class="p-sub">Helmet visor, N95 seal &amp; corridor timing</div>
        </div>
        <span>›</span>
      </button>
      <button type="button" class="persona-btn" data-persona="Asthma / Sensitive">
        <div>
          <div class="p-title">🫁 Asthma / Sensitive</div>
          <div class="p-sub">Inhaler readiness, HEPA &amp; exertion limits</div>
        </div>
        <span>›</span>
      </button>
      <button type="button" class="persona-btn" data-persona="Senior Citizen">
        <div>
          <div class="p-title">👴 Senior Citizen</div>
          <div class="p-sub">Safe walk window &amp; cardiovascular alert</div>
        </div>
        <span>›</span>
      </button>
      <button type="button" class="persona-btn" data-persona="Child / Kids Safety">
        <div>
          <div class="p-title">🧒 Child / Kids</div>
          <div class="p-sub">School travel, outdoor play &amp; child N95 safety</div>
        </div>
        <span>›</span>
      </button>
    </div>
  </div>

  <div class="card">
    <label for="custom-q">Ask Specific Health Question (Optional)</label>
    <div class="ask-row">
      <input type="text" id="custom-q" maxlength="250" placeholder="e.g. Best time outside tomorrow in Pune?" />
      <button type="button" class="ask-btn" id="btn-ask">Get CPCB Advice</button>
    </div>
  </div>

  <div class="advisory-card" id="advisory-card">
    <div class="adv-head">
      <span class="adv-title" id="adv-persona-title">CPCB Advisory</span>
      <span class="adv-engine" id="adv-engine-tag">CPCB Offline Rule Engine</span>
    </div>
    <div class="adv-body" id="adv-body"></div>
    <div class="adv-win" id="adv-win"></div>
  </div>
</div>

<script>
(function() {{
  const CITIES = {cities_json};
  const SESSION_TOKEN = {token_json};
  const sel = document.getElementById("city-select");
  const dot = document.getElementById("m-aqi-dot");
  const valEl = document.getElementById("m-aqi-val");
  const metaEl = document.getElementById("m-aqi-meta");
  const advCard = document.getElementById("advisory-card");
  const advTitle = document.getElementById("adv-persona-title");
  const advEngine = document.getElementById("adv-engine-tag");
  const advBody = document.getElementById("adv-body");
  const advWin = document.getElementById("adv-win");
  const customInput = document.getElementById("custom-q");
  let activePersona = "Asthma / Sensitive";

  function renderCityBanner() {{
    const c = CITIES[sel.value] || Object.values(CITIES)[0];
    if (!c) return;
    dot.style.background = c.color;
    dot.style.boxShadow = "0 0 10px " + c.color;
    valEl.textContent = c.aqi + " · " + c.category;
    metaEl.innerHTML = "PM2.5: <b>" + c.pm25 + " µg/m³</b><br>" + c.cigs + " Cigarettes/Day Eq.";
  }}

  async function requestAdvice(personaName, customQ) {{
    activePersona = personaName;
    advCard.classList.add("visible");
    advTitle.textContent = personaName;
    advEngine.textContent = "Checking CPCB...";
    advBody.textContent = "Generating personalized advisory...";
    advWin.textContent = "";

    try {{
      const resp = await fetch("/api/advise", {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "X-AirSense-Token": SESSION_TOKEN
        }},
        body: JSON.stringify({{
          city: sel.value,
          persona: personaName,
          question: customQ || "",
          token: SESSION_TOKEN
        }})
      }});
      if (!resp.ok) {{
        throw new Error("HTTP " + resp.status);
      }}
      const data = await resp.json();
      if (data.city_slug && CITIES[data.city_slug]) {{
        sel.value = data.city_slug;
        renderCityBanner();
      }}
      if (data.persona) {{
        activePersona = data.persona;
        document.querySelectorAll(".persona-btn").forEach((b) => {{
          if (b.getAttribute("data-persona") === data.persona) b.classList.add("active");
          else b.classList.remove("active");
        }});
      }}
      advTitle.textContent = (data.persona || personaName) + " · " + (data.city || "");
      advEngine.textContent = data.engine || "CPCB Offline Rule Engine";
      advBody.textContent = data.advisory || "";
      advWin.textContent = "🌿 Safest 2-Hour Window: " + (data.safest_window || "Today 2:00 PM – 4:00 PM");
    }} catch (err) {{
      advEngine.textContent = "Connection Error";
      advBody.textContent = "Unable to reach local AirSense companion API.";
    }}
  }}

  sel.addEventListener("change", renderCityBanner);
  renderCityBanner();

  document.querySelectorAll(".persona-btn").forEach((btn) => {{
    btn.addEventListener("click", () => {{
      document.querySelectorAll(".persona-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      requestAdvice(btn.getAttribute("data-persona"), customInput.value);
    }});
  }});

  document.getElementById("btn-ask").addEventListener("click", () => {{
    requestAdvice(activePersona, customInput.value);
  }});
}})();
</script>
</body>
</html>
"""


try:
    from pydantic import BaseModel as _PydanticBaseModel
except ImportError:  # pragma: no cover
    _PydanticBaseModel = object  # type: ignore


class AdviseRequest(_PydanticBaseModel):
    city: str = "delhi"
    persona: str = "Asthma / Sensitive"
    question: str = ""
    token: str = ""


def create_app():
    """Build FastAPI application (or fallback ThreadingHTTPServer runner)."""
    from fastapi import FastAPI, Header, Query, Request
    from fastapi.responses import HTMLResponse, JSONResponse

    app = FastAPI(title="AirSense Mobile Companion", version="1.0.0")

    @app.get("/", response_class=HTMLResponse)
    def home(token: str | None = Query(default=None)):
        if not _is_valid_token(token):
            return HTMLResponse(content=_render_locked_html(), status_code=401)
        return HTMLResponse(content=_render_mobile_html(token or _STARTUP_TOKEN))

    @app.post("/api/advise")
    def advise(
        req: AdviseRequest,
        request: Request,
        x_airsense_token: str | None = Header(default=None),
        token: str | None = Query(default=None),
    ):
        supplied = x_airsense_token or token or req.token
        if not _is_valid_token(supplied):
            return JSONResponse(
                content={"detail": "🔒 Access Locked — Please scan the live AirSense QR code."},
                status_code=401,
            )
        client_ip = request.client.host if request.client else "unknown"
        if not _check_rate_limit(client_ip):
            return JSONResponse(
                content={"detail": "Rate limit exceeded (max 20 requests/min). Please wait."},
                status_code=429,
            )
        return JSONResponse(content=_compute_advisory_payload(req.city, req.persona, req.question))

    @app.get("/api/health")
    def health():
        ollama_up, model_name, _ = fast_ollama_probe(timeout_sec=0.4)
        return {
            "status": "ok",
            "ollama_running": ollama_up,
            "ollama_model": model_name,
        }

    @app.get("/api/recent")
    def recent(
        x_airsense_token: str | None = Header(default=None),
        token: str | None = Query(default=None),
    ):
        if not _is_valid_token(x_airsense_token or token):
            return JSONResponse(
                content={"detail": "🔒 Access Locked — Please scan the live AirSense QR code."},
                status_code=401,
            )
        return JSONResponse(content=read_mobile_activity() or {"status": "idle"})

    return app


def run_server(host: str = "0.0.0.0", port: int = 8000) -> None:
    """Run FastAPI with Uvicorn, falling back to ThreadingHTTPServer if unavailable."""
    try:
        import uvicorn

        app = create_app()
        uvicorn.run(app, host=host, port=port, log_level="warning")
    except ImportError:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.parse import parse_qs, urlparse

        class FallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                parsed = urlparse(self.path)
                qs = parse_qs(parsed.query)
                q_tok = (qs.get("token") or [None])[0]
                hdr_tok = self.headers.get("X-AirSense-Token")

                if parsed.path == "/":
                    if not _is_valid_token(q_tok):
                        body = _render_locked_html().encode("utf-8")
                        self.send_response(401)
                    else:
                        body = _render_mobile_html(q_tok or _STARTUP_TOKEN).encode("utf-8")
                        self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body)
                elif parsed.path == "/api/health":
                    body = json.dumps({"status": "ok", "server": "stdlib"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                elif parsed.path == "/api/recent":
                    if not _is_valid_token(hdr_tok or q_tok):
                        body = json.dumps({"detail": "🔒 Access Locked — Please scan the live AirSense QR code."}).encode("utf-8")
                        self.send_response(401)
                    else:
                        body = json.dumps(read_mobile_activity() or {"status": "idle"}).encode("utf-8")
                        self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(404)

            def do_POST(self):  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path == "/api/advise":
                    qs = parse_qs(parsed.query)
                    q_tok = (qs.get("token") or [None])[0]
                    hdr_tok = self.headers.get("X-AirSense-Token")
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                    req = json.loads(raw)
                    if not _is_valid_token(hdr_tok or q_tok or req.get("token")):
                        body = json.dumps({"detail": "🔒 Access Locked — Please scan the live AirSense QR code."}).encode("utf-8")
                        self.send_response(401)
                    elif not _check_rate_limit(self.client_address[0]):
                        body = json.dumps({"detail": "Rate limit exceeded (max 20 requests/min)."}).encode("utf-8")
                        self.send_response(429)
                    else:
                        res = _compute_advisory_payload(
                            req.get("city", "delhi"),
                            req.get("persona", "Asthma / Sensitive"),
                            req.get("question", ""),
                        )
                        body = json.dumps(res).encode("utf-8")
                        self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(404)

        httpd = ThreadingHTTPServer((host, port), FallbackHandler)
        httpd.serve_forever()


if __name__ == "__main__":
    run_server()
