from datetime import timedelta

from app.agents.behaviour import analyze_behaviour
from app.agents.device import analyze_device
from app.util import now_ist


def _human():
    ivs = [180, 240, 130, 310, 95, 220, 400, 160, 205, 280, 150, 190]
    f = {"keys": 14, "pastes": 0, "backspaces": 2, "focus_ms": 6000, "intervals": ivs}
    return {"started_at": 0, "submitted_at": 240_000, "fields": {k: dict(f) for k in ("name", "aadhaar", "pan", "address")}}


def test_paste_and_fast_is_high():
    b = {"started_at": 0, "submitted_at": 20_000, "fields": {
        "name": {"keys": 0, "pastes": 1, "backspaces": 0, "intervals": []},
        "aadhaar": {"keys": 0, "pastes": 1, "backspaces": 0, "intervals": []},
        "address": {"keys": 30, "pastes": 0, "backspaces": 0, "intervals": [50.0 + (i % 2) * 0.5 for i in range(29)]}}}
    s = analyze_behaviour(b)
    assert s["score"] >= 0.8 and s["agent"] == "behaviour" and "behaviour" in s["features"]


def test_human_typing_is_low():
    s = analyze_behaviour(_human())
    assert s["score"] < 0.2


def test_missing_behaviour_is_neutral():
    assert analyze_behaviour(None)["confidence"] <= 0.3


def _dev(**kw):
    d = {"fingerprint": "abc123", "timezone": "Asia/Kolkata", "webdriver": False}
    d.update(kw)
    return d


def test_vpn_ip_flagged():
    s = analyze_device(_dev(), "146.70.12.9", {"lat": 13.0, "lon": 80.2}, lambda fp: [])
    assert s["features"]["network"] >= 0.8
    assert any("VPN" in d["v"] for d in s["details"])


def test_clean_indian_network_low():
    s = analyze_device(_dev(), "106.51.2.3", {"lat": 13.0, "lon": 80.2}, lambda fp: [])
    assert s["score"] < 0.2
    assert any(d["v"] == "Browser location in India" for d in s["details"])


def test_outside_india_and_tz():
    s = analyze_device(_dev(timezone="Europe/Berlin"), "106.51.2.3", {"lat": 52.5, "lon": 13.4}, None)
    assert s["features"]["network"] >= 0.7


def test_device_reuse_and_velocity():
    now = now_ist()
    hist = [{"created_at": (now - timedelta(days=d)).isoformat()} for d in (5, 4, 3, 2, 1)] + \
           [{"created_at": (now - timedelta(minutes=m)).isoformat()} for m in (10, 40, 70, 100)]
    s = analyze_device(_dev(fingerprint="D-77"), None, None, lambda fp: hist)
    assert s["features"]["device_reuse"] > 0.9 and s["features"]["velocity"] > 0.85
    assert any(d["v"] == "Seen in 9 applications this week" for d in s["details"])
    assert any(d["v"] == "4 applications in 2 hours" for d in s["details"])
