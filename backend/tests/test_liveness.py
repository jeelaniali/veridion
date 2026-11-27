"""Tests for builder B: liveness agents + flash simulation.

These verify the analysers on SYNTHETIC data only; they say nothing about
accuracy on real attacks.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents import liveness as L  # noqa: E402
from app.simulate import scenario_liveness, simulate_flash  # noqa: E402

SIGNAL_KEYS = {"id", "agent", "name", "score", "confidence", "summary", "details",
               "method", "simulated", "features", "evidence"}


def _check_signal(sig, agent):
    assert set(sig) == SIGNAL_KEYS
    assert sig["agent"] == agent
    assert 0.0 <= sig["score"] <= 1.0
    assert 0.0 <= sig["confidence"] <= 1.0
    assert isinstance(sig["summary"], str) and sig["summary"]
    for row in sig["details"]:
        assert set(row) == {"k", "v", "level"}
        assert row["level"] in {"ok", "warn", "bad", "info"}


def _schedule(seed):
    rng = np.random.default_rng(seed)
    cols = [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 0],
            [0, 255, 255], [255, 0, 255], [255, 255, 255], [255, 80, 0]]
    return [{"color": cols[i], "ms": int(rng.integers(200, 351))} for i in rng.permutation(8)]


# --------------------------------------------------------------------------- flash

SEEDS = range(12)


@pytest.mark.parametrize("seed", SEEDS)
def test_flash_genuine_low_risk_and_lag(seed):
    f = simulate_flash(_schedule(seed), "genuine", seed)
    assert f["schedule"][0]["t0"] == pytest.approx(500, abs=1)
    sig = L.flash_response(f)
    _check_signal(sig, "flash")
    assert sig["score"] < 0.3
    assert abs(sig["evidence"]["lag_ms"] - f["truth"]["lag_ms"]) <= 40
    assert sig["evidence"]["jitter_ms"] is not None and sig["evidence"]["jitter_ms"] < 60
    assert len(sig["evidence"]["response"]) <= 300
    assert sig["features"] == {"flash": sig["score"]}


@pytest.mark.parametrize("seed", SEEDS)
def test_flash_swap_and_replay_high_risk(seed):
    assert L.flash_response(simulate_flash(_schedule(seed), "swap", seed))["score"] > 0.6
    rep = L.flash_response(simulate_flash(_schedule(seed), "replay", seed))
    assert rep["score"] > 0.6
    assert rep["evidence"]["lag_ms"] is None


def test_flash_swap_lag_estimate():
    # Per-run swap lag is noisy (70 ms per-transition jitter over 7-9 steps), so
    # check the estimate is unbiased across runs and each run is in range.
    errs = []
    for seed in SEEDS:
        f = simulate_flash(_schedule(seed), "swap", seed)
        sig = L.flash_response(f)
        if sig["evidence"]["lag_ms"] is not None:
            errs.append(sig["evidence"]["lag_ms"] - f["truth"]["lag_ms"])
    assert len(errs) >= len(SEEDS) // 2
    assert abs(float(np.median(errs))) <= 40
    assert max(abs(e) for e in errs) <= 150


def test_flash_low_light_not_flagged_as_replay():
    for seed in SEEDS:
        sig = L.flash_response(simulate_flash(_schedule(seed), "low_light", seed))
        assert sig["score"] < 0.5


def test_flash_not_enough_data():
    for bad in (None, {}, {"schedule": [], "samples": []},
                {"schedule": [{"t0": 0, "t1": 200, "color": [255, 0, 0]}],
                 "samples": [{"t": 10, "r": 1, "g": 2, "b": 3}]},
                {"schedule": "junk", "samples": [None, {"t": "x"}]}):
        sig = L.flash_response(bad)
        _check_signal(sig, "flash")
        assert sig["score"] == 0.5 and sig["confidence"] == 0.1
        assert "not enough data" in sig["summary"]


# --------------------------------------------------------------------------- camera

def test_camera_flags_obs():
    sig = L.camera_provenance({"track_label": "OBS Virtual Camera",
                               "devices": ["OBS Virtual Camera"],
                               "frame_intervals": [33.33] * 120,
                               "has_capabilities": False, "webdriver": False})
    _check_signal(sig, "camera")
    assert sig["score"] > 0.9
    assert "OBS Virtual Camera" in sig["summary"]
    assert any(r["level"] == "bad" for r in sig["details"])


def test_camera_passes_facetime():
    rng = np.random.default_rng(0)
    sig = L.camera_provenance({"track_label": "FaceTime HD Camera",
                               "devices": ["FaceTime HD Camera"],
                               "settings": {"width": 1280, "height": 720, "frameRate": 30},
                               "frame_intervals": list(33.3 + rng.normal(0, 1.5, 120)),
                               "has_capabilities": True, "webdriver": False})
    _check_signal(sig, "camera")
    assert sig["score"] < 0.2
    assert sig["confidence"] >= 0.7


def test_camera_weaker_signals():
    base = {"track_label": "Integrated Webcam", "has_capabilities": True, "webdriver": False}
    other = L.camera_provenance({**base, "devices": ["Integrated Webcam", "ManyCam Virtual Webcam"]})
    perfect = L.camera_provenance({**base, "frame_intervals": [33.333] * 100})
    bot = L.camera_provenance({**base, "webdriver": True})
    clean = L.camera_provenance({**base, "frame_intervals": list(33.3 + np.random.default_rng(1).normal(0, 1, 100))})
    assert clean["score"] < other["score"] < 0.9
    assert perfect["score"] > 0.5
    assert bot["score"] > 0.7
    # "Camo" must match as a token, not inside "Camera"
    assert L._virtual_match("HD Camera") is None
    assert L._virtual_match("Camo") == "camo"


# --------------------------------------------------------------------------- images

def _natural(h=360, w=480, seed=0):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    img = np.zeros((h, w, 3))
    for c, base in enumerate((90, 120, 160)):
        img[..., c] = base + 40 * xx / w + 25 * yy / h
    for _ in range(6):
        cy, cx, r = rng.uniform(0, h), rng.uniform(0, w), rng.uniform(30, 90)
        col = rng.uniform(-50, 50, 3)
        blob = np.exp(-((yy - cy) ** 2 + (xx - cx) ** 2) / (2 * r * r))
        img += blob[..., None] * col
    img += rng.normal(0, 3, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def _moire(seed=0):
    img = _natural(seed=seed).astype(float)
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    pattern = 45 * np.sin(2 * np.pi * (xx * 0.21 + yy * 0.07))
    return np.clip(img + pattern[..., None], 0, 255).astype(np.uint8)


def test_replay_moire_higher_than_natural():
    nat = L.replay_check([_natural(seed=s) for s in range(3)])
    moi = L.replay_check([_moire(seed=s) for s in range(3)])
    _check_signal(nat, "replay")
    _check_signal(moi, "replay")
    assert moi["score"] > nat["score"] + 0.3
    assert moi["score"] >= 0.6
    assert nat["score"] < 0.4


def test_capture_quality_dark_is_low():
    dark = [np.full((360, 480, 3), 8, np.uint8) for _ in range(3)]
    q = L.capture_quality(dark)
    assert set(q) >= {"quality", "brightness", "face_rate", "notes"}
    assert q["quality"] < 0.3
    assert q["brightness"] < 20
    assert any("dark" in n.lower() for n in q["notes"])
    bright = L.capture_quality([_natural()])
    assert bright["quality"] > q["quality"]


def test_detect_faces_no_face():
    assert L.detect_faces(_natural()) == []
    assert L.detect_faces(None) == []
    assert L.detect_faces(np.zeros((4, 4, 3), np.uint8)) == []


# --------------------------------------------------------------------------- robustness

def test_empty_inputs_do_not_crash():
    for fn in (L.deepfake_check, L.replay_check):
        for arg in (None, [], [None], [np.zeros((0, 0, 3), np.uint8)], ["data:image/png;base64,xx"]):
            sig = fn(arg)
            _check_signal(sig, fn.__name__.split("_")[0])
            assert sig["confidence"] <= 0.2
    for args in ((None, None, None), ({}, [], []), ({"head": "left", "digits": [1, 2, 3]}, [None], [])):
        sig = L.challenge_check(*args)
        _check_signal(sig, "challenge")
        assert sig["confidence"] <= 0.2
    q = L.capture_quality(None)
    assert q["quality"] == 0.0
    sig = L.camera_provenance(None)
    _check_signal(sig, "camera")
    sig = L.camera_provenance({})
    _check_signal(sig, "camera")


def test_faceless_frames_low_confidence():
    frames = [_natural(seed=s) for s in range(3)]
    df = L.deepfake_check(frames)
    assert df["confidence"] <= 0.2
    assert "heuristic" in df["method"]
    ch = L.challenge_check({"head": "right"}, frames, frames)
    assert ch["confidence"] <= 0.2


# --------------------------------------------------------------------------- scenarios

@pytest.mark.parametrize("profile", ["genuine", "low_light", "replay", "swap"])
def test_scenario_liveness(profile):
    sigs = scenario_liveness(profile, seed=3)
    assert [s["agent"] for s in sigs] == ["deepfake", "replay", "challenge", "flash"]
    for s in sigs:
        _check_signal(s, s["agent"])
        assert s["simulated"] is True
        assert any("simulated" in r["v"] for r in s["details"])
    flash = sigs[-1]
    if profile == "genuine":
        assert flash["score"] < 0.3
    if profile in ("replay", "swap"):
        assert flash["score"] > 0.6


def test_face_paths_with_stub_detector(monkeypatch):
    """Exercise the face-dependent code paths without a real face image by
    stubbing the detector (no real-face accuracy is implied)."""
    state = {"i": 0}

    def fake(img):
        i = state["i"]
        state["i"] += 1
        x = 150 + 25 * (i % 6)          # face drifts sideways -> head turn
        lm = np.array([[x + 35, 150], [x + 85, 150], [x + 60 + 4 * (i % 6), 185], [x + 40, 215], [x + 80, 215]], float)
        return [{"box": (x, 100, 120, 150), "score": 0.9, "lm": lm}]

    monkeypatch.setattr(L, "_detect_full", fake)
    frames = [_natural(seed=s) for s in range(6)]
    df = L.deepfake_check(frames)
    _check_signal(df, "deepfake")
    assert "face" in df["evidence"]
    turn = L.challenge_check({"head": "left", "digits": [4, 7, 2], "language": "ta"}, frames, [])
    _check_signal(turn, "challenge")
    assert any(r["k"] == "Head turn" and r["level"] == "ok" for r in turn["details"])

    # Speaking: mouth region changes, upper face static
    still = _natural(seed=9)
    speak = []
    for k in range(6):
        im = still.copy()
        im[250:300, 160:280] = 40 if k % 2 else 220
        speak.append(im)
    monkeypatch.setattr(L, "_detect_full", lambda img: [{"box": (150, 100, 150, 200), "score": 0.9, "lm": None}])
    both = L.challenge_check({"head": "left"}, [still] * 4, speak)
    lips = [r for r in both["details"] if r["k"] == "Lip movement"][0]
    assert lips["level"] == "ok"
    assert L.capture_quality(frames)["face_rate"] == 1.0
