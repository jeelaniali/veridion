# Veridion: handoff document

Written 2026-11-28 from the code in this repository. Every constant below has a `file:line` reference
to `backend/app/...` unless another path is given; check the line if you change the code.

Companion documents:

- [`API.md`](API.md): every endpoint with request and response examples.
- [`MODELS_AND_DATASETS.md`](MODELS_AND_DATASETS.md): where each model and dataset comes from, its licence and how to download it.
- [`EVALUATION.md`](EVALUATION.md): how each detector was evaluated, and the results.
- [`CONTRACT.md`](CONTRACT.md): the original build contract (Signal shape, Submission shape). Still accurate for the core shapes; this handoff covers what was added since.

---

## 1. What Veridion is

**Hexaware hackathon, Track 2: "AI Deepfake & Synthetic Identity Defence for Digital Onboarding".** The set stack is React and Python.

Veridion screens a remote onboarding session, as in Indian bank video-KYC (RBI V-CIP), for these attacks:

- deepfakes and face-swaps injected through a virtual camera;
- screen replays;
- tampered or AI-generated ID documents;
- synthetic-identity mule rings that reuse devices, IPs, phones and ID photos.

Independent agents each produce a *Signal*. Their features go into one calibrated risk score. A fixed policy table then routes the session to one of:

- **approve**;
- **re-capture**;
- **live agent call**;
- **reject**.

Each decision comes with a plain-English explanation that cites the signals, and an audit PDF. A reviewer queue handles concurrent audit.

The signature feature is **flash-response timing** (section 8). The screen flashes a random colour sequence, and the backend times how the skin colour in the camera follows it:

- a live camera follows in roughly 100–200 ms;
- a live face-swap adds inference latency and jitter;
- a replayed or injected video does not respond to the flashes at all.

Product principles, from `PRODUCT.md`:

1. Uncertain capture leads to re-capture, not rejection.
2. Many weak signals are shown openly, and no single model decides.
3. Every decision carries its evidence.
4. Customer data stays on-prem. The LLM (Gemma via Ollama) explains, but never decides.

### Judging criteria

| Criterion | Weight |
|---|---|
| Functionality / UI | 25 |
| Innovation / Business | 25 |
| AI Awareness / Technical | 30 |
| Presentation | 20 |

---

## 2. Status

| Area | State |
|---|---|
| Backend API, orchestrator, 9 agents, risk model, policy, explainer, PDF | Working. **101 unit tests pass** (`cd backend && .venv/bin/python -m pytest -q` → `101 passed in 21.71s`, 2026-11-28, MacBook), including the login and read-id tests. |
| Logins (admin + applicant) | Added 2026-11-28, while this handoff was being written: `backend/app/auth.py`, `frontend/src/lib/auth.js`, `pages/Login.jsx`, `pages/Admin.jsx`. Covered by tests in `tests/test_api.py`. See section 10.1. |
| Frontend (11 routes) | Working. A built copy sits in `frontend/dist` and is served by the backend; rebuild with `npm run build` after any frontend change. |
| Docker Compose deployment | Added 2026-11-28 (`Dockerfile`, `docker-compose.yml`, `deploy/`). Summary in section 3.6; not tried on the lab machine. |
| UI redesign | Landed 2026-11-28: night-print applicant flow, public landing page at `/`, applicant flow moved to `/verify` (section 3.7, section 10). |
| Applicant live flow (webcam) | Works on macOS Chrome with the built-in camera. **Not tested on the Windows lab VM** (section 3.4). |
| Red-team scenarios (7) | Work without a camera. Routes observed on 2026-11-28 are in section 12. |
| Dataset Lab | Works, with all 6 datasets present on the original machine under `data/datasets/` (gitignored, about 2.3 GB). |
| Replay detector | MiniFASNet-V2 ONNX, evaluated on public data (`EVALUATION.md`). |
| Face match | YuNet + SFace, evaluated on public data. |
| Document forensics | The trained SIDTD field forgery model now leads; the classical heuristics (ELA at chance on SIDTD) are advisory. Dataset Lab on SIDTD: 85–93% accuracy, 15–20% of genuine flagged (was about 50% accuracy, 60–70% flagged). |
| SIDTD field-level forgery model | **v2 is live** (`FORGERY_MODEL_LIVE = True`, `forgery_model.py:22`). Trained on RapidOCR lines by `backend/scripts/train_sidtd_ocr.py`: held-out card AUC 0.961, 90% of forgeries caught, 4% of genuine flagged (section 13, `EVALUATION.md` §6). v1 (annotated field boxes) is kept as `sidtd_field_forgery.v1.json` and was never used for decisions. |
| Deepfake detector | Heuristic placeholder, near chance on WildDeepfake. |
| Risk model | XGBoost trained at startup on **synthetic** data (section 6). |
| Gemma explainer | Code path complete and validated by tests. On the original machine `ollama list` currently shows no models, so the deterministic template is what runs. |
| Windows | Code is written to be portable: `pathlib` everywhere, fixed IST offset, `run.bat`. **The lab VM itself has not been tested.** |

---

## 3. How to run it

Requirements:

- **Python:** 3.12 (the original machine runs 3.12.0).
- **Node:** 18 or later, only needed to rebuild the frontend. The original machine runs v22.
- **GPU:** none needed.

Installed versions on the original machine:

| Package | Version |
|---|---|
| fastapi | 0.165.0 |
| numpy | 2.2.6 |
| opencv-python-headless | 5.1.0.95 |
| onnxruntime | 1.32.0 |
| rapidocr-onnxruntime | 1.4.4 |
| xgboost | 3.4.1 |
| scikit-learn | 1.9.1 |
| networkx | 3.7 |

**Model files are not in version control.** `.gitignore` excludes `*.onnx`, so a fresh copy needs the three ONNX files in `backend/models/`. See `MODELS_AND_DATASETS.md` §1 for the download commands.

Without them:

- **YuNet/SFace missing:** face detection falls back to Haar, which is absent in OpenCV 5.x, so no faces are found, and face match is skipped.
- **MiniFASNet missing:** the replay agent silently falls back to the weak FFT heuristic.

`onnxruntime` (used directly by MiniFASNet) is listed in `backend/requirements.txt` (`>=1.17`). `.gitattributes` keeps `*.sh` as LF and `*.bat`/`*.ps1` as CRLF, so the scripts survive a Windows checkout.

### 3.1 macOS / Linux

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./run.sh                       # uvicorn app.main:app --host 0.0.0.0 --port 8000
# open http://localhost:8000   (serves frontend/dist if it exists)

# frontend dev mode (hot reload, proxies /api to 127.0.0.1:8000)
cd ../frontend
npm install
npm run dev                    # http://localhost:5173
npm run build                  # rebuild frontend/dist
```

### 3.2 Windows 10 (lab machine)

```bat
cd backend
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
run.bat                        REM same uvicorn command; extra args pass through, e.g. run.bat --port 8010
```

Then open `http://localhost:8000`.

**First sign-in.** Every page now needs a login (section 10.1).

1. Before the first start, set `VERIDION_ADMIN_PASSWORD` (and optionally `VERIDION_ADMIN_USER`, default `admin`). Otherwise the backend generates a password on first start, prints it once to the server log and writes it to `backend/data/admin_password.txt`. Store it somewhere safe and delete the file.
2. Sign in as the admin at `/admin/login`. The admin home is `/admin`, the KYC applicants page.
3. Create an applicant login there. The username and 12-character password are shown **once**.
4. The applicant signs in at `/login` (use a second browser profile or a private window, since the login is a cookie) and does the video KYC at `/verify`.

The review queue, Ring Radar, Red team and Dataset lab need the admin login.

If you change the port, the Vite dev server needs `set VERIDION_API=http://127.0.0.1:8010` before `npm run dev` (`frontend/vite.config.js`). The built `dist` served by the backend needs nothing.

### 3.3 What happens at startup

`main.py` `lifespan()`:

1. `db.init_db()` creates `backend/data/veridion.db` (SQLite), with the tables `sessions`, `meta`, `users`, `cases` and `auth_tokens`. Override the path with `VERIDION_DB`.
2. `auth.ensure_admin()` creates the admin account if it is missing (section 10.1).
3. `risk.train()` trains the risk model: 0.64 s on the MacBook. On the Xeon, expect a few seconds (not measured).
4. `seed_if_empty()` inserts about 73 synthetic historic applications.

On 2026-11-28 the full startup took 1.61 s. To reseed, delete the DB file.

### 3.4 The lab VM: CPU-only Xeon, 16 GB RAM, Windows 10, possibly remote

**CPU.** The whole stack is CPU-only:

- the ONNX models are small;
- OCR (RapidOCR) is the slowest step, at roughly 0.5–1.5 s per document;
- risk-model training takes about 1 s.

16 GB is plenty. Gemma 3 4B via Ollama on CPU would take seconds per explanation. `VERIDION_LLM_TIMEOUT` (default 20 s) bounds it, and the template takes over on timeout.

**Camera on a remote VM.** These points are unverified and are the main demo risk:

- `getUserMedia` only works in a secure context (HTTPS or `localhost`), see `frontend/src/lib/capture.js:13-19`:
  - **Browser on the VM itself, at `http://localhost:8000`:** fine.
  - **Browser on another machine, at `http://<vm-ip>:8000`:** the camera is blocked. `crypto.subtle` is also unavailable, so the device fingerprint falls back to FNV-1a (`capture.js:86-94`). Workarounds: an SSH tunnel so the page is on the client's own `localhost` (`ssh -L 8000:localhost:8000 user@lab-machine`), the Docker `https` profile with Caddy (section 3.6, `deploy/README.md` §5), or Chrome's `--unsafely-treat-insecure-origin-as-secure=http://<vm-ip>:8000` flag.
- If the VM is reached over RDP, webcam redirection may or may not be enabled.
- **Flash timing over RDP is likely to fail for genuine users.** The flashes render on the VM's virtual display, reach the physical screen with RDP latency, and the redirected webcam frames come back with more latency. The measured lag will probably exceed the 215–275 ms ramp (section 8), so a genuine user may be scored as a "slow response" (swap-like).
  - For a remote-VM demo, run the browser on a local laptop pointed at the VM, over TLS or with the flag.
  - Otherwise, use the Red-team page, which needs no camera.
- **Fallback demo without any camera** (all need the admin login):
  - `/redteam` runs all 7 scenarios through the real orchestrator;
  - `/lab` runs real detectors on the public datasets;
  - the queue, rings and report pages work on the seeded data.

### 3.5 Environment variables

| Variable | Default | Used in |
|---|---|---|
| `VERIDION_DB` | `backend/data/veridion.db` | `db.py:24` |
| `VERIDION_DATA` | `<repo>/data/datasets` | `datasets.py:24` |
| `VERIDION_LLM_MODEL` | `gemma3:1b` (CPU-friendly) | `explainer.py:34` |
| `VERIDION_LLM_TIMEOUT` | `45` (seconds) | `explainer.py:87` |
| `VERIDION_OLLAMA_URL` | `http://127.0.0.1:11434` | `explainer.py:21` |
| `VERIDION_LLM` | unset; `off` forces the template | `explainer.py:30` |
| `VERIDION_ADMIN_USER` | `admin` | `auth.py` `ensure_admin` |
| `VERIDION_ADMIN_PASSWORD` | unset: a random password is generated into `backend/data/admin_password.txt` | `auth.py` `ensure_admin`; setting it again resets the admin password |
| `VERIDION_TRUST_PROXY` | unset; `1` trusts `X-Forwarded-For` for the client IP | `main.py` `_client_ip`. Set it only behind a reverse proxy you control (for example the Caddy profile). |
| `VERIDION_COOKIE_SECURE` | unset; `1` marks the login cookie `Secure` | `auth.py` `login` |
| `VERIDION_API` (frontend) | `http://127.0.0.1:8000` | `frontend/vite.config.js` |

### 3.6 Docker Compose

Added on 2026-11-28 while this handoff was being written (`Dockerfile`, `docker-compose.yml`, `deploy/`). **`deploy/README.md` is the full guide**; this is a summary as of 00:51 that day. It has not been tried on the lab machine.

```bash
sh deploy/fetch_models.sh            # Windows: powershell -ExecutionPolicy Bypass -File deploy\fetch_models.ps1
cp deploy/.env.example .env          # set VERIDION_ADMIN_USER and VERIDION_ADMIN_PASSWORD at minimum
docker compose up -d --build         # http://localhost:8000
docker compose --profile llm up -d   # optional: Ollama + one-shot pull of VERIDION_LLM_MODEL
docker compose --profile https up -d # optional: Caddy HTTPS, so the camera works from other machines
```

| Part | Detail |
|---|---|
| Image | One multi-stage image (`python:3.12-slim` + `node:22-alpine` build), linux/amd64 and arm64. It serves the API and the built SPA on port 8000 (`VERIDION_PORT` to change). |
| Model gate | The build **fails** if the three ONNX files are missing from `backend/models/`. `fetch_models.sh` / `.ps1` download them and check SHA-256. The SIDTD forgery model is optional. |
| State | The named volume `veridion_veridion-data` at `/app/backend/data` holds the SQLite DB and any generated `admin_password.txt`. |
| Datasets | `./data/datasets` (or `VERIDION_DATASETS_DIR`) is mounted read-only for the Dataset Lab. |
| LLM | Profile `llm`. The default model is **`gemma3:1b`** with `VERIDION_LLM_TIMEOUT=45`, the same as the app's own defaults, sized for the CPU-only Xeon. |
| HTTPS | Profile `https`: Caddy with a private CA for `VERIDION_HOSTS`. This is the documented answer to the remote-camera problem in section 3.4, along with an SSH tunnel to `localhost`. |
| Memory limits | App 3 GB, Ollama 6 GB (`VERIDION_MEM_LIMIT`, `OLLAMA_MEM_LIMIT`). On Windows, WSL2 gets 50% of host RAM by default; raise it in `.wslconfig` for `gemma3:4b`. |

### 3.7 UI redesign

Landed on 2026-11-28. The design system is written up in `DESIGN.md` (theme "security print at night": a dark night-ink applicant portal with jade accents, and a light console for staff screens) with working material in `.impeccable/`.

- **Public landing page** at `/` (`pages/Landing.jsx`, `components/landing/`): a hero with an engraved-face canvas and scroll scenes. It renders outside the auth provider, so it makes no `/api/auth/me` call. New frontend dependencies: `gsap`, `lenis`, `framer-motion` and two font packages (`frontend/package.json`).
- **Applicant flow** moved to **`/verify`** (`HOME.applicant` in `lib/auth.js`). Steps are in section 10.
- New components: `components/Guilloche.jsx`, `components/applicant/WelcomeStep.jsx`, `ScanStep.jsx`, `Serial.jsx`. `DetailsStep.jsx` is now the Confirm step. `DocumentStep.jsx` was removed.

---

## 4. Repo map

```
PRODUCT.md                 product brief (users, positioning, principles, constraints)
README.md                  quick start, architecture summary, honesty notes
docs/
  HANDOFF.md               this file
  API.md                   endpoint reference
  MODELS_AND_DATASETS.md   models/datasets: source, licence, size, download, location
  EVALUATION.md            evaluation method and results
  CONTRACT.md              original builder contract (Signal / Submission shapes)
backend/
  run.sh, run.bat          start uvicorn on :8000
  requirements.txt
  app/
    main.py                FastAPI app, all routes, role checks, body-size limit (25 MB), SPA fallback
    auth.py                admin + applicant logins: scrypt passwords, 12 h tokens, throttle, KYC cases, admin endpoints
    orchestrator.py        runs agents in order, fuses features, policy, explainer, stores result
    schemas.py             FEATURES (13), FEATURE_LABELS, make_signal, noisy-OR combine
    risk.py                XGBoost + isotonic calibration, TreeSHAP contributions, bootstrap interval
    policy.py              routing rules R1-R4, HARD, HOLD
    explainer.py           Gemma via Ollama with output validation; template fallback
    agents/
      liveness.py          camera provenance, flash timing, deepfake heuristic, replay (MiniFASNet), challenge, capture quality
      document.py          OCR + field parse, Verhoeff, cross-check, ELA, copy-move, font, noise, EXIF, QR, SFace face match
      device.py            device reuse, velocity, VPN demo list, India geotag, timezone
      behaviour.py         paste / completion time / keystroke rhythm / corrections
      links.py             application-attribute graph, Louvain clusters, ring signal
    forgery_model.py       SIDTD field-level forgery classifier (feature extraction + scoring); used by agents/document.py
    datasets.py            Dataset Lab: dataset registry, sampling, scoring, metrics
    specimens.py           SPECIMEN Aadhaar-format card generator (genuine / tampered / ai_generated / copy_move)
    scenarios.py           7 red-team scenarios -> synthetic submissions -> real orchestrator
    simulate.py            synthetic flash samples + simulated liveness signals for scenarios
    seed.py                ~73 synthetic historic applications incl. ring C-7
    report.py              A4 audit PDF (reportlab)
    db.py                  SQLite: sessions, meta, users, cases, auth_tokens
    util.py                IST time helpers, data-URL/image helpers, masking, sha256
  models/                  ONNX + XGBoost model files (ONNX gitignored)
  scripts/train_sidtd.py   v1 trainer (annotated field boxes) -> now kept as sidtd_field_forgery.v1.json
  scripts/train_sidtd_ocr.py v2 trainer (RapidOCR lines, the live model) -> sidtd_field_forgery.json
  tests/                   pytest: api, risk, device/behaviour, document, liveness
  data/veridion.db         runtime DB (gitignored)
frontend/
  package.json             React 18, react-router-dom 6, Vite 5
  vite.config.js           dev proxy /api -> VERIDION_API
  src/App.jsx              routes
  src/api.js               fetch wrapper + endpoint helpers; reviewer name fixed to "R. Iyer"
  src/lib/capture.js       camera, device info, geolocation, frame grabs, flash player, RGB sampler
  src/lib/telemetry.js     per-field keystroke telemetry
  src/lib/i18n.js          en / hi / ta prompts
  src/lib/auth.js          auth context (/api/auth/me), role homes and login routes
  src/pages/               Login (applicant + staff), Admin, Applicant, Queue, Session, Report, Rings, RedTeam, Lab
  src/components/          panels, charts, applicant steps
data/datasets/             public datasets (gitignored, ~2.3 GB, original machine only)
```

---

## 5. Architecture and request flow

```mermaid
flowchart TD
  subgraph Browser["Browser (React, frontend/src)"]
    A0["/login: applicant signs in (cookie veridion_token)"] --> A1
    A1[WelcomeStep: consent + language] --> A2[ScanStep: card camera / upload / demo card]
    A2 -- "POST /api/me/read-id" --> A4[Confirm: prefilled fields + keystroke telemetry]
    A4 --> A3[LiveCheck: camera, neutral frames, colour flashes + RGB sampler, head turn, speak digits]
  end
  ADM["/admin: staff creates KYC case + applicant login"] -.->|POST /api/admin/applicants| A0
  A3 -- "POST /api/sessions/start (applicant)" --> S[make_challenge: 8 flashes, 3 digits en/hi/ta, head left/right]
  S -- challenge --> A3
  A3 -- "POST /api/sessions/{id}/submit (frames, flash samples, telemetry, device, geo, ID image)" --> O

  subgraph Backend["FastAPI backend (backend/app)"]
    O[orchestrator.run_session] --> B[behaviour]
    O --> C[camera provenance]
    O --> Q[capture quality]
    O --> F[flash timing]
    O --> D[deepfake heuristic]
    O --> R[replay: MiniFASNet]
    O --> CH[challenge]
    O --> DOC[document: OCR, forensics, SFace]
    O --> DEV[device / network]
    O --> L[links: graph + Louvain]
    B & C & F & D & R & CH & DOC & DEV & L --> FU[fuse: max per feature, missing = 0.2]
    FU --> RK[risk.score: XGBoost + isotonic, TreeSHAP, bootstrap interval]
    RK --> P[policy.decide: R1-R4, HARD, HOLD]
    Q --> P
    P --> E[explainer: Gemma via Ollama, validated, else template]
    E --> DB[(SQLite sessions)]
  end
  DB --> UI1["/review queue"]
  DB --> UI2["/review/:id session evidence + decision"]
  DB --> UI3["/review/:id/report + report.pdf"]
  DB --> UI4["/rings graph"]
  RT["/redteam scenarios"] -- "POST /api/scenarios/{name}/run" --> O
  LAB["/lab"] -- "POST /api/datasets/{ds}/run" --> DS[datasets.run: real detectors on public data] 
```

### Step by step

**Before the flow.** An admin creates a KYC case and an applicant login (`POST /api/admin/applicants`). The applicant signs in at `/login`; the details form is pre-filled with the case's name, phone and product.

**Applicant side: `frontend/src/components/applicant/LiveCheck.jsx` `run()`**

1. `POST /api/sessions/start?language=xx` returns the session id and the challenge (`orchestrator.make_challenge`, `orchestrator.py:32-44`):
   - 8 flashes drawn from 7 palette colours, with no colour twice in a row and each lasting 200–350 ms;
   - 3 random digits, given as words in en/hi/ta;
   - head direction left or right.
2. The RGB sampler starts (`capture.js:168`). It waits 700 ms, then grabs **4 neutral frames over 1 s**.
3. Flash stage: after a 400 ms pause, `playFlashes` paints the stage element on animation-frame ticks and records the actual `t0/t1` of each flash (`capture.js:236`). After a 600 ms tail the sampler stops. Samples are kept in the window [first t0 − 500 ms, last t1 + 700 ms].
4. **6 head-turn frames over 2.5 s**, then **6 speaking frames over 3 s**, each JPEG 640 px wide at quality 0.8.
5. The browser submits:
   - `device` info, with the last 400 frame intervals from the sampler;
   - `geo`;
   - `flash {schedule, samples}`;
   - `frames`;
   - `behaviour`;
   - `applicant`;
   - `document`.

**Backend: `main.py` `submit()`**

- The applicant must be signed in, and the session must be the one linked to their KYC case (otherwise 403).
- The client IP is the socket peer address; `X-Forwarded-For` is used only when `VERIDION_TRUST_PROXY=1`. Loopback becomes `null`.
- The `_sim` key is stripped: scenarios use it as a private channel.
- A second submit to the same session returns **409**.
- After the run the case is marked `submitted`. The applicant gets back only a friendly outcome (`approve`, `recapture` or `call`), never scores or signals. On `recapture` the applicant may start a new session.

**Orchestrator: `run_session`, `orchestrator.py:156-332`**

Agents run in a fixed order. Each one adds a timeline entry with an IST timestamp:

1. behaviour
2. camera
3. capture quality
4. flash, deepfake, replay, challenge
5. document
6. device
7. links

What the orchestrator does around them:

- **Errors:** a failing agent becomes an error signal with score 0.2 and confidence 0.1, and no features (`_error_signal`, `:64`).
- **No frames:** a live submission without frames records "feature treated as missing" for the four liveness agents instead of inventing results (`:247-251`).
- **Signal ids:** signals get ids `S1..S9` in `SIGNAL_ORDER` (`:21`).

**Fusion: `fuse`, `orchestrator.py:93-103`**

- Each of the 13 features takes the **maximum** value any agent reported for it.
- A missing feature is set to **0.2** and counted in `missing`.

**Risk, then policy, then explainer: `assemble`, `orchestrator.py:106-145`**

- `risk.score` returns `p`, an interval and contributions.
- `policy.decide` takes `p`, the interval, capture quality, the camera score and "holds".
- `overall_confidence` (`:70-75`) = mean signal confidence × (1 − 0.06·missing) × (1 − 0.8·interval width), clipped to [0.05, 0.99].
- A counterfactual is computed (`:78-90`):
  - when p ≥ 0.3: what p would be with the top contributor set to 0.05;
  - otherwise: the feature that would raise p most if set to 0.95.
- The explainer writes the text.
- SLA due times (`SLA_MIN`, `:22`): reject 30 min, live_call 45, recapture 90, approve 240.

**Storage (`orchestrator.py:321-331`)**

The row is upserted into SQLite with:

- `name`, `phone`, `ip`, `device_fp`, `photo_hash`, `aadhaar_last4` as columns;
- the full result JSON.

The applicant's Aadhaar is masked to `XXXX XXXX 1234` before it is stored.

**What the UI reads**

| Page | Data |
|---|---|
| Queue | `GET /api/queue` |
| Session | `GET /api/sessions/{id}` (cluster recomputed on read) |
| Report | `GET /api/sessions/{id}/report.pdf` |
| Rings | `GET /api/graph` |

The reviewer's decision is `POST /api/sessions/{id}/decision`.

### The 13 risk features

`schemas.py:9-13`: `camera, deepfake, replay, flash, challenge, doc_tamper, field_mismatch, face_mismatch, device_reuse, velocity, network, behaviour, ring`. Each is 0..1, where 1 is fraud-like.

---

## 6. Agents

All scores are **risk** (1 = fraud-like). Unless stated, the thresholds are hand-set engineering defaults, not fitted to labelled data. Every agent returns the Signal dict from `docs/CONTRACT.md`.

### 6.1 Behaviour: `agents/behaviour.py`

- **Input:** `submission.behaviour`, from `frontend/src/lib/telemetry.js`:
  - per field: `keys`, `pastes`, `backspaces`, `focus_ms`, `first_input_ms`, `last_input_ms`, and `intervals` (up to 200 inter-key ms values);
  - overall: `started_at` and `submitted_at` in epoch ms.
- **Method:** each cue below is combined with a noisy-OR (`schemas.combine`); the score is floored at 0.03.

| Cue | Rule | Cue risk | Line |
|---|---|---|---|
| Paste into `name`, `aadhaar` or `pan` (`ID_FIELDS`, `:14`) | any paste | min(0.9, 0.45 + 0.2 × number of pasted fields) | `:36-41` |
| Completion time | < 30 s | 0.75 | `:50-52` |
| | < 60 s | 0.5 | `:53-55` |
| Inter-key interval coefficient of variation (needs ≥ 8 intervals) | CV < 0.12, bot-like | 0.8 | `:70-72` |
| | CV < 0.25 | 0.35 | `:73-75` |
| No corrections | ≥ 20 keys and 0 backspaces | 0.25 | `:82-84` |

- **Output:** the feature `behaviour` = score. Confidence = 0.55 + min(0.3, intervals/200).
- **No telemetry:** score 0.2, confidence 0.3.
- **Limits:**
  - a careful human who pastes their Aadhaar number from a password manager gets flagged;
  - the scripted keystroke CV threshold is easily evaded with random delays;
  - the rules are not learned.

### 6.2 Camera provenance: `agents/liveness.py:114-210`

- **Input:** `submission.device`, from `capture.js:41-84`:
  - `track_label`;
  - `devices` (labels of all video inputs);
  - `settings`;
  - `has_capabilities`;
  - `frame_intervals` (from `requestVideoFrameCallback`);
  - `webdriver`.
- **Method:** each check adds a risk; the risks are combined by noisy-OR with a 0.05 base (`:190-193`).

| Check | Constant / rule | Risk added |
|---|---|---|
| Active track label matches `VIRTUAL_CAMERAS` (`:76-84`). Short names `obs`, `camo`, `vcam` match only as whole tokens (`:87`). | substring / token | 0.95 |
| No track label | | 0.25 |
| Another, unselected device is virtual | | 0.3 |
| Frame intervals too perfect | `JITTER_TOO_PERFECT_MS = 0.2` (`:95`), needs ≥ `JITTER_MIN_INTERVALS = 60` (`:96`) | 0.6 |
| Frame intervals irregular | CV > `INTERVAL_CV_IRREGULAR = 0.5` (`:97`) | 0.35 |
| `has_capabilities === false` | | 0.3 |
| `navigator.webdriver === true` | | 0.8 |

- **Output:**
  - feature `camera`;
  - confidence 0.2 + 0.15 × evidence points (max 5), forced ≥ 0.9 if any risk ≥ 0.9.
  - A virtual-camera hit gives a score ≥ 0.95, which triggers the policy's HARD rule.
- **Limits:**
  - the label list is trivially evaded by renaming the virtual device, or by a driver-level injector;
  - the jitter test is unproven on real virtual cameras;
  - the browser reports `has_capabilities` as `typeof getCapabilities === 'function'` (`capture.js:67`). That is a property of the browser, not of the stream, and is true in current Chromium browsers, so the check almost never fires.

### 6.3 Capture quality (not a Signal): `agents/liveness.py:1077-1112`

- **Input:** neutral and turn frames, up to 12.
- **Method:**
  - `b_score` = min(ramp(brightness, 40, 80), 1 − ramp(brightness, 200, 235));
  - `s_score` = ramp(Laplacian variance, 20, 120) on frames of at most 480 px;
  - face rate from YuNet.
  - **quality = 0.4·b_score + 0.4·face_rate + 0.2·s_score.** It is capped at 0.35 if there is no usable brightness or no face.
  - Notes are added: "Too dark" below a mean brightness of 60, "Overexposed" above 210.
- **Output:** a dict with `quality`, `brightness`, `face_rate`, `blur` and `notes`. Policy uses `GOOD_QUALITY = 0.55` (`policy.py:14`).

### 6.4 Flash-response timing: `agents/liveness.py:217-550`

See section 8.

### 6.5 Deepfake: `agents/liveness.py:705-778`

This is a **heuristic placeholder** (`DEEPFAKE_METHOD`, `:705`).

- **Input:** neutral frames, up to 12.
- **Method:** on the largest YuNet face in each frame, three heuristics are measured.

| Heuristic | Risk ramp |
|---|---|
| Blend-seam ratio: interior Laplacian variance ÷ boundary ring | ramp below 0.15→0.05, or above 3→6 |
| Skin colour: Lab a/b distance, cheeks vs forehead | ramp(10, 22) |
| Face-box size flicker between frames | ramp(0.08, 0.2) × 0.7 |

  Score = 0.1 + 0.8·max(risks) + 0.1·mean(risks).
- **Output:**
  - feature `deepfake`;
  - confidence 0.2 + 0.3·ramp(faces, 1, 6), so **at most 0.5**;
  - with no face: score 0.3, confidence 0.08.
- **Limits:** **near chance on WildDeepfake** (AUC 0.55–0.60). Treat it as a slot for a trained classifier (section 15).

### 6.6 Replay / presentation attack: `agents/liveness.py:812-946`

- **Input:** neutral frames, up to 8.
- **Primary method: MiniFASNet-V2 ONNX** (`backend/models/minifasnet_v2.onnx`, `_fas_session` at `:816-827`).
  1. Take the largest face box.
  2. `_crop27` (`:830`): a 2.7× face-box crop resized to 80×80.
  3. Feed it as **raw 0–255 BGR float, not divided by 255**, in shape `(1, 3, 80, 80)`.
  4. Apply softmax over 3 classes: **index 0 = print, 1 = live, 2 = replay.** The HF model card's order is wrong (`:818-819`).
  5. `p_live` = median over the frames.
  6. **Score = clip(1 − p_live, 0.03, 0.97)** (`:868`).
  7. The attack type is "screen replay" if median(replay) ≥ median(print).
  8. Confidence = 0.5 + 0.35·ramp(frames with a face, 1, 4).
- **Detail levels:** `p_live` < 0.5 is bad; < 0.7 is warn.
- **Fallback:** `_heuristic_replay` (`:885-946`), used if the model or `onnxruntime` is missing or no face is found:
  - whitened FFT moiré peak, ramp(25, 60);
  - glare share, ramp(0.01, 0.06);
  - long horizontal and vertical straight edges;
  - Hasler-Süsstrunk colourfulness below 15.

  It **scored AUC 0.26** on the same data, worse than chance. With the model present it is shown only "for context".
- **Output:** feature `replay`.
- **Limits:**
  - evaluated on a small public sample of only 5 replay videos;
  - 5–10% of genuine selfies were flagged at the 0.5 threshold.

### 6.7 Randomised challenge: `agents/liveness.py:962-1069`

- **Input:** the challenge (head direction, digits), 6 turn frames and 6 speak frames.
- **Head turn (`:998`):** OK if any of these holds:
  - the face centre moves ≥ 0.25 face widths;
  - the YuNet landmark yaw range (nose vs eye midpoint, ÷ inter-ocular distance) is ≥ 0.35;
  - the face is lost in a frame and displacement is ≥ 0.1.

  The direction is reported along with a mirroring note, but **not enforced**.
- **Lips (`:1038`):** OK if mean frame-difference of the mouth band ÷ the upper face is ≥ 1.25, and mouth motion is ≥ 2.0.
- **Score:**

| Parts known | Result | Score |
|---|---|---|
| Both | both pass | 0.10 |
| Both | one passes | 0.5 |
| Both | neither passes | 0.85 |
| Only one | passes | 0.25 |
| Only one | fails | 0.65 |
| Neither | | 0.5, confidence 0.15 |

- **Output:** feature `challenge`.
- **Limits:**
  - **the digits are not transcribed** (no ASR), so any lip movement passes;
  - the head direction is not checked against the request;
  - a face-swap model reproduces head turns and lip motion.

### 6.8 Document: `agents/document.py:566-737`

- **Input:**
  - ID image bytes: an upload, a generated specimen, or the custom-photo specimen;
  - typed applicant fields;
  - the middle neutral frame, used as the selfie.

  Images wider than 1400 px are downscaled, and the ELA score is then multiplied by 0.6 (`:581-603`).

**Pipeline**

1. **OCR:** RapidOCR (`_run_ocr`, `:156`).
2. **Field parse** (`_parse_fields`, `:189-287`):
   - boxes are grouped into visual rows, and label regexes (`LABELS`, `:168`) find each field;
   - the parser handles the real-Aadhaar layout, where the value sits on the line below its label;
   - the number is found as a 12-digit run, or as three 4-digit groups on one row;
   - DOB and gender have regex fallbacks;
   - PAN is matched against a pattern.
3. **Verhoeff checksum** (`verhoeff_valid`, `:58`): an invalid checksum forces `field_mismatch` ≥ 0.9; a number that was not read forces ≥ 0.5 (`:594-597`).
4. **Cross-check** (`_crosscheck`, `:290-331`), rapidfuzz on normalised strings:

| Similarity | Result | Risk |
|---|---|---|
| ≥ 90 | Match | 0 |
| ≥ 75 | Close match | 0.35 |
| below 75 | Mismatch | 1.0 |
| field not read | Unreadable | 0.5 |
| PAN with an invalid format | | 0.7 |

   `field_mismatch` = 0.7·max + 0.3·mean.

5. **Forensics.** Each check produces a sub-score:

| Check | Function | Constants | Notes |
|---|---|---|---|
| Error-level analysis | `_ela` `:339` | `ELA_QUALITY = 90`, `ELA_BLOCK = 16`, `ELA_COLD, ELA_HOT = 0.4, 3.0` (`:26-28`) | Counts flat blocks whose re-save error is < 0.4× or > 3× the image's median floor. Skipped if the floor is < 0.08. Capped at 0.4 on digital-native images (`:608-612`). |
| Copy-move | `_copy_move` `:386` | `COPY_MOVE_MIN_MATCHES = 14`, `COPY_MOVE_MIN_SHIFT = 40` px (`:29-30`) | SIFT self-matching with OCR text boxes excluded. Looks for a cluster of matches sharing one offset. |
| Font consistency | `_font_consistency` `:459` | `FONT_DEVIATION = 1.2` (`:31`) | Stroke-width/glyph-height ratio per field vs the median of same-size fields. Needs ≥ 3 such fields. |
| "AI-generated ID" | `_noise_residual` `:481`, scored at `:615-621` | `AI_RESIDUAL_LOW = 0.45` (`:32`) | Low median-filter noise residual in flat areas means no sensor noise. `ai_s = noise_s × 0.4` (× 0.35 with camera EXIF), so **at most 0.4: it can only say "Check", never "Flag".** |
| EXIF | `_read_exif` `:494` | `EDITORS` regex `:505` | Editor software → 0.9 |
| QR | `_qr` `:508` | | Decodes a JSON payload with `n`, `d`, `a`; a mismatch with the printed fields → 1.0. Real Aadhaar QR codes are signed XML, which this does not parse. |
| Field forgery model (trained, **live**) | `forgery_model.score_card`, called at `document.py:626-658` | `FORGERY_MODEL_LIVE = True` (`forgery_model.py:22`); threshold 0.257 from `sidtd_field_forgery.meta.json` | XGBoost (v2) on each RapidOCR text line. Card score = mean of the top 2 line probabilities, mapped so the threshold lands at 0.5: `fm_s = 0.5 + 0.5·(sc − thr)/(1 − thr)` above it, `0.5·sc/thr` below. Flag ≥ 0.5, Check ≥ 0.35. **On digital-native images** (noise residual < `AI_RESIDUAL_LOW × 1.6`) it is capped at 0.4, "Check", because it flagged 63% of clean digital Aadhaar renders. **When the model is present, ELA is capped at 0.4** (advisory), since ELA was at chance on SIDTD. The row names the most suspicious OCR line (Aadhaar numbers masked). If the model file is missing: "Model not installed". |

6. **Aggregation** (`:656-661`): **`doc_tamper = max(parts) + 0.25 × (noisyOR(parts) − max(parts))`**, where `parts = [0.85·ela, copy_move, 0.9·font, 0.85·ai, exif, 0.9·qr, field_model]`. The field model enters at full weight, so on its own it can push `doc_tamper` past 0.5. This replaced plain noisy-OR, which turned two inconclusive "Check" results into a flag and flagged about 80% of genuine SIDTD IDs.
7. **Face** (`_id_face`, `:533-562`):
   - YuNet (score threshold 0.6) on the ID image;
   - SFace `alignCrop` + `feature` on both the ID and the selfie;
   - cosine similarity.

   `face_mismatch = 1 − clip((cos − 0.2)/0.33, 0, 1)` (`:665-667`). At `SFACE_COS_THRESHOLD = 0.363` (`:33`) this gives about 0.5. With no selfie or no face, the value is 0.2.

   The function also returns:
   - a 64-bit dHash of the ID-photo region, used by the links agent;
   - the 128-d ID embedding, which is used for the match but **not stored** (`evidence.id_embedding` is always `None`, `document.py:739`).

**Output**

- Features: `doc_tamper`, `field_mismatch`, `face_mismatch`.
- Signal score (`:752-753`): 0.85·max(doc_tamper, field_mismatch, face_mismatch if compared) + 0.15·mean(doc_tamper, field_mismatch).
- Evidence: ELA heatmap, ID face crop, OCR text (12-digit runs masked), parsed fields, cross-check rows, forensics rows, `photo_hash`, `face_match`.

**Limits**

- The forensic heuristics are **near chance on SIDTD** (section 13).
- The "AI-generated" check cannot tell an honest e-Aadhaar PDF or screenshot from a generated card. Hence it is capped at "Check", and the policy's HOLD rule applies.
- The field forgery model was trained only on SIDTD's 10 MIDV-2020 templates, **never on Aadhaar**. On our Aadhaar specimens it scores genuine 0.01–0.04 and tampered 0.93–0.96, but on clean digital Aadhaar renders it over-flagged 63% before the digital-image cap. Its behaviour on real photographed Aadhaar cards is unmeasured.
- The specimen "tampered" variant edits the **name and Aadhaar number** (`specimens.py:269-281`). The scenario text now says so; the sample label in `main.py` (`SAMPLE_LABELS`) still says "edited name and DOB".

### 6.9 Device and network: `agents/device.py:63-148`

- **Input:**
  - `device.fingerprint`: SHA-256 of user agent, platform, screen, timezone, language, cores, DPR, device labels and track label (`capture.js:78-82`);
  - the IP;
  - `geo`;
  - `timezone`;
  - `webdriver`;
  - a DB lookup of earlier sessions with the same fingerprint (`db.by_device`).
- **Scores:**

| Feature | Formula | Line |
|---|---|---|
| `device_reuse` | 0.03 if n = 0, else min(0.98, 1 − e^(−0.35n)) | `:85` |
| `velocity` | 0.03 if r = 0, else min(0.97, 1 − e^(−0.55r)), where r = earlier sessions in the last 2 h | `:86` |
| `network` | max(0.03, noisy-OR of the cues below) | `:130` |

  The network cues:

| Cue | Risk |
|---|---|
| IP in `DEMO_HOSTING_RANGES` (`:19-25`, **5 demo CIDRs, not a feed**) | 0.85 |
| Geolocation not shared | 0.2 |
| Geolocation outside `INDIA_BBOX = (6.5, 35.7, 68.1, 97.4)` (`:27`) | 0.7 |
| Timezone not in `INDIA_TZ` (`:28`) | 0.45 |
| webdriver | 0.7 |

- **Output:** signal score = noisy-OR of the three features. Confidence is 0.85 with a fingerprint and 0.5 without, minus 0.2 if both the IP and geo are unknown.
- **Limits:**
  - the fingerprint is weak: it changes with browser updates, and two identical phone models collide;
  - the VPN list is illustrative;
  - the geolocation comes from the browser and is spoofable.

### 6.10 Links / ring: `agents/links.py`

- **Graph** (`build`, `:105-171`):
  - one node per application, plus one per shared attribute: device fingerprint, IPv4 /24 block, phone (last 10 digits), and ID-photo dHash;
  - photo hashes within `PHOTO_HAMMING = 2` bits (`:23`) are merged;
  - an attribute node exists only if ≥ 2 applications share it. A photo node additionally needs **different names**: a person re-applying with their own photo is not linked.
- **Communities:** Louvain (networkx, seed 7, resolution 0.8). Communities that share a device node are then merged (`_merge_by_device`, `:81`).
  - A cluster needs ≥ 2 applications.
  - The cluster holding device `D-77` is labelled `C-7`; the others are `C-1`, `C-2`, and so on.
  - **Cluster risk = 0.6·mean member risk + 0.4·min(1, size/12)** (`:158`).
- **Ring signal** (`ring_signal`, `:254-301`):
  - per shared attribute, `min(0.95, WEIGHT[kind] + 0.06·(others − 1))`, where `WEIGHT = {device 0.55, photo 0.65, phone 0.4, ip 0.25}` (`:251`);
  - the cues are combined by noisy-OR;
  - in a cluster of ≥ 3, the score is at least the cluster risk.
- **Output:** feature `ring`; `evidence.cluster`.
- **Limits:**
  - dHash on a photo crop is an exact-ish match, not face identity. A production system would compare face embeddings (SFace embeddings are computed during the match, but deliberately not stored).
  - `/api/graph`, `/api/queue` and every session read rebuild the whole graph, which is O(all sessions).
  - The seeded ring rows carry a placeholder photo hash until the first `ring_member` run adopts the real one (`seed.py:287-299`).

---

## 7. Risk model and policy

### 7.1 Risk model: `risk.py`

- **Training data is synthetic.** `make_training_set` (`:76-104`) draws `N_ROWS = 6000` rows (`:38`):
  - from Beta distributions with concentration `K = 8` (`:42`);
  - over 7 hand-written classes (`CLASSES`, `:46-58`), with per-feature means in `BASE` (`:43`).

| Class | Share | Label |
|---|---|---|
| genuine | 38% | 0 |
| genuine_poor_capture | 14% | 0 |
| replay | 9% | 1 |
| injection_swap | 9% | 1 |
| tampered_document | 8% | 1 |
| ai_document | 8% | 1 |
| synthetic_ring_mule | 14% | 1 |

  Noise is added on purpose:
  - 20% of fraud rows are "stealthy" (their tell-tale features halved);
  - 6% of genuine rows get one spurious high feature;
  - Gaussian jitter with σ 0.03;
  - 1.5% label flips.

  **The probabilities therefore encode analyst priors, not measured fraud rates.**
- **Model:**
  - `XGBClassifier(n_estimators=150, max_depth=3, lr=0.1, subsample=0.9, colsample=0.9, min_child_weight=3)`, **monotone non-decreasing in every feature** (`:107-111`);
  - calibrated with `CalibratedClassifierCV(method="isotonic", cv=3)`;
  - `p` is clipped to [0.01, 0.99].
- **Contributions** (`:148-165`): exact TreeSHAP from `booster.predict(pred_contribs=True)`, in log-odds. They are rescaled to probability points so that they sum to p − base rate. If the signs disagree, they are spread by magnitude instead.
- **Interval** (`:168-175`):
  - `N_BOOT = 12` bootstrap models, each of 100 trees and each isotonic-calibrated on its out-of-bag rows;
  - the interval is their 5th–95th percentile, widened to contain p.
- **Training time:** about 0.6 s on the MacBook. It runs once at startup, behind a lock.

### 7.2 Policy: `policy.py:19-50`

The first matching rule of R1–R4 sets the route; HARD and HOLD then apply on top.

| Rule | Condition | Route |
|---|---|---|
| **R1** | p ≥ 0.80 **and** interval lower bound ≥ 0.60 | reject |
| **R2** | p < 0.30 **and** capture quality ≥ `GOOD_QUALITY` (0.55) | approve: automatic, queued for fast-track concurrent audit |
| **R3** | quality < 0.55 **and** p < 0.60 | recapture |
| **R4** | anything else | live_call (agent-assisted V-CIP call) |
| **HARD** | camera score ≥ 0.9 and the route would be approve | changed to live_call. On any other route, "approval is blocked by policy" is appended to the reason. |
| **HOLD** | any "hold" exists and the route would be approve | changed to live_call |

A "hold" is defined in `orchestrator.py:114-116`: any document forensics row whose key starts with "AI-generated" and whose result is "Check".

Session status after policy (`STATUS`, `:15`):

- approve → `approved`;
- every other route → `pending`, for a reviewer.

A reviewer decision (`POST /decision`) sets the status to `approved`, `rejected`, `recapture` or `live_call`.

**Gemma never decides.** The table above does.

---

## 8. Signature feature: flash-response timing

### How it works

1. **Challenge** (`orchestrator.py:32-40`): 8 colours from `PALETTE` (red, green, blue, yellow, magenta, cyan, white), no immediate repeats, each lasting 200–350 ms (random). Total: about 2.2 s.
2. **Browser playback** (`capture.js:236-276`): the stage element's background is set to each colour on `requestAnimationFrame` ticks. The *actual* `t0/t1` of each segment are recorded on the `performance.now()` clock.
3. **Browser sampling** (`capture.js:168-230`):
   - every video frame is drawn to a 64×48 canvas;
   - the mean RGB of the central region (x 35–65%, y 30–70%) is recorded with the frame's timestamp;
   - `requestVideoFrameCallback` is used where available, otherwise a rAF loop that samples when `video.currentTime` advances;
   - the frame intervals also feed the camera-provenance jitter test.
4. **Server analysis** (`flash_response`, `liveness.py:382-550`):
   1. Convert samples to chromaticity, r/(r+g+b) etc., so brightness changes cancel.
   2. Resample to a `FLASH_GRID_MS = 5` ms grid (`:217`).
   3. Build the expected chromaticity from the schedule, with a +20 per-channel ambient offset.
   4. High-pass both signals with an `FLASH_HIGHPASS_MS = 800` ms moving average (`:233`). This removes auto-exposure, white-balance and head-motion drift.
   5. Compute the normalised cross-correlation at lags 0..`FLASH_MAX_LAG_MS = 500` ms (`:218`). Refine the peak lag with a parabola.
   6. **Chance level:** repeat with `FLASH_SURROGATES = 40` schedules (`:234`) that keep the timing but shuffle the colours. Take the 95th percentile of their peak correlation.
   7. **Per-transition lags** (`_transition_lags`, `:299-349`): at each contiguous colour change, project the observed chromaticity on the expected step direction and find the half-level crossing.
      - **Jitter** = 1.4826 × MAD of these lags (needs ≥ 3).
      - **Consistency** = transitions with a step in the right direction ÷ transitions tested.
   8. **"No response" decision:**
      - Response if amplitude ≥ `FLASH_AMP_NONE = 0.30` (`:228`).
      - It is downgraded to "no response" if either:
        - ≥ 4 transitions were tested and consistency < `FLASH_MIN_CONSISTENCY = 0.5` (`:236`); or
        - amplitude − null p95 < `FLASH_MIN_MARGIN = 0.15` (`:235`).

### Thresholds and score (`liveness.py:474-515`)

| Situation | Score |
|---|---|
| No response (amplitude < 0.30, or inconsistent) | 0.85 + 0.1·(0.30 − amp)/0.30, i.e. 0.85–0.95: "consistent with a replayed or injected video" |
| Response present | min(0.97, 0.08 + 0.72·max(lag_risk, jit_risk) + 0.1·min(lag_risk, jit_risk) + 0.25·weak_risk) |

The parts of the second formula:

- `lag_risk` = max(ramp(lag, **215, 275**), 0.6·[lag < `FLASH_LAG_TOO_FAST_MS = 30`]);
- `jit_risk` = ramp(jitter, **35, 65**);
- `weak_risk` = max(ramp of amplitude from 0.50 down to 0.30, ramp of margin from 0.25 down to 0.15).

Display levels:

| Reading | Level |
|---|---|
| lag > `FLASH_LAG_ELEVATED_MS = 250` (`:230`) | bad ("slow response") |
| lag 215–250 | warn |
| jitter > `FLASH_JITTER_ELEVATED_MS = 60` (`:232`) | bad |
| jitter > 40 | warn |
| amplitude < `FLASH_AMP_WEAK = 0.50` (`:229`) | warn |

**Confidence** (`:517-526`) scales with:

- sample count, ramp(20, 120);
- mean brightness, ramp(25, 70) — a "no response" verdict in a dark room is not credible;
- amplitude.

Fewer than `FLASH_MIN_SAMPLES = 20` samples, no schedule, or samples not covering the flash window gives "not enough data": score 0.5, confidence 0.1.

### Real measurement

**A MacBook built-in camera in Chrome measured a 199 ms lag** for a live face. This is recorded in the summary string at `liveness.py:495`: "60-215 ms for a real webcam (MacBook camera measured 199 ms)". The lag ramp starts at 215 ms, so this genuine camera sits **only 16 ms below the point where the flash risk starts to rise**.

Notes for the next team:

- The comment block at `liveness.py:220-227` now says 60–215 ms and records the 199 ms measurement.
- Only this one real device has been measured. Slower webcams, Windows camera stacks, USB cameras, Android phones, or an RDP session (section 3.4) may well exceed 215 ms.
- **Before any demo on new hardware, do one live run and read the "Response lag" row** on the session page.
- If a genuine run comes out slow, move the ramp in `liveness.py:487` and the 250 ms constant together. Record the value you measured.

### Simulated profiles (`simulate.py:29-35`)

Scenarios feed synthetic samples to the **real** analyser.

| Profile | Lag | Jitter | Smear τ | Flash gain | Scene level |
|---|---|---|---|---|---|
| genuine | 110 ms | 8 ms | 15 ms | 0.45 | 150 |
| low_light | 110 ms | 8 ms | 15 ms | 0.25 | 35 |
| swap | 300 ms | 70 ms | 35 ms | 0.22 | 140 |
| replay | none (no response) | | | | slow colour drift only |

These parameters are illustrative, not measured. The genuine scenario on 2026-11-28 measured a lag of 117 ms with 4 ms jitter and amplitude 0.91.

### Known limits

- There is no real measurement of a face-swap pipeline (for example DeepFaceLive into OBS). The 300 ms / 70 ms swap profile is an assumption.
- A sophisticated injector could relight the face to follow the screen colour. The random order and durations make that harder, not impossible.
- The ROI is a fixed central rectangle, not the detected face. If the face is off-centre, the sampler reads background.

---

## 9. Explainer: `explainer.py`

- **Primary:** a local Gemma model via Ollama `POST /api/generate`, with temperature 0.2 and `num_predict` 260 (`:80-92`).
  - The model is chosen by `llm_status` (`:28-46`): `VERIDION_LLM_MODEL`, default `gemma3:1b`, else **any installed model whose name contains "gemma"**. The check is cached for 30 s, with a 1.5 s timeout on `/api/tags`.
  - The payload holds only:
    - risk score and interval;
    - the top 5 contributors;
    - capture quality;
    - each signal's id, name, risk, confidence, summary and simulated flag.

    **No images and no raw PII fields are sent**, but the signal summaries can contain names and numbers taken from the document cross-check.
  - The prompt forbids deciding and requires `[S#]` citations.
- **Validation** (`validate`, `:60-77`): the output is rejected if any of these holds:
  - text shorter than 40 characters;
  - no `[S#]` citation, or a citation of a signal that does not exist;
  - a number (`NUM_RE`, `:23`) that does not appear **as a substring** of the input JSON. This is substring matching, so "0.9" passes if "0.91" is present;
  - fewer than 2 or more than 6 sentences;
  - any decision word: `approve|approved|approval|reject|rejected|rejection|recommend*|should be` (`FORBIDDEN`, `:25`).
- **Fallback:** `template_text` (`:111-151`) is used on a validation failure, a timeout, a connection error, `VERIDION_LLM=off`, or Ollama absent. It is deterministic and states:
  - the risk and interval;
  - the top 2 positive contributors;
  - the top 3 risky signals, with their worst detail row;
  - up to 2 calm, confident signals;
  - a poor-capture warning;
  - which signals were simulated.

  `source` is `"template"`, and `fallback_reason` says why.
- **Counterfactual text** (`counterfactual_text`, `:154-161`) is always template-made.
- **Status on the original machine:** Ollama is installed but no model is pulled. Run `ollama pull gemma3:1b` (the default) to exercise the LLM path; `gemma3:4b` writes better text but is slow on the CPU-only Xeon. Gemma output quality on this prompt has not been reviewed recently.

---

## 10. Frontend

### Routes: `frontend/src/App.jsx`

| Route | Page | Purpose |
|---|---|---|
| `/login` | `pages/Login.jsx` (`ApplicantLogin`) | Applicant sign-in. Public. |
| `/admin/login` | `pages/Login.jsx` (`AdminLogin`) | Staff sign-in. Public. |
| `/admin` | `pages/Admin.jsx` | **Admin.** KYC applicants: create a login (name, optional mobile, product), list cases with status, risk score, recommendation and reviewer decision (refreshes every 10 s), reset password, deactivate. |
| `/` | `pages/Landing.jsx` | **Public** landing page (hero and scroll scenes). |
| `/verify` | `pages/Applicant.jsx` | **Applicant.** Flow in a phone-sized frame: Welcome, Scan Aadhaar, Confirm details, Live check, Result. If the case is already submitted and cannot restart, it shows a status card instead. |
| `/review` | `pages/Queue.jsx` | Reviewer queue: pending sessions sorted by SLA due time, filter by recommendation, stats, top cluster. |
| `/review/:id` | `pages/Session.jsx` | Evidence view: decision panel (approve / ask to re-capture / reject), selfie vs ID face, flash chart, document panel (cross-check, forensics, ELA heatmap), device and behaviour, SHAP contribution bars, agent timeline, explanation, signal list. |
| `/review/:id/report` | `pages/Report.jsx` | On-screen audit report with a sign-off button, plus a link to `report.pdf`. |
| `/rings` | `pages/Rings.jsx` | "Ring Radar": graph of applications and shared attributes, cluster details. |
| `/redteam` | `pages/RedTeam.jsx` | Runs the 7 attack scenarios. |
| `/lab` | `pages/Lab.jsx` | Dataset Lab (section 11). |

All routes from `/review` to `/lab` need the **admin** role (`RequireRole` in `App.jsx`). Signed out, a page redirects to that role's login; signed in with the other role, it redirects to that role's home (`HOME` in `lib/auth.js`: admin `/admin`, applicant `/verify`).

`TopBar.jsx` calls `/api/health` and shows LLM and model status. The reviewer display name sent with decisions is still hard-coded as `R. Iyer` (`api.js`, `REVIEWER`); the backend also records the signed-in admin's username as `decision.login`.

### 10.1 Logins

Source: `backend/app/auth.py`, `frontend/src/lib/auth.js`. Full endpoint reference in `API.md` ("Auth").

| Part | Detail |
|---|---|
| Admin account | Made at startup. Password from `VERIDION_ADMIN_PASSWORD`, else generated once into `backend/data/admin_password.txt`. **Never print, commit or share that file**; delete it once the password is stored. |
| Applicant logins | Created by an admin at `/admin`: username `kyc-<firstname>-NNNN`, 12-character password shown once. Each is tied to one KYC case `K-NNNN` with status invited → in_progress → submitted. |
| Passwords | scrypt with a per-user random salt. |
| Tokens | 12 h, random, stored only as a SHA-256 hash. The browser gets an HttpOnly, SameSite=Lax cookie `veridion_token`; API clients may use `Authorization: Bearer`. |
| Throttle | 10 failed logins per username in 5 minutes → 429. In memory only. |
| Applicant privacy | Applicants see only a friendly title and message, never risk details. |
| Roles on the API | Admin: queue, sessions, decision, report, graph, scenarios, datasets, admin endpoints. Applicant: `/api/sessions/start`, `/api/sessions/{id}/submit`, `/api/me/case`. Any login: samples. Public: `/api/health`, login and logout. |

Limits: there is no self-service password change, no re-activation, no audit log of logins, and only one admin account (created from env). The cookie is only `Secure` over HTTPS or with `VERIDION_COOKIE_SECURE=1`.

### Applicant flow and telemetry

1. **Welcome** (`components/applicant/WelcomeStep.jsx`): greets the applicant by first name, language choice (en/hi/ta) and a consent checkbox; the start button stays disabled until consent is ticked.
2. **Scan Aadhaar** (`ScanStep.jsx`), one of three options:
   - photograph the card with the camera;
   - upload a photo, downscaled in the browser;
   - **"Use a demo card"**: pick a specimen card, or make a SPECIMEN card with the applicant's own webcam photo (`POST /api/samples/custom`) so a real person can pass the face match in a live demo.
3. **Confirm details** (`DetailsStep.jsx`): the card image is sent to `POST /api/me/read-id`, which OCRs it and pre-fills name, DOB, gender and address. The applicant checks them and types the Aadhaar number and PAN. Name, phone and product are also pre-filled from the KYC case. Every input is wired to `useTelemetry().bind(field)` (`lib/telemetry.js`), which records:
   - keydown count, backspace/delete count, paste count;
   - focus time;
   - first and last input timestamps;
   - up to 200 inter-key intervals.

   Field contents are not part of the telemetry. Pre-filled fields have little typing, which the behaviour agent sees as fewer keystrokes; it does not count pre-fill as pasting.
4. **Live check** (`LiveCheck.jsx`): the sequence in section 5. Prompts are in the chosen language, with English alongside. Escape cancels.
5. **Result** (`ResultStep.jsx`): a status timeline with the applicant-facing outcome only; on re-capture, retry goes back to the live check.

Telemetry sent with each submission:

- behaviour;
- device: `capture.js:41-84`, plus `frame_intervals`;
- geolocation: `getGeo`, 5 s timeout, 4-decimal lat/lon;
- flash schedule and samples;
- frames: 4 neutral, 6 turn, 6 speak.

---

## 11. Dataset Lab: `/lab`, `app/datasets.py`

It runs the **real** detectors live on public datasets, so judges and reviewers can see the actual hit and miss rates.

- **Datasets:** the registry is `DATASETS` (`datasets.py:29-90`). Data lives under `VERIDION_DATA`, default `data/datasets/`. `_pool` (`:173-224`) lists what is on disk.

| id | Pool (genuine / attack) on the original machine | Detector |
|---|---|---|
| `replay_axon` | 125 / 30 (5 videos × 6 frames) | `replay_check` (MiniFASNet) |
| `selfie_id` | 150 / 156 pairs | YuNet + SFace cosine ≥ 0.363 |
| `lfw` | 3000 / 3000 pairs (`pairs.csv`) | YuNet + SFace |
| `sidtd` | 1000 / 1222 | `analyze_document` → `doc_tamper` ≥ 0.5 |
| `aadhaar_synth` | 500 / 500 (attacks: an on-the-fly copy-move of a block, `_copy_move` `:238`) | `analyze_document` |
| `wilddeepfake` | 6591 / 1818 frames | `deepfake_check` |

- **Run** (`run`, `:298-348`):
  - draws a fresh stratified random sample of `n` (clamped to 4–60): half genuine, half attack, with a seed;
  - scores each item;
  - returns per-item verdicts with thumbnails, plus accuracy, catch rate, false-flag rate and AUC (Mann-Whitney, `_auc`).
- **Run all** (`run_all`, `:351`): n = 16 per dataset, seed 7, metrics only.
- **Where the numbers come from:** the results in `EVALUATION.md` come from these runs and from larger offline runs with the same scoring code.
- **Privacy:** only small thumbnails, at most 220–300 px, go to the local UI. Nothing is stored.
- **Document runs** (`sidtd`, `aadhaar_synth`) go through `analyze_document`, which since 2026-11-28 includes the SIDTD field forgery model. Document numbers measured before that change (including the reproduction in `EVALUATION.md` §8) do not include it.

---

## 12. Red-team scenarios: `/redteam`, `app/scenarios.py`

Each scenario builds a full synthetic submission and runs the **real orchestrator**. Which parts are real and which simulated:

| Part | Source |
|---|---|
| Device, behaviour, network and links agents | Real, on synthetic inputs |
| Document agent | Real, on a SPECIMEN card |
| Flash agent | Real analyser, on simulated camera samples |
| Deepfake, replay and challenge | Fixed simulated values (`simulate.py:122-128`) |

Simulated parts are flagged `simulated: true` and labelled in the UI, the explanation and the PDF.

Routes observed on 2026-11-28 (MacBook, `VERIDION_LLM=off`). Each run uses a fresh random seed, so the numbers vary a little:

| Scenario | What it simulates | Observed route (rule, p, interval) | Expected (`scenarios.py:17-39`) |
|---|---|---|---|
| `genuine` | Physical camera, genuine specimen ID, typed by hand, Indian mobile IP | approve (R2, 0.012, [0.00, 0.02]) | approve |
| `low_light` | Same person, dark room (quality 0.31) | recapture (R3, 0.02) | recapture |
| `replay` | Recorded video held to the camera; flashes get no response | reject (R1, 0.99) | reject / live_call |
| `injection_swap` | OBS Virtual Camera, machine-perfect frame timing, VPN IP (146.70.x), no geo, pasted fields in 21 s | reject (R1, 0.99) | reject |
| `tampered_doc` | Name and number overwritten on the ID, EXIF "Adobe Photoshop" | reject (R1, 0.979) | live_call / reject |
| `ai_generated_doc` | Bilateral-smoothed card, no EXIF | live_call (**HOLD**, 0.134) | live_call / reject |
| `ring_member` | New name on device D-77, IP 49.36.112.x, the ring's reused photo → joins C-7 | reject (R1, 0.933) | reject / live_call |

**Seeded history** (`seed.py`): 73 synthetic rows from the last 7 days.

- **Ring C-7:** 11 seeded applications on device `D-77`.
  - 4 share the IP block 49.36.112.0/24.
  - 4 share one ID photo under different names.
  - 2 share a phone number.
  - 3 were already approved.
  - 4 arrived in the last 2 h.
- **Two smaller rings:** 4 applications sharing a phone and IP block, and 3 sharing a device and photo.
- **The rest:** genuine applications.

---

## 13. Known limitations and honest results

The full method is in `EVALUATION.md`. Results to date:

| Component | Dataset | Result | Verdict |
|---|---|---|---|
| Replay: MiniFASNet-V2 | Axon Labs replay sample (5 replay videos) + genuine selfies | AUC 0.96–0.99; about 95% accuracy; 5–10% of genuine flagged at p_live < 0.5 | Good, on a **small** sample |
| Replay: old FFT/glare heuristic | same | AUC 0.26 | Replaced; now shown for context only |
| Face match: SFace | AxonData selfie vs ID | AUC 0.99; 96.6% of genuine pairs accepted; 0% of impostors accepted; South Asia subset 91.7% of genuine pairs accepted | Good |
| Face match: SFace | LFW `pairs.csv` | AUC 0.99; 97.7% of same-person pairs accepted; 0% of different-person pairs accepted | Good |
| Aadhaar parser | Mendeley synthetic Aadhaar | name 0% → 89%, DOB 0% → 90%, number 57% → 66% (before → after the parser fix) | Improved; number reading still weak |
| "AI-generated ID" heuristic | Mendeley synthetic Aadhaar (digital renders) | Flagged 100% of these honest digital cards | Now capped at "Check" plus the HOLD policy, because it cannot tell an e-Aadhaar from a generated card |
| Hand-made document forensics (ELA, copy-move, font, noise) | SIDTD | Near chance, AUC about 0.5; ELA distributions identical for real and forged cards | Advisory only now; ELA capped at 0.4 when the field model is present. Aggregation changed from noisy-OR to max + 0.25 × rest. |
| Deepfake heuristic | WildDeepfake | AUC 0.55–0.60 | Placeholder |
| SIDTD field forgery model **v1** (annotated field boxes) | SIDTD held-out | Within forged cards AUC 0.992, localisation 96%, equalised-compression AUC 0.966 | Flagged every card when fed OCR lines (training/serving mismatch); never used for decisions |
| SIDTD field forgery model **v2** (RapidOCR lines, live) | SIDTD, 545 held-out cards, split by original card | Card AUC 0.961; 90% caught, 4% of genuine flagged at threshold 0.257; within-card AUC 0.994; localisation 96% (chance about 8%); equalised compression AUC 0.925 with 18% flagged | Live in the document agent |
| v2 inside `analyze_document` | SIDTD sample; our Aadhaar specimens; Mendeley digital Aadhaar | SIDTD 29/30 caught, 2/30 genuine flagged; specimens genuine 0.01–0.04, tampered 0.93–0.96; digital renders over-flagged 63% → capped at "Check" on digital images | Good on SIDTD and our specimens; not measured on real Aadhaar photos |
| Dataset Lab on SIDTD (whole document agent, with v2) | SIDTD, 3 seeds × 40 | 85–93% accuracy, 90–100% caught, 15–20% genuine flagged, AUC 0.84–0.998 | Was about 50% accuracy and 60–70% genuine flagged before |
| Risk model | synthetic | no accuracy claimed | Encodes priors only |
| Flash timing | 1 real MacBook camera (lag 199 ms); attack profiles simulated | No attack measurements | Promising, unvalidated |

### Other known limitations

- **Untested:**
  - Windows, and the remote lab VM in particular (section 3.4);
  - Android phones and low-end cameras.
- **Challenge:** there is no ASR for the spoken digits, and the head-turn direction is not enforced.
- **Fingerprint and network:** the device fingerprint is weak, and the VPN list is a 5-entry demo.
- **Security layer is basic** (section 10.1):
  - one env-configured admin account; no per-reviewer accounts, so "who decided" is the admin login plus a free-text display name that the frontend fixes to "R. Iyer";
  - the login throttle is in memory;
  - no HTTPS out of the box, so cookies are not `Secure` unless you configure it;
  - CORS is limited to the Vite dev origins.
- **Scaling:**
  - the graph is rebuilt on every queue, graph or session read;
  - SQLite with a single write lock.
- **Specimen text:** the "tampered" specimen label says "edited name and DOB", but the code edits the name and number (`specimens.py:269-281`).
- **Recorded data:**
  - the risk model never sees real fraud data;
  - the team's planned own attack-clip set (about 150 clips, `PRODUCT.md`) has not been recorded.

---

## 14. Data handling and privacy

### Legal context

- **DPDP Act 2023:** purpose limitation and data minimisation. Biometric data such as face images and face embeddings is personal data and needs care.
- **Aadhaar Act 2016 and UIDAI rules:**
  - do not store full Aadhaar numbers unless you are an authorised entity;
  - mask them to the last 4 digits when displayed;
  - do not reproduce UIDAI branding.

### What the code does

- **Aadhaar:** masked to `XXXX XXXX 1234` in the stored applicant (`orchestrator.py:321`), in OCR evidence (12-digit runs masked, `document.py:736`) and in cross-check rows. Only `aadhaar_last4` is a DB column.
- **Frames:** raw frames are **not stored**. The stored result keeps:
  - a selfie thumbnail, at most 320 px (`util.bgr_to_data_url`);
  - a challenge thumbnail;
  - the ID face crop, 160 px;
  - SHA-256 hashes of every frame and of the document image (`orchestrator.py:314-319`).
- **Still stored in clear, in `backend/data/veridion.db`:**
  - name, DOB, PAN, phone, address, IP and device fingerprint;
  - the ELA heatmap and OCR text of the document.

  The ID face's 128-d SFace embedding is computed for the match but **not stored** (`evidence.id_embedding` is `None`). The thumbnails above are still biometric data: before any real pilot, add encryption at rest and a retention policy.
- **ID reading:** `POST /api/me/read-id` OCRs the card image to pre-fill the form. It returns only the last 4 Aadhaar digits and does not store the image; the full forensics run on submit.
- **Specimens:** every generated card carries a "SPECIMEN - NOT A REAL DOCUMENT" banner (`specimens.py:192`) and no UIDAI logo. The header reads "Government of India ID (Aadhaar format)" (`specimens.py:189`); consider whether that header is appropriate for public slides. The custom-photo card lives only in the browser session and in that session's stored result.
- **Logins:** passwords are stored only as scrypt hashes, tokens only as SHA-256 hashes. `backend/data/admin_password.txt` holds the generated admin password in clear (mode 600) until someone deletes it.
- **Applicants** see only a friendly outcome; scores, signals and explanations are admin-only.
- **On-prem:** no external API is called at runtime. Gemma runs locally through Ollama. The only outbound calls are to `VERIDION_OLLAMA_URL`, which defaults to localhost.
- **Real faces stay local:**
  - the public datasets (LFW, AxonData selfies, Axon replay, WildDeepfake) contain real people's faces;
  - they live only in `data/datasets/`, which is **gitignored** (`.gitignore`: `data/`), as is the runtime DB (`backend/data/`);
  - do not commit them, upload them, or put them in slides beyond the small thumbnails the Lab shows;
  - the Dataset Lab stores nothing.
- **Licences:** several datasets are CC BY-NC or research-only (`MODELS_AND_DATASETS.md`). They are fine for a hackathon evaluation, not for commercial training.

---

## 15. Roadmap and next steps

Ordered by value for the judging criteria.

1. **Measure flash timing on the lab hardware** and on 2–3 more cameras (phone, USB). Set the lag ramp from data.
2. **Record the team's own attack set**, as planned in `PRODUCT.md` (about 150 clips):
   - live face-swap (DeepFaceLive or similar into OBS);
   - phone-screen replay;
   - printed photo.

   This would give the first measured end-to-end numbers for flash, replay and camera provenance.
3. **Take the field forgery model to Aadhaar** (`document.py:626-658`, live since 2026-11-28):
   - measure it on real photographed Aadhaar cards (with consent); it has only seen SIDTD templates and our specimens;
   - replace the digital-image cap with a model trained on digital e-Aadhaar layouts, since it over-flagged 63% of clean digital renders;
   - the equalised-compression false-flag rate (18%) shows some residual compression sensitivity; more augmentation or a compression-invariant feature set would help.
4. **Replace the deepfake heuristic with a trained classifier** that runs on CPU via ONNX:
   - candidates looked at earlier: `prithivMLmods/Deep-Fake-Detector-v2-Model` (ViT) and `Deressa/GenConViT`;
   - evaluate on WildDeepfake in the Lab;
   - mind the CPU latency on the Xeon.
5. **Add ASR for the spoken digits** (for example a small Whisper or Vosk model for en/hi/ta), and enforce the head-turn direction. This needs care with the mirrored preview.
6. **Link rings with face embeddings** instead of dHash: SFace embeddings are already computed during the match (they would need a deliberate, privacy-reviewed storage decision).
7. **Per-reviewer accounts and real reviewer identity** on top of the new login system (one admin today), with a login audit log. Make the audit trail tamper-evident by signing the PDF and chaining hashes.
8. **Calibrate the risk model on real labelled outcomes** once any exist. Until then, keep the synthetic-data caveat visible.
9. **Real Aadhaar QR:** parse and verify the signed Secure QR (UIDAI public key) instead of the specimen JSON payload.
10. **Housekeeping:**
    - test the Docker deployment (`deploy/`) on the Windows lab machine;
    - fix the "name and DOB" sample label in `main.py` `SAMPLE_LABELS`;
    - cache the link graph.

---

## 16. Credentials note

A **Kaggle API token** exists at `~/.kaggle/access_token` on the original development machine. It was used to download the Kaggle datasets (Axon replay, LFW).

- **It must be rotated:** revoke it on kaggle.com → Settings → API.
- **It must not be shared,** copied into this repo, pasted into documents or chats, or handed over with the machine image.
- The next team should create **their own** Kaggle token. See `MODELS_AND_DATASETS.md` §2.

**The admin password.** If `VERIDION_ADMIN_PASSWORD` was not set on the original machine, the generated admin password is in `backend/data/admin_password.txt` there. Do not copy it into documents or hand it over; set your own `VERIDION_ADMIN_PASSWORD` on the new machine instead. Applicant passwords handed out during demos should be reset or deactivated at `/admin`.

No other credentials are used by the code. Ollama runs locally without a key, and the Hugging Face and Mendeley downloads used were public.
