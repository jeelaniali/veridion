"""Plain-English explanation of a session's signals.

Primary: a local Gemma model through Ollama (on-prem; nothing leaves the machine). It only
EXPLAINS the evidence: it is told not to decide, and its output is validated:
  * every number it writes must appear verbatim in the JSON it was given,
  * every [S#] citation must refer to a real signal and at least one must be present,
  * 2-6 sentences, no decision verbs (approve/reject/recommend/should be).
Any failure, timeout, or Ollama being absent -> deterministic template (source "template").
Env: VERIDION_LLM_MODEL (default gemma3:1b, CPU-friendly), VERIDION_LLM_TIMEOUT (seconds, default 45),
     VERIDION_OLLAMA_URL (default http://127.0.0.1:11434), VERIDION_LLM=off to disable.
"""
from __future__ import annotations

import json
import os
import re
import time

import httpx

OLLAMA = os.environ.get("VERIDION_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
_cache = {"t": 0.0, "model": None, "available": False}
NUM_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
CITE_RE = re.compile(r"\[S(\d+)\]")
FORBIDDEN = re.compile(r"\b(approve|approved|approval|reject|rejected|rejection|recommend\w*|should be)\b", re.I)


def llm_status(force: bool = False) -> dict:
    """{"available": bool, "model": str|None}; cached for 30 s; never raises."""
    if os.environ.get("VERIDION_LLM", "").lower() == "off":
        return {"available": False, "model": None}
    if not force and time.time() - _cache["t"] < 30:
        return {"available": _cache["available"], "model": _cache["model"]}
    want = os.environ.get("VERIDION_LLM_MODEL", "gemma3:1b")
    model = None
    try:
        r = httpx.get(f"{OLLAMA}/api/tags", timeout=1.5)
        names = [m.get("name", "") for m in r.json().get("models", [])]
        if want in names or f"{want}:latest" in names:
            model = want
        else:
            model = next((n for n in names if "gemma" in n.lower()), None)
    except Exception:
        model = None
    _cache.update(t=time.time(), model=model, available=model is not None)
    return {"available": model is not None, "model": model}


def _payload(signals, risk, capture) -> dict:
    return {
        "risk": {"score": risk.get("p"), "interval": risk.get("interval")},
        "top_contributors": [{"feature": c["label"], "points": round(c["value"], 2)}
                             for c in (risk.get("contributions") or [])[:5]],
        "capture_quality": round(float((capture or {}).get("quality", 0.0)), 2),
        "signals": [{"id": s["id"], "name": s["name"], "risk": s["score"], "confidence": s["confidence"],
                     "summary": s["summary"], "simulated": s.get("simulated", False)} for s in signals],
    }


def validate(text: str, source_json: str, signal_ids: set[str]) -> tuple[bool, str]:
    if not text or len(text) < 40:
        return False, "empty"
    cites = CITE_RE.findall(text)
    if not cites:
        return False, "no citations"
    if any(f"S{c}" not in signal_ids for c in cites):
        return False, "unknown citation"
    stripped = CITE_RE.sub("", text)
    for num in NUM_RE.findall(stripped):
        if num not in source_json:
            return False, f"number {num} not in input"
    n_sent = len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s])
    if not 2 <= n_sent <= 6:
        return False, "sentence count"
    if FORBIDDEN.search(text):
        return False, "decision language"
    return True, "ok"


def _ask_llm(model: str, payload_json: str) -> str:
    prompt = (
        "You are assisting a bank's video-KYC fraud reviewer. Below is JSON from independent detection agents.\n"
        "Write 3 to 5 plain-English sentences explaining which signals raise or lower the risk and why. "
        "Cite signals as [S1], [S2] etc. Only use numbers that appear in the JSON, copied exactly. "
        "Do NOT make or suggest a decision; do not use the words approve, reject or recommend. "
        "If a signal is simulated, say so. Output only the sentences.\n\nJSON:\n" + payload_json)
    timeout = float(os.environ.get("VERIDION_LLM_TIMEOUT", "45"))
    r = httpx.post(f"{OLLAMA}/api/generate", timeout=timeout,
                   json={"model": model, "prompt": prompt, "stream": False,
                         "options": {"temperature": 0.2, "num_predict": 260}})
    r.raise_for_status()
    return (r.json().get("response") or "").strip()


def _sig_for_feature(signals, feature):
    for s in signals:
        if feature in (s.get("features") or {}):
            return s
    return None


def _lc(s: str) -> str:
    """Lower-case the first letter unless the word is an acronym (ID, IP...)."""
    return s if s[:2].isupper() else s[:1].lower() + s[1:]


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def template_text(signals: list[dict], risk: dict, capture: dict | None) -> str:
    p = risk.get("p", 0.0)
    lo, hi = (risk.get("interval") or [p, p])[:2]
    contribs = risk.get("contributions") or []
    ups = [c for c in contribs if c["value"] > 0.01][:2]
    downs = [c for c in contribs if c["value"] < -0.01][:1]
    out = []

    if ups:
        drv = _join([f"{_lc(c['label'])} (+{c['value']:.2f})" for c in ups])
        out.append(f"Estimated identity risk is {p:.2f} (interval {lo:.2f}-{hi:.2f}), pushed up mainly by {drv}.")
    else:
        out.append(f"Estimated identity risk is {p:.2f} (interval {lo:.2f}-{hi:.2f}); no feature pushed it materially above the baseline.")

    risky = sorted([s for s in signals if s["score"] >= 0.3], key=lambda s: -s["score"] * (0.5 + s["confidence"]))
    for s in risky[:3]:
        bad = next((d for d in s.get("details", []) if d.get("level") == "bad"), None) or \
            next((d for d in s.get("details", []) if d.get("level") == "warn"), None)
        extra = f" ({bad['k']}: {bad['v']})" if bad and bad["v"] not in s["summary"] else ""
        out.append(f"{s['name']} [{s['id']}] scored {s['score']:.2f}: {s['summary'].rstrip('.')}{extra}.")
    if not risky and signals:
        top = max(signals, key=lambda s: s["score"])
        out.append(f"No agent raised a strong flag; the highest was {_lc(top['name'])} [{top['id']}] at {top['score']:.2f}.")

    calm = sorted([s for s in signals if s["score"] < 0.2 and s["confidence"] >= 0.5], key=lambda s: -s["confidence"])
    if calm:
        names = _join([f"{_lc(s['name'])} [{s['id']}]" for s in calm[:2]])
        lead = "On the reassuring side" if risky else "Supporting this"
        out.append(f"{lead}, {names} looked normal.")
    if downs and risky:
        out.append(f"{downs[0]['label']} pulled the risk down by {abs(downs[0]['value']):.2f}.")

    q = (capture or {}).get("quality")
    if q is not None and q < 0.55:
        out.append(f"Capture quality was poor ({q:.2f}), so the liveness signals are less reliable than usual.")
    sim = [s["id"] for s in signals if s.get("simulated")]
    if sim and len(sim) == len(signals):
        out.append("All signals here come from simulated demo telemetry, not a live capture.")
    elif sim:
        out.append(f"Signals {_join(['[' + i + ']' for i in sim])} were computed on simulated demo telemetry, not a live capture.")
    return " ".join(out[:6])


def counterfactual_text(cf: dict | None) -> str:
    if not cf:
        return ""
    if cf.get("direction") == "down":
        return (f"If {_lc(cf['label'])} [{cf['signal_id']}] had looked genuine, estimated risk would fall "
                f"from {cf['from_p']:.2f} to {cf['to_p']:.2f}.")
    return (f"If {_lc(cf['label'])} [{cf['signal_id']}] had looked fraud-like, estimated risk would rise "
            f"from {cf['from_p']:.2f} to {cf['to_p']:.2f}.")


def explain(signals: list[dict], risk: dict, capture: dict | None = None, cf: dict | None = None,
            use_llm: bool = True) -> dict:
    cf_text = counterfactual_text(cf)
    status = llm_status() if use_llm else {"available": False, "model": None}
    if status["available"]:
        payload_json = json.dumps(_payload(signals, risk, capture), ensure_ascii=False)
        try:
            text = _ask_llm(status["model"], payload_json)
            ok, why = validate(text, payload_json, {s["id"] for s in signals})
            if ok:
                return {"text": text, "source": status["model"], "counterfactual": cf_text}
            fallback_reason = f"LLM output failed validation ({why})"
        except Exception as e:  # timeout, connection refused, bad JSON
            fallback_reason = f"LLM unavailable ({type(e).__name__})"
    else:
        fallback_reason = "LLM not running"
    return {"text": template_text(signals, risk, capture), "source": "template",
            "counterfactual": cf_text, "fallback_reason": fallback_reason}
