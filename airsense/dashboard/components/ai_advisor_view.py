"""
AirSense — AI Health Advisor Dashboard View
File: dashboard/components/ai_advisor_view.py
Phase: 4 + 6

Renders View 5 — the AI Health Advisor chat interface:
  - Phase 6 persona quick-pills (runner / parent / asthma / commuter)
  - Suggested quick questions for non-technical users
  - Real-time AQI context injection into the RAG prompt
  - Domain-guarded chat with mandatory medical disclaimer
  - Source citation display (which WHO/CPCB docs were used)
  - Ollama status indicator
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import pandas as pd

from dashboard.components.chat_view import render_persona_pills, resolve_default_city


# ── Quick-Start Suggestion Prompts ────────────────────────────────────────────
SUGGESTED_QUESTIONS = [
    "Is it safe to jog outside today in Delhi?",
    "Should my child go to school when AQI is 250?",
    "What precautions should a heart patient take today?",
    "Which mask should I wear when AQI is above 200?",
    "Is Mumbai's air quality safe for a pregnant woman?",
    "What is the safest time of day to exercise in Ahmedabad?",
    "What AQI is considered dangerous for elderly people?",
    "Should I use an air purifier at home when AQI is 150?",
]


def _resolve_question_city(
    question: str,
    df_latest: pd.DataFrame | None,
    fallback_city: str,
) -> tuple[str, str]:
    """Match a city mentioned in the user's question (even with minor typos), returning (slug, display_name)."""
    aliases = {
        "ahmedabad": ("ahmedabad", "Ahmedabad"),
        "ahmedabd": ("ahmedabad", "Ahmedabad"),
        "amdavad": ("ahmedabad", "Ahmedabad"),
        "ahmdabad": ("ahmedabad", "Ahmedabad"),
        "ahemdabad": ("ahmedabad", "Ahmedabad"),
        "delhi": ("delhi", "Delhi"),
        "dilli": ("delhi", "Delhi"),
        "ncr": ("delhi", "Delhi"),
        "mumbai": ("mumbai", "Mumbai"),
        "bombay": ("mumbai", "Mumbai"),
        "mumbi": ("mumbai", "Mumbai"),
        "bengaluru": ("bengaluru", "Bengaluru"),
        "bangalore": ("bengaluru", "Bengaluru"),
        "pune": ("pune", "Pune"),
        "gandhinagar": ("gandhinagar", "Gandhinagar"),
    }
    q_low = (question or "").lower()
    for alias, pair in aliases.items():
        if alias in q_low:
            return pair

    if df_latest is not None and not df_latest.empty and "city_display_name" in df_latest.columns:
        match = df_latest[df_latest["city_display_name"] == fallback_city]
        if not match.empty and "city" in match.columns:
            return str(match.iloc[0]["city"]), fallback_city
    return fallback_city.lower(), fallback_city


def _format_forecast_context(
    engine: object | None,
    city_slug: str,
    city_display: str,
    question: str = "",
) -> str:
    """Summarize today's & tomorrow's 48h LightGBM forecast in exact IST dates & hours."""
    if engine is None:
        return ""
    try:
        from dashboard.data_access import get_city_forecast
        from dashboard.components.gauges import get_aqi_category

        fc_df = get_city_forecast(engine, city_slug)
        if fc_df is None or fc_df.empty:
            return ""

        now_ist = datetime.now(IST)
        today_date = now_ist.date()
        tomorrow_date = today_date + timedelta(days=1)
        day_after = today_date + timedelta(days=2)

        df = fc_df.copy()
        ts = pd.to_datetime(df["forecast_time"], utc=True, errors="coerce")
        df["ist_dt"] = ts.dt.tz_convert(IST)
        df = df.dropna(subset=["ist_dt"]).sort_values("ist_dt")
        if df.empty:
            return ""

        q_low = (question or "").lower()
        include_day_after = any(k in q_low for k in ("day after", "48", "2 day", "two day", day_after.strftime("%A").lower()))
        target_days = [("Today", today_date), ("Tomorrow", tomorrow_date)]
        if include_day_after:
            target_days.append(("Day After Tomorrow", day_after))

        lines: list[str] = []
        for label, target_date in target_days:
            sub = df[df["ist_dt"].dt.date == target_date]
            if sub.empty:
                continue
            date_str = target_date.strftime("%A, %b %d, %Y")
            best_row = sub.loc[sub["predicted_aqi"].idxmin()]
            worst_row = sub.loc[sub["predicted_aqi"].idxmax()]
            best_dt = best_row["ist_dt"]
            worst_dt = worst_row["ist_dt"]
            best_cat = get_aqi_category(float(best_row["predicted_aqi"]))["label"]
            worst_cat = get_aqi_category(float(worst_row["predicted_aqi"]))["label"]

            lines.append(
                f"- {label} ({date_str}) Forecast for {city_display}:\n"
                f"  • Cleanest Window: ~{best_dt.strftime('%I:%M %p IST')} to {(best_dt + timedelta(hours=2)).strftime('%I:%M %p IST')} "
                f"(Forecast AQI ≈ {float(best_row['predicted_aqi']):.0f} — {best_cat})\n"
                f"  • Peak Pollution (Avoid heavy exertion): ~{worst_dt.strftime('%I:%M %p IST')} "
                f"(Forecast AQI ≈ {float(worst_row['predicted_aqi']):.0f} — {worst_cat})"
            )
        return "\n".join(lines)
    except Exception:
        return ""


def _format_live_aqi_context(
    df_latest: pd.DataFrame,
    engine: object | None = None,
    question: str = "",
    selected_city: str = "",
) -> str:
    """Format compact IST date/time, target city telemetry, summary of other cities, and 48h forecast windows."""
    now_ist = datetime.now(IST)
    tomorrow_ist = now_ist + timedelta(days=1)
    header = (
        f"Current Date & Time: {now_ist.strftime('%A, %b %d, %Y at %I:%M %p IST')}\n"
        f"Tomorrow's Date: {tomorrow_ist.strftime('%A, %b %d, %Y')}"
    )

    if df_latest is None or df_latest.empty:
        return f"{header}\nNo live data available."
    
    from dashboard.components.gauges import get_aqi_category

    q_slug, q_display = _resolve_question_city(question, df_latest, selected_city or "Ahmedabad")
    focus_line = ""
    other_cities: list[str] = []

    for _, row in df_latest.iterrows():
        city_slug = str(row.get("city", ""))
        city = str(row.get("city_display_name", city_slug or "Unknown"))
        cpcb = row.get("cpcb_aqi")
        eff_aqi = cpcb if (pd.notna(cpcb) and cpcb is not None) else row.get("aqi")
        pm25 = row.get("pm25")
        pm10 = row.get("pm10")
        prom = row.get("prominent_pollutant") or "PM2.5"
        
        if pd.notna(eff_aqi) and eff_aqi is not None:
            cat_name = get_aqi_category(eff_aqi)["label"]
            if city_slug == q_slug or city.lower() == q_display.lower():
                focus_line = f"- {city}: AQI = {eff_aqi:.0f} ({cat_name}, Dominant: {prom})"
                if pm25 and pd.notna(pm25):
                    focus_line += f", PM2.5 = {pm25:.1f} µg/m³"
                if pm10 and pd.notna(pm10):
                    focus_line += f", PM10 = {pm10:.1f} µg/m³"
            else:
                other_cities.append(f"{city}: {eff_aqi:.0f}")

    lines = [header]
    if focus_line:
        lines.append(focus_line)
    if other_cities:
        lines.append("Other Cities Current AQI: " + ", ".join(other_cities))

    fc_text = _format_forecast_context(engine, q_slug, q_display, question=question)
    if fc_text:
        lines.append(fc_text)
    
    return "\n".join(lines)


def render_ai_advisor_view(
    df_latest: pd.DataFrame | None = None,
    engine: object | None = None,
) -> None:
    """
    Render the AI Health Advisor tab in the Streamlit dashboard.
    
    Parameters
    ----------
    df_latest : pd.DataFrame | None
        Latest AQI readings for all cities (to inject as live context into RAG).
    """
    # Lazy import with auto-reload guard if Streamlit cached an older module version in sys.modules
    try:
        import importlib
        import rag.health_advisor as _ha

        if not hasattr(_ha, "prepare_advisor_stream") or not hasattr(_ha, "finalize_streamed_answer"):
            _ha = importlib.reload(_ha)

        ask_health_advisor = _ha.ask_health_advisor
        finalize_streamed_answer = _ha.finalize_streamed_answer
        is_knowledge_base_ready = _ha.is_knowledge_base_ready
        is_ollama_running = _ha.is_ollama_running
        prepare_advisor_stream = _ha.prepare_advisor_stream
    except ImportError as e:
        st.error(f"RAG module could not be loaded: {e}")
        return

    st.markdown("<h4 style='margin-top:0; margin-bottom:2px;'>🤖 Private AI Health Advisor — Safe, Open-Book Guidance for Your City</h4>", unsafe_allow_html=True)
    st.markdown(
        "<p style='color:#94A3B8; font-size:13px; margin-top:0; margin-bottom:10px;'>"
        "A bare AQI number does not tell a child, runner, or asthma patient what to do. Ask any air-health question—answered locally from official WHO and Indian CPCB books with zero cloud leaks."
        "</p>",
        unsafe_allow_html=True,
    )
    with st.expander("💡 How This AI Works Without Guessing (5-Step Open-Book Summary)", expanded=False):
        st.markdown("""
- **What is RAG?** Retrieval-Augmented Generation — like an **honest student taking an open-book exam** using only official **WHO (2021) & CPCB** rulebooks, never guessing from memory.
- **1. Guard (Domain Filter):** Blocks off-topic questions (stocks, code, jokes) and medicine dosage requests at the door.
- **2. Librarian (ChromaDB):** Searches the official WHO/CPCB books and pulls the **Top-3 most relevant pages**.
- **3. Honesty Check (0.75 Cosine Gate):** Checks if those pages truly match; if distance is `> 0.75`, the AI refuses to guess and shows verified static CPCB guidance instead.
- **4. Writer (Local Ollama `llama3.2:3b`):** Summarizes **only** those 3 verified pages + your city's live AQI—100% on this laptop with zero internet privacy leaks.
- **5. Disclaimer (Safety Notice):** Always attaches a clear medical warning advising users to consult a doctor for symptoms.
- *Quick Memory Formula:* **`G-L-H-W-D`** — *Guard checks → Librarian finds → Honesty stops guessing → Writer summarizes → Disclaimer warns.*
        """)
    
    # ── System Status Indicators ──────────────────────────────────────────────
    col_status1, col_status2, col_status3 = st.columns(3)
    
    ollama_ok = is_ollama_running()
    kb_ok = is_knowledge_base_ready()
    
    with col_status1:
        if ollama_ok:
            st.success("🟢 Ollama LLM: Running")
        else:
            st.info("🟡 Ollama LLM: Offline (Semantic Mode)")
    
    with col_status2:
        if kb_ok:
            st.success("🟢 Knowledge Base: Ready")
        else:
            st.warning("🟡 Knowledge Base: Not Built")
    
    with col_status3:
        live_ok = df_latest is not None and not df_latest.empty
        if live_ok:
            st.success("🟢 Live AQI: Injected")
        else:
            st.warning("🟡 Live AQI: Unavailable")
    
    # ── Setup Instructions if Not Ready ───────────────────────────────────────
    if not ollama_ok or not kb_ok:
        with st.expander("⚙️ Setup Instructions — Click to Expand", expanded=True):
            if not ollama_ok:
                st.markdown("""
                **Ollama is not running.** Start it with:
                ```powershell
                ollama serve
                ```
                Then refresh this page.
                """)
            if not kb_ok:
                st.markdown("""
                **Knowledge base not built yet.** Run once:
                ```powershell
                python rag/build_knowledge_base.py
                ```
                This indexes WHO/CPCB guidelines into ChromaDB. Takes ~30 seconds. 
                Run again only if you want to update the knowledge base.
                """)
    
    st.markdown("---")
    
    # ── Initialize Chat History in Session State ───────────────────────────────
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    # ── City context for persona pills ─────────────────────────────────────────
    city_options: list[str] = []
    if df_latest is not None and not df_latest.empty and "city_display_name" in df_latest.columns:
        city_options = df_latest["city_display_name"].dropna().astype(str).tolist()
    default_city = resolve_default_city(df_latest)
    if city_options:
        selected_city = st.selectbox(
            "City context for persona questions:",
            options=city_options,
            index=0,
            key="advisor_persona_city",
        )
    else:
        selected_city = default_city

    selected_aqi: float | None = None
    if df_latest is not None and not df_latest.empty and "city_display_name" in df_latest.columns:
        match = df_latest[df_latest["city_display_name"] == selected_city]
        if not match.empty and pd.notna(match.iloc[0].get("aqi")):
            selected_aqi = float(match.iloc[0]["aqi"])

    # Track which query should be evaluated in this run (One-Click Instant Execution or Form Rerun)
    active_query: str | None = st.session_state.pop("_queued_advisor_query", None)

    # Phase 6.4 — Persona quick-pills (One-click instant trigger)
    pill_clicked = render_persona_pills(df_latest=df_latest, city=selected_city)
    if pill_clicked:
        active_query = pill_clicked

    st.markdown("---")
    
    # ── Suggested Quick-Start Questions (One-Click Instant Trigger) ───────────
    st.markdown("#### 💡 Quick Questions — Click to Ask Instantly")
    cols = st.columns(2)
    for i, question in enumerate(SUGGESTED_QUESTIONS):
        with cols[i % 2]:
            if st.button(question, key=f"quick_q_{i}", use_container_width=True):
                active_query = question
    
    st.markdown("---")
    
    # ── Conversation Stream (Chronological Oldest-to-Newest) ─────────────────
    conv_col1, conv_col2 = st.columns([4, 1])
    with conv_col1:
        st.markdown("#### 💬 Conversation")
    with conv_col2:
        if st.session_state.chat_history:
            if st.button("🗑️ Clear Chat", key="clear_chat_btn", use_container_width=True):
                st.session_state.chat_history = []
                st.rerun()

    if st.session_state.chat_history:
        for msg in st.session_state.chat_history:  # Oldest to newest
            if msg["role"] == "user":
                with st.chat_message("user", avatar="🙋"):
                    st.markdown(f"**You:** {msg['content']}")
            elif msg["role"] == "assistant":
                with st.chat_message("assistant", avatar="🤖"):
                    model = msg.get("model", "ollama")
                    chunks = msg.get("chunks", 0)
                    st.caption(f"🤖 Engine: `{model}` · 📚 {chunks} reference chunks")
                    st.markdown(msg["content"])
                    sources = msg.get("sources", [])
                    if sources:
                        with st.expander(f"📚 {len(sources)} Verified Guidelines & Sources", expanded=False):
                            for s in sources:
                                st.markdown(f"- `{s}`")
    else:
        if not active_query:
            st.info(
                "👇 Type any health or AQI question in the box right below and press **Enter** (or click **Ask AI**), "
                "or click one of the **Persona Pills** / **Quick Questions** above."
            )

    # ── Live Query Execution (Streams directly inside Conversation before Input Box) ──
    if active_query:
        q_slug, q_display = _resolve_question_city(active_query, df_latest, selected_city)
        target_aqi = selected_aqi
        if df_latest is not None and not df_latest.empty and "city" in df_latest.columns:
            c_match = df_latest[df_latest["city"] == q_slug]
            if not c_match.empty:
                raw_c_aqi = c_match.iloc[0].get("cpcb_aqi")
                if pd.isna(raw_c_aqi) or raw_c_aqi is None:
                    raw_c_aqi = c_match.iloc[0].get("aqi")
                if pd.notna(raw_c_aqi) and raw_c_aqi is not None:
                    target_aqi = float(raw_c_aqi)

        live_context = _format_live_aqi_context(
            df_latest,
            engine=engine,
            question=active_query,
            selected_city=q_display,
        )

        with st.chat_message("user", avatar="🙋"):
            st.markdown(f"**You:** {active_query}")

        meta, token_gen = prepare_advisor_stream(
            question=active_query,
            live_aqi_context=live_context,
            current_aqi=target_aqi,
            city=q_display,
        )

        if token_gen is not None:
            with st.chat_message("assistant", avatar="🤖"):
                st.caption(f"🤖 Engine: `{meta['model_used']}` (streaming live...) · 📚 {meta['chunks_retrieved']} reference chunks")
                try:
                    raw_streamed = st.write_stream(token_gen)
                except Exception:
                    raw_streamed = ""
            result = finalize_streamed_answer(active_query, raw_streamed, meta)
        else:
            result = meta

        st.session_state.chat_history.append({
            "role": "user",
            "content": active_query,
        })
        st.session_state.chat_history.append({
            "role": "assistant",
            "content": result["answer"],
            "sources": result["sources"],
            "model": result["model_used"],
            "chunks": result["chunks_retrieved"],
            "refused": result.get("refused", False),
            "low_confidence": result.get("low_confidence", False),
        })
        st.rerun()

    # ── Inline Chat Input Form (Always Visible Directly Under Conversation) ───
    st.markdown(
        """
        <style>
        div[data-testid="stForm"] {
            background: rgba(20, 31, 53, 0.85) !important;
            border: 1px solid rgba(56, 189, 248, 0.45) !important;
            border-radius: 12px !important;
            padding: 12px 14px 10px 14px !important;
            margin-top: 8px !important;
            margin-bottom: 12px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    with st.form(key="advisor_chat_form", clear_on_submit=True):
        q_col, btn_col = st.columns([5, 1])
        nonce = int(st.session_state.get("chat_input_nonce", 0))
        with q_col:
            user_chat_input = st.text_input(
                "Ask a health or air quality question:",
                placeholder="Type your question here (e.g. Is it safe for an asthma patient to jog in Ahmedabad today?)",
                label_visibility="collapsed",
                key=f"advisor_text_input_{nonce}",
            )
        with btn_col:
            ask_submitted = st.form_submit_button(
                "Ask AI 🚀",
                type="primary",
                use_container_width=True,
            )
    if ask_submitted and user_chat_input and user_chat_input.strip():
        st.session_state["chat_input_nonce"] = nonce + 1
        st.session_state["_queued_advisor_query"] = user_chat_input.strip()
        st.rerun()
    
    # ── Knowledge Base Info ────────────────────────────────────────────────────
    with st.expander("📚 About the Knowledge Base", expanded=False):
        st.markdown("""
        The AirSense Health Advisor uses **Retrieval-Augmented Generation (RAG)** with these sources:
        
        | Source | Content | Authority |
        |--------|---------|-----------|
        | **WHO Air Quality Guidelines (2021)** | Global PM2.5, PM10, NO2, O3, SO2, CO limits | World Health Organization |
        | **CPCB NAAQS India (2009)** | India-specific 6-tier AQI categories, GRAP emergency levels | Ministry of Environment, India |
        | **AirSense Health Advisory Q&A** | Practical advice for exercise, children, elderly, asthma patients | AirSense curated knowledge |
        
        **How it works:**
        1. Your question is converted to a mathematical embedding (vector)
        2. The 4 most relevant guideline excerpts are retrieved by similarity
        3. Your live city AQI data is added as real-time context
        4. The local LLM (Ollama) generates an answer grounded in these sources
        5. No data leaves your laptop — fully private
        """)

    st.markdown("<h5 style='margin-top:16px; margin-bottom:8px;'>⚡ How This Advisor Beats Regular Chatbots & AQI Apps</h5>", unsafe_allow_html=True)
    adv_cmp_cols = st.columns(3)
    adv_cmp_cards = [
        (
            "1. Open-Book Facts (No Guessing)",
            "Unlike generic chatbots that can hallucinate medical advice, every answer is locked to retrieved WHO & CPCB rules.",
            "#38BDF8",
        ),
        (
            "2. 100% Private on Your Laptop",
            "Powered locally by Ollama—zero personal health questions ever leave your computer to external cloud servers.",
            "#10B981",
        ),
        (
            "3. Connected to Live City Air",
            "Regular AQI apps only show 1-line static tips; AirSense pairs your exact question with live TimescaleDB readings and 48-hour forecasts.",
            "#F59E0B",
        ),
    ]
    for col, (a_title, a_body, a_accent) in zip(adv_cmp_cols, adv_cmp_cards):
        with col:
            st.markdown(f"""
            <div style="background:#141F35; border:1px solid #253554; border-top:3px solid {a_accent}; border-radius:10px; padding:12px 14px; min-height:118px;">
                <div style="font-size:13px; font-weight:700; color:#F8FAFC; margin-bottom:6px;">{a_title}</div>
                <div style="font-size:12px; color:#CBD5E1; line-height:1.45;">{a_body}</div>
            </div>
            """, unsafe_allow_html=True)
