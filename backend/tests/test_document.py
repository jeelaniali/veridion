import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.document import analyze_document, mask_aadhaar, pan_valid, verhoeff_valid  # noqa: E402
from app.specimens import VARIANTS, make_specimen, sample_people, valid_aadhaar  # noqa: E402

PEOPLE = sample_people()
SIGNAL_KEYS = {"id", "agent", "name", "score", "confidence", "summary", "details", "method",
               "simulated", "features", "evidence"}
FORENSIC_KS = {"Font consistency", "AI-generated ID detector", "Error-level analysis", "Copy-move", "EXIF", "QR code", "Field forgery model"}


def typed_for(p):
    return {"name": p["name"], "dob": p["dob"], "aadhaar": p["aadhaar"], "address": p["address"], "pan": ""}


def row(sig, k):
    return next(r for r in sig["evidence"]["forensics"] if r["k"] == k)


_cache = {}


def run(pi, variant, seed=0, typed=None):
    key = (pi, variant, seed, None if typed is None else tuple(sorted(typed.items())))
    if key not in _cache:
        p = PEOPLE[pi]
        _cache[key] = analyze_document(make_specimen(p, variant, seed=seed), typed or typed_for(p))
    return _cache[key]


# ------------------------------------------------------------------ unit checks
def test_verhoeff():
    for p in PEOPLE:
        assert verhoeff_valid(p["aadhaar"])
        assert verhoeff_valid(f"{p['aadhaar'][:4]} {p['aadhaar'][4:8]} {p['aadhaar'][8:]}")
    for s in range(50):
        n = valid_aadhaar(s)
        assert len(n) == 12 and n[0] in "23456789" and verhoeff_valid(n)
        bad = n[:-1] + str((int(n[-1]) + 1) % 10)
        assert not verhoeff_valid(bad)
    assert not verhoeff_valid("123456789012")    # first digit 1 not allowed
    assert not verhoeff_valid("23456789012")     # 11 digits
    assert not verhoeff_valid("")


def test_pan():
    assert pan_valid("ABCPE1234F")
    assert pan_valid("abcpe1234f")
    assert not pan_valid("ABCDE1234F")     # 4th char must be a holder-type letter
    assert not pan_valid("ABCP1234F")
    assert not pan_valid("ABCPE12345")
    assert not pan_valid("")


def test_mask():
    assert mask_aadhaar("2345 6789 0123") == "XXXX XXXX 0123"


def test_specimens_are_jpeg_and_labelled():
    for v in VARIANTS:
        b = make_specimen(PEOPLE[0], v)
        assert b[:2] == b"\xff\xd8"
        img = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
        assert abs(img.shape[1] - 1000) < 50 and abs(img.shape[0] - 630) < 50
    with pytest.raises(ValueError):
        make_specimen(PEOPLE[0], "nope")


# ------------------------------------------------------------------ variants
@pytest.mark.parametrize("pi", range(len(PEOPLE)))
def test_genuine_passes(pi):
    sig = run(pi, "genuine")
    assert set(sig) == SIGNAL_KEYS and sig["agent"] == "document" and sig["simulated"] is False
    ev = sig["evidence"]
    assert {r["k"] for r in ev["forensics"]} == FORENSIC_KS
    for r in ev["forensics"]:
        assert (r["r"] in ("Pass", "Flag", "Check") and r["level"] in ("ok", "bad", "warn")) or \
            (r["k"] == "Field forgery model" and r["r"] == "Info" and r["level"] == "info")
        assert r["r"] != "Flag", r
    assert ev["verhoeff_valid"] is True
    assert sig["features"]["doc_tamper"] < 0.35
    assert sig["features"]["field_mismatch"] < 0.2
    assert all(c["result"] == "Match" for c in ev["crosscheck"] if c["field"] in ("Name", "Date of birth", "Aadhaar"))
    assert ev["fields"]["aadhaar"] == mask_aadhaar(PEOPLE[pi]["aadhaar"])
    assert PEOPLE[pi]["aadhaar"] not in str(ev)          # full number never leaves the agent
    assert ev["ela_heatmap"].startswith("data:image/") and len(ev["ela_heatmap"]) < 120_000
    assert ev["id_face"] and ev["id_face"].startswith("data:image/jpeg")
    assert len(ev["photo_hash"]) == 16
    assert ev["face_match"] is None and sig["features"]["face_mismatch"] == pytest.approx(0.2)
    assert row(sig, "EXIF")["r"] == "Pass"


@pytest.mark.parametrize("pi", range(len(PEOPLE)))
def test_tampered_flagged(pi):
    g, t = run(pi, "genuine"), run(pi, "tampered")
    assert t["features"]["doc_tamper"] >= 0.7
    assert t["features"]["doc_tamper"] - g["features"]["doc_tamper"] >= 0.4
    assert row(t, "Error-level analysis")["r"] == "Flag" or row(t, "Font consistency")["r"] == "Flag"
    assert row(t, "EXIF")["r"] == "Flag"
    assert row(t, "QR code")["r"] == "Flag"        # QR still carries the original holder's data


@pytest.mark.parametrize("pi", range(len(PEOPLE)))
def test_ai_generated_flagged(pi):
    # The noise-residual heuristic cannot separate a generated card from an honest digital original
    # (e-Aadhaar PDF/screenshot): both lack sensor noise and camera EXIF. Verified on 100 synthetic
    # digital Aadhaar renders. So it must send these to a human ("Check"), not call them fraud.
    sig = run(pi, "ai_generated")
    assert row(sig, "AI-generated ID detector")["r"] == "Check"
    assert row(run(pi, "genuine"), "AI-generated ID detector")["r"] == "Pass"
    assert 0.25 <= sig["features"]["doc_tamper"] < 0.5


@pytest.mark.parametrize("pi", range(len(PEOPLE)))
def test_copy_move_flagged(pi):
    sig = run(pi, "copy_move")
    assert row(sig, "Copy-move")["r"] == "Flag"
    assert sig["features"]["doc_tamper"] >= 0.5
    for v in ("genuine", "tampered", "ai_generated"):
        assert row(run(pi, v), "Copy-move")["r"] != "Flag", v


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_genuine_stable_across_seeds(seed):
    sig = run(seed % len(PEOPLE), "genuine", seed=seed)
    assert sig["features"]["doc_tamper"] < 0.35
    assert not [r for r in sig["evidence"]["forensics"] if r["r"] == "Flag"]


def test_mistyped_name_raises_field_mismatch():
    p = PEOPLE[1]
    ok = run(1, "genuine")
    bad = run(1, "genuine", typed=dict(typed_for(p), name="Rohit Mehra"))
    assert bad["features"]["field_mismatch"] >= 0.6
    assert bad["features"]["field_mismatch"] > ok["features"]["field_mismatch"] + 0.5
    name_row = next(c for c in bad["evidence"]["crosscheck"] if c["field"] == "Name")
    assert name_row["result"] == "Mismatch" and name_row["level"] == "bad"


def test_mistyped_aadhaar_is_masked_and_flagged():
    p = PEOPLE[2]
    wrong = valid_aadhaar(999)
    sig = run(2, "genuine", typed=dict(typed_for(p), aadhaar=wrong))
    row_ = next(c for c in sig["evidence"]["crosscheck"] if c["field"] == "Aadhaar")
    assert row_["result"] == "Mismatch" and row_["typed"] == mask_aadhaar(wrong)
    assert sig["features"]["field_mismatch"] >= 0.6


def test_ndarray_input_and_selfie_match():
    p = PEOPLE[0]
    img = cv2.imdecode(np.frombuffer(make_specimen(p, "genuine"), np.uint8), cv2.IMREAD_COLOR)
    selfie = img[150:430, 20:260].copy()           # the card's own photo as a stand-in selfie
    sig = analyze_document(img, typed_for(p), selfie_bgr=selfie)
    assert row(sig, "EXIF")["r"] == "Check"          # pixels only: EXIF unavailable, said so
    ev = sig["evidence"]
    if ev["face_match"] is not None:                 # SFace model present
        assert ev["face_match"] > 0.363
        assert ev["id_embedding"] is None   # biometric template is never stored
        assert sig["features"]["face_mismatch"] < 0.5


def test_runtime_under_budget():
    b = make_specimen(PEOPLE[3], "tampered", seed=5)
    analyze_document(b, typed_for(PEOPLE[3]))       # warm-up (model load)
    t = time.perf_counter()
    analyze_document(b, typed_for(PEOPLE[3]))
    assert time.perf_counter() - t < 4.0
