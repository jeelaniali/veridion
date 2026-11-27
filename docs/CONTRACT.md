# Veridion build contract (shared by all builders)

Product context: `/Users/thiru/Documents/college/deepfake/PRODUCT.md`. Repo root: `/Users/thiru/Documents/college/deepfake`.
Backend: Python 3.12, FastAPI, venv at `backend/.venv` (already has: fastapi uvicorn numpy opencv-python-headless pillow rapidfuzz networkx scikit-learn xgboost rapidocr-onnxruntime qrcode reportlab httpx faker pytest). Run python as `backend/.venv/bin/python`. Do NOT add torch/transformers/shap. Must run on CPU-only Windows lab machine too: use `pathlib`, no shell-specific code.
Face models already downloaded: `backend/models/face_detection_yunet_2023mar.onnx`, `backend/models/face_recognition_sface_2021dec.onnx` (OpenCV `cv2.FaceDetectorYN` / `cv2.FaceRecognizerSF`). Fallback: Haar cascade from `cv2.data.haarcascades`.
Honesty rule: every signal reports its `method`; anything simulated (scenario data with no real image/video) sets `simulated: true`. Never claim measured accuracy.

## Package layout (backend/app)

```
app/__init__.py
app/schemas.py          # shared dataclasses/helpers (owned by builder C; others import only make_signal)
app/util.py             # b64 image helpers (owned by builder C)
app/agents/__init__.py  # empty (builder C)
app/agents/document.py  # builder A
app/specimens.py        # builder A (generate specimen ID images)
app/agents/liveness.py  # builder B (camera provenance, flash, deepfake/replay, challenge, capture quality)
app/simulate.py         # builder B (synthetic flash samples + scenario liveness telemetry)
app/agents/device.py    # builder C (device/network/velocity)
app/agents/behaviour.py # builder C
app/agents/links.py     # builder C (graph, Louvain, ring signal)
app/risk.py             # builder C (XGBoost + calibration + contributions + interval)
app/policy.py           # builder C
app/explainer.py        # builder C (Gemma via Ollama + validated template fallback)
app/orchestrator.py     # builder C
app/db.py, app/seed.py, app/report.py, app/scenarios.py, app/main.py   # builder C
backend/tests/test_document.py   # A
backend/tests/test_liveness.py   # B
backend/tests/test_api.py, test_risk.py, test_device_behaviour.py  # C
```

To avoid import errors while others are still writing, builders A and B must NOT import from modules owned by C except `app.schemas.make_signal` — and since C may not have written it yet, A and B each define the signal dict inline using the exact shape below (a plain dict is fine).

## Signal dict (every agent returns exactly this shape)

```python
{
  "id": "S1",                 # assigned by orchestrator; agents may put "" 
  "agent": "camera",          # one of: camera, deepfake, replay, flash, challenge, document, device, behaviour, links
  "name": "Camera provenance",# human label
  "score": 0.0-1.0,           # RISK (1 = fraud-like)
  "confidence": 0.0-1.0,      # how sure the agent is of its own score
  "summary": "Virtual camera 'OBS Virtual Camera' detected",   # one short sentence, plain English
  "details": [ {"k": "Track label", "v": "OBS Virtual Camera", "level": "bad"} ],   # level: ok|warn|bad|info
  "method": "Track label vs known virtual-camera list; frame-interval jitter",
  "simulated": False,
  "features": {"camera": 0.95},   # model features this agent contributes (see FEATURES)
  "evidence": {}                  # optional: small base64 PNG/JPEG data URLs, arrays for charts
}
```

FEATURES (risk model inputs, each 0..1, 1 = risky), and which agent supplies each:
`camera` (liveness.camera_provenance), `deepfake` (liveness.deepfake_check), `replay` (liveness.replay_check), `flash` (liveness.flash_response), `challenge` (liveness.challenge_check), `doc_tamper` + `field_mismatch` + `face_mismatch` (document.analyze_document), `device_reuse` + `velocity` + `network` (device.analyze_device), `behaviour` (behaviour.analyze_behaviour), `ring` (links.ring_signal).
Missing feature → orchestrator fills 0.2 (neutral-low) and lowers overall confidence.

## Function signatures (exact)

Builder A — `app/agents/document.py`:
```python
def analyze_document(image_bgr: "np.ndarray", typed: dict, selfie_bgr: "np.ndarray|None" = None, doc_type: str = "aadhaar") -> dict
# typed keys: name, dob (DD/MM/YYYY), aadhaar (12 digits, spaces allowed), pan, address
# returns a Signal dict (agent="document") with features doc_tamper, field_mismatch, face_mismatch
# evidence: {"ela_heatmap": dataURL, "id_face": dataURL|None, "ocr": [{"text","conf"}], "fields": {...},
#            "crosscheck": [{"field","id","typed","result","level"}],
#            "forensics": [{"k","v","r","level"}],   # Font consistency, AI-generated ID detector, Error-level analysis, Copy-move, EXIF, QR code
#            "photo_hash": "hex dHash of ID photo region", "face_match": float|None, "id_embedding": list|None}
def verhoeff_valid(number: str) -> bool
def pan_valid(pan: str) -> bool
```
`app/specimens.py`:
```python
VARIANTS = ["genuine", "tampered", "ai_generated", "copy_move"]
def make_specimen(person: dict, variant: str = "genuine", photo_bgr=None, seed: int = 0) -> bytes   # JPEG bytes
# person keys: name, dob, aadhaar (valid Verhoeff 12 digits), gender, address, photo_seed
def sample_people() -> list[dict]   # 4 fixed sample people with VALID Verhoeff Aadhaar numbers
def valid_aadhaar(seed: int) -> str  # generate a Verhoeff-valid 12-digit number, first digit 2-9
```
Specimen must say "SPECIMEN - NOT A REAL DOCUMENT" and must not copy UIDAI logos/branding (generic "Government ID (Aadhaar format)").

Builder B — `app/agents/liveness.py`:
```python
VIRTUAL_CAMERAS = [...]
def camera_provenance(device: dict) -> dict            # device: see Submission.device
def flash_response(flash: dict) -> dict                 # flash: see Submission.flash; evidence: {"lag_ms","jitter_ms","amplitude","schedule":[...],"response":[{"t","r","g","b"}...] (downsampled ≤300 pts)}
def deepfake_check(frames: list["np.ndarray"]) -> dict  # heuristic artifact detector on face crops (method says heuristic)
def replay_check(frames: list["np.ndarray"]) -> dict    # moiré FFT peaks, glare, flat-colour
def challenge_check(challenge: dict, turn_frames: list, speak_frames: list) -> dict  # head turn displacement + lip activity
def capture_quality(frames: list) -> dict               # {"quality": 0..1 (1 = good), "brightness": float, "face_rate": float, "notes": [..]}  (NOT a Signal)
def detect_faces(img_bgr) -> list[tuple[int,int,int,int]]  # shared helper (YuNet → Haar fallback); builder A may copy, not import
```
`app/simulate.py`:
```python
def simulate_flash(schedule: list[dict], profile: str, seed: int = 0) -> dict   # profile: genuine|low_light|swap|replay ; returns a Submission.flash dict
def scenario_liveness(profile: str, seed: int = 0) -> list[dict]   # list of Signal dicts for deepfake, replay, challenge with simulated=True, plus a flash signal computed by REAL flash_response on simulate_flash output (simulated=True flag on that one too because input was synthetic)
```

Builder C owns everything else (DB, models, API, orchestrator, seed, scenarios, report).

## Session challenge (issued by server)
`POST /api/sessions/start` → 
```json
{"session_id":"A-1234","challenge":{"flash":[{"color":[255,0,0],"ms":260}, ... 8 items, random order and durations 200-350],
 "digits":[4,7,2],"language":"ta","digit_words":["நான்கு","ஏழு","இரண்டு"],"head":"left"}}
```
Languages: en, hi, ta. Digit words:
en zero one two three four five six seven eight nine; hi शून्य एक दो तीन चार पाँच छह सात आठ नौ; ta பூஜ்ஜியம் ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது.

## Submission (frontend → `POST /api/sessions/{id}/submit`, JSON)
```json
{
 "applicant": {"name":"","dob":"DD/MM/YYYY","aadhaar":"","pan":"","phone":"","address":"","product":"Savings account","language":"ta"},
 "behaviour": {"started_at":ms,"submitted_at":ms,"fields":{"name":{"keys":12,"pastes":0,"backspaces":1,"focus_ms":5300,"first_input_ms":..,"last_input_ms":..,"intervals":[ms...]}, "aadhaar":{...}, ...}},
 "device": {"track_label":"FaceTime HD Camera","devices":["FaceTime HD Camera","OBS Virtual Camera"],"settings":{"width":1280,"height":720,"frameRate":30},"has_capabilities":true,
            "frame_intervals":[33.1,33.4,...],"user_agent":"...","platform":"MacIntel","screen":"1512x982","timezone":"Asia/Kolkata","language":"en-IN","cores":8,"webdriver":false,"fingerprint":"sha256hex","ip":null},
 "geo": {"lat":13.04,"lon":80.23,"accuracy":30} | null,
 "flash": {"schedule":[{"t0":ms,"t1":ms,"color":[r,g,b]}],"samples":[{"t":ms,"r":..,"g":..,"b":..}]},   // samples = mean RGB of central face ROI per video frame, same clock as schedule
 "frames": {"neutral":[dataURL...],"turn":[dataURL...],"speak":[dataURL...]},
 "document": {"type":"aadhaar","image": dataURL | null, "sample": "genuine|tampered|ai_generated|copy_move" | null}
}
```
Server fills device.ip from request if null (but loopback → treat as unknown).

## Session result (GET /api/sessions/{id})
```json
{"id":"A-1234","created_at":"ISO","status":"pending|approved|rejected|recapture|live_call",
 "applicant":{...},"scenario":null|"replay",
 "recommendation":{"decision":"approve|recapture|live_call|reject","score":0.91,"interval":[0.87,0.95],"confidence":0.9,"reason":"..."},
 "signals":[Signal...ids S1..S9],
 "contributions":[{"feature":"camera","label":"Virtual camera","value":0.31}],
 "capture":{"quality":0.8,...},
 "timeline":[{"t":"14:32:04","agent":"camera","name":"Camera provenance","what":"...","confidence":0.95,"level":"bad"}],
 "explanation":{"text":"...[S1]...","source":"gemma3:4b|template","counterfactual":"..."},
 "frames":{"id_face":dataURL|null,"selfie":dataURL|null,"challenge":dataURL|null},
 "cluster":{"id":"C-7","size":11,"risk":0.87}|null,
 "decision":null|{"decision":"reject","reviewer":"R. Iyer","at":"ISO","note":"","signed":true}}
```
Other endpoints: `GET /api/health` → {"ok":true,"llm":{"available":bool,"model":str|null},"face_model":bool,"ocr":bool};
`GET /api/queue?filter=all|reject|live_call|recapture` → {"stats":{"pending":n,"reject":n,"live_call":n,"recapture":n,"auto_approved_today":n},"items":[{"id","name","product","score","top_signal","recommendation","due_minutes","status"}],"top_cluster":{...}|null};
`POST /api/sessions/{id}/decision` {"decision":"approve|reject|recapture","reviewer":"R. Iyer","note":""} → session;
`GET /api/sessions/{id}/report.pdf`; `GET /api/graph` → {"nodes":[{"id","kind":"app|device|ip|phone|photo","label","x","y","status","cluster","risk","name"}],"edges":[{"source","target","kind"}],"clusters":[{"id","size","risk","links":[{"kind","label","count"}],"members":[ids],"opened":n}]};
`GET /api/samples` → [{"id":"genuine","label":"Genuine specimen","person":{...}}]; `GET /api/samples/{variant}.jpg`;
`POST /api/scenarios/{name}/run` names: genuine, low_light, replay, injection_swap, tampered_doc, ai_generated_doc, ring_member → session result;
`GET /api/scenarios` → [{"name","label","description"}].
Frontend dev server proxies `/api` to `http://127.0.0.1:8000`. FastAPI also serves `frontend/dist` at `/` if present (SPA fallback).

## Auth (app/auth.py)
Login sets HttpOnly cookie `veridion_token` (12 h); `Authorization: Bearer <token>` is also accepted. 401 = not signed in, 403 = wrong role.
`POST /api/auth/login` {"username","password"} → {"username","role":"admin|applicant","case":null|ApplicantCase}; `POST /api/auth/logout`; `GET /api/auth/me` → same as login.
ApplicantCase (`GET /api/me/case`, applicant only): {"id":"K-1042","applicant_name","phone","product","status":"invited|in_progress|submitted","outcome":null|"approve|recapture|call","title","message","can_start"}.
Applicant only: `POST /api/sessions/start` (own case; refused once submitted unless re-capture) and `POST /api/sessions/{id}/submit` (own latest session) → {"id","outcome","case":ApplicantCase} (no scores/signals).
Admin only: queue, sessions detail/decision/report, graph, scenarios, datasets, and
`POST /api/admin/applicants` {"name","phone?","product?"} → {"case":AdminCase,"username","password"} (password shown only here);
`GET /api/admin/applicants` → {"items":[AdminCase],"counts":{"invited","in_progress","submitted","deactivated","total"}};
`POST /api/admin/applicants/{case_id}/reset-password` → {"case_id","username","password"}; `DELETE /api/admin/applicants/{case_id}` deactivates the login.
AdminCase: {"id","applicant_name","phone","product","username","active","status","created_by","created_at","last_login_at","session_id","session":null|{"id","status","recommendation","score","submitted_at","decision","reviewer"}}.
Any signed-in user: `/api/samples`, `/api/samples/{v}.jpg`, `/api/samples/custom`. Public: `/api/health`.
