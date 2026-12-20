"""
Capture 7 clean headless Playwright screenshots of the live AirSense Dashboard
and Experience Lab into airsense/report_assets/figures/.
Stops local Streamlit (8501) and Mobile Companion (8000) servers immediately after.
"""

from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps
from playwright.sync_api import sync_playwright

AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
if str(AIRSENSE_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRSENSE_ROOT))

from scripts.launcher import ensure_kafka, ensure_ollama, ensure_timescaledb, kill_listeners_on_ports

FIG_DIR = AIRSENSE_ROOT / "report_assets" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

STREAMLIT_SHIM = (
    "import torch  # noqa: F401 — load c10.dll before lightgbm/numpy\n"
    "import sys, pandas as pd\n"
    "from sqlalchemy import text\n"
    "from sqlalchemy.engine import Connection, Engine\n"
    "_orig = pd.read_sql\n"
    "def _compat(sql, con, *a, **kw):\n"
    "    if isinstance(con, (Connection, Engine)):\n"
    "        params = kw.get('params') or {}\n"
    "        stmt = text(sql) if isinstance(sql, str) else sql\n"
    "        if isinstance(con, Engine):\n"
    "            with con.connect() as c:\n"
    "                r = c.execute(stmt, params)\n"
    "                return pd.DataFrame(r.fetchall(), columns=list(r.keys()))\n"
    "        r = con.execute(stmt, params)\n"
    "        return pd.DataFrame(r.fetchall(), columns=list(r.keys()))\n"
    "    return _orig(sql, con, *a, **kw)\n"
    "pd.read_sql = _compat\n"
    "import dashboard.app  # noqa: F401\n"
    "from rag.health_advisor import _get_chroma_collection\n"
    "_get_chroma_collection()\n"
    "from streamlit.web import cli as stcli\n"
    "sys.argv = [\n"
    "    'streamlit', 'run', 'dashboard/app.py',\n"
    "    '--server.headless', 'true',\n"
    "    '--server.port', '8501',\n"
    "    '--server.fileWatcherType', 'none',\n"
    "    '--browser.gatherUsageStats', 'false',\n"
    "]\n"
    "raise SystemExit(stcli.main())\n"
)


def is_port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.6):
            return True
    except OSError:
        return False


def wait_port(port: int, timeout_s: float = 55.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if is_port_open(port):
            return True
        time.sleep(0.4)
    return False


def wait_streamlit_idle(page, extra_s: float = 2.0) -> None:
    page.wait_for_timeout(800)
    try:
        page.wait_for_function(
            "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')",
            timeout=35000,
        )
    except Exception:
        pass
    page.wait_for_timeout(int(extra_s * 1000))


def hide_chrome(page) -> None:
    page.add_style_tag(
        content="""
        ::-webkit-scrollbar { display: none !important; width: 0 !important; height: 0 !important; }
        header[data-testid="stHeader"] { visibility: hidden !important; height: 0 !important; }
        [data-testid="stToolbar"] { display: none !important; }
        .stDeployButton { display: none !important; }
        """
    )


def scroll_main(page, y_px: int) -> None:
    page.evaluate(
        f"""() => {{
            const c = document.querySelector('[data-testid="stMain"]')
                   || document.querySelector('[data-testid="stAppViewContainer"]')
                   || document.querySelector('section.main');
            if (c) c.scrollTop = {y_px};
            window.scrollTo(0, {y_px});
        }}"""
    )
    page.wait_for_timeout(500)


def frame_png(path: Path) -> None:
    im = Image.open(path).convert("RGB")
    framed = ImageOps.expand(im, border=4, fill="#CBD5E1")
    framed.save(path, dpi=(300, 300))


def make_vertical_stack(top_path: Path, bot_path: Path, out_path: Path) -> None:
    """Stack two full-width captures vertically so every city label and QR code prints sharp."""
    im1 = Image.open(top_path).convert("RGB")
    im2 = Image.open(bot_path).convert("RGB")
    target_w = 1520
    r1 = im1.resize((target_w, int(im1.height * (target_w / im1.width))), Image.Resampling.LANCZOS)
    r2 = im2.resize((target_w, int(im2.height * (target_w / im2.width))), Image.Resampling.LANCZOS)
    b1 = ImageOps.expand(r1, border=3, fill="#94A3B8")
    b2 = ImageOps.expand(r2, border=3, fill="#94A3B8")

    pad = 22
    hdr_h = 36
    canvas_w = b1.width + 2 * pad
    canvas_h = pad + hdr_h + b1.height + 24 + hdr_h + b2.height + pad

    canvas = Image.new("RGB", (canvas_w, canvas_h), "white")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arialbd.ttf", 22)
    except Exception:
        font = ImageFont.load_default()

    draw.text((pad, pad), "Panel A: 100% Offline 3D India Hologram & Diwali Crisis Replay", fill="#1F3864", font=font)
    canvas.paste(b1, (pad, pad + hdr_h))

    y2 = pad + hdr_h + b1.height + 24
    draw.text((pad, y2), "Panel B: Offline WAV TV Broadcast Bulletin & Token-Locked Phone QR", fill="#1F3864", font=font)
    canvas.paste(b2, (pad, y2 + hdr_h))

    final = ImageOps.expand(canvas, border=4, fill="#CBD5E1")
    final.save(out_path, dpi=(300, 300))


def warmup_ollama() -> None:
    try:
        requests.post(
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": "llama3.2:3b",
                "prompt": "Reply OK.",
                "stream": False,
                "keep_alive": "10m",
                "options": {"num_predict": 4, "num_ctx": 1024},
            },
            timeout=90,
        )
        print("OLLAMA_WARMED_UP")
    except Exception as exc:
        print("OLLAMA_WARMUP_WARN:", exc)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="Comma-separated IDs (e.g. 6_3,7_2,7_4)")
    args = parser.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    want = lambda k: (not only) or (k in only)

    if not ensure_timescaledb():
        raise RuntimeError("TimescaleDB must be running")
    ensure_ollama()
    warmup_ollama()
    ensure_kafka()

    if want("7_5"):
        import json as _json
        from datetime import datetime as _dt, timezone as _tz
        hb_path = AIRSENSE_ROOT / "logs" / "heartbeat.json"
        need_fetch = True
        if hb_path.exists():
            try:
                hb = _json.loads(hb_path.read_text(encoding="utf-8"))
                ts = hb.get("last_success") or hb.get("timestamp_utc") or ""
                if ts:
                    age_m = (_dt.now(_tz.utc) - _dt.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds() / 60.0
                    if 0 <= age_m < 30:
                        need_fetch = False
                        print(f"Heartbeat already fresh ({age_m:.1f}m ago); skipping fetch_aqi.py.")
            except Exception:
                pass
        if need_fetch:
            print("Running live fetch_aqi.py batch to update Ingestion Daemon heartbeat...")
            fetch_res = subprocess.run(
                [sys.executable, str(AIRSENSE_ROOT / "ingestion" / "fetch_aqi.py")],
                cwd=str(AIRSENSE_ROOT),
                capture_output=True,
                text=True,
                timeout=150,
            )
            print("FETCH_AQI_EXIT:", fetch_res.returncode)
            if fetch_res.returncode != 0:
                print("FETCH_AQI_ERR:", fetch_res.stderr[-500:])

    started_procs: list[subprocess.Popen[bytes]] = []
    tmp_files: list[Path] = []
    st_log_path = FIG_DIR / "_tmp_st_capture.log"
    tmp_files.append(st_log_path)
    kill_listeners_on_ports([8000, 8501])

    try:
        if want("7_10") or want("7_11"):
            started_procs.append(
                subprocess.Popen(
                    [sys.executable, str(AIRSENSE_ROOT / "mobile_companion" / "server.py")],
                    cwd=str(AIRSENSE_ROOT),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            wait_port(8000, 15)

        st_log_f = open(st_log_path, "w", encoding="utf-8", errors="replace")
        st_proc = subprocess.Popen(
            [sys.executable, "-c", STREAMLIT_SHIM],
            cwd=str(AIRSENSE_ROOT),
            stdout=st_log_f,
            stderr=subprocess.STDOUT,
        )
        started_procs.append(st_proc)
        if not wait_port(8501, 90):
            st_log_f.flush()
            st_txt = st_log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
            raise RuntimeError(f"Streamlit failed to start on port 8501. Log:\n{st_txt}")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 1220}, device_scale_factor=2)
            page = ctx.new_page()

            page.goto("http://127.0.0.1:8501", wait_until="domcontentloaded", timeout=45000)
            page.get_by_text("India Air Quality Map", exact=False).first.wait_for(state="visible", timeout=35000)

            if want("6_1"):
                wait_streamlit_idle(page, 3.0)
                hide_chrome(page)
                scroll_main(page, 180)
                p61 = FIG_DIR / "fig_6_1_live_telemetry.png"
                page.screenshot(path=str(p61))
                frame_png(p61)
                print("CAPTURED:", p61)

            if want("6_2"):
                page.set_viewport_size({"width": 1440, "height": 900})
                page.get_by_text("India Air Quality Map", exact=False).first.click()
                wait_streamlit_idle(page, 5.0)
                hide_chrome(page)
                scroll_main(page, 120)
                p62 = FIG_DIR / "fig_6_2_india_map.png"
                page.screenshot(path=str(p62))
                frame_png(p62)
                print("CAPTURED:", p62)

            if want("6_3"):
                page.set_viewport_size({"width": 1440, "height": 1020})
                page.get_by_text("Business Intelligence & Analytics", exact=False).first.click()
                wait_streamlit_idle(page, 4.0)
                hide_chrome(page)
                # Scroll directly to Urban Air Quality League + Smoke vs Dust charts
                page.evaluate(
                    """() => {
                        const els = Array.from(document.querySelectorAll('.js-plotly-plot'));
                        if (els.length >= 2) {
                            els[1].scrollIntoView({block: 'start'});
                        }
                    }"""
                )
                page.wait_for_timeout(800)
                # Nudge up slightly to include section heading above the two bar charts
                page.evaluate(
                    """() => {
                        const c = document.querySelector('[data-testid="stMain"]') || document.querySelector('section.main');
                        if (c) c.scrollTop = Math.max(0, c.scrollTop - 85);
                    }"""
                )
                page.wait_for_timeout(500)
                p63 = FIG_DIR / "fig_6_3_bi_analytics.png"
                page.screenshot(path=str(p63))
                frame_png(p63)
                print("CAPTURED:", p63)

            if want("7_2"):
                page.set_viewport_size({"width": 1680, "height": 960})
                page.get_by_text("48-Hour AQI Forecast", exact=False).first.click()
                wait_streamlit_idle(page, 4.0)
                hide_chrome(page)
                # Adjust Plotly DOM margins/legend slightly so legend never touches title or Current annotation
                diag = page.evaluate(
                    """() => {
                        const out = [];
                        const plots = Array.from(document.querySelectorAll('.js-plotly-plot'));
                        for (const fc of plots) {
                            const txt = fc.textContent || '';
                            if (!txt.includes('48-Hour') && plots.length > 1) continue;

                            const svgs = Array.from(fc.querySelectorAll('svg.main-svg'));
                            const svg0 = svgs[0];
                            if (!svg0) continue;
                            const curH = parseFloat(svg0.getAttribute('height') || svg0.getBoundingClientRect().height || 450);
                            const curW = parseFloat(svg0.getAttribute('width') || svg0.getBoundingClientRect().width || 1200);
                            const extraH = 48;
                            const newH = curH + extraH;

                            // Expand plot container & all overlay main-svg viewBoxes/heights
                            for (const el of [fc, fc.closest('[data-testid="stPlotlyChart"]'), fc.querySelector('.plot-container'), fc.querySelector('.svg-container')]) {
                                if (el) {
                                    el.style.height = newH + 'px';
                                    el.style.minHeight = newH + 'px';
                                }
                            }
                            for (const s of svgs) {
                                const sh = parseFloat(s.getAttribute('height') || curH);
                                const sw = parseFloat(s.getAttribute('width') || curW);
                                if (Math.abs(sh - curH) < 5) {
                                    s.setAttribute('height', String(newH));
                                    s.style.height = newH + 'px';
                                    if (s.getAttribute('viewBox')) {
                                        s.setAttribute('viewBox', `0 0 ${sw} ${newH}`);
                                    }
                                }
                            }

                            // Keep title high and clear
                            const titleEl = fc.querySelector('text.gtitle');
                            if (titleEl) {
                                const ty = parseFloat(titleEl.getAttribute('y') || '28');
                                if (ty > 24) titleEl.setAttribute('y', '22');
                            }

                            // Move "Current (...)" vertical-line annotation cleanly below the 200 line inside plot box
                            const parseTranslate = (s) => {
                                const idx = (s || '').indexOf('translate(');
                                if (idx < 0) return null;
                                const sub = s.slice(idx + 10);
                                const end = sub.indexOf(')');
                                if (end < 0) return null;
                                const parts = sub.slice(0, end).split(/[\s,]+/).filter(Boolean);
                                return parts.length >= 2 ? [parseFloat(parts[0]), parseFloat(parts[1])] : null;
                            };
                            const plotDrag = fc.querySelector('rect.nsewdrag');
                            const plotRect = plotDrag ? plotDrag.getBoundingClientRect() : null;
                            for (const ann of fc.querySelectorAll('g.annotation')) {
                                const aRect = ann.getBoundingClientRect();
                                const curTr = ann.getAttribute('transform') || '';
                                if (plotRect && aRect.top < plotRect.top + 24) {
                                    const dy = Math.round((plotRect.top + 22) - aRect.top);
                                    const xy = parseTranslate(curTr);
                                    if (xy) {
                                        ann.setAttribute('transform', `translate(${xy[0] - 8}, ${xy[1] + dy})`);
                                    } else {
                                        ann.setAttribute('transform', `${curTr} translate(-8, ${dy})`.trim());
                                    }
                                }
                            }

                            // Unclip legend scrollbox & space legend traces cleanly below x-axis
                            const leg = fc.querySelector('g.legend');
                            if (leg) {
                                const scrollBox = leg.querySelector('g.scrollbox');
                                if (scrollBox) scrollBox.removeAttribute('clip-path');
                                const legTraces = Array.from(leg.querySelectorAll('g.traces'));
                                for (let i = 1; i < legTraces.length; i++) {
                                    const xy = parseTranslate(legTraces[i].getAttribute('transform'));
                                    if (xy) {
                                        legTraces[i].setAttribute('transform', `translate(${(xy[0] + i * 10).toFixed(1)}, ${xy[1]})`);
                                    }
                                }
                                const bg = leg.querySelector('rect.bg');
                                if (bg) {
                                    const bw = parseFloat(bg.getAttribute('width') || '0');
                                    if (bw > 0) bg.setAttribute('width', String(bw + 48));
                                }
                                const legSvg = leg.ownerSVGElement || svg0;
                                const legSvgRect = legSvg.getBoundingClientRect();
                                const legBox = leg.getBBox();
                                const targetX = Math.max(20, (curW - legBox.width) / 2);
                                const xTitle = fc.querySelector('g.g-xtitle');
                                const bottomAnchor = xTitle
                                    ? (xTitle.getBoundingClientRect().bottom - legSvgRect.top) + 10
                                    : (plotRect ? (plotRect.bottom - legSvgRect.top) + 46 : curH + 4);
                                const targetY = Math.min(newH - legBox.height - 6, bottomAnchor);
                                leg.setAttribute('transform', `translate(${targetX.toFixed(1)}, ${targetY.toFixed(1)})`);
                            }

                            const rTitle = titleEl ? titleEl.getBoundingClientRect() : null;
                            const rLeg = leg ? leg.getBoundingClientRect() : null;
                            out.push({
                                title: titleEl ? titleEl.textContent : '',
                                titleRect: rTitle ? [Math.round(rTitle.top), Math.round(rTitle.bottom)] : null,
                                legendRect: rLeg ? [Math.round(rLeg.top), Math.round(rLeg.bottom)] : null,
                                plotTop: plotRect ? Math.round(plotRect.top) : null
                            });
                        }
                        return out;
                    }"""
                )
                print("7_2_LAYOUT_DIAG:", diag)
                page.wait_for_timeout(600)
                scroll_main(page, 420)
                p72 = FIG_DIR / "fig_7_2_forecast_48h.png"
                page.screenshot(path=str(p72))
                frame_png(p72)
                print("CAPTURED:", p72)

            if want("7_4"):
                page.set_viewport_size({"width": 1440, "height": 960})
                page.get_by_text("AI Health Advisor", exact=False).first.click()
                wait_streamlit_idle(page, 2.5)
                hide_chrome(page)

                prompts = [
                    "Should an asthma patient walk outdoors in Ahmedabad today? Answer in 2 brief bullets, under 65 words total.",
                    "Asthma outdoor walk safety in Ahmedabad today: give one short summary paragraph only (under 55 words).",
                ]
                body_txt = ""
                for idx_p, q_txt in enumerate(prompts):
                    if idx_p > 0:
                        clr = page.get_by_text("Clear Chat", exact=False).first
                        if clr.is_visible():
                            clr.click()
                            wait_streamlit_idle(page, 1.5)
                    chat_box = page.locator('[data-testid="stChatInputTextArea"]').first
                    chat_box.wait_for(state="visible", timeout=20000)
                    chat_box.fill(q_txt)
                    chat_box.press("Enter")
                    page.get_by_text("reference chunks", exact=False).first.wait_for(state="visible", timeout=50000)
                    wait_streamlit_idle(page, 2.5)
                    body_txt = page.locator('[data-testid="stMainBlockContainer"]').inner_text()
                    pre_disc = body_txt.split("Medical Disclaimer:")[0].strip() if "Medical Disclaimer:" in body_txt else ""
                    cleaned = pre_disc.rstrip("⚠️ \n\t")
                    print(f"RAG_TRY_{idx_p + 1}_ENDS_WITH:", repr(cleaned[-45:]))
                    if cleaned.endswith((".", "!")) and not cleaned.endswith("..."):
                        break

                # Scroll "Conversation" heading cleanly to the top so the entire Q&A + disclaimer + citations fit unclipped
                page.evaluate(
                    """() => {
                        const els = Array.from(document.querySelectorAll('h1,h2,h3,div,p,span'));
                        const conv = els.find(e => e.textContent && e.textContent.trim().endsWith('Conversation'));
                        if (conv) conv.scrollIntoView({ behavior: 'instant', block: 'start' });
                    }"""
                )
                page.wait_for_timeout(500)
                p74 = FIG_DIR / "fig_7_4_ai_advisor.png"
                page.screenshot(path=str(p74))
                frame_png(p74)
                print(
                    "RAG_VERIFY:",
                    "AHMEDABAD=" + str("Ahmedabad" in body_txt),
                    "NO_STATIC=" + str("static_cpcb_fallback" not in body_txt),
                    "HAS_LLAMA=" + str("llama3.2:3b" in body_txt or "ChromaDB" in body_txt),
                    "NO_RAW_HASH=" + str("###" not in body_txt),
                )
                print("CAPTURED:", p74)

            if want("7_5"):
                page.set_viewport_size({"width": 1440, "height": 900})
                page.get_by_text("Pipeline Health", exact=False).first.click()
                wait_streamlit_idle(page, 3.5)
                hide_chrome(page)
                scroll_main(page, 140)
                body_txt = page.locator('[data-testid="stMainBlockContainer"]').inner_text()
                print(
                    "HEALTH_VERIFY:",
                    "ALL_OK=" + str("All systems operational" in body_txt),
                    "NO_OFFLINE=" + str("Offline" not in body_txt),
                    "NO_DEGRADED=" + str("Degraded" not in body_txt),
                )
                p75 = FIG_DIR / "fig_7_5_pipeline_health.png"
                page.screenshot(path=str(p75))
                frame_png(p75)
                print("CAPTURED:", p75)

            if want("7_10") or want("7_11"):
                page.set_viewport_size({"width": 1440, "height": 1100})
                page.goto("http://127.0.0.1:8501/Experience_Lab", wait_until="domcontentloaded", timeout=45000)
                page.get_by_text("3D India Hologram", exact=False).first.wait_for(state="visible", timeout=35000)
                wait_streamlit_idle(page, 3.5)
                hide_chrome(page)
                try:
                    col_btn = page.locator('[data-testid="stSidebarCollapseButton"] button').first
                    if col_btn.is_visible():
                        col_btn.click()
                        page.wait_for_timeout(600)
                except Exception:
                    pass

                if want("7_10"):
                    scroll_main(page, 60)
                    p710 = FIG_DIR / "fig_7_10_experience_lab_bio.png"
                    page.screenshot(path=str(p710))
                    frame_png(p710)
                    print("CAPTURED:", p710)

                if want("7_11"):
                    page.set_viewport_size({"width": 1440, "height": 900})
                    el2 = FIG_DIR / "_tmp_el_holo.png"
                    el3 = FIG_DIR / "_tmp_el_tv.png"
                    tmp_files = [el2, el3]

                    page.get_by_text("3D India Hologram", exact=False).first.click()
                    wait_streamlit_idle(page, 3.5)
                    hide_chrome(page)
                    scroll_main(page, 40)
                    page.screenshot(path=str(el2))

                    page.get_by_text("Live TV Bulletin & Phone QR", exact=False).first.click()
                    wait_streamlit_idle(page, 3.5)
                    hide_chrome(page)
                    scroll_main(page, 40)
                    page.screenshot(path=str(el3))

                    p711 = FIG_DIR / "fig_7_11_experience_lab_holo_tv.png"
                    make_vertical_stack(el2, el3, p711)
                    print("CAPTURED:", p711)

            browser.close()
    finally:
        for proc in started_procs:
            try:
                proc.terminate()
            except Exception:
                pass
        kill_listeners_on_ports([8000, 8501])
        try:
            st_log_f.close()
        except Exception:
            pass
        for tp in tmp_files:
            if tp.exists():
                tp.unlink(missing_ok=True)
        print("SERVERS_STOPPED_CLEANLY")


if __name__ == "__main__":
    main()
