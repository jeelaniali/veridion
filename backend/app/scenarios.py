"""Demo scenarios: each builds a full synthetic submission and runs the real orchestrator.

Liveness telemetry comes from builder B's `scenario_liveness` (simulated, flagged as such); the
ID document is a SPECIMEN from builder A's `make_specimen`, analysed by the real document agent;
device, behaviour, network and link agents run for real on the synthetic inputs below.
"""
from __future__ import annotations

import hashlib
import random
import time

from app import db
from app.orchestrator import make_challenge, new_session_id, run_session
from app.util import iso_now

SCENARIOS = [
    {"name": "genuine", "label": "Genuine applicant",
     "description": "Real person, physical camera, genuine specimen ID, typed by hand on an Indian mobile network.",
     "expect": ["approve"]},
    {"name": "low_light", "label": "Genuine, poor light",
     "description": "Same genuine applicant in a dark room: capture is too poor to judge, so the session is sent back for re-capture.",
     "expect": ["recapture"]},
    {"name": "replay", "label": "Screen replay",
     "description": "A recorded video of the applicant held up to the camera: flashes produce no skin response.",
     "expect": ["reject", "live_call"]},
    {"name": "injection_swap", "label": "Injected face-swap",
     "description": "Live face-swap piped through OBS Virtual Camera from a VPN, form fields pasted in 20 seconds.",
     "expect": ["reject"]},
    {"name": "tampered_doc", "label": "Tampered ID",
     "description": "Genuine person, but the ID's name and Aadhaar number were edited.",
     "expect": ["live_call", "reject"]},
    {"name": "ai_generated_doc", "label": "AI-generated ID",
     "description": "A fully synthetic ID image (generator artefacts, no camera EXIF).",
     "expect": ["live_call", "reject"]},
    {"name": "ring_member", "label": "Mule-ring member",
     "description": "New name on device D-77, IP block 49.36.112.x and the ring's reused ID photo: joins cluster C-7.",
     "expect": ["reject", "live_call"]},
]
BY_NAME = {s["name"]: s for s in SCENARIOS}
CITIES = [(13.04, 80.23), (19.11, 72.84), (12.97, 77.64), (22.58, 88.41), (28.61, 77.21)]


def _pan(name: str, rng: random.Random) -> str:
    sur = (name.split()[-1][:1] or "K").upper()
    return "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3)) + "P" + sur + \
        f"{rng.randint(1000, 9999)}" + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ")


def human_behaviour(rng: random.Random, applicant: dict) -> dict:
    start = int(time.time() * 1000) - rng.randint(180_000, 330_000)
    fields, t = {}, start + rng.randint(4000, 9000)
    for f in ("name", "dob", "aadhaar", "pan", "phone", "address"):
        n = max(6, len(str(applicant.get(f, ""))))
        ivs = [round(max(40.0, rng.lognormvariate(5.1, 0.45)), 1) for _ in range(n - 1)]
        bs = rng.choice([0, 1, 1, 2, 3])
        dur = sum(ivs) + rng.randint(800, 4000)
        fields[f] = {"keys": n + bs, "pastes": 0, "backspaces": bs, "focus_ms": int(dur), "first_input_ms": t,
                     "last_input_ms": int(t + dur), "intervals": ivs}
        t += int(dur) + rng.randint(3000, 20000)
    return {"started_at": start, "submitted_at": int(time.time() * 1000), "fields": fields}


def bot_behaviour(rng: random.Random, applicant: dict) -> dict:
    now = int(time.time() * 1000)
    fields = {}
    for f in ("name", "dob", "aadhaar", "pan", "phone", "address"):
        pasted = f in ("name", "aadhaar", "pan", "address")
        n = len(str(applicant.get(f, "")))
        ivs = [] if pasted else [round(50.0 + rng.uniform(-0.6, 0.6), 2) for _ in range(max(1, n - 1))]
        fields[f] = {"keys": 0 if pasted else n, "pastes": 1 if pasted else 0, "backspaces": 0, "focus_ms": 600,
                     "first_input_ms": now - 15000, "last_input_ms": now - 14000, "intervals": ivs}
    return {"started_at": now - 21_000, "submitted_at": now, "fields": fields}


_U = random.SystemRandom()  # unique per run: repeated demo runs must not look linked to each other


def normal_device(rng: random.Random, ip: str | None = None, fp: str | None = None) -> dict:
    return {"track_label": rng.choice(["Integrated Webcam", "Front Camera", "FaceTime HD Camera"]),
            "devices": ["Integrated Webcam"], "settings": {"width": 1280, "height": 720, "frameRate": 30},
            "has_capabilities": True,
            "frame_intervals": [round(33.3 + rng.gauss(0, 2.6), 2) for _ in range(90)],
            "user_agent": "Mozilla/5.0 (Linux; Android 13) Chrome/120 Mobile", "platform": "Linux armv8l",
            "screen": "412x915", "timezone": "Asia/Kolkata", "language": "en-IN", "cores": 8, "webdriver": False,
            "fingerprint": fp or hashlib.sha256(f"{_U.random()}-{time.time()}".encode()).hexdigest(),
            "ip": ip or f"{_U.choice([106, 117, 152, 182, 223])}.{_U.randint(0, 255)}.{_U.randint(0, 255)}.{_U.randint(2, 254)}"}


def _geo(rng):
    lat, lon = rng.choice(CITIES)
    return {"lat": round(lat + rng.uniform(-.05, .05), 4), "lon": round(lon + rng.uniform(-.05, .05), 4), "accuracy": 35}


def build_submission(name: str, seed: int | None = None) -> tuple[dict, str]:
    from app.specimens import make_specimen, sample_people
    if name not in BY_NAME:
        raise KeyError(name)
    seed = random.SystemRandom().randint(1, 10_000) if seed is None else seed
    rng = random.Random(f"{name}-{seed}")
    people = sample_people()
    idx = {"genuine": 0, "low_light": 0, "replay": 1, "injection_swap": 2, "tampered_doc": 3,
           "ai_generated_doc": 1}.get(name, 0)
    person = dict(people[idx % len(people)])
    variant = {"tampered_doc": "tampered", "ai_generated_doc": "ai_generated"}.get(name, "genuine")
    profile = {"low_light": "low_light", "replay": "replay", "injection_swap": "swap"}.get(name, "genuine")
    sim = {"profile": profile, "seed": seed}
    device = normal_device(rng)
    geo = _geo(rng)
    if name == "ring_member":
        from app.seed import RING_DEVICE, RING_IP_PREFIX, ring_person
        person = ring_person(seed % 50)
        device = normal_device(rng, ip=RING_IP_PREFIX + str(rng.randint(2, 254)), fp=RING_DEVICE)
        sim["ring_photo"] = True
    applicant = {"name": person["name"], "dob": person["dob"], "aadhaar": person["aadhaar"],
                 "pan": _pan(person["name"], rng),
                 "phone": "+91 " + str(_U.choice([7, 8, 9])) + "".join(str(_U.randint(0, 9)) for _ in range(9)),
                 "address": person["address"], "product": rng.choice(["Savings account", "Personal loan", "Credit card"]),
                 "language": rng.choice(["en", "hi", "ta"])}
    behaviour = human_behaviour(rng, applicant)
    if name == "injection_swap":
        device.update(track_label="OBS Virtual Camera", devices=["FaceTime HD Camera", "OBS Virtual Camera"],
                      frame_intervals=[round(33.333 + rng.uniform(-0.02, 0.02), 3) for _ in range(90)],
                      user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/120", platform="MacIntel",
                      screen="1512x982", ip=f"146.70.{_U.randint(0, 255)}.{_U.randint(2, 254)}")
        geo = None
        behaviour = bot_behaviour(rng, applicant)
    # The ring reuses one photo file, so its specimen is rendered identically (fixed seed) under each new name.
    doc_bytes = make_specimen(person, variant, seed=777 if name == "ring_member" else seed % 1000)
    sub = {"applicant": applicant, "behaviour": behaviour, "device": device, "geo": geo,
           "flash": None, "frames": {"neutral": [], "turn": [], "speak": []},
           "document": {"type": "aadhaar", "image": None, "sample": variant}, "_sim": {**sim, "document_bytes": doc_bytes}}
    return sub, profile


def run_scenario(name: str, seed: int | None = None) -> dict:
    sub, _ = build_submission(name, seed)
    sid = new_session_id()
    challenge = make_challenge(sub["applicant"].get("language"))
    db.insert_session({"id": sid, "created_at": iso_now(), "status": "started", "scenario": name, "challenge": challenge})
    return run_session(sid, sub, challenge, scenario=name)
