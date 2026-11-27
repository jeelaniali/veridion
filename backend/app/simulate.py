"""Synthetic telemetry for demo scenarios (builder B).

Everything produced here is SIMULATED: no real camera or video is involved.
`simulate_flash` models a 30 fps camera filming skin lit by the screen, and its
output is fed to the REAL `flash_response` analyser in `scenario_liveness`.

Camera / attack models (physically motivated, parameters are illustrative):
  genuine   : screen -> skin reflection appears ~110 ms later (display + sensor
              exposure + ISP + browser), per-transition jitter ~8 ms, light
              exposure smoothing ~15 ms, good flash contribution, small noise.
  low_light : same timing, but dim scene (low signal), weaker flash
              contribution and much higher sensor noise.
  swap      : live face-swap through a virtual camera; the swap model adds
              inference latency (total ~300 ms) that varies frame to frame
              (jitter ~70 ms) and re-renders skin, so the colour response is
              weaker and smeared (extra time constant ~35 ms).
  replay    : pre-recorded / injected video; the screen colour never reaches
              the "face", only slow unrelated colour drift + noise.
"""
from __future__ import annotations

import numpy as np

from app.agents.liveness import flash_response

PROFILES = ("genuine", "low_light", "swap", "replay")
_ALIASES = {"injection_swap": "swap", "face_swap": "swap", "deepfake": "swap"}

_PARAMS = {
    #            lag   jitter  tau  flash_gain  scene_level  noise
    "genuine":   (110.0, 8.0,  15.0, 0.45, 150.0, 1.2),
    "low_light": (110.0, 8.0,  15.0, 0.25, 35.0, 2.5),
    "swap":      (300.0, 70.0, 35.0, 0.22, 140.0, 1.5),
    "replay":    (0.0,   0.0,  0.0,  0.0,  145.0, 1.2),
}
SKIN = np.array([0.80, 0.58, 0.47])   # rough skin reflectance (R, G, B)


def _norm_profile(profile: str) -> str:
    p = str(profile or "genuine").lower()
    p = _ALIASES.get(p, p)
    return p if p in PROFILES else "genuine"


def _normalise_schedule(schedule, rng) -> list[dict]:
    """Accept either [{"t0","t1","color"}] or the server challenge format
    [{"color","ms"}]; return t0/t1 form starting at ~500 ms."""
    out = []
    items = list(schedule or [])
    if not items:
        cols = [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 0],
                [0, 255, 255], [255, 0, 255], [255, 255, 255], [255, 80, 0]]
        rng.shuffle(cols)
        items = [{"color": c, "ms": int(rng.integers(200, 351))} for c in cols]
    if all(isinstance(i, dict) and "t0" in i and "t1" in i for i in items):
        return [{"t0": float(i["t0"]), "t1": float(i["t1"]), "color": [int(v) for v in i["color"]]} for i in items]
    t = 500.0
    for i in items:
        ms = float(i.get("ms", 260))
        out.append({"t0": t, "t1": t + ms, "color": [int(v) for v in i.get("color", [255, 255, 255])]})
        t += ms
    return out


def simulate_flash(schedule: list[dict], profile: str, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    profile = _norm_profile(profile)
    sched = _normalise_schedule(schedule, rng)
    lag, jit, tau, gain, level, noise = _PARAMS[profile]

    t_end = sched[-1]["t1"] + 900.0
    fine = np.arange(0.0, t_end, 1.0)                       # 1 ms light model
    neutral = np.array([128.0, 128.0, 128.0])               # UI background before/after
    screen = np.tile(neutral, (fine.size, 1))
    truth = {"profile": profile, "lag_ms": None, "jitter_ms": None}
    if profile != "replay":
        # each schedule boundary is delayed by lag + per-transition jitter
        bounds = [s["t0"] for s in sched] + [sched[-1]["t1"]]
        delayed = [b + lag + rng.normal(0, jit) for b in bounds]
        delayed = list(np.maximum.accumulate(delayed))      # keep monotone
        realised = np.asarray(delayed) - np.asarray(bounds)
        # Effective lag: pipeline delay + half-rise of the exponential smear; for tests only
        truth = {"profile": profile, "lag_ms": round(float(realised.mean() + tau * np.log(2)), 1),
                 "jitter_ms": round(float(realised.std()), 1)}
        for k, s in enumerate(sched):
            m = (fine >= delayed[k]) & (fine < delayed[k + 1])
            screen[m] = s["color"]
        if tau > 0:                                         # exposure / swap smear
            a = 1.0 / tau
            for i in range(1, fine.size):
                screen[i] = screen[i - 1] + a * (screen[i] - screen[i - 1])
    ambient = np.ones(3) * (1.0 - gain)
    if profile == "replay":
        # slow unrelated hue/brightness drift of the recorded video
        ph = rng.uniform(0, 2 * np.pi, 3)
        drift = 0.03 * np.sin(2 * np.pi * fine[:, None] / rng.uniform(1500, 4000, 3) + ph)
        light = ambient[None, :] + drift
    else:
        light = ambient[None, :] + gain * screen / 255.0
    radiance = level * SKIN[None, :] * light / SKIN.mean()

    # 30 fps camera with timestamp jitter; each frame integrates its exposure
    samples = []
    t = float(rng.uniform(0, 33))
    while t < t_end - 1:
        # ~30 ms exposure centred on the frame timestamp
        val = radiance[max(0, int(t - 15)):int(t + 15) + 1].mean(axis=0)
        val = val + rng.normal(0, noise, 3) + rng.normal(0, noise * 0.5)  # sensor + common noise
        val = np.clip(np.round(val, 1), 0, 255)
        samples.append({"t": round(t, 2), "r": float(val[0]), "g": float(val[1]), "b": float(val[2])})
        t += 33.33 + rng.normal(0, 1.5)
    # "truth" is extra metadata for tests/debugging; flash_response ignores it.
    return {"schedule": sched, "samples": samples, "truth": truth}


# ---------------------------------------------------------------------------
# Scenario liveness signals
# ---------------------------------------------------------------------------

_SIM_NOTE = {"k": "Source", "v": "simulated scenario: no real video", "level": "info"}

#            deepfake(score, conf)  replay(score, conf)  challenge(score, conf)
_SCEN = {
    "genuine":   ((0.08, 0.45), (0.07, 0.55), (0.10, 0.75)),
    "low_light": ((0.22, 0.25), (0.15, 0.35), (0.30, 0.45)),
    "replay":    ((0.35, 0.35), (0.88, 0.65), (0.88, 0.75)),
    "swap":      ((0.78, 0.45), (0.12, 0.50), (0.35, 0.60)),
}

_TEXT = {
    "genuine": (
        "No strong deepfake artifacts found by the heuristic checks",
        "No strong signs of a screen replay",
        "Applicant performed the requested head turn and spoke",
    ),
    "low_light": (
        "Dark capture: artifact checks are unreliable",
        "No strong signs of a screen replay (dark capture)",
        "Head turn seen; lip movement hard to measure in low light",
    ),
    "replay": (
        "Some softness typical of recaptured video; no clear swap seams",
        "Signs of a screen being filmed: moiré pattern, screen-like straight edges",
        "Requested head turn and speech were not observed",
    ),
    "swap": (
        "Possible face-swap artifacts (blend seams or colour mismatch)",
        "No strong signs of a screen replay",
        "Head turn followed, but lip movement is weak relative to the face",
    ),
}

_DETAILS = {
    "genuine": (
        [("Blend-seam sharpness (interior/boundary)", "0.82", "ok"), ("Skin colour mismatch (cheeks vs forehead, Lab a/b)", "4.1", "ok")],
        [("Moiré peak (FFT, whitened)", "11.3", "ok"), ("Specular glare", "0.2% of pixels", "ok")],
        [("Head turn", "Detected, displacement 0.41 face widths", "ok"), ("Lip movement", "Detected: ratio 1.9", "ok")],
    ),
    "low_light": (
        [("Blend-seam sharpness (interior/boundary)", "0.31", "warn"), ("Skin colour mismatch (cheeks vs forehead, Lab a/b)", "8.7", "ok")],
        [("Moiré peak (FFT, whitened)", "14.0", "ok"), ("Colourfulness", "9.2", "warn")],
        [("Head turn", "Detected, displacement 0.33 face widths", "ok"), ("Lip movement", "Too noisy to measure", "warn")],
    ),
    "replay": (
        [("Blend-seam sharpness (interior/boundary)", "0.40", "ok"), ("Skin colour mismatch (cheeks vs forehead, Lab a/b)", "6.0", "ok")],
        [("Moiré peak (FFT, whitened)", "71.5", "bad"), ("Long straight edges (h/v)", "2/2", "warn"), ("Specular glare", "3.8% of pixels", "warn")],
        [("Head turn", "Not detected; displacement 0.03 face widths", "bad"), ("Lip movement", "Not detected: ratio 0.95", "bad")],
    ),
    "swap": (
        [("Blend-seam sharpness (interior/boundary)", "0.09", "bad"), ("Skin colour mismatch (cheeks vs forehead, Lab a/b)", "17.5", "warn")],
        [("Moiré peak (FFT, whitened)", "12.8", "ok"), ("Specular glare", "0.4% of pixels", "ok")],
        [("Head turn", "Detected, displacement 0.37 face widths", "ok"), ("Lip movement", "Weak: ratio 1.15", "warn")],
    ),
}

_META = (
    ("deepfake", "Deepfake artifacts", "heuristic artifact detector (a ViT deepfake classifier plugs in here)"),
    ("replay", "Screen replay", "2D-FFT moiré peaks (whitened peak/median), specular glare, straight screen edges, colour gamut"),
    ("challenge", "Randomised challenge", "Head turn displacement/yaw + lip-region motion (simulated values)"),
)


def scenario_liveness(profile: str, seed: int = 0) -> list[dict]:
    """Signals for deepfake, replay, challenge (simulated values) and flash
    (REAL flash_response on simulated samples). Camera provenance is not
    included (builder C derives the scenario device)."""
    p = _norm_profile(profile)
    rng = np.random.default_rng(seed + 1009)
    out = []
    for k, (agent, name, method) in enumerate(_META):
        sc, cf = _SCEN[p][k]
        sc = float(np.clip(sc + rng.normal(0, 0.02), 0.01, 0.99))
        rows = [{"k": a, "v": b, "level": c} for a, b, c in _DETAILS[p][k]] + [dict(_SIM_NOTE)]
        out.append({
            "id": "", "agent": agent, "name": name,
            "score": round(sc, 3), "confidence": cf,
            "summary": _TEXT[p][k], "details": rows,
            "method": method + " [simulated scenario]",
            "simulated": True, "features": {agent: round(sc, 3)}, "evidence": {},
        })
    # Flash: random schedule like the server would issue, then the real analyser
    cols = [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 0],
            [0, 255, 255], [255, 0, 255], [255, 255, 255], [255, 80, 0]]
    order = rng.permutation(len(cols))
    schedule = [{"color": cols[i], "ms": int(rng.integers(200, 351))} for i in order]
    flash = flash_response(simulate_flash(schedule, p, seed))
    flash["simulated"] = True
    flash["details"] = list(flash.get("details", [])) + [
        {"k": "Source", "v": f"simulated camera samples ({p} profile) analysed by the real flash-timing analyser",
         "level": "info"}]
    out.append(flash)
    return out
