from app import policy, risk
from app.explainer import template_text, validate
from app.schemas import FEATURES


def test_monotone_extremes():
    assert risk.score({f: 0.95 for f in FEATURES})["p"] > 0.8
    assert risk.score({f: 0.05 for f in FEATURES})["p"] < 0.2


def test_raising_a_feature_never_lowers_risk():
    base = {f: 0.15 for f in FEATURES}
    p0 = risk.predict_p(base)
    for f in FEATURES:
        assert risk.predict_p({**base, f: 0.9}) >= p0 - 1e-6


def test_interval_contains_p():
    for feats in ({f: 0.5 for f in FEATURES}, {"camera": 0.95, "deepfake": 0.8}, {f: 0.1 for f in FEATURES}):
        s = risk.score(feats)
        lo, hi = s["interval"]
        assert lo <= s["p"] <= hi


def test_contributions_sum_to_delta():
    s = risk.score({"camera": 0.95, "flash": 0.8, "deepfake": 0.7})
    total = sum(c["value"] for c in s["contributions"])
    assert abs(total - (s["p"] - s["base"])) < 0.02
    assert s["contributions"][0]["feature"] == "camera"
    assert all("label" in c for c in s["contributions"])


def test_policy_rules():
    assert policy.decide(0.9, [0.7, 0.95], 0.9)["decision"] == "reject"
    assert policy.decide(0.85, [0.5, 0.95], 0.9)["decision"] == "live_call"   # lower bound too low
    assert policy.decide(0.1, [0.05, 0.2], 0.9)["decision"] == "approve"
    assert policy.decide(0.1, [0.05, 0.2], 0.9)["status"] == "approved"
    assert policy.decide(0.1, [0.05, 0.2], 0.3)["decision"] == "recapture"
    assert policy.decide(0.5, [0.3, 0.7], 0.9)["decision"] == "live_call"
    assert policy.decide(0.7, [0.5, 0.8], 0.3)["decision"] == "live_call"
    hard = policy.decide(0.1, [0.05, 0.2], 0.9, camera_score=0.95)
    assert hard["decision"] != "approve" and hard["rule"] == "HARD"


def _sig(i, agent, score, summary):
    return {"id": f"S{i}", "agent": agent, "name": agent.title(), "score": score, "confidence": 0.9,
            "summary": summary, "details": [], "simulated": False, "features": {agent: score}}


def test_template_and_validator():
    sigs = [_sig(1, "camera", 0.95, "Virtual camera 'OBS Virtual Camera' detected"), _sig(2, "replay", 0.05, "No replay")]
    s = risk.score({"camera": 0.95})
    txt = template_text(sigs, {"p": s["p"], "interval": s["interval"], "contributions": s["contributions"]}, {"quality": 0.9})
    assert "[S1]" in txt and "Virtual camera" in txt
    src = '{"risk": 0.91, "signals": [{"id": "S1"}]}'
    ok, _ = validate("The camera signal [S1] is high at 0.91. It is a virtual device. Other signals are calm.", src, {"S1"})
    assert ok
    assert not validate("Risk is 0.73 because of [S1]. It is high. Very high.", src, {"S1"})[0]   # invented number
    assert not validate("Camera [S4] is risky. It is high. It is odd.", src, {"S1"})[0]          # unknown citation
    assert not validate("Camera [S1] is risky. We should reject it. Done here.", src, {"S1"})[0]  # decides
