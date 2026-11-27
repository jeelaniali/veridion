"""Routing policy: turns the calibrated risk, its interval and capture quality into a recommendation.

Rules (first match wins, after the hard rule):
  HARD  virtual camera with camera score >= 0.9 can never be approved
  R1    p >= 0.80 and interval lower bound >= 0.60          -> reject
  R2    p <  0.30 and capture quality good (>= 0.55)         -> approve (auto, fast-track concurrent audit)
  R3    capture quality poor (< 0.55) and p < 0.60           -> recapture (friction for fraudsters, not customers)
  R4    otherwise                                            -> live_call (agent-assisted V-CIP call)
  HOLD  an inconclusive check (e.g. AI-generated-ID heuristic says 'Check') blocks auto-approval -> live_call
Gemma never decides; this table does.
"""
from __future__ import annotations

GOOD_QUALITY = 0.55
STATUS = {"approve": "approved", "reject": "pending", "recapture": "pending", "live_call": "pending"}
LABELS = {"approve": "Approve", "reject": "Reject", "recapture": "Re-capture", "live_call": "Live agent call"}


def decide(p: float, interval, quality: float | None, camera_score: float | None = None,
           holds: list[str] | None = None) -> dict:
    lo, hi = (interval or [p, p])[:2]
    q = 0.5 if quality is None else float(quality)
    good = q >= GOOD_QUALITY
    cam = float(camera_score or 0.0)

    if p >= 0.8 and lo >= 0.6:
        d, rule = "reject", "R1"
        reason = f"Risk {p:.2f} with lower bound {lo:.2f}: confidently high."
    elif p < 0.3 and good:
        d, rule = "approve", "R2"
        reason = f"Risk {p:.2f} is low and capture quality {q:.2f} is good; auto-approved, queued for fast-track concurrent audit."
    elif not good and p < 0.6:
        d, rule = "recapture", "R3"
        reason = f"Capture quality {q:.2f} is too poor to judge (risk {p:.2f}); ask the applicant to re-capture in better light."
    else:
        d, rule = "live_call", "R4"
        reason = f"Risk {p:.2f} (interval {lo:.2f}-{hi:.2f}) is not decisive; route to a live agent call."

    if cam >= 0.9 and d == "approve":
        d, rule = "live_call", "HARD"
        reason = f"Virtual camera detected (camera score {cam:.2f}); policy forbids approval, routed to a live agent call."
    elif cam >= 0.9:
        reason += " Virtual camera detected: approval is blocked by policy."
    if holds and d == "approve":
        d, rule = "live_call", "HOLD"
        reason = (f"Risk {p:.2f} is low, but a check was inconclusive ({holds[0]}); "
                  "a human confirms on a live agent call instead of auto-approving.")

    return {"decision": d, "label": LABELS[d], "rule": rule, "reason": reason, "status": STATUS[d],
            "auto": d == "approve", "fast_track_audit": d == "approve"}
