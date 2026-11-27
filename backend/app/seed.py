"""Seeds ~70 historic demo applications (Faker en_IN, fixed seed) on first start.

ALL seeded rows are synthetic demo records (signals marked simulated). Layout:
  * Ring C-7: 11 applications on device fingerprint "D-77"; 4 share IP block 49.36.112.0/24,
    4 share one ID photo under different names (synthetic identity), 2 share a phone number,
    3 were approved (accounts already opened), the rest pending or rejected, 4 within the last 2 h.
  * Two smaller rings: 4 apps sharing a phone + IP block, 3 apps sharing a device + ID photo.
  * The rest genuine with unique attributes, mostly approved; a few pending for recapture/live call,
    two lone injection attempts pending, one replay rejected.
"""
from __future__ import annotations

import hashlib
import random
from datetime import timedelta

from faker import Faker

from app import db, risk
from app.schemas import FEATURES, make_signal
from app.util import mask_aadhaar, now_ist

SEED = 77
RING_DEVICE = "D-77"
RING_IP_PREFIX = "49.36.112."
RING_PHOTO_PLACEHOLDER = "c7c7c7c7c7c7c7c7"  # replaced by the real dHash the first time ring_member runs
RING_PHOTO_SEED = 777
PRODUCTS = ["Savings account", "Savings account", "Personal loan", "Credit card", "Wallet full-KYC", "Postpaid SIM"]
REVIEWERS = ["R. Iyer", "S. Menon", "A. Kulkarni"]
SIM_METHOD = "Historic demo record (seeded, synthetic)"

TEXT = {
    "behaviour": ("Form behaviour", "Form typed by hand at a human pace", "Identity fields pasted; form finished in under a minute"),
    "camera": ("Camera provenance", "Physical camera with natural frame timing", "Virtual camera 'OBS Virtual Camera' detected"),
    "flash": ("Flash response", "Skin reflected the colour flashes on time", "Face colour did not follow the flash sequence"),
    "deepfake": ("Deepfake check", "No face-swap artefacts found", "Blending artefacts along the face boundary"),
    "replay": ("Replay check", "No screen-replay patterns", "Moire pattern consistent with a screen replay"),
    "challenge": ("Random challenge", "Head turn and spoken digits matched the challenge", "Head turn missing; lips did not track the digits"),
}


def _sig(agent, feats, key, simulated=True, details=None):
    name, low, high = TEXT[agent]
    s = feats[key]
    summary = low if s < 0.3 else (high if s >= 0.6 else "Inconclusive: " + high[0].lower() + high[1:])
    return make_signal(agent, name, s, 0.8 if s < 0.3 or s >= 0.6 else 0.55, summary,
                       details or [{"k": "Record", "v": "seeded demo history", "level": "info"}],
                       SIM_METHOD, simulated, {key: s})


def seeded_signals(feats: dict, ctx: dict) -> list[dict]:
    sigs = [_sig("behaviour", feats, "behaviour"), _sig("camera", feats, "camera"), _sig("flash", feats, "flash"),
            _sig("deepfake", feats, "deepfake"), _sig("replay", feats, "replay"), _sig("challenge", feats, "challenge")]
    dt, fm, fc = feats["doc_tamper"], feats["field_mismatch"], feats["face_mismatch"]
    worst = max(dt, fm, fc)
    if worst < 0.3:
        ds = "ID document consistent with typed details"
    elif dt == worst:
        ds = "Edited region on the ID (error-level analysis)"
    elif fm == worst:
        ds = "Name or DOB on the ID differs from typed details"
    else:
        ds = "ID photo does not match the selfie well"
    sigs.append(make_signal("document", "Document check", worst, 0.75, ds,
                            [{"k": "Record", "v": "seeded demo history", "level": "info"}], SIM_METHOD, True,
                            {"doc_tamper": dt, "field_mismatch": fm, "face_mismatch": fc}))
    dr, ve, ne = feats["device_reuse"], feats["velocity"], feats["network"]
    det = []
    if ctx.get("prior_on_device"):
        det.append({"k": "Device fingerprint", "v": f"Seen in {ctx['prior_on_device']} applications this week",
                    "level": "bad" if ctx["prior_on_device"] >= 3 else "warn"})
    if ctx.get("recent_on_device"):
        det.append({"k": "Velocity", "v": f"{ctx['recent_on_device']} applications in 2 hours", "level": "bad"})
    det.append({"k": "Geotag", "v": "Browser location in India", "level": "ok"})
    ds = ("Device and network risk: device seen in %d applications" % ctx["prior_on_device"]
          if ctx.get("prior_on_device", 0) >= 3 else "New device on an ordinary Indian network" if max(dr, ve, ne) < 0.3
          else "Minor device / network anomalies")
    sigs.append(make_signal("device", "Device and network", max(dr, ve, ne), 0.8, ds, det, SIM_METHOD, True,
                            {"device_reuse": dr, "velocity": ve, "network": ne}))
    rg = feats["ring"]
    sigs.append(make_signal("links", "Ring / link analysis", rg, 0.8,
                            ctx.get("ring_text") or ("No links to other applications" if rg < 0.3 else "Shares attributes with other applications"),
                            [{"k": "Record", "v": "seeded demo history", "level": "info"}], SIM_METHOD, True, {"ring": rg}))
    for i, s in enumerate(sigs, 1):
        s["id"] = f"S{i}"
    return sigs


PROFILES = {
    "genuine": {},
    "poor": {"deepfake": .32, "replay": .25, "flash": .42, "challenge": .38, "face_mismatch": .35, "field_mismatch": .28},
    "mismatch": {"field_mismatch": .72, "face_mismatch": .62, "deepfake": .35, "doc_tamper": .38},
    "injection": {"camera": .96, "deepfake": .82, "flash": .80, "challenge": .45, "network": .86, "behaviour": .82},
    "replay": {"replay": .88, "flash": .84, "challenge": .72, "deepfake": .35},
    "ring_early": {"device_reuse": .2, "behaviour": .2},
    "ring": {"device_reuse": .93, "velocity": .5, "ring": .88, "network": .3, "behaviour": .55, "doc_tamper": .25},
    "c1": {"ring": .6, "field_mismatch": .55, "behaviour": .55, "network": .3},
    "ring_mid": {"device_reuse": .6, "velocity": .2, "ring": .45, "behaviour": .3, "network": .2},
    "c2": {"ring": .65, "device_reuse": .55, "face_mismatch": .35, "doc_tamper": .35},
}
LOW = {"camera": .04, "deepfake": .08, "replay": .07, "flash": .1, "challenge": .08, "doc_tamper": .07,
       "field_mismatch": .08, "face_mismatch": .12, "device_reuse": .03, "velocity": .03, "network": .06,
       "behaviour": .08, "ring": .03}


def _feats(rng: random.Random, profile: str, extra: dict | None = None) -> dict:
    f = {k: v for k, v in LOW.items()}
    f.update(PROFILES[profile])
    f.update(extra or {})
    return {k: round(min(0.99, max(0.01, v + rng.uniform(-0.05, 0.05))), 3) for k, v in f.items()}


def _uniq_ip(rng, used):
    while True:
        ip = f"{rng.choice([49, 106, 117, 122, 152, 157, 182, 223])}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(2, 254)}"
        blk = ip.rsplit(".", 1)[0]
        if blk not in used and not ip.startswith(RING_IP_PREFIX):
            used.add(blk)
            return ip


def build_rows(now=None) -> list[dict]:
    from app.orchestrator import assemble  # local import: orchestrator imports seed lazily too
    now = now or now_ist()
    rng = random.Random(SEED)
    fk = Faker("en_IN")
    fk.seed_instance(SEED)
    used_blocks: set[str] = set()
    used_ids: set[str] = set()
    plans = []

    def plan(kind, profile, ago_min, outcome=None, **kw):
        plans.append({"kind": kind, "profile": profile, "ago": ago_min, "outcome": outcome, **kw})

    # Ring C-7 (11): chronological, first 3 approved days ago
    ring_phone = "+91 98" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    ring = [  # (minutes ago, profile, outcome, shared ip, shared photo, shared phone)
        (6 * 1440 + 200, "ring_early", "approved", False, True, False),
        (5 * 1440 + 90, "ring_early", "approved", True, False, False),
        (4 * 1440 + 400, "ring_early", "approved", False, False, True),
        (3 * 1440 + 30, "ring", "rejected", False, True, False),
        (2 * 1440 + 610, "ring", "rejected", True, False, False),
        (230, "ring_mid", "pending", False, False, True),
        (160, "ring", "pending", False, True, False),
        (95, "ring", "pending", True, False, False),
        (62, "ring_mid", "pending", False, False, False),
        (35, "ring", "pending", True, True, False),
        (14, "ring", "pending", False, False, False),
    ]
    for i, (ago, prof, out, sip, sph, sphone) in enumerate(ring):
        plan("ring", prof, ago, out, ring_idx=i, ip_shared=sip, photo_shared=sph, phone_shared=sphone)
    # Small ring 1 (4): phone + IP block shared
    c1_phone = "+91 70" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    c1_block = "157.48.201."
    for ago, out in [(2 * 1440 + 100, "approved"), (1440 + 300, "rejected"), (180, "pending"), (75, "pending")]:
        plan("c1", "c1", ago, out)
    # Small ring 2 (3): device + photo
    c2_dev = hashlib.sha256(b"veridion-c2").hexdigest()
    c2_photo = "9a3c5e7f10b2d4f6"
    for ago, out in [(1440 + 700, "rejected"), (140, "pending"), (50, "pending")]:
        plan("c2", "c2", ago, out)
    # Genuine & lone attempts (52)
    for _ in range(43):
        plan("genuine", "genuine", rng.randint(300, 7 * 1440 - 60), "approved")
    for ago in (40, 110, 150, 205):
        plan("genuine", "poor", ago, "pending")
    for ago in (25, 130, 260):
        plan("genuine", "mismatch", ago, "pending")
    plan("genuine", "injection", 20, "pending")
    plan("genuine", "injection", 190, "pending")
    plan("genuine", "replay", 3 * 1440 + 500, "rejected")
    # Two genuine "today" auto-approvals for the stats tile
    plan("genuine", "genuine", 120, "approved")
    plan("genuine", "genuine", 45, "approved")

    plans.sort(key=lambda p: -p["ago"])
    rows = []
    ring_seen = []  # created times of earlier ring apps, for prior/velocity context
    for p in plans:
        while True:
            sid = f"A-{rng.randint(1000, 9999)}"
            if sid not in used_ids:
                used_ids.add(sid)
                break
        created = now - timedelta(minutes=p["ago"], seconds=rng.randint(0, 59))
        name = fk.name()
        gender = rng.choice(["Male", "Female"])
        phone = "+91 " + str(rng.choice([6, 7, 8, 9])) + "".join(str(rng.randint(0, 9)) for _ in range(9))
        ip = _uniq_ip(rng, used_blocks)
        device_fp = hashlib.sha256(f"dev-{sid}".encode()).hexdigest()
        photo = hashlib.sha256(f"photo-{sid}".encode()).hexdigest()[:16]
        ctx, extra = {}, {}
        if p["kind"] == "ring":
            device_fp = RING_DEVICE
            if p["ip_shared"]:
                ip = RING_IP_PREFIX + str(rng.randint(2, 254))
            if p["photo_shared"]:
                photo = RING_PHOTO_PLACEHOLDER
            if p["phone_shared"]:
                phone = ring_phone
            prior = len(ring_seen)
            recent = sum(1 for t in ring_seen if (created - t) <= timedelta(hours=2))
            ring_seen.append(created)
            ctx = {"prior_on_device": prior, "recent_on_device": recent}
            if p["profile"] == "ring_mid":
                ctx["ring_text"] = f"Linked through device {RING_DEVICE} to {prior} earlier applications"
            elif p["profile"] == "ring":
                extra = {"device_reuse": min(0.97, 0.55 + 0.05 * prior), "velocity": min(0.95, 0.15 + 0.25 * recent)}
                ctx["ring_text"] = f"Linked through device {RING_DEVICE} to {prior} earlier applications"
            else:
                extra = {"device_reuse": 0.03 if prior == 0 else 0.3 + 0.1 * prior}
        elif p["kind"] == "c1":
            phone = c1_phone
            ip = c1_block + str(rng.randint(2, 254))
            ctx = {"ring_text": "Phone number and IP block shared with other applications"}
        elif p["kind"] == "c2":
            device_fp = c2_dev
            photo = c2_photo
            ctx = {"prior_on_device": 1, "ring_text": "Same ID photo and device as other applications under different names"}
        feats = _feats(rng, p["profile"], extra)
        aad = "".join(str(rng.randint(0, 9)) for _ in range(12))
        applicant = {"name": name, "dob": fk.date_of_birth(minimum_age=21, maximum_age=62).strftime("%d/%m/%Y"),
                     "aadhaar": mask_aadhaar(aad), "pan": "XXXXX" + str(rng.randint(1000, 9999)) + "X",
                     "phone": phone, "address": fk.address().replace("\n", ", "),
                     "product": rng.choice(PRODUCTS), "language": rng.choice(["en", "hi", "ta"]), "gender": gender}
        sigs = seeded_signals(feats, ctx)
        quality = round(rng.uniform(0.28, 0.45), 2) if p["profile"] == "poor" else round(rng.uniform(0.72, 0.93), 2)
        capture = {"quality": quality, "simulated": True,
                   "notes": ["Too dark: ask the applicant to face a light source"] if quality < 0.55 else ["Capture quality is good"]}
        timeline = [{"t": "", "agent": s["agent"], "name": s["name"], "what": s["summary"], "confidence": s["confidence"],
                     "level": "bad" if s["score"] >= .6 else "warn" if s["score"] >= .3 else "ok"} for s in sigs]
        created_iso = created.isoformat(timespec="seconds")
        res = assemble(sid, created_iso, applicant, None, sigs, capture, timeline, {"id_face": None, "selfie": None,
                       "challenge": None}, None, [], use_llm=False)
        for i, e in enumerate(res["timeline"]):
            e["t"] = (created + timedelta(seconds=2 + 3 * i)).strftime("%H:%M:%S")
        res["seeded"] = True
        status = res["status"]
        decision = None
        rec = res["recommendation"]["decision"]
        if p["outcome"] == "rejected":
            status = "rejected"
            decision = {"decision": "reject", "reviewer": rng.choice(REVIEWERS),
                        "at": (created + timedelta(minutes=rng.randint(12, 40))).isoformat(timespec="seconds"),
                        "note": "Concurrent audit: rejected", "signed": True}
        elif p["outcome"] == "approved":
            status = "approved"
            if rec != "approve":
                decision = {"decision": "approve", "reviewer": rng.choice(REVIEWERS),
                            "at": (created + timedelta(minutes=rng.randint(10, 50))).isoformat(timespec="seconds"),
                            "note": "Cleared after live call", "signed": True}
        elif p["outcome"] == "pending" and rec == "approve":
            status = "approved"
        if status == "pending":
            res["due_at"] = (now + timedelta(minutes=rng.randint(4, 110))).isoformat(timespec="seconds")
        res["status"] = status
        res["decision"] = decision
        rows.append({"id": sid, "created_at": created_iso, "status": status, "name": name,
                     "product": applicant["product"], "phone": phone, "ip": ip, "device_fp": device_fp,
                     "photo_hash": photo, "aadhaar_last4": aad[-4:], "scenario": None, "applicant": applicant,
                     "result": res, "decision": decision, "challenge": None})
    return rows


def seed_if_empty() -> int:
    db.init_db()
    if db.count_sessions() > 0:
        return 0
    risk.train()
    rows = build_rows()
    db.insert_many(rows)
    db.set_meta("seeded_at", now_ist().isoformat(timespec="seconds"))
    return len(rows)


def ring_person(seed: int = 0) -> dict:
    """A NEW name/number but the ring's photo (photo_seed) - the synthetic-identity pattern."""
    from app.specimens import valid_aadhaar
    fk = Faker("en_IN")
    fk.seed_instance(9000 + seed)
    r = random.Random(9000 + seed)
    return {"name": fk.name(), "dob": f"{r.randint(1, 28):02d}/{r.randint(1, 12):02d}/{r.randint(1975, 2001)}",
            "gender": r.choice(["Male", "Female"]), "address": fk.address().replace("\n", ", "),
            "aadhaar": valid_aadhaar(9000 + seed), "photo_seed": RING_PHOTO_SEED}


def adopt_ring_photo(photo_hash: str | None) -> str:
    """Seeded ring rows carry a placeholder photo key (no image existed at seed time). The first
    ring_member run computes the real dHash of the ring's photo; seeded rows adopt it so the graph
    links them by the same photo. Returns the hash to store for the new session."""
    known = db.get_meta("ring_photo_hash")
    if known:
        return photo_hash if photo_hash else known
    if not photo_hash:
        return RING_PHOTO_PLACEHOLDER
    db.set_meta("ring_photo_hash", photo_hash)
    with db._write_lock, db.connect() as con:
        con.execute("UPDATE sessions SET photo_hash=? WHERE photo_hash=?", (photo_hash, RING_PHOTO_PLACEHOLDER))
    return photo_hash
