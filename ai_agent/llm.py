"""Optional LLM advisory layer (the only module that talks to an LLM API).

Offline-safe by contract: with no ``GEMINI_API_KEY`` (or on any network /
HTTP / response-shape failure) every function returns ``(None, status)``
and the deterministic agents carry on without it.  No agent *depends* on
this module; it only enriches planner/triage reasoning with free text.
"""
import os

DEFAULT_MODEL = "gemini-2.0-flash"

_GENERIC_PROMPT = (
    "You are a senior DFx (DFT/DfV) verification engineer. Analyse the "
    "following scan/JTAG DFx verification run summary. Give concise bullet "
    "points: likely root causes, which RTL files/lines to inspect, and "
    "concrete next actions. Do not invent signal names not present in the "
    "summary.\n\n")


def llm_available():
    """True when an API key is configured (says nothing about network)."""
    return bool(os.environ.get("GEMINI_API_KEY"))


def llm_analyze(summary_text, system_prompt=None, max_chars=6000):
    """Optional Gemini analysis. Returns (text_or_None, status_string)."""
    api_key = os.environ.get("GEMINI_API_KEY")
    model = os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
    if not api_key:
        return None, "skipped: GEMINI_API_KEY not set"
    try:
        import requests
        prompt = (system_prompt or _GENERIC_PROMPT) + summary_text[:max_chars]
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{model}:generateContent?key={api_key}")
        resp = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=30)
        if resp.status_code != 200:
            return None, f"failed: HTTP {resp.status_code}"
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return text.strip(), f"ok (model={model})"
    except Exception as exc:  # network down, bad key, shape change -> fall back
        return None, f"failed: {type(exc).__name__}: {str(exc)[:160]}"
