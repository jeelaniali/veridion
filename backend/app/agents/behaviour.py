"""Form-filling behaviour agent.

Looks at how the applicant filled the form (keystroke telemetry from the browser, no content):
paste events in identity fields, total completion time, keystroke-interval regularity
(scripts type at near-constant intervals) and the absence of any corrections.
Thresholds are hand-set heuristics, not learned.
"""
from __future__ import annotations

import statistics

from app.schemas import combine, detail, make_signal

ID_FIELDS = ("name", "aadhaar", "pan")
METHOD = ("Rule-based keystroke telemetry: paste events in identity fields, completion time, "
          "inter-key interval coefficient of variation, correction count")


def _fmt_secs(s: float) -> str:
    if s >= 90:
        return f"{s / 60:.1f} min"
    return f"{s:.0f} s"


def analyze_behaviour(behaviour: dict | None) -> dict:
    b = behaviour or {}
    fields = b.get("fields") or {}
    if not fields and not b.get("started_at"):
        return make_signal("behaviour", "Form behaviour", 0.2, 0.3,
                           "No form telemetry was captured", [detail("Telemetry", "missing", "warn")],
                           METHOD, features={"behaviour": 0.2})

    cues, details = [], []

    # 1. Pastes into identity fields
    pasted = [f for f in ID_FIELDS if int((fields.get(f) or {}).get("pastes") or 0) > 0]
    if pasted:
        cues.append(min(0.9, 0.45 + 0.2 * len(pasted)))
        details.append(detail("Pasted fields", ", ".join(pasted), "bad"))
    else:
        details.append(detail("Pasted fields", "none (typed by hand)", "ok"))

    # 2. Completion time
    total_s = None
    try:
        total_s = (float(b["submitted_at"]) - float(b["started_at"])) / 1000.0
    except (KeyError, TypeError, ValueError):
        pass
    if total_s is not None and total_s >= 0:
        if total_s < 30:
            cues.append(0.75)
            details.append(detail("Time to complete", _fmt_secs(total_s) + " (genuine users take minutes)", "bad"))
        elif total_s < 60:
            cues.append(0.5)
            details.append(detail("Time to complete", _fmt_secs(total_s) + " (unusually fast)", "warn"))
        else:
            details.append(detail("Time to complete", _fmt_secs(total_s), "ok"))

    # 3. Typing regularity across all fields
    intervals = []
    keys = backspaces = 0
    for f in fields.values():
        f = f or {}
        intervals += [float(x) for x in (f.get("intervals") or []) if isinstance(x, (int, float)) and 0 < x < 5000]
        keys += int(f.get("keys") or 0)
        backspaces += int(f.get("backspaces") or 0)
    if len(intervals) >= 8:
        mean = statistics.fmean(intervals)
        cv = statistics.pstdev(intervals) / mean if mean > 0 else 0.0
        if cv < 0.12:
            cues.append(0.8)
            details.append(detail("Keystroke rhythm", f"near-constant ({mean:.0f} ms, CV {cv:.2f}): bot-like", "bad"))
        elif cv < 0.25:
            cues.append(0.35)
            details.append(detail("Keystroke rhythm", f"very regular (CV {cv:.2f})", "warn"))
        else:
            details.append(detail("Keystroke rhythm", f"human-like variation (CV {cv:.2f})", "ok"))
    else:
        details.append(detail("Keystroke rhythm", "too few keystrokes to judge", "info"))

    # 4. Corrections
    if keys >= 20 and backspaces == 0:
        cues.append(0.25)
        details.append(detail("Corrections", f"0 in {keys} keystrokes", "warn"))
    else:
        details.append(detail("Corrections", f"{backspaces} backspaces in {keys} keystrokes", "ok" if keys else "info"))

    score = max(0.03, combine(cues))
    if score >= 0.6:
        summary = "Form filled like a script: " + ("pasted identity fields" if pasted else "machine-regular typing") + \
                  (f", done in {_fmt_secs(total_s)}" if total_s is not None and total_s < 60 else "")
    elif score >= 0.3:
        summary = "Some unusual form-filling behaviour"
    else:
        summary = "Form typed by hand at a human pace"
    conf = 0.55 + min(0.3, len(intervals) / 200.0)
    return make_signal("behaviour", "Form behaviour", score, conf, summary, details, METHOD,
                       features={"behaviour": score},
                       evidence={"total_s": round(total_s, 1) if total_s is not None else None,
                                 "pasted": pasted, "keys": keys, "backspaces": backspaces})
