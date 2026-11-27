"""Runs every agent for a session, fuses the features, applies policy, explains, stores.

Order (each step gets a timeline entry, HH:MM:SS IST): behaviour, camera provenance, capture quality,
flash, deepfake, replay, challenge, document, device/network, links, risk, policy, explainer.
Builder A/B modules are imported lazily so this file imports even while they are being written.
"""
from __future__ import annotations

import random
import traceback
from datetime import timedelta

from app import db, policy, risk
from app.agents.behaviour import analyze_behaviour
from app.agents.device import analyze_device
from app.explainer import explain
from app.schemas import FEATURES, FEATURE_LABELS, level_for, make_signal
from app.util import (bgr_to_data_url, data_url_to_bgr, data_url_to_bytes, hms_ist, iso_now, mask_aadhaar,
                      now_ist, parse_iso, sha256_hex, bytes_to_bgr)

SIGNAL_ORDER = ["behaviour", "camera", "flash", "deepfake", "replay", "challenge", "document", "device", "links"]
SLA_MIN = {"reject": 30, "live_call": 45, "recapture": 90, "approve": 240}
PALETTE = {"red": [255, 0, 0], "green": [0, 255, 0], "blue": [0, 0, 255], "yellow": [255, 255, 0],
           "magenta": [255, 0, 255], "cyan": [0, 255, 255], "white": [255, 255, 255]}
DIGIT_WORDS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
    "hi": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"],
    "ta": ["பூஜ்ஜியம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது"],
}


def make_challenge(language: str | None = None, rng: random.Random | None = None) -> dict:
    rng = rng or random.SystemRandom()
    names = list(PALETTE)
    flash = []
    prev = None
    for _ in range(8):  # 8 flashes, no colour twice in a row
        c = rng.choice([n for n in names if n != prev])
        prev = c
        flash.append({"color": PALETTE[c], "ms": rng.randint(200, 350)})
    digits = [rng.randint(0, 9) for _ in range(3)]
    lang = language if language in DIGIT_WORDS else rng.choice(list(DIGIT_WORDS))
    return {"flash": flash, "digits": digits, "language": lang,
            "digit_words": [DIGIT_WORDS[lang][d] for d in digits], "head": rng.choice(["left", "right"])}


def new_session_id() -> str:
    rng = random.SystemRandom()
    for _ in range(200):
        sid = f"A-{rng.randint(1000, 9999)}"
        if not db.exists(sid):
            return sid
    return f"A-{rng.randint(10000, 99999)}"


def _sim_capture(profile: str) -> dict:
    if profile == "low_light":
        return {"quality": 0.31, "brightness": 36.0, "face_rate": 0.55, "blur": 28.0, "frames": 0, "simulated": True,
                "notes": ["Too dark: ask the applicant to face a light source", "Face found in only 6/11 frames"]}
    return {"quality": 0.86, "brightness": 132.0, "face_rate": 1.0, "blur": 160.0, "frames": 0, "simulated": True,
            "notes": ["Capture quality is good"]}


def _error_signal(agent: str, name: str, err: Exception) -> dict:
    return make_signal(agent, name, 0.2, 0.1, f"{name} could not run ({type(err).__name__})",
                       [{"k": "Error", "v": str(err)[:160], "level": "warn"}], "agent error; feature treated as missing",
                       features={})


def overall_confidence(signals: list[dict], interval, missing: int) -> float:
    if not signals:
        return 0.3
    mean_c = sum(s["confidence"] for s in signals) / len(signals)
    width = max(0.0, interval[1] - interval[0])
    return round(max(0.05, min(0.99, mean_c * (1 - 0.06 * missing) * (1 - 0.8 * width))), 3)


def pick_counterfactual(features: dict, p: float, contribs: list[dict], signals: list[dict]) -> dict | None:
    def sid_for(f):
        return next((s["id"] for s in signals if f in (s.get("features") or {})), "?")
    if p >= 0.3:
        top = next((c for c in contribs if c["value"] > 0), None)
        if not top:
            return None
        to_p = risk.counterfactual(features, top["feature"], 0.05)
        return {"feature": top["feature"], "label": FEATURE_LABELS[top["feature"]], "signal_id": sid_for(top["feature"]),
                "from_p": p, "to_p": to_p, "direction": "down"}
    best = max(FEATURES, key=lambda f: risk.counterfactual(features, f, 0.95))
    return {"feature": best, "label": FEATURE_LABELS[best], "signal_id": sid_for(best), "from_p": p,
            "to_p": risk.counterfactual(features, best, 0.95), "direction": "up"}


def fuse(signals: list[dict]) -> tuple[dict, int]:
    feats, missing = {}, 0
    for s in signals:
        for k, v in (s.get("features") or {}).items():
            if k in FEATURES:
                feats[k] = max(feats.get(k, 0.0), float(v))
    for f in FEATURES:
        if f not in feats:
            feats[f] = 0.2
            missing += 1
    return feats, missing


def assemble(sid: str, created_at: str, applicant: dict, scenario, signals: list[dict], capture: dict,
             timeline: list[dict], frames: dict, cluster, evidence_hashes: list[dict], use_llm: bool = True,
             decided_at=None) -> dict:
    """Risk + policy + explanation over already-id'd signals -> contract Session result."""
    feats, missing = fuse(signals)
    sc = risk.score(feats)
    p, iv = sc["p"], sc["interval"]
    cam = next((s["score"] for s in signals if s["agent"] == "camera"), 0.0)
    holds = [f"{r['k']}: {r['v']}" for sg in signals if sg["agent"] == "document"
             for r in (sg.get("evidence") or {}).get("forensics", [])
             if r.get("k", "").startswith("AI-generated") and r.get("r") == "Check"]
    dec = policy.decide(p, iv, capture.get("quality"), cam, holds)
    conf = overall_confidence(signals, iv, missing)
    contribs = [c for c in sc["contributions"] if abs(c["value"]) >= 0.005][:8]
    timeline.append({"t": hms_ist(), "agent": "risk", "name": "Risk fusion",
                     "what": f"Calibrated risk {p:.2f} (interval {iv[0]:.2f}-{iv[1]:.2f})"
                             + (f"; {missing} feature(s) missing, filled with 0.2" if missing else ""),
                     "confidence": conf, "level": level_for(p)})
    timeline.append({"t": hms_ist(), "agent": "policy", "name": "Routing policy",
                     "what": f"{dec['label']} (rule {dec['rule']}): {dec['reason']}", "confidence": conf,
                     "level": {"reject": "bad", "approve": "ok"}.get(dec["decision"], "warn")})
    cf = pick_counterfactual(feats, p, sc["contributions"], signals)
    exp = explain(signals, {"p": p, "interval": iv, "contributions": contribs}, capture, cf, use_llm=use_llm)
    timeline.append({"t": hms_ist(), "agent": "explainer", "name": "Explanation",
                     "what": f"Explanation written by {exp['source']}" +
                             (f" ({exp['fallback_reason']})" if exp.get("fallback_reason") else ""),
                     "confidence": 1.0, "level": "info"})
    created = parse_iso(created_at)
    due_at = (created + timedelta(minutes=SLA_MIN[dec["decision"]])).isoformat(timespec="seconds")
    return {
        "id": sid, "created_at": created_at, "status": dec["status"], "applicant": applicant, "scenario": scenario,
        "recommendation": {"decision": dec["decision"], "score": p, "interval": iv, "confidence": conf,
                           "reason": dec["reason"], "rule": dec["rule"], "label": dec["label"],
                           "auto": dec["auto"], "fast_track_audit": dec["fast_track_audit"]},
        "signals": signals, "contributions": contribs, "features": {k: round(v, 3) for k, v in feats.items()},
        "missing_features": missing, "base_rate": sc["base"],
        "capture": capture, "timeline": timeline, "explanation": exp, "frames": frames, "cluster": cluster,
        "decision": None, "due_at": due_at, "evidence_hashes": evidence_hashes,
        "models": model_list(signals),
    }


def model_list(signals: list[dict]) -> list[dict]:
    out = [{"agent": s["agent"], "name": s["name"], "method": s["method"], "simulated": s.get("simulated", False)}
           for s in signals]
    out.append({"agent": "risk", "name": "Risk fusion", "method": risk.MODEL_INFO["name"] + "; "
                + risk.MODEL_INFO["training_data"], "simulated": False})
    return out


def run_session(session_id: str, submission: dict, challenge: dict | None, scenario: str | None = None) -> dict:
    sub = submission or {}
    sim = sub.get("_sim") or {}
    timeline: list[dict] = []
    by_agent: dict[str, dict] = {}
    applicant_in = dict(sub.get("applicant") or {})
    device = dict(sub.get("device") or {})
    ip = device.get("ip")
    row = db.get_session(session_id)
    created_at = (row or {}).get("created_at") or iso_now()
    challenge = challenge or (row or {}).get("challenge") or {}

    def tl(agent, name, what, conf, level):
        timeline.append({"t": hms_ist(), "agent": agent, "name": name, "what": what,
                         "confidence": round(float(conf), 3), "level": level})

    def record(sig):
        by_agent[sig["agent"]] = sig
        tl(sig["agent"], sig["name"], sig["summary"], sig["confidence"], level_for(sig["score"]))

    # Frames
    fr = sub.get("frames") or {}
    neutral_urls = [u for u in (fr.get("neutral") or []) if u]
    turn_urls = [u for u in (fr.get("turn") or []) if u]
    speak_urls = [u for u in (fr.get("speak") or []) if u]
    neutral = [i for i in (data_url_to_bgr(u) for u in neutral_urls) if i is not None]
    turn = [i for i in (data_url_to_bgr(u) for u in turn_urls) if i is not None]
    speak = [i for i in (data_url_to_bgr(u) for u in speak_urls) if i is not None]
    has_frames = bool(neutral or turn or speak)
    profile = sim.get("profile") or "genuine"

    # 1 behaviour
    record(analyze_behaviour(sub.get("behaviour")))

    try:
        from app.agents import liveness
    except Exception as e:  # pragma: no cover - only while builder B is mid-write
        liveness = None
        print("liveness import failed:", e)

    # 2 camera provenance
    try:
        cam = liveness.camera_provenance(device)
        if sim:
            cam["simulated"] = True
    except Exception as e:
        cam = _error_signal("camera", "Camera provenance", e)
    record(cam)

    # 3 capture quality
    if has_frames and liveness:
        try:
            capture = liveness.capture_quality(neutral + turn)
        except Exception as e:
            capture = {"quality": 0.5, "notes": [f"capture quality failed: {type(e).__name__}"]}
    elif sim or scenario:
        capture = sim.get("capture") or _sim_capture(profile)
    else:
        capture = {"quality": 0.0, "brightness": 0.0, "face_rate": 0.0, "frames": 0, "notes": ["No frames received"]}
    q = float(capture.get("quality", 0.5))
    tl("capture", "Capture quality", f"Quality {q:.2f}: " + "; ".join(capture.get("notes", [])[:2]), 0.9,
       "ok" if q >= policy.GOOD_QUALITY else "warn")

    # 4-7 liveness
    if has_frames and liveness:
        calls = [("flash", "Flash response", lambda: liveness.flash_response(sub.get("flash"))),
                 ("deepfake", "Deepfake check", lambda: liveness.deepfake_check(neutral)),
                 ("replay", "Replay check", lambda: liveness.replay_check(neutral)),
                 ("challenge", "Random challenge", lambda: liveness.challenge_check(challenge, turn, speak))]
        for agent, name, fn in calls:
            try:
                record(fn())
            except Exception as e:
                traceback.print_exc()
                record(_error_signal(agent, name, e))
    elif sim or scenario:
        try:
            from app.simulate import scenario_liveness
            sims = {s["agent"]: s for s in scenario_liveness(profile, int(sim.get("seed", 0)))}
            err = None
        except Exception as e:
            traceback.print_exc()
            sims, err = {}, e
        for agent, name in [("flash", "Flash response"), ("deepfake", "Deepfake check"),
                            ("replay", "Replay check"), ("challenge", "Random challenge")]:
            s = sims.get(agent)
            if s:
                s["simulated"] = True
                record(s)
            else:
                record(_error_signal(agent, name, err or KeyError(agent)))
    else:
        # A live submission without frames: say so instead of inventing liveness results.
        for agent, name in [("flash", "Flash response"), ("deepfake", "Deepfake check"),
                            ("replay", "Replay check"), ("challenge", "Random challenge")]:
            tl(agent, name, "No video frames received; feature treated as missing", 0.0, "warn")

    # 8 document
    docsub = sub.get("document") or {}
    doc_bytes = data_url_to_bytes(docsub.get("image")) if docsub.get("image") else sim.get("document_bytes")
    sample_person = None
    if doc_bytes is None and docsub.get("sample"):
        try:
            from app.specimens import make_specimen, sample_people
            people = sample_people()
            nm = (applicant_in.get("name") or "").strip().lower()
            sample_person = next((p for p in people if p["name"].lower() == nm), people[0])
            doc_bytes = make_specimen(sample_person, docsub["sample"], seed=0)
        except Exception as e:
            traceback.print_exc()
            doc_bytes = None
    selfie = neutral[len(neutral) // 2] if neutral else None
    photo_hash = None
    doc_sig = None
    if doc_bytes:
        try:
            from app.agents.document import analyze_document
            typed = {k: applicant_in.get(k, "") for k in ("name", "dob", "aadhaar", "pan", "address")}
            doc_sig = analyze_document(doc_bytes, typed, selfie, docsub.get("type") or "aadhaar")
            if sim or (docsub.get("sample") and not docsub.get("image")):
                doc_sig.setdefault("details", []).append(
                    {"k": "Source", "v": "SPECIMEN document generated for the demo", "level": "info"})
            photo_hash = (doc_sig.get("evidence") or {}).get("photo_hash")
            record(doc_sig)
        except Exception as e:
            traceback.print_exc()
            record(_error_signal("document", "Document check", e))
    else:
        tl("document", "Document check", "No ID document submitted; document features treated as missing", 0.0, "warn")

    if sim.get("ring_photo"):
        from app.seed import adopt_ring_photo
        photo_hash = adopt_ring_photo(photo_hash)

    # 9 device / network
    record(analyze_device(device, ip, sub.get("geo"), lambda fp: db.by_device(fp, exclude_id=session_id)))

    # 10 links
    attrs = {"id": session_id, "name": applicant_in.get("name"), "device_fp": device.get("fingerprint"),
             "ip": ip, "phone": applicant_in.get("phone"), "photo_hash": photo_hash}
    try:
        from app.agents.links import ring_signal
        ring = ring_signal(attrs)
    except Exception as e:
        traceback.print_exc()
        ring = _error_signal("links", "Ring / link analysis", e)
    record(ring)
    cluster = (ring.get("evidence") or {}).get("cluster")

    # ids S1.. in stable order
    signals = [by_agent[a] for a in SIGNAL_ORDER if a in by_agent]
    for i, s in enumerate(signals, 1):
        s["id"] = f"S{i}"

    # thumbnails and evidence hashes
    id_face = ((doc_sig or {}).get("evidence") or {}).get("id_face")
    frames = {"id_face": _small(id_face), "selfie": bgr_to_data_url(selfie) if selfie is not None else None,
              "challenge": bgr_to_data_url(turn[len(turn) // 2]) if turn else None}
    hashes = []
    for label, urls in (("Neutral frame", neutral_urls), ("Head-turn frame", turn_urls), ("Speech frame", speak_urls)):
        for i, u in enumerate(urls, 1):
            hashes.append({"item": f"{label} {i}", "sha256": sha256_hex(data_url_to_bytes(u))})
    if doc_bytes:
        hashes.append({"item": "ID document image", "sha256": sha256_hex(doc_bytes)})

    applicant = {**applicant_in, "aadhaar": mask_aadhaar(applicant_in.get("aadhaar"))}
    applicant.pop("pan_full", None)
    result = assemble(session_id, created_at, applicant, scenario, signals, capture, timeline, frames, cluster, hashes)
    result["challenge"] = challenge
    digits = "".join(ch for ch in str(applicant_in.get("aadhaar", "")) if ch.isdigit())
    db.insert_session({
        "id": session_id, "created_at": created_at, "status": result["status"], "name": applicant_in.get("name"),
        "product": applicant_in.get("product") or "Savings account", "phone": applicant_in.get("phone"), "ip": ip,
        "device_fp": device.get("fingerprint"), "photo_hash": photo_hash, "aadhaar_last4": digits[-4:] or None,
        "scenario": scenario, "applicant": applicant, "result": result, "decision": None, "challenge": challenge,
    })
    return result


def _small(url):
    if not url:
        return None
    img = data_url_to_bgr(url)
    return bgr_to_data_url(img) if img is not None else None
