"""Liveness agents for Veridion (builder B).

Public functions (see docs/CONTRACT.md):
    camera_provenance(device)            -> Signal (agent="camera")
    flash_response(flash)                -> Signal (agent="flash")   <- signature check
    deepfake_check(frames)               -> Signal (agent="deepfake")
    replay_check(frames)                 -> Signal (agent="replay")
    challenge_check(challenge, turn, speak) -> Signal (agent="challenge")
    capture_quality(frames)              -> dict (NOT a Signal)
    detect_faces(img_bgr)                -> list[(x, y, w, h)]

Every score is a RISK in 0..1 (1 = fraud-like). None of the thresholds here are
fitted on labelled data: they are engineering defaults chosen from physics /
camera-pipeline reasoning and are documented next to each constant. No accuracy
figures are claimed.
"""
from __future__ import annotations

import base64
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

# ---------------------------------------------------------------------------
# Signal helper (inline, per contract: do not import builder C's schemas)
# ---------------------------------------------------------------------------


def _clip01(x: float) -> float:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(x):
        return 0.0
    return max(0.0, min(1.0, x))


def _signal(agent: str, name: str, score: float, confidence: float, summary: str,
            details: list[dict], method: str, features: dict | None = None,
            evidence: dict | None = None, simulated: bool = False) -> dict:
    score = round(_clip01(score), 3)
    return {
        "id": "",
        "agent": agent,
        "name": name,
        "score": score,
        "confidence": round(_clip01(confidence), 3),
        "summary": summary,
        "details": details,
        "method": method,
        "simulated": bool(simulated),
        "features": features if features is not None else {agent: score},
        "evidence": evidence or {},
    }


def _row(k: str, v: Any, level: str = "info") -> dict:
    return {"k": k, "v": str(v), "level": level}


def _ramp(x: float, lo: float, hi: float) -> float:
    """0 at x<=lo, 1 at x>=hi, linear in between."""
    if hi == lo:
        return 1.0 if x >= hi else 0.0
    return _clip01((x - lo) / (hi - lo))


# ---------------------------------------------------------------------------
# Camera provenance
# ---------------------------------------------------------------------------

VIRTUAL_CAMERAS = [
    "obs virtual camera", "obs-camera", "obs cam", "obs",
    "manycam", "snap camera", "snapcamera", "xsplit", "vcam",
    "e2esoft", "splitcam", "camtwist", "mmhmm", "nvidia broadcast",
    "virtual", "droidcam", "iriun", "epoccam", "camo", "youcam",
    "chromacam", "avatarify", "deepfacelive", "fake webcam", "akvcam",
    "v4l2loopback", "unity video capture", "streamlabs", "vmix",
    "webcamoid", "logi capture", "elgato camera hub", "facerig",
]
# Words that are matched only as whole tokens (short names that would
# otherwise collide with real device names).
_TOKEN_ONLY = {"obs", "camo", "vcam"}

# Frame-interval thresholds (ms). A real sensor driven by its own clock and
# delivered through USB/OS scheduling shows ~0.5-3 ms interval std. A purely
# software source (file player, virtual camera timer) often emits frames on a
# perfect timer. Std < 0.2 ms over >= 60 intervals is therefore suspicious.
# Coefficient of variation > 0.5 means wildly irregular delivery (heavy
# processing in the path, dropped frames) which is a weaker signal.
JITTER_TOO_PERFECT_MS = 0.2
JITTER_MIN_INTERVALS = 60
INTERVAL_CV_IRREGULAR = 0.5


def _virtual_match(label: str) -> str | None:
    low = (label or "").lower()
    if not low:
        return None
    tokens = set("".join(c if c.isalnum() else " " for c in low).split())
    for v in VIRTUAL_CAMERAS:
        if v in _TOKEN_ONLY:
            if v in tokens:
                return v
        elif v in low:
            return v
    return None


def camera_provenance(device: dict | None) -> dict:
    device = device if isinstance(device, dict) else {}
    details: list[dict] = []
    risks: list[float] = []
    reasons: list[str] = []
    evidence_points = 0

    label = str(device.get("track_label") or "").strip()
    if label:
        evidence_points += 1
        hit = _virtual_match(label)
        if hit:
            risks.append(0.95)
            reasons.append(f"Virtual camera '{label}' is the active video source")
            details.append(_row("Active camera", f"{label} (matches virtual camera '{hit}')", "bad"))
        else:
            details.append(_row("Active camera", f"{label} (not on the virtual-camera list)", "ok"))
    else:
        details.append(_row("Active camera", "No track label reported", "warn"))
        risks.append(0.25)

    devices = [str(d) for d in (device.get("devices") or []) if d]
    others = [d for d in devices if d != label and _virtual_match(d)]
    if devices:
        evidence_points += 1
    if others:
        risks.append(0.3)
        reasons.append("virtual camera software installed")
        details.append(_row("Other video devices", f"Virtual device present but not selected: {', '.join(others)}", "warn"))
    elif devices:
        details.append(_row("Other video devices", f"{len(devices)} device(s), none virtual", "ok"))

    iv = np.asarray([x for x in (device.get("frame_intervals") or [])
                     if isinstance(x, (int, float)) and 0 < x < 2000], dtype=float)
    if iv.size >= 10:
        evidence_points += 1
        mean, std = float(iv.mean()), float(iv.std())
        cv = std / mean if mean > 0 else 0.0
        txt = f"mean {mean:.1f} ms, std {std:.2f} ms over {iv.size} frames"
        if iv.size >= JITTER_MIN_INTERVALS and std < JITTER_TOO_PERFECT_MS:
            risks.append(0.6)
            reasons.append("frame timing is machine-perfect (synthetic source)")
            details.append(_row("Frame timing", txt + " - suspiciously perfect, typical of a software source", "bad"))
        elif cv > INTERVAL_CV_IRREGULAR:
            risks.append(0.35)
            reasons.append("frame timing is highly irregular")
            details.append(_row("Frame timing", txt + " - highly irregular delivery", "warn"))
        else:
            details.append(_row("Frame timing", txt + " - normal sensor jitter", "ok"))
    else:
        details.append(_row("Frame timing", "Not enough frame intervals reported", "info"))

    if "has_capabilities" in device:
        evidence_points += 1
        if device.get("has_capabilities") is False:
            risks.append(0.3)
            reasons.append("camera exposes no capabilities")
            details.append(_row("Camera capabilities", "Not exposed (common for virtual/injected streams)", "warn"))
        else:
            details.append(_row("Camera capabilities", "Exposed normally", "ok"))

    settings = device.get("settings") or {}
    if isinstance(settings, dict) and settings:
        w, h, fr = settings.get("width"), settings.get("height"), settings.get("frameRate")
        details.append(_row("Stream settings", f"{w}x{h} @ {fr} fps", "info"))

    if device.get("webdriver") is True:
        evidence_points += 1
        risks.append(0.8)
        reasons.append("browser is under automation (navigator.webdriver)")
        details.append(_row("Browser automation", "navigator.webdriver = true", "bad"))
    elif "webdriver" in device:
        evidence_points += 1
        details.append(_row("Browser automation", "Not detected", "ok"))

    # Noisy-OR fusion with a small base rate.
    p_ok = 1.0 - 0.05
    for r in risks:
        p_ok *= (1.0 - r)
    score = 1.0 - p_ok
    confidence = 0.2 + 0.15 * min(evidence_points, 5)
    if any(r >= 0.9 for r in risks):
        confidence = max(confidence, 0.9)

    if reasons:
        summary = reasons[0][0].upper() + reasons[0][1:]
        if len(reasons) > 1:
            summary += f" (+{len(reasons) - 1} more)"
    elif not device:
        summary = "No device telemetry received"
        score, confidence = 0.3, 0.1
    else:
        summary = f"Physical camera '{label or 'unknown'}' with normal frame timing"

    return _signal("camera", "Camera provenance", score, confidence, summary, details,
                   "Track label vs known virtual-camera list; other devices; frame-interval jitter; "
                   "capabilities; navigator.webdriver")


# ---------------------------------------------------------------------------
# Flash-response timing (signature check)
# ---------------------------------------------------------------------------

FLASH_GRID_MS = 5.0          # uniform resampling grid
FLASH_MAX_LAG_MS = 500.0     # cross-correlation search range 0..500 ms
FLASH_MIN_SAMPLES = 20       # below this: "not enough data"
# Thresholds (engineering defaults, not fitted):
#  * Real webcams: skin chromaticity follows the screen after ~60-215 ms (MacBook camera measured 199 ms)
#    (sensor exposure + ISP + browser pipeline + display latency).
#  * A live face-swap adds a model inference step (typically 50-200 ms) and
#    frame-to-frame variable latency, so lag > 250 ms or jitter > 60 ms is
#    "elevated".
#  * A replayed/injected file does not see the screen at all: peak normalised
#    correlation stays near chance (< 0.3 here, given ~8 transitions).
FLASH_AMP_NONE = 0.30
FLASH_AMP_WEAK = 0.50
FLASH_LAG_ELEVATED_MS = 250.0
FLASH_LAG_TOO_FAST_MS = 30.0   # faster than any real capture+display pipeline
FLASH_JITTER_ELEVATED_MS = 60.0
FLASH_HIGHPASS_MS = 800.0      # remove drift slower than ~1 s (AE/AWB, head motion)
FLASH_SURROGATES = 40          # shuffled-colour schedules for the chance-level null
FLASH_MIN_MARGIN = 0.15        # true-order correlation must beat the null's 95th pct by this
FLASH_MIN_CONSISTENCY = 0.5    # fraction of transitions with a step in the right direction


def _flash_not_enough(reason: str, n: int) -> dict:
    return _signal("flash", "Flash-response timing", 0.5, 0.1,
                   f"Flash response: not enough data ({reason})",
                   [_row("Samples", n, "warn"), _row("Status", "not enough data", "warn")],
                   "Screen colour-flash vs skin chromaticity cross-correlation (lag, amplitude, jitter)",
                   evidence={"lag_ms": None, "jitter_ms": None, "amplitude": None,
                             "schedule": [], "response": []})


def _parse_schedule(schedule) -> list[tuple[float, float, np.ndarray]]:
    out = []
    for item in schedule or []:
        if not isinstance(item, dict):
            continue
        try:
            t0, t1 = float(item["t0"]), float(item["t1"])
            col = np.asarray(item.get("color", [0, 0, 0]), dtype=float)[:3]
        except (KeyError, TypeError, ValueError):
            continue
        if t1 > t0 and col.size == 3:
            out.append((t0, t1, col))
    out.sort(key=lambda x: x[0])
    return out


def _parse_samples(samples) -> tuple[np.ndarray, np.ndarray]:
    ts, rgb = [], []
    for s in samples or []:
        if not isinstance(s, dict):
            continue
        try:
            t, r, g, b = float(s["t"]), float(s["r"]), float(s["g"]), float(s["b"])
        except (KeyError, TypeError, ValueError):
            continue
        if all(math.isfinite(v) for v in (t, r, g, b)):
            ts.append(t)
            rgb.append((r, g, b))
    if not ts:
        return np.zeros(0), np.zeros((0, 3))
    t = np.asarray(ts)
    c = np.asarray(rgb)
    order = np.argsort(t, kind="stable")
    t, c = t[order], c[order]
    keep = np.concatenate([[True], np.diff(t) > 0])  # drop duplicate timestamps
    return t[keep], c[keep]


def _chroma(rgb: np.ndarray) -> np.ndarray:
    s = rgb.sum(axis=-1, keepdims=True)
    return rgb / np.maximum(s, 1e-6)


def _downsample(t: np.ndarray, c: np.ndarray, n: int = 300) -> list[dict]:
    if t.size == 0:
        return []
    idx = np.unique(np.linspace(0, t.size - 1, min(n, t.size)).round().astype(int))
    return [{"t": round(float(t[i]), 1), "r": round(float(c[i, 0]), 4),
             "g": round(float(c[i, 1]), 4), "b": round(float(c[i, 2]), 4)} for i in idx]


def _transition_lags(grid: np.ndarray, obs: np.ndarray, sched, lag: float) -> tuple[list[float], int, int]:
    """Per-transition response lag: time after each schedule transition at which
    the observed chromaticity (projected on the step direction) crosses halfway
    between the plateau before and the plateau after. Also returns how many
    transitions showed a step in the expected direction (consistency) and how
    many were testable."""
    lags: list[float] = []
    consistent = tested = 0
    exp_c = [_chroma((col + 20.0)[None, :])[0] for _, _, col in sched]
    for i in range(len(sched) - 1):
        t0a, t1a, _ = sched[i]
        t0b, t1b, _ = sched[i + 1]
        if t0b - t1a > 50:          # not contiguous: skip
            continue
        T = t0b
        d = exp_c[i + 1] - exp_c[i]
        nd = float(np.linalg.norm(d))
        if nd < 0.02:               # colours too similar in chromaticity
            continue
        d = d / nd
        s = obs[:, 0] * d[0] + obs[:, 1] * d[1] + obs[:, 2] * d[2]
        da, db = t1a - t0a, t1b - t0b
        before = (grid >= T + lag - 0.45 * da) & (grid <= T + lag - 0.08 * da)
        after = (grid >= t1b + lag - 0.45 * db) & (grid <= t1b + lag - 0.08 * db)
        if before.sum() < 3 or after.sum() < 3:
            continue
        tested += 1
        a, b = float(np.median(s[before])), float(np.median(s[after]))
        noise = float(np.std(s[before]) + np.std(s[after])) / 2 + 1e-9
        if b - a <= 0.5 * noise:    # expected step should increase s
            continue
        consistent += 1
        if b - a < 3 * noise:       # too noisy to time this transition
            continue
        h = (a + b) / 2
        half = 0.7 * min(da, db)
        win = (grid >= max(T, T + lag - half)) & (grid <= T + lag + half)
        gw, sw = grid[win], s[win]
        if sw.size >= 7:            # ~30 ms box smoothing against sensor noise
            sw = np.convolve(np.pad(sw, 3, mode="edge"), np.ones(7) / 7, mode="valid")
        if sw.size < 3 or sw[0] >= h:
            continue
        above = sw >= h
        idx = np.flatnonzero(above[1:] & ~above[:-1])
        if idx.size == 0:
            continue
        k = idx[0]
        y0, y1 = sw[k], sw[k + 1]
        frac = (h - y0) / (y1 - y0) if y1 != y0 else 0.0
        lags.append(float(gw[k] + frac * (gw[k + 1] - gw[k]) - T))
    return lags, consistent, tested


def _expected(grid: np.ndarray, sched, colours, hp_win: int) -> np.ndarray | None:
    """Expected skin chromaticity on the grid (screen chromaticity with a +20
    per-channel offset standing in for ambient light / skin albedo), drift
    removed and zero-mean. None if the schedule has no chromatic contrast."""
    exp = np.zeros((grid.size, 3))
    filled = np.zeros(grid.size, bool)
    for (t0_, t1_, _), col in zip(sched, colours):
        m = (grid >= t0_) & (grid < t1_)
        exp[m] = _chroma((np.asarray(col, float) + 20.0)[None, :])[0]
        filled |= m
    if not filled.any():
        return None
    exp[~filled] = exp[filled].mean(axis=0)
    e = _highpass(exp, hp_win)
    e = e - e.mean(axis=0)
    return e if np.linalg.norm(e) > 1e-9 else None


def _highpass(x: np.ndarray, win: int) -> np.ndarray:
    """Remove slow drift (moving average over `win` samples, reflect-padded)."""
    if x.shape[0] <= 3 or win < 3:
        return x - x.mean(axis=0)
    win = min(win, x.shape[0] - 1) | 1
    pad = win // 2
    xp = np.pad(x, ((pad, pad), (0, 0)), mode="reflect")
    k = np.ones(win) / win
    ma = np.stack([np.convolve(xp[:, c], k, mode="valid") for c in range(x.shape[1])], axis=1)
    return x - ma


def flash_response(flash: dict | None) -> dict:
    flash = flash if isinstance(flash, dict) else {}
    sched = _parse_schedule(flash.get("schedule"))
    t, rgb = _parse_samples(flash.get("samples"))
    n = int(t.size)
    if not sched:
        return _flash_not_enough("no flash schedule", n)
    if n < FLASH_MIN_SAMPLES:
        return _flash_not_enough(f"only {n} samples", n)

    s0, s1 = sched[0][0], sched[-1][1]
    if t[0] > s0 + 100 or t[-1] < s1 - 100:
        # samples must cover the flash window
        covered = np.mean((t >= s0) & (t <= s1)) if n else 0
        if covered < 0.5 or t[-1] < s0 or t[0] > s1:
            return _flash_not_enough("samples do not cover the flash window", n)

    obs_c = _chroma(rgb)
    grid = np.arange(s0, s1, FLASH_GRID_MS)
    # Expected skin chromaticity follows screen chromaticity (offset +20 per
    # channel models ambient light / skin albedo so pure black stays defined).
    hp_win = int(FLASH_HIGHPASS_MS / FLASH_GRID_MS)
    colours = [c for _, _, c in sched]
    e = _expected(grid, sched, colours, hp_win)
    if e is None:
        return _flash_not_enough("flash colours have no chromatic contrast", n)

    full_grid = np.arange(s0, s1 + FLASH_MAX_LAG_MS + FLASH_GRID_MS, FLASH_GRID_MS)
    obs_full = np.stack([np.interp(full_grid, t, obs_c[:, k]) for k in range(3)], axis=1)
    obs_hp = _highpass(obs_full, hp_win)
    lag_steps = int(FLASH_MAX_LAG_MS / FLASH_GRID_MS)
    win = np.lib.stride_tricks.sliding_window_view(obs_hp, grid.size, axis=0)[:lag_steps + 1]  # (L, 3, G)
    win_c = win - win.mean(axis=2, keepdims=True)
    win_n = np.sqrt((win_c ** 2).sum(axis=(1, 2)))
    win_n[win_n < 1e-12] = np.inf

    def xcorr(ev: np.ndarray) -> np.ndarray:
        return np.einsum("lcg,gc->l", win_c, ev) / (np.linalg.norm(ev) * win_n)

    corr = xcorr(e)
    # Surrogate null: same timing, colours shuffled. A face that really
    # reflects the screen matches the TRUE order far better than shuffles;
    # drift in a replayed video matches true and shuffled orders equally.
    rng = np.random.default_rng(1234)
    null = []
    for _ in range(FLASH_SURROGATES):
        perm = rng.permutation(len(colours))
        if np.all(perm == np.arange(len(colours))):
            continue
        es = _expected(grid, sched, [colours[i] for i in perm], hp_win)
        if es is not None:
            null.append(float(xcorr(es).max()))
    null_p95 = float(np.percentile(null, 95)) if null else 0.0
    best = int(np.argmax(corr))
    amplitude = max(0.0, float(corr[best]))
    # Parabolic refinement of the peak
    lag_ms = best * FLASH_GRID_MS
    if 0 < best < lag_steps:
        y0, y1, y2 = corr[best - 1], corr[best], corr[best + 1]
        den = y0 - 2 * y1 + y2
        if abs(den) > 1e-12:
            lag_ms += 0.5 * (y0 - y2) / den * FLASH_GRID_MS
    tl, consistent, tested = _transition_lags(full_grid, obs_full, sched, lag_ms)
    # A real camera shows a step in the expected colour direction at (nearly)
    # every transition; a coincidental correlation with drift does not.
    consistency = consistent / tested if tested else 0.0
    raw_amplitude = amplitude
    margin = raw_amplitude - null_p95
    inconsistent = amplitude >= FLASH_AMP_NONE and (
        (tested >= 4 and consistency < FLASH_MIN_CONSISTENCY) or margin < FLASH_MIN_MARGIN)
    if inconsistent:
        amplitude = min(amplitude, FLASH_AMP_NONE - 0.01)
    if amplitude < FLASH_AMP_NONE:
        tl = []
    # Robust spread (1.4826 * MAD) so one noisy crossing does not dominate.
    jitter_ms = float(1.4826 * np.median(np.abs(np.asarray(tl) - np.median(tl)))) if len(tl) >= 3 else None
    median_tl = float(np.median(tl)) if tl else None

    mean_level = float(rgb.mean())
    span_ms = float(t[-1] - t[0])
    fps = (n - 1) / span_ms * 1000 if span_ms > 0 else 0.0

    # ---- risk scoring -----------------------------------------------------
    details = [
        _row("Response lag", f"{lag_ms:.0f} ms", "ok"),
        _row("Response strength", f"{amplitude:.2f} (normalised correlation)", "ok"),
        _row("Lag jitter", "n/a (too few clean transitions)" if jitter_ms is None
             else f"{jitter_ms:.0f} ms over {len(tl)} transitions", "ok"),
        _row("Consistent transitions", f"{consistent}/{tested}", "ok" if consistency >= 0.7 else "warn"),
        _row("Chance level (shuffled flash order, 95th pct)", f"{null_p95:.2f}", "info"),
        _row("Samples", f"{n} frames (~{fps:.0f} fps), mean level {mean_level:.0f}/255", "info"),
    ]
    if amplitude < FLASH_AMP_NONE:
        score = 0.85 + 0.1 * (FLASH_AMP_NONE - amplitude) / FLASH_AMP_NONE
        if inconsistent:
            summary = (f"Skin colour does not follow the flash order (correlation {raw_amplitude:.2f} is no "
                       f"better than shuffled orders, {consistent}/{tested} transitions consistent); "
                       "consistent with a replayed or injected video")
        else:
            summary = (f"No skin response to the screen flashes (correlation {amplitude:.2f}); "
                       "consistent with a replayed or injected video")
        details[1] = _row("Response strength", f"{raw_amplitude:.2f} (normalised correlation)", "bad")
        details[0] = _row("Response lag", "no correlated response", "bad")
        details[2]["level"] = "info"
    else:
        lag_risk = max(_ramp(lag_ms, 215.0, 275.0), _ramp(-lag_ms, -FLASH_LAG_TOO_FAST_MS, 0.0) * 0.6)
        jit_risk = _ramp(jitter_ms, 35.0, 65.0) if jitter_ms is not None else 0.0
        weak_risk = max(_ramp(-amplitude, -FLASH_AMP_WEAK, -FLASH_AMP_NONE),
                        _ramp(-margin, -0.25, -FLASH_MIN_MARGIN))
        score = min(0.97, 0.08 + 0.72 * max(lag_risk, jit_risk) + 0.1 * min(lag_risk, jit_risk)
                    + 0.25 * weak_risk)
        problems = []
        if lag_ms > FLASH_LAG_ELEVATED_MS:
            problems.append(f"slow response ({lag_ms:.0f} ms vs 60-215 ms for a real webcam (MacBook camera measured 199 ms))")
            details[0]["level"] = "bad"
        elif lag_ms > 215:
            details[0]["level"] = "warn"
        elif lag_ms < FLASH_LAG_TOO_FAST_MS:
            problems.append(f"implausibly fast response ({lag_ms:.0f} ms)")
            details[0]["level"] = "warn"
        if jitter_ms is not None and jitter_ms > FLASH_JITTER_ELEVATED_MS:
            problems.append(f"variable latency (jitter {jitter_ms:.0f} ms)")
            details[2]["level"] = "bad"
        elif jitter_ms is not None and jitter_ms > 40:
            details[2]["level"] = "warn"
        if amplitude < FLASH_AMP_WEAK:
            details[1]["level"] = "warn"
            problems.append(f"weak response ({amplitude:.2f})")
        if problems:
            summary = "Flash response suggests extra processing in the video path: " + "; ".join(problems)
        else:
            summary = (f"Skin follows the screen flashes after {lag_ms:.0f} ms"
                       + (f" with {jitter_ms:.0f} ms jitter" if jitter_ms is not None else "")
                       + ", as a live camera does")

    # ---- confidence ---------------------------------------------------------
    samp_f = _ramp(n, FLASH_MIN_SAMPLES, 120)
    light_f = 0.4 + 0.6 * _ramp(mean_level, 25.0, 70.0)    # dark capture -> less sure
    if amplitude < FLASH_AMP_NONE:
        amp_f = light_f                                       # "no response" is only credible in good light
    else:
        amp_f = 0.5 + 0.5 * _ramp(amplitude, FLASH_AMP_NONE, 0.7)
        if jitter_ms is None:
            amp_f *= 0.8
    confidence = 0.1 + 0.85 * samp_f * amp_f * (1.0 if amplitude < FLASH_AMP_NONE else light_f ** 0.5)
    if mean_level < 40:
        details.append(_row("Lighting", "Dark capture: flash response is harder to measure", "warn"))

    evidence = {
        "lag_ms": round(lag_ms, 1) if amplitude >= FLASH_AMP_NONE else None,
        "jitter_ms": round(jitter_ms, 1) if jitter_ms is not None else None,
        "amplitude": round(raw_amplitude, 3),
        "consistent_transitions": [consistent, tested],
        "null_p95": round(null_p95, 3),
        "transition_lags_ms": [round(x, 1) for x in tl],
        "median_transition_lag_ms": round(median_tl, 1) if median_tl is not None else None,
        "schedule": [{"t0": round(a, 1), "t1": round(b, 1), "color": [int(v) for v in c]} for a, b, c in sched],
        "response": _downsample(t, obs_c, 300),
        "response_units": "chromaticity (r/(r+g+b) etc.)",
        "correlation": [{"lag": int(i * FLASH_GRID_MS * 4), "c": round(float(corr[i * 4]), 3)}
                        for i in range(len(corr) // 4 + 1) if i * 4 < len(corr)],
    }
    method = ("Random screen colour flashes; skin chromaticity resampled to a 5 ms grid and "
              "cross-correlated (drift removed) with the schedule over 0-500 ms lags and compared with "
              "40 shuffled-colour schedules (chance level); per-transition half-level crossings give "
              "jitter (robust MAD). Thresholds: no response < 0.30 corr or < chance+0.15; lag > 250 ms or "
              "jitter > 60 ms elevated (engineering defaults, not fitted).")
    return _signal("flash", "Flash-response timing", score, confidence, summary, details, method,
                   evidence=evidence)


# ---------------------------------------------------------------------------
# Face detection helpers
# ---------------------------------------------------------------------------

_MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "face_detection_yunet_2023mar.onnx"
_yunet = None
_yunet_failed = False
_haar = None
_haar_failed = False


def _get_yunet():
    global _yunet, _yunet_failed
    if _yunet is None and not _yunet_failed:
        try:
            if _MODEL_PATH.exists() and hasattr(cv2, "FaceDetectorYN"):
                _yunet = cv2.FaceDetectorYN.create(str(_MODEL_PATH), "", (320, 320), 0.7, 0.3, 50)
            else:
                _yunet_failed = True
        except Exception:
            _yunet_failed = True
    return _yunet


def _get_haar():
    global _haar, _haar_failed
    if _haar is None and not _haar_failed:
        try:
            path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if hasattr(cv2, "CascadeClassifier") and path.exists():
                c = cv2.CascadeClassifier(str(path))
                _haar = c if not c.empty() else None
            _haar_failed = _haar is None
        except Exception:
            _haar_failed = True
    return _haar


def _to_bgr(img) -> np.ndarray | None:
    """Accept BGR/gray ndarray, or a base64 data URL / raw bytes; return BGR uint8."""
    if img is None:
        return None
    if isinstance(img, (str, bytes, bytearray)):
        try:
            if isinstance(img, str):
                payload = img.split(",", 1)[1] if img.startswith("data:") else img
                raw = base64.b64decode(payload)
            else:
                raw = bytes(img)
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        except Exception:
            return None
        if img is None:
            return None
    if not isinstance(img, np.ndarray) or img.size == 0 or img.ndim not in (2, 3):
        return None
    if img.dtype != np.uint8:
        img = np.clip(img, 0, 255).astype(np.uint8)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    elif img.shape[2] != 3:
        return None
    if min(img.shape[:2]) < 16:
        return None
    return img


def _detect_full(img_bgr) -> list[dict]:
    """Faces with optional landmarks: [{"box":(x,y,w,h), "score":f, "lm":ndarray(5,2)|None}]"""
    img = _to_bgr(img_bgr)
    if img is None:
        return []
    h, w = img.shape[:2]
    det = _get_yunet()
    out: list[dict] = []
    if det is not None:
        try:
            scale = 1.0
            work = img
            if max(h, w) > 960:
                scale = 960.0 / max(h, w)
                work = cv2.resize(img, (int(w * scale), int(h * scale)))
            det.setInputSize((work.shape[1], work.shape[0]))
            _, faces = det.detect(work)
            if faces is not None:
                for f in faces:
                    x, y, fw, fh = (f[:4] / scale)
                    x0, y0 = max(0, int(x)), max(0, int(y))
                    x1, y1 = min(w, int(x + fw)), min(h, int(y + fh))
                    if x1 - x0 < 8 or y1 - y0 < 8:
                        continue
                    lm = (f[4:14].reshape(5, 2) / scale) if f.size >= 14 else None
                    out.append({"box": (x0, y0, x1 - x0, y1 - y0), "score": float(f[-1]), "lm": lm})
            out.sort(key=lambda d: d["box"][2] * d["box"][3], reverse=True)
            return out
        except Exception:
            out = []
    haar = _get_haar()
    if haar is not None:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        try:
            rects = haar.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
        except Exception:
            rects = []
        for (x, y, fw, fh) in rects:
            out.append({"box": (int(x), int(y), int(fw), int(fh)), "score": 0.5, "lm": None})
        out.sort(key=lambda d: d["box"][2] * d["box"][3], reverse=True)
    return out


def detect_faces(img_bgr) -> list[tuple[int, int, int, int]]:
    """YuNet (ONNX) face detector with Haar fallback. Returns [(x, y, w, h)] largest first."""
    return [d["box"] for d in _detect_full(img_bgr)]


def _prep_frames(frames, limit: int = 16) -> list[np.ndarray]:
    imgs = [im for im in (_to_bgr(f) for f in (frames or [])) if im is not None]
    if len(imgs) > limit:
        idx = np.linspace(0, len(imgs) - 1, limit).round().astype(int)
        imgs = [imgs[i] for i in idx]
    return imgs


def _lap_var(gray: np.ndarray, mask: np.ndarray | None = None) -> float:
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    if mask is not None:
        vals = lap[mask > 0]
        return float(vals.var()) if vals.size > 10 else 0.0
    return float(lap.var())


def _thumb(img: np.ndarray, box=None, size: int = 160) -> str | None:
    try:
        if box is not None:
            x, y, w, h = box
            img = img[max(0, y):y + h, max(0, x):x + w]
        if img.size == 0:
            return None
        s = size / max(img.shape[:2])
        img = cv2.resize(img, (max(1, int(img.shape[1] * s)), max(1, int(img.shape[0] * s))))
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode() if ok else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Deepfake (heuristic artifact detector)
# ---------------------------------------------------------------------------

DEEPFAKE_METHOD = "heuristic artifact detector (a ViT deepfake classifier plugs in here)"


def deepfake_check(frames) -> dict:
    imgs = _prep_frames(frames, 12)
    if not imgs:
        return _signal("deepfake", "Deepfake artifacts", 0.3, 0.05,
                       "No frames to analyse for deepfake artifacts",
                       [_row("Frames", 0, "warn")], DEEPFAKE_METHOD)
    ratios, color_d, boxes, thumb = [], [], [], None
    for img in imgs:
        faces = _detect_full(img)
        if not faces:
            continue
        x, y, w, h = faces[0]["box"]
        H, W = img.shape[:2]
        boxes.append((x + w / 2, y + h / 2, w, h))
        if thumb is None:
            thumb = _thumb(img, (x, y, w, h))
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cx, cy = int(x + w / 2), int(y + h / 2)
        inner = np.zeros((H, W), np.uint8)
        cv2.ellipse(inner, (cx, cy), (max(1, int(w * 0.30)), max(1, int(h * 0.36))), 0, 0, 360, 255, -1)
        outer = np.zeros((H, W), np.uint8)
        cv2.ellipse(outer, (cx, cy), (max(1, int(w * 0.62)), max(1, int(h * 0.70))), 0, 0, 360, 255, -1)
        ring_in = np.zeros((H, W), np.uint8)
        cv2.ellipse(ring_in, (cx, cy), (max(1, int(w * 0.44)), max(1, int(h * 0.52))), 0, 0, 360, 255, -1)
        ring = cv2.subtract(outer, ring_in)
        li, lr = _lap_var(gray, inner), _lap_var(gray, ring)
        if lr > 1e-3:
            ratios.append(li / lr)
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(float)
        cheek = lab[int(y + 0.45 * h):int(y + 0.70 * h), int(x + 0.2 * w):int(x + 0.8 * w)]
        fore = lab[max(0, int(y + 0.02 * h)):int(y + 0.16 * h), int(x + 0.3 * w):int(x + 0.7 * w)]
        if cheek.size and fore.size:
            d = np.linalg.norm(cheek[..., 1:].reshape(-1, 2).mean(0) - fore[..., 1:].reshape(-1, 2).mean(0))
            color_d.append(float(d))
    nf = len(boxes)
    details = [_row("Frames analysed", f"{len(imgs)} ({nf} with a face)", "info" if nf else "warn")]
    if nf == 0:
        return _signal("deepfake", "Deepfake artifacts", 0.3, 0.08,
                       "No face found in the frames, so deepfake artifacts could not be checked",
                       details, DEEPFAKE_METHOD)

    risks = []
    med_ratio = float(np.median(ratios)) if ratios else None
    if med_ratio is not None:
        # Interior much smoother than the boundary ring -> generated face pasted
        # into a sharper frame; much sharper -> sharpened overlay. Typical real
        # captures fall roughly in 0.15..3 (heuristic band, not fitted).
        r = max(_ramp(-med_ratio, -0.15, -0.05), _ramp(med_ratio, 3.0, 6.0))
        risks.append(r)
        details.append(_row("Blend-seam sharpness (interior/boundary)", f"{med_ratio:.2f}",
                            "bad" if r > 0.6 else "warn" if r > 0.2 else "ok"))
    if color_d:
        cd = float(np.median(color_d))
        r = _ramp(cd, 10.0, 22.0)    # Lab a/b distance between cheeks and forehead
        risks.append(r)
        details.append(_row("Skin colour mismatch (cheeks vs forehead, Lab a/b)", f"{cd:.1f}",
                            "bad" if r > 0.6 else "warn" if r > 0.2 else "ok"))
    if nf >= 3:
        b = np.asarray(boxes)
        dw = np.abs(np.diff(b[:, 2])) / np.maximum(b[:-1, 2], 1)
        flick = float(np.median(dw))
        r = _ramp(flick, 0.08, 0.2)   # face box size jumping between frames
        risks.append(0.7 * r)
        details.append(_row("Face-box flicker (median size change)", f"{flick * 100:.1f}%",
                            "warn" if r > 0.3 else "ok"))
    score = 0.1 + 0.8 * (max(risks) if risks else 0.0) + 0.1 * (float(np.mean(risks)) if risks else 0.0)
    confidence = 0.2 + 0.3 * _ramp(nf, 1, 6)    # heuristics: capped at 0.5
    summary = ("Possible face-swap artifacts (blend seams or colour mismatch)" if score >= 0.5
               else "No strong deepfake artifacts found by the heuristic checks")
    return _signal("deepfake", "Deepfake artifacts", score, confidence, summary, details,
                   DEEPFAKE_METHOD, evidence={"face": thumb} if thumb else {})


# ---------------------------------------------------------------------------
# Replay / screen recapture
# ---------------------------------------------------------------------------


def _moire_peak(gray: np.ndarray) -> float:
    """Max of the radially-whitened FFT magnitude outside the low-frequency
    centre. A recaptured screen gives sharp periodic peaks far above the
    natural 1/f envelope."""
    g = gray.astype(np.float64)
    s = 256.0 / max(g.shape)
    if s < 1:
        g = cv2.resize(g, (max(16, int(g.shape[1] * s)), max(16, int(g.shape[0] * s))), interpolation=cv2.INTER_AREA)
    g = g - g.mean()
    win = np.outer(np.hanning(g.shape[0]), np.hanning(g.shape[1]))
    F = np.abs(np.fft.fftshift(np.fft.fft2(g * win)))
    H, W = F.shape
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((yy - H / 2) / (H / 2)) ** 2 + ((xx - W / 2) / (W / 2)) ** 2)
    valid = (r > 0.12) & (r < 1.0)
    if valid.sum() < 50:
        return 0.0
    bins = np.clip((r * 24).astype(int), 0, 24)
    white = np.zeros_like(F)
    for bnum in np.unique(bins[valid]):
        m = valid & (bins == bnum)
        med = np.median(F[m])
        white[m] = F[m] / (med + 1e-9)
    return float(white[valid].max())


_FAS_PATH = Path(__file__).resolve().parents[2] / "models" / "minifasnet_v2.onnx"
_FAS = None


def _fas_session():
    """MiniFASNet-V2 (minivision Silent-Face-Anti-Spoofing, Apache-2.0), ONNX export.
    Verified on public data: input is RAW 0-255 BGR (not /255) and class index 1 = live
    (the HF model card's [live, print, replay] order is wrong)."""
    global _FAS
    if _FAS is None:
        try:
            import onnxruntime as ort
            _FAS = ort.InferenceSession(str(_FAS_PATH), providers=["CPUExecutionProvider"]) if _FAS_PATH.exists() else False
        except Exception:
            _FAS = False
    return _FAS or None


def _crop27(img, box, scale=2.7, size=80):
    H, W = img.shape[:2]
    x, y, w, h = box
    s = min((H - 1) / max(h, 1), (W - 1) / max(w, 1), scale)
    cx, cy = x + w / 2, y + h / 2
    x0, y0 = max(0, cx - w * s / 2), max(0, cy - h * s / 2)
    x1, y1 = min(W - 1, cx + w * s / 2), min(H - 1, cy + h * s / 2)
    c = img[int(y0):int(y1) + 1, int(x0):int(x1) + 1]
    return cv2.resize(c, (size, size)) if c.size else None


def replay_check(frames) -> dict:
    """Presentation-attack (screen replay / printed photo) check.
    Primary: MiniFASNet-V2. On a public sample (122 real selfies vs 40 frames from 5 screen-replay
    videos, Axon Labs Kaggle sample) it scored AUC 0.989; at p_live >= 0.5 it accepted 94% real and
    caught 95% replays. Small sample: treat as indicative, not a measured production rate.
    The older FFT/glare heuristic scored AUC 0.26 on the same data, so it is shown for context only."""
    heur = _heuristic_replay(frames)
    sess = _fas_session()
    imgs = _prep_frames(frames, 8)
    if sess is None or not imgs:
        return heur
    lives, prints, replays = [], [], []
    for img in imgs:
        faces = detect_faces(img)
        if not faces:
            continue
        c = _crop27(img, max(faces, key=lambda b: b[2] * b[3]))
        if c is None:
            continue
        z = sess.run(None, {sess.get_inputs()[0].name: c.astype(np.float32).transpose(2, 0, 1)[None]})[0][0]
        e = np.exp(z - z.max())
        p = e / e.sum()
        prints.append(float(p[0])); lives.append(float(p[1])); replays.append(float(p[2]))
    if not lives:
        heur["details"].append(_row("Spoof model", "no face found, heuristic only", "warn"))
        return heur
    p_live = float(np.median(lives))
    score = float(min(0.97, max(0.03, 1.0 - p_live)))
    kind = "screen replay" if np.median(replays) >= np.median(prints) else "printed photo"
    details = [
        _row("Spoof model live probability", f"{p_live:.2f} (median of {len(lives)} frames)",
             "bad" if p_live < 0.5 else "warn" if p_live < 0.7 else "ok"),
        _row("Most likely attack type", f"{kind} ({max(np.median(replays), np.median(prints)):.2f})",
             "bad" if score >= 0.5 else "info"),
    ] + [dict(r, level="info", k=r["k"] + " (heuristic, context only)") for r in heur["details"]]
    summary = (f"Spoof model says this looks like a {kind} (live probability {p_live:.2f})"
               if score >= 0.5 else f"Spoof model sees a live face (live probability {p_live:.2f})")
    confidence = 0.5 + 0.35 * _ramp(len(lives), 1, 4)
    method = ("MiniFASNet-V2 anti-spoofing CNN (minivision, Apache-2.0) on 2.7x face crops; "
              "public-sample check AUC 0.989 (122 real / 40 replay frames, small sample). "
              "FFT moiré/glare heuristic shown for context only.")
    return _signal("replay", "Screen replay", score, confidence, summary, details, method)


def _heuristic_replay(frames) -> dict:
    imgs = _prep_frames(frames, 8)
    method = "2D-FFT moiré peaks (whitened peak/median), specular glare, straight screen edges, colour gamut"
    if not imgs:
        return _signal("replay", "Screen replay", 0.3, 0.05, "No frames to analyse for screen replay",
                       [_row("Frames", 0, "warn")], method)
    peaks, glare, lines_hv, colourf = [], [], [], []
    for img in imgs:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        peaks.append(_moire_peak(gray))
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        glare.append(float(np.mean((hsv[..., 2] > 245) & (hsv[..., 1] < 30))))
        # Straight long edges (bezel / phone frame)
        small = gray
        sc = 480.0 / max(gray.shape)
        if sc < 1:
            small = cv2.resize(gray, (int(gray.shape[1] * sc), int(gray.shape[0] * sc)))
        edges = cv2.Canny(small, 60, 160)
        minlen = int(0.45 * min(small.shape))
        segs = None
        if hasattr(cv2, "HoughLinesP"):
            try:
                segs = cv2.HoughLinesP(edges, 1, np.pi / 180, 80, minLineLength=minlen, maxLineGap=6)
            except Exception:
                segs = None
        hcount = vcount = 0
        if segs is not None:
            for x1, y1, x2, y2 in np.asarray(segs).reshape(-1, 4):
                ang = abs(math.degrees(math.atan2(y2 - y1, x2 - x1))) % 180
                if ang < 8 or ang > 172:
                    hcount += 1
                elif 82 < ang < 98:
                    vcount += 1
        lines_hv.append((hcount, vcount))
        b, g_, r = [c.astype(float) for c in cv2.split(img)]
        rg, yb = r - g_, 0.5 * (r + g_) - b
        colourf.append(float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)))

    peak = float(np.median(peaks))
    gl = float(np.median(glare))
    hv = max(lines_hv, key=lambda p: min(p[0], p[1]) * 10 + p[0] + p[1])
    col = float(np.median(colourf))
    # Thresholds (heuristic): whitened peak of ~10-20 is normal texture/edges;
    # > 40 is a strong periodic component (pixel-grid moiré).
    r_moire = _ramp(peak, 25.0, 60.0)
    r_glare = _ramp(gl, 0.01, 0.06)         # >1% saturated, colourless pixels
    r_edges = 1.0 if (hv[0] >= 1 and hv[1] >= 1) else 0.4 if (hv[0] + hv[1]) >= 2 else 0.0
    r_gamut = _ramp(-col, -15.0, -6.0)      # Hasler-Süsstrunk colourfulness < 15 is dull
    score = 0.08 + 0.75 * r_moire + 0.25 * r_glare + 0.2 * r_edges + 0.12 * r_gamut
    score = min(score, 0.97)
    details = [
        _row("Moiré peak (FFT, whitened)", f"{peak:.1f}", "bad" if r_moire > 0.6 else "warn" if r_moire > 0.2 else "ok"),
        _row("Specular glare", f"{gl * 100:.1f}% of pixels", "warn" if r_glare > 0.3 else "ok"),
        _row("Long straight edges (h/v)", f"{hv[0]}/{hv[1]}", "warn" if r_edges >= 0.4 else "ok"),
        _row("Colourfulness", f"{col:.1f}", "warn" if r_gamut > 0.3 else "ok"),
    ]
    reasons = [n for n, r in (("moiré pattern", r_moire), ("screen glare", r_glare),
                              ("screen-like straight edges", r_edges), ("narrow colour gamut", r_gamut)) if r > 0.5]
    summary = ("Signs of a screen being filmed: " + ", ".join(reasons)) if score >= 0.5 else \
        "No strong signs of a screen replay"
    confidence = 0.25 + 0.35 * _ramp(len(imgs), 1, 5)
    return _signal("replay", "Screen replay", score, confidence, summary, details, method)


# ---------------------------------------------------------------------------
# Randomised challenge (head turn + spoken digits)
# ---------------------------------------------------------------------------


def _norm_crop(gray: np.ndarray, box, size=(64, 64)) -> np.ndarray | None:
    x, y, w, h = box
    c = gray[max(0, y):y + h, max(0, x):x + w]
    if c.size == 0:
        return None
    return cv2.resize(c, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def challenge_check(challenge: dict | None, turn_frames, speak_frames) -> dict:
    challenge = challenge if isinstance(challenge, dict) else {}
    method = ("Head turn: face-centre displacement / face width and YuNet landmark yaw "
              "(nose vs eye midpoint); spoken digits: lip-region frame difference vs upper face. "
              "Does not transcribe the digits (no ASR).")
    want = str(challenge.get("head") or "").lower() or "either"
    digits = challenge.get("digits") or []
    details: list[dict] = []

    # ---- head turn -----------------------------------------------------------
    tf = _prep_frames(turn_frames, 16)
    cxs, yaws, widths, nface = [], [], [], 0
    for img in tf:
        faces = _detect_full(img)
        if not faces:
            cxs.append(None)
            continue
        nface += 1
        x, y, w, h = faces[0]["box"]
        widths.append(w)
        cxs.append((x + w / 2))
        lm = faces[0]["lm"]
        if lm is not None:
            eye_mid = (lm[0] + lm[1]) / 2
            iod = np.linalg.norm(lm[0] - lm[1]) + 1e-6
            yaws.append(float((lm[2][0] - eye_mid[0]) / iod))
    head_ok = None
    head_dir = ""
    if tf and nface >= 2:
        wref = float(np.median(widths))
        valid = [c for c in cxs if c is not None]
        disp = (max(valid) - min(valid)) / wref
        first = valid[0]
        far = max(valid, key=lambda c: abs(c - first))
        yaw_range = (max(yaws) - min(yaws)) if len(yaws) >= 2 else 0.0
        lost = sum(1 for c in cxs if c is None)
        head_ok = disp >= 0.25 or yaw_range >= 0.35 or (lost >= 1 and nface >= 1 and disp >= 0.1)
        if yaws and len(yaws) >= 2:
            ext = max(yaws, key=lambda v: abs(v - yaws[0]))
            sgn = ext - yaws[0]
        else:
            sgn = far - first
        head_dir = "image-left" if sgn < 0 else "image-right"
        mirror_note = ("matches the request if the preview is mirrored" if (want == "left") == (head_dir == "image-right")
                       else "matches the request if the preview is not mirrored")
        details.append(_row("Head turn", (f"Detected, toward {head_dir} ({mirror_note}); "
                                          if head_ok else "Not detected; ")
                            + f"displacement {disp:.2f} face widths, yaw change {yaw_range:.2f}",
                            "ok" if head_ok else "bad"))
    elif tf:
        details.append(_row("Head turn", f"Face found in only {nface}/{len(tf)} frames", "warn"))
    else:
        details.append(_row("Head turn", "No head-turn frames received", "warn"))

    # ---- lip activity ---------------------------------------------------------
    sf = _prep_frames(speak_frames, 16)
    lower, upper, prev = [], [], None
    for img in sf:
        faces = _detect_full(img)
        if not faces:
            prev = None
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        crop = _norm_crop(gray, faces[0]["box"], (64, 66))
        if crop is None:
            continue
        crop = crop - crop.mean()
        if prev is not None:
            d = np.abs(crop - prev)
            upper.append(float(d[:22].mean()))
            lower.append(float(d[44:].mean()))
        prev = crop
    lips_ok = None
    if len(lower) >= 2:
        lo, up = float(np.mean(lower)), float(np.mean(upper))
        ratio = lo / (up + 1e-6)
        lips_ok = ratio >= 1.25 and lo >= 2.0
        details.append(_row("Lip movement", f"{'Detected' if lips_ok else 'Not detected'}: "
                                            f"mouth/upper-face motion ratio {ratio:.2f} (mouth motion {lo:.1f})",
                            "ok" if lips_ok else "bad"))
    elif sf:
        details.append(_row("Lip movement", "Too few frames with a face to measure", "warn"))
    else:
        details.append(_row("Lip movement", "No speaking frames received", "warn"))
    if digits:
        details.append(_row("Digits requested", " ".join(str(d) for d in digits)
                            + f" ({challenge.get('language', 'en')}); not transcribed", "info"))

    known = [v for v in (head_ok, lips_ok) if v is not None]
    if not known:
        return _signal("challenge", "Randomised challenge", 0.5, 0.15,
                       "Challenge could not be evaluated (no usable face frames)", details, method)
    passed = sum(1 for v in known if v)
    if len(known) == 2:
        score = {2: 0.1, 1: 0.5, 0: 0.85}[passed]
    else:
        score = 0.25 if passed else 0.65
    confidence = 0.3 + 0.2 * len(known) + 0.1 * _ramp(len(tf) + len(sf), 4, 16)
    if passed == len(known):
        summary = "Applicant performed the requested head turn and spoke" if len(known) == 2 else \
            "Requested challenge action was observed"
    elif passed == 0:
        summary = "Requested head turn and speech were not observed" if len(known) == 2 else \
            "Requested challenge action was not observed"
    else:
        summary = "Only part of the challenge was performed (" + \
                  ("head turn missing" if head_ok is False else "no lip movement") + ")"
    return _signal("challenge", "Randomised challenge", score, confidence, summary, details, method)


# ---------------------------------------------------------------------------
# Capture quality (NOT a Signal)
# ---------------------------------------------------------------------------


def capture_quality(frames) -> dict:
    imgs = _prep_frames(frames, 12)
    if not imgs:
        return {"quality": 0.0, "brightness": 0.0, "face_rate": 0.0, "blur": 0.0, "frames": 0,
                "notes": ["No frames received"]}
    bright, blur, faces = [], [], 0
    for img in imgs:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        bright.append(float(gray.mean()))
        sc = 480.0 / max(gray.shape)
        g = cv2.resize(gray, (int(gray.shape[1] * sc), int(gray.shape[0] * sc))) if sc < 1 else gray
        blur.append(_lap_var(g))
        if _detect_full(img):
            faces += 1
    b = float(np.median(bright))
    sharp = float(np.median(blur))
    face_rate = faces / len(imgs)
    # Brightness: usable 80..190 mean grey; unusable below 40 or above 235.
    b_score = min(_ramp(b, 40, 80), 1 - _ramp(b, 200, 235))
    s_score = _ramp(sharp, 20, 120)     # Laplacian variance on <=480 px frames
    quality = 0.4 * b_score + 0.4 * face_rate + 0.2 * s_score
    if b_score == 0 or face_rate == 0:
        quality = min(quality, 0.35)
    notes = []
    if b < 60:
        notes.append("Too dark: ask the applicant to face a light source")
    elif b > 210:
        notes.append("Overexposed: move away from direct light")
    if face_rate < 0.6:
        notes.append(f"Face found in only {faces}/{len(imgs)} frames")
    if s_score < 0.4:
        notes.append("Image is blurry: hold the phone steady")
    if not notes:
        notes.append("Capture quality is good")
    return {"quality": round(_clip01(quality), 3), "brightness": round(b, 1), "face_rate": round(face_rate, 3),
            "blur": round(sharp, 1), "frames": len(imgs), "notes": notes}
