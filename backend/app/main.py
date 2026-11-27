"""Veridion FastAPI app. Run: uvicorn app.main:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import importlib.util
import ipaddress
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app import auth, db, risk
from app.auth import require_admin, require_any, require_applicant
from app.agents import links
from app.explainer import llm_status
from app.orchestrator import make_challenge, new_session_id, run_session
from app.seed import seed_if_empty
from app.util import iso_now, now_ist, parse_iso

ROOT = Path(__file__).resolve().parent.parent.parent
DIST = ROOT / "frontend" / "dist"
MODELS = Path(__file__).resolve().parent.parent / "models"
MAX_BODY = 25 * 1024 * 1024
STARTUP: dict = {}
SAMPLE_LABELS = {"genuine": "Genuine specimen", "tampered": "Tampered specimen (edited name and Aadhaar number)",
                 "ai_generated": "AI-generated specimen", "copy_move": "Copy-move forged specimen"}
_sample_cache: dict[str, bytes] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    t0 = time.perf_counter()
    db.init_db()
    auth.ensure_admin()
    risk.train()
    n = seed_if_empty()
    STARTUP.update(seconds=round(time.perf_counter() - t0, 2), seeded=n, model_s=risk.MODEL_INFO.get("trained_in_s"))
    print(f"Veridion ready in {STARTUP['seconds']} s (model {STARTUP['model_s']} s, seeded {n} rows, db {db.db_path()})")
    yield


app = FastAPI(title="Veridion", version="0.1", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"], allow_credentials=True)
app.include_router(auth.router)
ADMIN = [Depends(require_admin)]
ANY_USER = [Depends(require_any)]


@app.middleware("http")
async def limit_body(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY:
        return JSONResponse({"detail": "Request body too large (max 25 MB)"}, status_code=413)
    return await call_next(request)


# ------------------------------------------------------------------ helpers
def _session_view(row: dict, with_cluster: bool = True) -> dict:
    res = dict(row.get("result") or {})
    if not res:
        return {"id": row["id"], "created_at": row["created_at"], "status": row["status"], "applicant": row.get("applicant"),
                "scenario": row.get("scenario"), "recommendation": None, "signals": [], "contributions": [],
                "capture": None, "timeline": [], "explanation": None,
                "frames": {"id_face": None, "selfie": None, "challenge": None}, "cluster": None,
                "decision": row.get("decision"), "challenge": row.get("challenge")}
    res["status"] = row["status"]
    res["decision"] = row.get("decision")
    if with_cluster:
        try:
            res["cluster"] = links.cluster_of(row["id"])
        except Exception:
            pass
    return res


def _due_minutes(res: dict) -> int | None:
    try:
        return int((parse_iso(res["due_at"]) - now_ist()).total_seconds() // 60)
    except (KeyError, TypeError, ValueError):
        return None


def _client_ip(request: Request) -> str | None:
    # X-Forwarded-For is client-controlled; trust it only when running behind our own proxy (Caddy).
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip() if os.environ.get("VERIDION_TRUST_PROXY") == "1" else ""
    ip = fwd or (request.client.host if request.client else None)
    try:
        a = ipaddress.ip_address(ip)
        return None if a.is_loopback or a.is_unspecified else ip
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ API
@app.get("/api/health")
def health():
    return {"ok": True, "llm": llm_status(), "face_model": (MODELS / "face_detection_yunet_2023mar.onnx").exists(),
            "ocr": importlib.util.find_spec("rapidocr_onnxruntime") is not None,
            "model": {k: risk.MODEL_INFO.get(k) for k in ("name", "trained", "trained_in_s", "training_data", "note")},
            "startup_s": STARTUP.get("seconds")}


@app.post("/api/sessions/start")
def start_session(language: str | None = None, user: dict = Depends(require_applicant)):
    case = db.get_case(user["case_id"])
    if case is None or not auth.can_start(case):
        raise HTTPException(409, "Your video KYC is already submitted")
    sid = new_session_id()
    ch = make_challenge(language)
    db.insert_session({"id": sid, "created_at": iso_now(), "status": "started", "challenge": ch})
    db.update_case(case["id"], status="in_progress", session_id=sid)
    return {"session_id": sid, "challenge": ch}


@app.post("/api/sessions/{sid}/submit")
def submit(sid: str, request: Request, submission: dict = Body(...), user: dict = Depends(require_applicant)):
    case = db.get_case(user["case_id"])
    if case is None or case.get("session_id") != sid:
        raise HTTPException(403, "This session does not belong to your KYC case")
    row = db.get_session(sid)
    if row is None:
        raise HTTPException(404, "Session not found")
    if row.get("result"):
        raise HTTPException(409, "Session already submitted")
    submission.pop("_sim", None)  # scenario-only channel; never accepted from clients
    dev = submission.setdefault("device", {}) or {}
    submission["device"] = dev
    if not dev.get("ip"):
        dev["ip"] = _client_ip(request)
    run_session(sid, submission, row.get("challenge"))
    db.update_case(case["id"], status="submitted")
    # Applicants see only a friendly outcome; scores and signals stay with the bank.
    view = auth.applicant_case_view(db.get_case(case["id"]))
    return {"id": sid, "outcome": view["outcome"], "case": view}


@app.get("/api/scenarios", dependencies=ADMIN)
def scenarios():
    from app.scenarios import SCENARIOS
    return [{"name": s["name"], "label": s["label"], "description": s["description"]} for s in SCENARIOS]


@app.post("/api/scenarios/{name}/run", dependencies=ADMIN)
def run_scenario(name: str):
    from app.scenarios import BY_NAME, run_scenario as run
    if name not in BY_NAME:
        raise HTTPException(404, f"Unknown scenario '{name}'")
    return run(name)


@app.get("/api/queue", dependencies=ADMIN)
def queue(filter: str = "all"):
    rows = db.list_sessions()
    today = now_ist().date()
    items, stats = [], {"pending": 0, "reject": 0, "live_call": 0, "recapture": 0, "auto_approved_today": 0}
    for r in rows:
        res = r.get("result") or {}
        rec = (res.get("recommendation") or {})
        if r["status"] == "approved" and not r.get("decision") and parse_iso(r["created_at"]).date() == today:
            stats["auto_approved_today"] += 1
        if r["status"] != "pending" or not rec:
            continue
        d = rec.get("decision")
        stats["pending"] += 1
        if d in stats:
            stats[d] += 1
        if filter != "all" and d != filter:
            continue
        sigs = res.get("signals") or []
        top = max(sigs, key=lambda s: s["score"], default=None)
        items.append({"id": r["id"], "name": r.get("name"), "product": r.get("product"), "score": rec.get("score"),
                      "top_signal": top["summary"] if top else None, "top_agent": top["agent"] if top else None,
                      "recommendation": d, "due_minutes": _due_minutes(res), "status": r["status"],
                      "created_at": r["created_at"], "scenario": r.get("scenario")})
    items.sort(key=lambda i: (i["due_minutes"] if i["due_minutes"] is not None else 10**6))
    g = links.build(rows)
    return {"stats": stats, "items": items, "top_cluster": g["clusters"][0] if g["clusters"] else None}


@app.get("/api/sessions/{sid}", dependencies=ADMIN)
def get_session(sid: str):
    row = db.get_session(sid)
    if not row:
        raise HTTPException(404, "Session not found")
    return _session_view(row)


@app.post("/api/sessions/{sid}/decision")
def decide(sid: str, body: dict = Body(...), admin: dict = Depends(require_admin)):
    row = db.get_session(sid)
    if not row or not row.get("result"):
        raise HTTPException(404, "Session not found or not yet submitted")
    d = body.get("decision")
    status = {"approve": "approved", "reject": "rejected", "recapture": "recapture", "live_call": "live_call"}.get(d)
    if not status:
        raise HTTPException(422, "decision must be approve, reject, recapture or live_call")
    dec = {"decision": d, "reviewer": body.get("reviewer") or admin["username"], "login": admin["username"], "at": iso_now(),
           "note": body.get("note") or "", "signed": True}
    res = row["result"]
    res["status"], res["decision"] = status, dec
    db.update_session(sid, status=status, decision=dec, result=res)
    return _session_view(db.get_session(sid))


@app.get("/api/sessions/{sid}/report.pdf", dependencies=ADMIN)
def report(sid: str):
    from app.report import build_pdf
    row = db.get_session(sid)
    if not row or not row.get("result"):
        raise HTTPException(404, "Session not found or not yet submitted")
    row["result"] = _session_view(row)
    pdf = build_pdf(row)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="veridion-{sid}.pdf"'})


@app.get("/api/graph", dependencies=ADMIN)
def graph():
    return links.graph_payload()


@app.get("/api/samples", dependencies=ANY_USER)
def samples():
    from app.specimens import VARIANTS, sample_people
    person = sample_people()[0]
    return [{"id": v, "label": SAMPLE_LABELS.get(v, v.replace("_", " ").title()), "person": person,
             "url": f"/api/samples/{v}.jpg"} for v in VARIANTS]


@app.get("/api/datasets", dependencies=ADMIN)
def datasets_list():
    from app import datasets
    return datasets.list_datasets()


@app.post("/api/datasets/run-all", dependencies=ADMIN)
def datasets_run_all(body: dict = Body(default={})):
    from app import datasets
    return datasets.run_all(int((body or {}).get("n") or 16))


@app.post("/api/datasets/{ds}/run", dependencies=ADMIN)
def datasets_run(ds: str, body: dict = Body(default={})):
    from app import datasets
    body = body or {}
    try:
        return datasets.run(ds, int(body.get("n") or 24), body.get("seed"))
    except KeyError:
        raise HTTPException(404, "Unknown dataset")
    except FileNotFoundError:
        raise HTTPException(409, "Dataset not downloaded on this machine")


@app.post("/api/me/read-id", dependencies=ANY_USER)
def read_id(body: dict = Body(...)):
    """Read the details printed on an ID image so the applicant only confirms them.
    Returns parsed fields; the Aadhaar number comes back masked except the last 4 digits.
    The image is not stored; full forensics run later, on submit."""
    from app.agents.document import _parse_fields, _run_ocr, verhoeff_valid
    from app.util import data_url_to_bgr
    img = data_url_to_bgr(body.get("image"))
    if img is None:
        raise HTTPException(400, "No readable image received")
    h, w = img.shape[:2]
    if w > 1400:
        import cv2
        img = cv2.resize(img, (1400, int(h * 1400 / w)), interpolation=cv2.INTER_AREA)
    fields, _ = _parse_fields(_run_ocr(img))
    num = (fields.get("aadhaar") or "").replace(" ", "")
    found = [k for k in ("name", "dob", "gender", "address", "aadhaar") if fields.get(k)]
    return {
        "name": fields.get("name"), "dob": fields.get("dob"), "gender": fields.get("gender"),
        "address": fields.get("address"), "pan": fields.get("pan"),
        "aadhaar_last4": num[-4:] if len(num) == 12 else None,
        "aadhaar_valid": verhoeff_valid(num) if len(num) == 12 else None,
        "found": found, "quality": "good" if len(found) >= 3 else "partial" if found else "unreadable",
    }


@app.post("/api/samples/custom", dependencies=ANY_USER)
def custom_sample(body: dict = Body(...)):
    """Demo helper: a genuine SPECIMEN card carrying the applicant's typed details and their own
    webcam photo, so a real person can complete a passing demo (face match needs their face on the ID).
    Never a real document: the card is watermarked SPECIMEN and only lives in this session."""
    import base64
    import re
    import zlib
    from app.agents.document import detect_faces, verhoeff_valid
    from app.specimens import make_specimen, valid_aadhaar
    from app.util import data_url_to_bgr
    name = str(body.get("name") or "").strip()
    dob = str(body.get("dob") or "").strip()
    if not name or not re.fullmatch(r"\d{2}/\d{2}/\d{4}", dob):
        raise HTTPException(400, "Enter your name and date of birth (DD/MM/YYYY) first")
    photo = data_url_to_bgr(body.get("photo"))
    if photo is None:
        raise HTTPException(400, "No photo received from the camera")
    faces = detect_faces(photo)
    if not faces:
        raise HTTPException(422, "No face found in the photo. Face the camera in good light and try again.")
    x, y, w, h = max(faces, key=lambda b: b[2] * b[3])
    H, W = photo.shape[:2]
    cx, cy = x + w / 2, y + h * 0.55
    half_w, half_h = w * 0.95, h * 1.25
    crop = photo[max(0, int(cy - half_h)):min(H, int(cy + half_h)), max(0, int(cx - half_w)):min(W, int(cx + half_w))]
    aadhaar = re.sub(r"\D", "", str(body.get("aadhaar") or ""))
    if len(aadhaar) != 12 or not verhoeff_valid(aadhaar):
        aadhaar = valid_aadhaar(zlib.crc32(name.encode()) % 100000)
    person = {"name": name, "dob": dob, "aadhaar": aadhaar,
              "gender": str(body.get("gender") or "Not stated"),
              "address": str(body.get("address") or "Address not given").strip(), "photo_seed": 1}
    jpeg = make_specimen(person, "genuine", photo_bgr=crop, seed=3)
    return {"image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(),
            "person": {k: person[k] for k in ("name", "dob", "aadhaar", "address")}}


@app.get("/api/samples/{variant}.jpg", dependencies=ANY_USER)
def sample_image(variant: str):
    from app.specimens import VARIANTS, make_specimen, sample_people
    if variant not in VARIANTS:
        raise HTTPException(404, "Unknown sample")
    if variant not in _sample_cache:
        _sample_cache[variant] = make_specimen(sample_people()[0], variant, seed=0)
    return Response(_sample_cache[variant], media_type="image/jpeg")


# ------------------------------------------------------------------ SPA
if DIST.is_dir():
    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
