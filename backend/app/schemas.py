"""Shared shapes for Veridion agents.

Every agent returns a *Signal* dict (see docs/CONTRACT.md). `make_signal` builds one
with defaults so the shape never drifts. FEATURES is the ordered list of risk-model
inputs (each 0..1, 1 = fraud-like).
"""
from __future__ import annotations

FEATURES: list[str] = [
    "camera", "deepfake", "replay", "flash", "challenge",
    "doc_tamper", "field_mismatch", "face_mismatch",
    "device_reuse", "velocity", "network", "behaviour", "ring",
]

FEATURE_LABELS: dict[str, str] = {
    "camera": "Camera provenance",
    "deepfake": "Face-swap artefacts",
    "replay": "Screen replay",
    "flash": "Flash-response timing",
    "challenge": "Random challenge",
    "doc_tamper": "Document tampering",
    "field_mismatch": "ID vs typed details",
    "face_mismatch": "ID photo vs selfie",
    "device_reuse": "Device reuse",
    "velocity": "Application velocity",
    "network": "Network / location",
    "behaviour": "Form-filling behaviour",
    "ring": "Linked to a ring",
}

AGENTS = ["camera", "deepfake", "replay", "flash", "challenge", "document", "device", "behaviour", "links"]
LEVELS = ("ok", "warn", "bad", "info")


def clamp01(x) -> float:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    if x != x:  # NaN
        return 0.0
    return max(0.0, min(1.0, x))


def level_for(score: float) -> str:
    """Map a 0..1 risk score to a display level."""
    if score >= 0.6:
        return "bad"
    if score >= 0.3:
        return "warn"
    return "ok"


def detail(k: str, v, level: str = "info") -> dict:
    return {"k": str(k), "v": str(v), "level": level if level in LEVELS else "info"}


def make_signal(agent: str, name: str, score: float, confidence: float, summary: str,
                details: list | None = None, method: str = "", simulated: bool = False,
                features: dict | None = None, evidence: dict | None = None, id: str = "") -> dict:
    return {
        "id": id,
        "agent": agent,
        "name": name,
        "score": round(clamp01(score), 3),
        "confidence": round(clamp01(confidence), 3),
        "summary": summary,
        "details": list(details or []),
        "method": method,
        "simulated": bool(simulated),
        "features": {k: round(clamp01(v), 3) for k, v in (features or {}).items()},
        "evidence": dict(evidence or {}),
    }


def combine(scores) -> float:
    """Noisy-OR combination of independent risk cues."""
    p = 1.0
    for s in scores:
        p *= 1.0 - clamp01(s)
    return 1.0 - p
