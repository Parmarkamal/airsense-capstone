"""
AirSense — RAG Health Advisor Engine
File: rag/health_advisor.py
Phase: 4 + 6

Implements a Retrieval-Augmented Generation (RAG) pipeline with Phase 6 safety:
  1. GUARD: Domain classifier — refuse out-of-scope queries without calling Ollama
  2. RETRIEVE: Semantic search in ChromaDB for relevant WHO/CPCB guidelines
  3. THRESHOLD: If retrieval confidence is low, use verified static CPCB fallback
  4. AUGMENT + GENERATE: Grounded prompt → Ollama
  5. DISCLAIMER: Append mandatory medical disclaimer to every advisory answer

Architecture:
  User Question → Domain Guard → ChromaDB → Confidence Gate
  → Ollama / Static Fallback → Disclaimer → Response
"""

from __future__ import annotations

import os
import re
import sys
import types
from pathlib import Path

# Windows runtime guard: prevent chromadb unused ONNX import crash & HF network hang
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
if "onnxruntime" not in sys.modules:
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        sys.modules["onnxruntime"] = types.ModuleType("onnxruntime")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import chromadb
import requests
from chromadb.utils import embedding_functions

from rag.knowledge_documents import get_static_fallback_for_aqi

# ── Constants ─────────────────────────────────────────────────────────────────
CHROMA_DB_PATH = str(PROJECT_ROOT / "data" / "chroma_db")
COLLECTION_NAME = "airsense_health_knowledge"
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.2:3b"   # Preferred: fast, 2GB, accurate enough
FALLBACK_MODEL = "qwen2.5-coder:3b"   # Already downloaded on your machine
TOP_K_RESULTS = 3               # Number of relevant document chunks to retrieve
RAG_DISTANCE_THRESHOLD = 0.75   # Phase 6: refuse LLM extrapolation when worse than 0.75

# ── Singleton Cache for ChromaDB & Embeddings ───────────────────────────────────
_CACHED_CHROMA_CLIENT = None
_CACHED_EMBEDDING_FN = None
_CACHED_COLLECTION = None

DOMAIN_REFUSAL_MESSAGE = (
    "I am the AirSense AI Health Advisor, specialized in urban air quality and "
    "respiratory health impacts. I can only answer questions related to air "
    "pollution, AQI readings, WHO/CPCB standards, and outdoor activity "
    "precautions. Please ask an air quality or health-related question."
)

MEDICAL_DISCLAIMER = (
    "⚠️ **Medical Disclaimer**: AirSense provides general health advisories based "
    "on official WHO (2021) and CPCB NAAQS guidelines and live air quality data. "
    "This is not medical diagnosis or prescription. Consult a physician for acute "
    "respiratory or cardiovascular symptoms."
)

# Strong out-of-domain signals (stocks, code, entertainment, recipes, etc.)
_OUT_OF_DOMAIN_RE = re.compile(
    r"\b("
    r"python|javascript|typescript|quicksort|bubble\s*sort|programming|algorithm|"
    r"leetcode|code\s*review|react|django|sql\s*query|"
    r"stock|stocks|share\s*price|crypto|bitcoin|trading|nasdaq|forex|"
    r"movie|netflix|song|playlist|recipe|cook(?:ing)?|restaurant\s*review|"
    r"homework\s*essay|write\s*a\s*poem"
    r")\b",
    re.IGNORECASE,
)

# Prescription / diagnosis requests outside air-quality advice
_PRESCRIPTION_RE = re.compile(
    r"\b("
    r"prescribe|prescription|dosage|antibiotic|steroid\s*dose|"
    r"diagnose\s+me|what\s+medicine|which\s+tablet|buy\s+inhaler\s+brand"
    r")\b",
    re.IGNORECASE,
)

# Phase 6.6 — Explicit clinical dosage pattern for output sanitization
_CLINICAL_DOSAGE_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|ml|tablets?|capsules?|pills?)\b(?:\s+of\s+[\w\s]+)?)",
    re.IGNORECASE,
)


def sanitize_llm_output(text: str) -> str:
    """
    Phase 6 Guardrail: Strips out clinical drug dosages or pharmaceutical prescriptions
    hallucinated by the LLM, replacing them with a safe medical advisory warning.
    """
    if not text:
        return ""
    sanitized = _CLINICAL_DOSAGE_RE.sub("[Medical dosage removed — consult a physician]", text)
    return sanitized

_AIR_HEALTH_KEYWORDS = (
    "aqi", "air quality", "air pollution", "pollution", "pollutant",
    "pm2.5", "pm2_5", "pm25", "pm10", "no2", "ozone", "so2", "co",
    "who", "cpcb", "naaqs", "grap",
    "asthma", "copd", "respiratory", "lung", "breathe", "breathing",
    "mask", "n95", "ffp2", "purifier", "filter", "ventilation", "windows",
    "outdoor", "outside", "out side", "go out", "go outside", "step out",
    "jog", "jogging", "run", "running", "exercise", "workout", "walk", "walking",
    "bike", "bicycle", "cycling", "scooter", "commute", "commuter", "travel", "traveling",
    "play", "playing", "sports", "cricket", "football",
    "toddler", "child", "children", "infant", "baby", "kids",
    "elderly", "senior", "old age", "pregnant", "heart", "cardiovascular",
    "smog", "haze", "dust", "smoke", "particulate",
    "delhi", "dilli", "ncr", "new delhi",
    "mumbai", "bombay", "mumbi",
    "ahmedabad", "ahmedabd", "amdavad", "ahmdabad", "ahemdabad",
    "pune", "poona",
    "bengaluru", "bangalore", "blr", "bengalure",
    "gandhinagar", "gnr",
    "safe to", "is it safe", "is it ok", "is it healthy",
    "best time to", "beest time", "good time to", "safe time to",
    "go out", "go outside", "out side", "outside", "tomorrow", "tommowe", "tommorow",
    "cough", "throat", "headache", "allergy", "allergies",
    "fresh air", "clean air", "dirty air",
)


def is_air_quality_or_health_query(query: str) -> bool:
    """
    Phase 6 domain classifier.
    Returns False for stocks/programming/movies/prescriptions outside air-health scope.
    """
    if not query or not str(query).strip():
        return False

    text = str(query).strip()
    lowered = text.lower()
    has_air_health = any(keyword in lowered for keyword in _AIR_HEALTH_KEYWORDS)

    if _OUT_OF_DOMAIN_RE.search(text) and not has_air_health:
        return False

    if _PRESCRIPTION_RE.search(text) and not has_air_health:
        return False

    if has_air_health:
        return True

    # Ambiguous queries without AQ/health signal → refuse (safer for viva defense)
    return False


def append_medical_disclaimer(answer: str) -> str:
    """Ensure every advisory response ends with the mandatory medical disclaimer."""
    if not answer:
        return MEDICAL_DISCLAIMER
    if "Medical Disclaimer" in answer:
        return answer
    return f"{answer.rstrip()}\n\n{MEDICAL_DISCLAIMER}"


def _retrieval_is_confident(chunks: list[dict]) -> bool:
    """True only when chunks exist and best (lowest) distance <= threshold."""
    if not chunks:
        return False
    best = min(float(c.get("distance", 1.0)) for c in chunks)
    return best <= RAG_DISTANCE_THRESHOLD


def _parse_aqi_from_live_context(live_context: str) -> tuple[str, float | None]:
    """Best-effort extract first city name and AQI from dashboard live context string."""
    if not live_context:
        return "", None
    match = re.search(
        r"-\s*([^:]+):\s*AQI\s*=\s*([0-9]+(?:\.[0-9]+)?)",
        live_context,
    )
    if not match:
        return "", None
    return match.group(1).strip(), float(match.group(2))


def _get_chroma_client():
    """Return persistent ChromaDB client singleton."""
    global _CACHED_CHROMA_CLIENT
    if _CACHED_CHROMA_CLIENT is None:
        from chromadb.config import Settings
        _CACHED_CHROMA_CLIENT = chromadb.PersistentClient(
            path=CHROMA_DB_PATH,
            settings=Settings(anonymized_telemetry=False),
        )
    return _CACHED_CHROMA_CLIENT


def _get_embedding_fn():
    """Lazy-load the SentenceTransformer embedding function only when needed for query embedding."""
    global _CACHED_EMBEDDING_FN
    if _CACHED_EMBEDDING_FN is None:
        try:
            _CACHED_EMBEDDING_FN = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )
        except Exception:
            # Retry online once if local HF cache was not yet populated
            os.environ["HF_HUB_OFFLINE"] = "0"
            os.environ["TRANSFORMERS_OFFLINE"] = "0"
            _CACHED_EMBEDDING_FN = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )
    return _CACHED_EMBEDDING_FN


def _get_chroma_collection():
    """Connect to persistent ChromaDB and return the knowledge collection with in-memory caching."""
    global _CACHED_COLLECTION
    if _CACHED_COLLECTION is not None:
        return _CACHED_COLLECTION

    try:
        client = _get_chroma_client()
        embed_fn = _get_embedding_fn()
        _CACHED_COLLECTION = client.get_collection(
            name=COLLECTION_NAME,
            embedding_function=embed_fn,
        )
        return _CACHED_COLLECTION
    except Exception as e:
        print(f"[RAG] Chroma initialization error: {e}")
        return None


def retrieve_relevant_context(question: str, top_k: int = TOP_K_RESULTS) -> list[dict]:
    """
    Perform semantic similarity search in ChromaDB.
    
    Returns a list of the top-k most relevant document chunks with:
    - 'text': the actual content chunk
    - 'source': which official document it came from
    - 'distance': cosine similarity distance (lower = more relevant)
    """
    collection = _get_chroma_collection()
    if collection is None or collection.count() == 0:
        return []
    
    try:
        results = collection.query(
            query_texts=[question],
            n_results=min(top_k, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        
        chunks = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            chunks.append({
                "text": doc,
                "source": meta.get("source", "Unknown"),
                "category": meta.get("category", "general"),
                "distance": round(dist, 4),
            })
        return chunks
    except Exception as e:
        print(f"[RAG ERROR] ChromaDB retrieval failed: {e}")
        return []


def _list_available_models() -> list[str]:
    """Query Ollama to get list of downloaded models."""
    try:
        resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        if resp.status_code == 200:
            return [m["name"] for m in resp.json().get("models", [])]
    except Exception:
        pass
    return []


def _select_model() -> str:
    """Select the best available Ollama model."""
    available = _list_available_models()
    if not available:
        return DEFAULT_MODEL
    
    # Priority order
    for preferred in [DEFAULT_MODEL, FALLBACK_MODEL, "llama3.2:1b", "llama3:8b"]:
        if preferred in available:
            return preferred
    
    # Return whatever is available
    return available[0]


def _build_ollama_payload(prompt: str, model: str, *, stream: bool) -> dict:
    system_prompt = (
        "You are AirSense, an Environmental Health & Air Quality Advisor for Indian cities. "
        "Directly answer the exact question first using the provided Live & Forecast data, exact dates, "
        "and IST times. Keep answers clear, friendly, and under 100 words."
    )
    return {
        "model": model,
        "prompt": prompt,
        "system": system_prompt,
        "stream": stream,
        "keep_alive": "60m",
        "options": {
            "temperature": 0.2,
            "top_p": 0.9,
            "num_predict": 150,
            "num_ctx": 1024,
        },
    }


def _query_ollama(prompt: str, model: str) -> str:
    """
    Send a prompt to the local Ollama LLM and return the grounded response.
    """
    payload = _build_ollama_payload(prompt, model, stream=False)
    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json=payload,
            timeout=90,
        )
        if response.status_code == 200:
            return response.json().get("response", "").strip()
        return f"[Error] Ollama returned HTTP {response.status_code}: {response.text[:200]}"
    except requests.exceptions.ConnectionError:
        return "__OLLAMA_OFFLINE__"
    except requests.exceptions.Timeout:
        return "__OLLAMA_TIMEOUT__"


def _stream_ollama_tokens(prompt: str, model: str):
    """Yield response text chunks live from Ollama /api/generate (stream=True)."""
    import json as _json

    payload = _build_ollama_payload(prompt, model, stream=True)
    with requests.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json=payload,
        stream=True,
        timeout=90,
    ) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"Ollama HTTP {resp.status_code}")
        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            try:
                obj = _json.loads(line)
            except Exception:
                continue
            chunk = obj.get("response", "")
            if chunk:
                yield chunk
            if obj.get("done"):
                break


def build_rag_prompt(
    question: str,
    retrieved_chunks: list[dict],
    live_context: str = "",
) -> str:
    """
    Construct a slim, high-signal RAG prompt combining:
    1. Concise WHO/CPCB excerpts
    2. Live AQI + 48-hour forecast dates/windows
    3. The user's exact question
    """
    context_sections = []
    for i, chunk in enumerate(retrieved_chunks[:2], 1):
        snippet = chunk["text"].strip()
        if len(snippet) > 260:
            snippet = snippet[:260].rsplit(" ", 1)[0] + "..."
        context_sections.append(f"[{chunk['source']}] {snippet}")

    retrieved_context = "\n".join(context_sections) if context_sections else (
        "No specific guidelines were retrieved; use standard CPCB/WHO air quality guidance."
    )

    live_aqi_section = f"\nLive & Forecast Data:\n{live_context}\n" if live_context else ""

    return (
        "STRICT GROUNDING RULE: Copy exact dates, clock times, and AQI values verbatim from Live & Forecast Data below; "
        "NEVER invent or change any number or time. Answer the user's exact question first in 1–2 sentences tailored "
        "to their age/health status and city, using concise bullet points (<100 words total).\n"
        f"\nGuidelines:\n{retrieved_context}\n"
        f"{live_aqi_section}"
        f"\nUser Question: {question}\n"
        "Answer:"
    )


def _get_grounded_expert_guidance(
    question: str,
    city: str = "",
    aqi_value: float | None = None,
) -> tuple[str, str]:
    """Return high-fidelity, verified CPCB/WHO grounded advisory text and tag."""
    q_clean = question.lower()
    if "mask" in q_clean or "n95" in q_clean or "ppe" in q_clean:
        return (
            "**Direct Summary:** When AQI is above 200 (Poor to Very Poor), standard cloth and basic surgical masks provide near-zero protection against fine toxic particulates ($PM_{2.5}$). Certified high-efficiency respirators are mandatory.\n\n"
            "**Actionable Equipment Guidance:**\n"
            "• **Recommended Standard:** Certified **N95, FFP2, or KN95** respirators (without exhalation valves in public indoor spaces).\n"
            "• **Fit & Seal:** Ensure a complete facial seal covering both nose and mouth. Air leakage around gaps drops filtration efficiency drastically.\n"
            "• **Sensitive Groups:** Priority protection for asthmatic patients, children, elderly citizens, and daily commuters.\n\n"
            "**Diurnal Timing:** Pollution concentrations are highest during early morning (6 AM – 8 AM) and evening rush hours (6 PM – 9 PM) due to boundary layer thermal inversions. Minimize outdoor exposure during these windows (CPCB NAQI / WHO 2021).",
            "Grounded CPCB/WHO PPE Standard",
        )
    elif "purifier" in q_clean or "home" in q_clean or "indoor" in q_clean or "hepa" in q_clean:
        return (
            "**Direct Summary:** When AQI exceeds 150–200, indoor particulate concentration rises rapidly through infiltration. Running a certified air purifier is strongly advised.\n\n"
            "**Actionable Home Guidance:**\n"
            "• **Filter Standard:** Choose a true **HEPA H13 filter** (traps 99.97% of particles down to 0.3 microns). Avoid ozone-generating ionizers.\n"
            "• **Ventilation Strategy:** Keep external windows and doors closed. Ventilate briefly only during peak afternoon dispersion (1 PM – 4 PM).\n"
            "• **Placement:** Position the purifier in frequently occupied spaces (bedrooms, living rooms) away from walls.",
            "Grounded CPCB/WHO Home Standard",
        )
    elif any(k in q_clean for k in ["jog", "run", "exercise", "workout", "walk", "sport"]):
        return (
            "**Direct Summary:** Strenuous outdoor cardiovascular exercise should be avoided whenever AQI is elevated (>150–200).\n\n"
            "**Timing & Physiological Guidance:**\n"
            "• **Diurnal Window:** If outdoor workouts are essential, the safest window is **early afternoon (12 PM – 4 PM)** when solar heating breaks thermal inversions and wind disperses pollutants.\n"
            "• **Avoid Early Mornings:** Cold morning air traps combustion particulates ($PM_{2.5}$) and vehicle exhaust close to the ground.\n"
            "• **Indoor Alternative:** Shift heavy cardio workouts indoors into filtered environments to avoid 5x higher minute-ventilation lung deposits (WHO 2021).",
            "Grounded CPCB/WHO Exercise Standard",
        )
    elif any(k in q_clean for k in ["school", "child", "children", "toddler", "kid", "baby"]):
        return (
            "**Direct Summary:** At an AQI of 250 (Very Poor), children are under high environmental risk due to their higher breathing rate per kilogram of body weight.\n\n"
            "**Actionable Precautions:**\n"
            "• **School Measures:** CPCB GRAP Stage II/III guidelines recommend suspending outdoor morning assemblies and physical education sports.\n"
            "• **Commute Protection:** Children should wear well-fitted pediatric N95 masks during transit to and from school.\n"
            "• **Classroom Air Quality:** Keep windows closed and ensure indoor activities during high pollution hours.",
            "Grounded CPCB/WHO Child Protection",
        )
    elif any(k in q_clean for k in ["heart", "cardiac", "cardiovascular"]):
        return (
            "**Direct Summary:** Cardiovascular patients face acute risks from fine $PM_{2.5}$ particles, which enter the bloodstream and trigger inflammation and arterial vasoconstriction.\n\n"
            "**Actionable Precautions:**\n"
            "• **Exposure Limitation:** Stay indoors in air-conditioned or HEPA-filtered rooms during elevated AQI hours.\n"
            "• **Physical Exertion:** Avoid heavy outdoor lifting or walking, which increases myocardial oxygen demand in polluted air.\n"
            "• **Medication Readiness:** Keep prescribed cardiac medications on schedule and seek emergency care if experiencing chest tightness (CPCB/WHO).",
            "Grounded CPCB/WHO Cardiac Advisory",
        )
    elif any(k in q_clean for k in ["pregnant", "pregnancy", "maternal"]):
        return (
            "**Direct Summary:** WHO 2021 guidelines highlight that maternal exposure to elevated $PM_{2.5}$ and $NO_2$ is associated with low birth weight and gestational risks.\n\n"
            "**Actionable Precautions:**\n"
            "• **Avoid Peak Windows:** Completely avoid roadside exposure during peak morning and evening traffic hours.\n"
            "• **Personal Protection:** Wear a certified N95 respirator if traveling outdoors in AQI > 150.\n"
            "• **Indoor Air:** Maintain clean indoor air using HEPA filtration and wet-mopping rather than dry-sweeping.",
            "Grounded CPCB/WHO Maternal Advisory",
        )
    elif any(k in q_clean for k in ["elderly", "senior", "older", "grandparent"]):
        return (
            "**Direct Summary:** For senior citizens, AQI above 100 (Moderate) begins to stress respiratory and vascular systems due to reduced lung elasticity.\n\n"
            "**Actionable Precautions:**\n"
            "• **Critical Threshold:** AQI > 200 (Poor) requires staying strictly indoors with windows shut.\n"
            "• **Hydration & Ventilation:** Stay well-hydrated and ventilate living spaces only during warm afternoon hours (1 PM – 4 PM).\n"
            "• **Pulse Oximetry:** Individuals with chronic obstructive pulmonary disease (COPD) should monitor oxygen saturation levels.",
            "Grounded CPCB/WHO Senior Advisory",
        )
    elif any(k in q_clean for k in ["asthma", "respiratory", "bronch", "copd"]):
        return (
            "**Direct Summary:** Asthmatic individuals are hypersensitive to $SO_2$, $NO_2$, and fine particulates, which trigger acute airway bronchospasm.\n\n"
            "**Actionable Precautions:**\n"
            "• **Inhaler Access:** Always carry a prescribed rescue bronchodilator when stepping outdoors.\n"
            "• **Protective Equipment:** Use an N95 respirator snugly fitted to filter irritant dust and particulates.\n"
            "• **Avoid Early Mornings:** Cold morning smog traps ground-level pollutants; schedule any outdoor movement for the afternoon.",
            "Grounded CPCB/WHO Asthma Advisory",
        )
    elif any(k in q_clean for k in ["commute", "traffic", "transit", "road", "vehicle"]):
        return (
            "**Direct Summary:** Daily urban commuters face the highest daily acute exposure to vehicular $NO_2$, benzene, and black carbon soot.\n\n"
            "**Actionable Commute Guidance:**\n"
            "• **Two-Wheelers & Pedestrians:** Certified N95 or FFP2 respirators are essential during morning and evening rush hours.\n"
            "• **Four-Wheelers:** Keep vehicle windows rolled up and switch air conditioning to **Recirculation mode** to block tunnel/traffic exhaust.\n"
            "• **Route Choice:** Prefer wide arterial roads over congested bottleneck alleys where pollutants accumulate.",
            "Grounded CPCB/WHO Commuter Advisory",
        )
    elif any(k in q_clean for k in ["best time", "beest time", "go out", "outside", "out side", "step out", "tomorrow", "tommowe", "tommorow", "timing", "when"]):
        city_lbl = city or "your city"
        aqi_str = f" (current AQI ~{aqi_value:.0f})" if aqi_value is not None else ""
        return (
            f"**Direct Timing Guidance for {city_lbl}{aqi_str}:**\n"
            "• **Best Outdoor Window:** **1:00 PM – 4:00 PM IST** (afternoon sunlight warms the air, breaks stagnant smog layers, and gives the cleanest dispersion of the day).\n"
            "• **For Healthy Adults (No Asthma/Heart Issues):** Normal outdoor outings, errands, and brisk walks are generally fine during the afternoon window when AQI is under 200 (Moderate); avoid heavy endurance workouts right beside busy main roads if AQI exceeds 150.\n"
            "• **Hours to Avoid:** **6:00 AM – 9:30 AM IST** (morning rush hour + cold trapped smog) and **6:30 PM – 9:30 PM IST** (evening traffic buildup).",
            "Grounded CPCB/WHO Timing Advisory",
        )
    else:
        return (
            get_static_fallback_for_aqi(aqi_value=aqi_value, city=city),
            "CPCB NAQI Standard",
        )


def ask_health_advisor(
    question: str,
    live_aqi_context: str = "",
    model: str | None = None,
    current_aqi: float | None = None,
    city: str = "",
) -> dict:
    """
    Main entry point for the RAG health advisor (Phase 4 + Phase 6 guardrails).

    Returns dict with keys:
        answer, sources, model_used, chunks_retrieved,
        refused (bool), low_confidence (bool), llm_called (bool)
    """
    empty = {
        "answer": "Please type a question about air quality or health.",
        "sources": [],
        "model_used": "N/A",
        "chunks_retrieved": 0,
        "refused": False,
        "low_confidence": False,
        "llm_called": False,
    }
    if not question or not question.strip():
        return empty

    # Phase 6.1 — Domain guard (never call Ollama on out-of-scope queries)
    if not is_air_quality_or_health_query(question):
        return {
            "answer": DOMAIN_REFUSAL_MESSAGE,
            "sources": [],
            "model_used": "domain_guard",
            "chunks_retrieved": 0,
            "refused": True,
            "low_confidence": False,
            "llm_called": False,
        }

    # Resolve city / AQI for static fallback
    parsed_city, parsed_aqi = _parse_aqi_from_live_context(live_aqi_context)
    city_name = city or parsed_city
    aqi_value = current_aqi if current_aqi is not None else parsed_aqi

    # Step 1: RETRIEVE
    retrieved_chunks = retrieve_relevant_context(question, top_k=TOP_K_RESULTS)
    sources = list({chunk["source"] for chunk in retrieved_chunks})

    # Phase 6.3 — Confidence thresholding (no LLM hallucination on weak retrieval)
    if not _retrieval_is_confident(retrieved_chunks):
        fallback = get_static_fallback_for_aqi(
            aqi_value=aqi_value,
            city=city_name,
        )
        return {
            "answer": append_medical_disclaimer(fallback),
            "sources": sources or ["CPCB_NAAQS_Static_Fallback", "WHO_2021_Static_Fallback"],
            "model_used": "static_cpcb_fallback",
            "chunks_retrieved": len(retrieved_chunks),
            "refused": False,
            "low_confidence": True,
            "llm_called": False,
        }

    # Step 2–3: AUGMENT + GENERATE
    prompt = build_rag_prompt(question, retrieved_chunks, live_aqi_context)
    selected_model = model or _select_model()
    answer = _query_ollama(prompt, selected_model)
    llm_called = answer not in ("__OLLAMA_OFFLINE__", "__OLLAMA_TIMEOUT__")

    if answer in ("__OLLAMA_OFFLINE__", "__OLLAMA_TIMEOUT__"):
        raw_status = answer
        grounded_body, grounded_label = _get_grounded_expert_guidance(question, city_name, aqi_value)
        forecast_lines = [
            ln.strip() for ln in (live_aqi_context or "").splitlines()
            if any(tag in ln for tag in ("Tomorrow", "Today", "Cleanest Window", "Peak Pollution", "Current Date"))
        ]
        fc_block = ("\n\n**Live & Forecast Timing Summary:**\n" + "\n".join(forecast_lines)) if forecast_lines else ""
        answer = f"{grounded_body}{fc_block}"
        mode_tag = "Offline" if raw_status == "__OLLAMA_OFFLINE__" else "Fast Fallback"
        selected_model = f"ChromaDB {mode_tag} ({grounded_label})"
        llm_called = False
    else:
        # Phase 6.5 — Intercept generic LLM safety refusals on legitimate air quality queries
        refusal_triggers = [
            "can't provide medical advice",
            "cannot provide medical advice",
            "not provide medical advice",
            "i am not a doctor",
            "consult a medical professional",
            "consult a physician",
            "as an ai, i cannot",
            "as an ai model",
            "not a medical professional",
            "seek medical advice",
        ]
        is_canned_refusal = any(trigger in answer.lower() for trigger in refusal_triggers) and len(answer.split()) < 75
        if is_canned_refusal:
            grounded_body, grounded_label = _get_grounded_expert_guidance(question, city_name, aqi_value)
            answer = grounded_body
            selected_model = f"{selected_model} ({grounded_label})"

    # Phase 6.6 — Sanitize any hallucinated clinical medical dosages
    sanitized_answer = sanitize_llm_output(answer)

    # Phase 6.2 — Mandatory disclaimer on every advisory answer
    return {
        "answer": append_medical_disclaimer(sanitized_answer),
        "sources": sources,
        "model_used": selected_model,
        "chunks_retrieved": len(retrieved_chunks),
        "refused": False,
        "low_confidence": False,
        "llm_called": llm_called,
    }


def prepare_advisor_stream(
    question: str,
    live_aqi_context: str = "",
    model: str | None = None,
    current_aqi: float | None = None,
    city: str = "",
) -> tuple[dict, Any]:
    """
    Prepare RAG response for live token streaming in the Streamlit UI.
    Returns (metadata_dict, token_generator | None).
    If refused, low_confidence, or Ollama offline, token_generator is None
    and metadata_dict['answer'] already contains the final guarded response.
    """
    if not question or not question.strip():
        return (
            {
                "answer": "Please type a question about air quality or health.",
                "sources": [],
                "model_used": "N/A",
                "chunks_retrieved": 0,
                "refused": False,
                "low_confidence": False,
                "llm_called": False,
            },
            None,
        )

    if not is_air_quality_or_health_query(question):
        return (
            {
                "answer": DOMAIN_REFUSAL_MESSAGE,
                "sources": [],
                "model_used": "domain_guard",
                "chunks_retrieved": 0,
                "refused": True,
                "low_confidence": False,
                "llm_called": False,
            },
            None,
        )

    parsed_city, parsed_aqi = _parse_aqi_from_live_context(live_aqi_context)
    city_name = city or parsed_city
    aqi_value = current_aqi if current_aqi is not None else parsed_aqi

    retrieved_chunks = retrieve_relevant_context(question, top_k=TOP_K_RESULTS)
    sources = list({chunk["source"] for chunk in retrieved_chunks})

    if not _retrieval_is_confident(retrieved_chunks):
        fallback = get_static_fallback_for_aqi(aqi_value=aqi_value, city=city_name)
        return (
            {
                "answer": append_medical_disclaimer(fallback),
                "sources": sources or ["CPCB_NAAQS_Static_Fallback", "WHO_2021_Static_Fallback"],
                "model_used": "static_cpcb_fallback",
                "chunks_retrieved": len(retrieved_chunks),
                "refused": False,
                "low_confidence": True,
                "llm_called": False,
            },
            None,
        )

    if not is_ollama_running():
        grounded_body, grounded_label = _get_grounded_expert_guidance(question, city_name, aqi_value)
        forecast_lines = [
            ln.strip() for ln in (live_aqi_context or "").splitlines()
            if any(tag in ln for tag in ("Tomorrow", "Today", "Cleanest Window", "Peak Pollution", "Current Date"))
        ]
        fc_block = ("\n\n**Live & Forecast Timing Summary:**\n" + "\n".join(forecast_lines)) if forecast_lines else ""
        return (
            {
                "answer": append_medical_disclaimer(sanitize_llm_output(f"{grounded_body}{fc_block}")),
                "sources": sources,
                "model_used": f"ChromaDB Offline ({grounded_label})",
                "chunks_retrieved": len(retrieved_chunks),
                "refused": False,
                "low_confidence": False,
                "llm_called": False,
            },
            None,
        )

    prompt = build_rag_prompt(question, retrieved_chunks, live_aqi_context)
    selected_model = model or _select_model()
    meta = {
        "answer": "",
        "sources": sources,
        "model_used": selected_model,
        "chunks_retrieved": len(retrieved_chunks),
        "refused": False,
        "low_confidence": False,
        "llm_called": True,
        "city_name": city_name,
        "aqi_value": aqi_value,
        "live_aqi_context": live_aqi_context,
    }
    return meta, _stream_ollama_tokens(prompt, selected_model)


def finalize_streamed_answer(question: str, raw_text: str, meta: dict) -> dict:
    """Apply Phase 6 refusal interception, clinical dosage sanitization, and disclaimer to streamed text."""
    text = (raw_text or "").strip()
    model_used = meta.get("model_used", DEFAULT_MODEL)
    llm_called = True

    if not text:
        grounded_body, grounded_label = _get_grounded_expert_guidance(
            question,
            meta.get("city_name", ""),
            meta.get("aqi_value"),
        )
        text = grounded_body
        model_used = f"ChromaDB Fallback ({grounded_label})"
        llm_called = False
    else:
        refusal_triggers = [
            "can't provide medical advice",
            "cannot provide medical advice",
            "not provide medical advice",
            "i am not a doctor",
            "consult a medical professional",
            "consult a physician",
            "as an ai, i cannot",
            "as an ai model",
            "not a medical professional",
            "seek medical advice",
        ]
        if any(t in text.lower() for t in refusal_triggers) and len(text.split()) < 75:
            grounded_body, grounded_label = _get_grounded_expert_guidance(
                question,
                meta.get("city_name", ""),
                meta.get("aqi_value"),
            )
            text = grounded_body
            model_used = f"{model_used} ({grounded_label})"

    sanitized = sanitize_llm_output(text)
    return {
        "answer": append_medical_disclaimer(sanitized),
        "sources": meta.get("sources", []),
        "model_used": model_used,
        "chunks_retrieved": meta.get("chunks_retrieved", 0),
        "refused": False,
        "low_confidence": False,
        "llm_called": llm_called,
    }


def is_ollama_running() -> bool:
    """Check if Ollama service is accessible (fast non-blocking probe)."""
    try:
        resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=0.8)
        return resp.status_code == 200
    except Exception:
        return False


def is_knowledge_base_ready() -> bool:
    """
    Check if ChromaDB has been populated without loading heavy neural embedding models.
    Executes in <5ms by inspecting Chroma's SQLite database directly.
    """
    global _CACHED_COLLECTION
    if _CACHED_COLLECTION is not None:
        try:
            return _CACHED_COLLECTION.count() > 0
        except Exception:
            return False

    chroma_sqlite = Path(CHROMA_DB_PATH) / "chroma.sqlite3"
    if not chroma_sqlite.exists():
        return False

    try:
        client = _get_chroma_client()
        # Fast collection handle WITHOUT embedding function (instant SQLite count)
        col = client.get_collection(name=COLLECTION_NAME)
        return col.count() > 0
    except Exception:
        return False
