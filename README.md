# Veridion

Deepfake and synthetic-identity screening for bank video-KYC (V-CIP) onboarding in India.
Every remote onboarding session is screened by independent agents (liveness, flash-response timing,
deepfake/replay, document forensics, device/velocity, form behaviour, ring/link analysis). Their
features go into one calibrated risk score, and a fixed policy table routes the session to **approve**,
**re-capture**, **live agent call** or **reject**, with an explanation and an audit-ready PDF.

> Hackathon prototype. All applicant data is synthetic or specimen data. The only accuracy figures
> are from small public datasets ([docs/EVALUATION.md](docs/EVALUATION.md)); see [Honesty notes](#honesty-notes).

Handoff documentation: [docs/HANDOFF.md](docs/HANDOFF.md) (start here), [docs/API.md](docs/API.md),
[docs/MODELS_AND_DATASETS.md](docs/MODELS_AND_DATASETS.md), [docs/EVALUATION.md](docs/EVALUATION.md).

## Run it

Requirements: Python 3.12 and Node 18+ (Node is only needed to rebuild the frontend). No GPU is needed.

```bash
# backend
cd backend
python3 -m venv .venv                 # Windows: py -3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip install -r requirements.txt
./run.sh                              # Windows: run.bat
# -> http://localhost:8000  (API at /api, frontend served from frontend/dist if it was built)

# frontend (dev mode with hot reload; proxies /api to :8000)
cd frontend
npm install
npm run dev                           # http://localhost:5173
npm run build                         # writes frontend/dist, which the backend then serves at /
```

On first start the backend:
1. creates `backend/data/veridion.db` (SQLite);
2. trains the risk model, which takes about 1 s;
3. seeds about 70 historic demo applications.

Delete the DB file to reseed.

**Docker:** `sh deploy/fetch_models.sh && cp deploy/.env.example .env && docker compose up -d --build`
(profiles `llm` for Gemma and `https` for Caddy). See [deploy/README.md](deploy/README.md).

### Logins

There are two portals:

- **Admin (bank staff):** `/admin/login`, then `/admin` (KYC applicants). The review queue, Ring Radar, Red team and Dataset lab are admin-only.
- **Applicant:** `/login`, then the video-KYC flow at `/verify`.

The page at `/` is a public landing page that needs no login.

**Admin password.** On startup the backend makes sure an admin account exists:

- If `VERIDION_ADMIN_PASSWORD` is set, it is used as the password (username from `VERIDION_ADMIN_USER`, default `admin`). Setting it again later resets the password.
- If it is not set, a random password is generated on first start, printed once to the server log, and written to `backend/data/admin_password.txt` (next to the DB; `backend/data/` is gitignored). Delete the file once you have stored the password.

**Creating an applicant.** Sign in at `/admin/login`, fill in **Create KYC login** (name, optional mobile number, product) and press **Create login**. The panel shows a generated username (like `kyc-priya-4821`) and a 12-character password **once**: share them with the applicant securely. The applicant signs in at `/login` and completes the video KYC. The case row moves from Invited to In progress to Submitted, and shows the risk score, recommendation and reviewer decision (the list refreshes every 10 s). Use **Reset password** if the applicant loses it, or **Deactivate** to block the login.

Via the API (cookie `veridion_token`, or `Authorization: Bearer <token>` with the token from that cookie):

```bash
curl -c admin.txt -H 'Content-Type: application/json' -d '{"username":"admin","password":"..."}' localhost:8000/api/auth/login
curl -b admin.txt -H 'Content-Type: application/json' -d '{"name":"Priya Sharma","phone":"+91 9000000001"}' localhost:8000/api/admin/applicants
```

Passwords are hashed with scrypt (per-user salt). Login tokens expire after 12 h, and 10 failed logins for one username within 5 minutes block further attempts for a while. Applicants never see risk scores or signals, only a plain status.

Tests: `cd backend && .venv/bin/python -m pytest -q` (Windows: `.venv\Scripts\python -m pytest -q`).

### Optional: local LLM explanations (Gemma via Ollama)

```bash
ollama pull gemma3:1b      # the default; any installed model whose name contains "gemma" is also accepted
ollama serve               # http://127.0.0.1:11434
```

Without Ollama, Veridion uses its deterministic template explainer (`source: "template"`).

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `VERIDION_DB` | `backend/data/veridion.db` | SQLite path (tests use a temp file) |
| `VERIDION_LLM_MODEL` | `gemma3:1b` | Ollama model (`gemma3:4b` writes better text but is slow on CPU) |
| `VERIDION_LLM_TIMEOUT` | `45` | seconds before falling back to the template |
| `VERIDION_OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama endpoint |
| `VERIDION_LLM` | (unset) | set to `off` to force the template |
| `VERIDION_ADMIN_USER` | `admin` | admin username |
| `VERIDION_ADMIN_PASSWORD` | (unset) | admin password; unset = generate one into `backend/data/admin_password.txt` |
| `VERIDION_TRUST_PROXY` | (unset) | set to `1` only behind your own reverse proxy, to take the client IP from `X-Forwarded-For` |
| `VERIDION_COOKIE_SECURE` | (unset) | set to `1` behind HTTPS to mark the login cookie `Secure` |

### Windows notes

- Use `run.bat`. Every path goes through `pathlib`, and there is no shell-specific code in the app.
- Times use a fixed IST offset (+05:30) rather than `zoneinfo`, because Windows has no tz database unless `tzdata` is installed.
- On the CPU-only lab machine (Xeon, 16 GB), model training at startup takes a few seconds and a scenario runs in about 0.5–1.5 s (OCR dominates).
- If port 8000 is taken: `run.bat --port 8010`, then change the Vite proxy target.
- OpenCV 5.x ships without Haar cascades, so face detection uses the bundled YuNet ONNX model in `backend/models/`.

## Architecture

```
browser (React)                              backend (FastAPI, app/main.py)
 applicant flow --POST /api/sessions/start--> random challenge (8 colour flashes, 3 digits in en/hi/ta, head turn)
                --POST /api/sessions/{id}/submit (frames, flash samples, keystroke telemetry, device, geo, ID image)
                                                  |
                                     orchestrator.run_session  (timeline entry per step, IST)
   1 behaviour      agents/behaviour.py   paste events, completion time, keystroke regularity, corrections
   2 camera         agents/liveness.py    virtual-camera labels, frame-interval jitter            (builder B)
   3 capture        agents/liveness.py    brightness, face rate, blur -> quality
   4 flash          agents/liveness.py    skin-colour response lag to the random flash sequence
   5 deepfake       agents/liveness.py    heuristic artefact detector on face crops
   6 replay         agents/liveness.py    MiniFASNet-V2 anti-spoofing ONNX (FFT moire/glare heuristic only as fallback)
   7 challenge      agents/liveness.py    head-turn displacement + lip activity
   8 document       agents/document.py    OCR cross-check, Verhoeff, SIDTD field forgery model, ELA (advisory), copy-move, EXIF, QR, ID-vs-selfie
   9 device         agents/device.py      fingerprint reuse, 2-hour velocity, demo VPN list, India geotag, timezone
  10 links          agents/links.py       shared device / IP /24 / phone / ID-photo graph, Louvain -> clusters (C-7 ...)
  11 risk           risk.py               XGBoost (13 features, monotone) + isotonic calibration, TreeSHAP, bootstrap interval
  12 policy         policy.py             fixed rule table -> approve | recapture | live_call | reject
  13 explainer      explainer.py          Gemma (validated) or template; cites [S#]; never decides
                                                  |
                     db.py (SQLite) <- result JSON; report.py -> A4 audit PDF
 reviewer UI  <-- /api/queue, /api/sessions/{id}, /decision, /report.pdf, /api/graph, /api/scenarios   (admin login)
 admin panel  <-- /api/admin/applicants (create login, list, reset password, deactivate)       app/auth.py
```

`docs/CONTRACT.md` defines the Signal dict and every API shape; `docs/API.md` has request and response examples.

Other parts:

- **Dataset Lab** (`/lab`, `app/datasets.py`, `POST /api/datasets/{id}/run`): runs the real detectors live on
  public datasets kept in `data/datasets/` (gitignored, downloaded separately, see `docs/MODELS_AND_DATASETS.md`):
  Axon replay attacks, AxonData selfie-vs-ID, LFW, SIDTD forged IDs, synthetic Aadhaar cards and WildDeepfake.
- **Custom-photo specimen** (`POST /api/samples/custom`): for a live demo, prints the applicant's typed details and
  their webcam photo on a SPECIMEN card so the ID-vs-selfie face match can pass.
- **SIDTD field-level forgery model** (`app/forgery_model.py`, v2 trained by `backend/scripts/train_sidtd_ocr.py`
  into `backend/models/sidtd_field_forgery.json`): an XGBoost classifier on RapidOCR text lines, live in the document
  agent (`FORGERY_MODEL_LIVE = True`). Held-out SIDTD: card AUC 0.961, 90% of forgeries caught, 4% of genuine cards
  flagged. It was trained on SIDTD only, never on Aadhaar, so it is capped at "Check" on digital-native images.
  With it present, error-level analysis is advisory only. v1 (`train_sidtd.py`) is kept as `sidtd_field_forgery.v1.json`.
- **ID reading** (`POST /api/me/read-id`): OCRs the scanned ID so the applicant only confirms the pre-filled details.
  It returns only the last 4 Aadhaar digits and does not store the image.
- **UI:** design system in `DESIGN.md` ("security print at night"); public landing page at `/`.

Models in `backend/models/`: YuNet face detector, SFace face recognition, MiniFASNet-V2 anti-spoofing (all ONNX,
gitignored: download them as in `docs/MODELS_AND_DATASETS.md`) and the SIDTD forgery model.

### Risk score and routing

- **Features (0..1, 1 = fraud-like):**
  - liveness: camera, deepfake, replay, flash, challenge;
  - document: doc_tamper, field_mismatch, face_mismatch;
  - device: device_reuse, velocity, network;
  - behaviour;
  - ring.

  A missing feature is filled with 0.2 and lowers the overall confidence.
- **Model:** XGBoost, 150 trees of depth 3, monotone non-decreasing in every feature. It is calibrated with `CalibratedClassifierCV(method="isotonic", cv=3)`.
- **Contributions:** exact TreeSHAP from `booster.predict(pred_contribs=True)`, without the shap library. The log-odds values are turned into probability points by sharing out (p − base rate) in proportion to each feature's value.
- **Interval:** 5th–95th percentile of 12 bootstrap models, each isotonic-calibrated on its out-of-bag rows. The interval is widened if needed so that it contains p.
- **Policy** (`policy.py`; first match wins):

  | Condition | Route |
  |---|---|
  | p ≥ 0.8 and lower bound ≥ 0.6 | reject |
  | p < 0.3 and capture quality ≥ 0.55 | approve (auto, queued for fast-track concurrent audit) |
  | quality < 0.55 and p < 0.6 | re-capture |
  | anything else | live agent call |

  Hard rule: a virtual camera with a camera score ≥ 0.9 can never be approved.

### Demo scenarios (`POST /api/scenarios/{name}/run`)

| Scenario | What it simulates | Typical route |
|---|---|---|
| genuine | real person, physical camera, genuine specimen ID, typed by hand | approve |
| low_light | same person in a dark room | re-capture |
| replay | recorded video held to the camera | reject |
| injection_swap | face-swap through OBS Virtual Camera, VPN IP, pasted fields, done in 21 s | reject |
| tampered_doc | edited name and DOB on the ID | reject or live call |
| ai_generated_doc | fully synthetic ID image | reject or live call |
| ring_member | new name on device D-77, IP block 49.36.112.x, the ring's reused photo | reject; joins cluster C-7 |

### Seeded history

About 70 applications from the past 7 days (Faker en_IN, fixed seed):

- **Ring C-7:** 11 applications on device `D-77`.
  - 4 share IP block 49.36.112.0/24.
  - 4 reuse one ID photo under different names.
  - 2 share a phone number.
  - 3 were already approved (accounts opened).
  - 4 arrived in the last 2 hours.
- **Two smaller rings.**
- **The rest:** genuine applications, mostly approved.

About 19 applications are pending in the queue.

## Honesty notes

- **The risk model is trained on synthetic data.** No labelled real-world video-KYC fraud data exists in this project. `risk.py` generates about 6,000 labelled rows from hand-written per-class distributions across 7 classes: genuine, genuine with poor capture, replay, injected face-swap, tampered document, AI-generated document and ring mule. It adds overlap, "stealthy" fraud rows and label noise. The probabilities therefore reflect those analyst priors, not measured fraud rates.
- **No end-to-end accuracy is claimed.** The team's own attack-clip set has not been recorded yet. Individual detectors were checked on small public datasets in the Dataset Lab: the replay model and face match score well there, and the trained SIDTD field forgery model does well on SIDTD, while the hand-made document heuristics (ELA and co.) and the deepfake heuristic are near chance. See `docs/EVALUATION.md`.
- **Simulated inputs are flagged.** Every signal reports its `method`. Any signal computed from simulated input (scenario liveness telemetry, seeded history) has `simulated: true`, and the UI, explanation and PDF all say so. In scenarios, the flash signal comes from the real flash analyser running on synthetic camera samples.
- **The deepfake check is a heuristic** artefact detector, not a trained deepfake classifier.
- **The VPN/hosting list is a short demo list** in `agents/device.py`, not an IP-intelligence feed.
- **Gemma only explains; it never decides.** Its output is rejected, and the template is used instead, if any of these hold:
  - it cites a signal that does not exist;
  - it uses a number not present in its input;
  - it uses decision words.
- **All ID images are labelled specimens** ("SPECIMEN - NOT A REAL DOCUMENT"), with no UIDAI branding. All names, numbers and addresses are fictional.
- **Data minimisation (DPDP Act 2023):** Aadhaar is stored masked, keeping only the last 4 digits. Raw frames are not stored: only small thumbnails plus SHA-256 hashes of every frame and of the document, for audit. Face embeddings are computed for the ID-vs-selfie match but never stored. Everything runs on-prem.

## Known limitations

- Photo-reuse linking uses an exact-ish dHash of the ID photo region, within 2 bits. A production system would compare face embeddings instead.
- The first `ring_member` run adopts its computed photo hash for the seeded ring rows, which only have a placeholder because no image existed at seed time.
- `/api/graph` recomputes the graph on every call. This is fine for hundreds of applications; larger volumes would need caching.
