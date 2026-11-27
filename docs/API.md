# Veridion API reference

Source: `backend/app/main.py`, with shapes from `docs/CONTRACT.md`.

**Base URLs**

| Setup | URL |
|---|---|
| Backend directly | `http://localhost:8000` |
| Vite dev server | `http://localhost:5173`, which proxies `/api` to the backend |

**General behaviour**

- All bodies are JSON unless stated.
- **Authentication:** every endpoint except `/api/health`, `/api/auth/login`, `/api/auth/logout` and the SPA needs a login (section "Auth"). The "Auth" column below gives the role.
  - `401 {"detail": "Sign in to continue"}`: no token, or an expired one.
  - `403`: wrong role. The detail is `"This needs a bank staff (admin) login"` or `"This needs an applicant login"`.
- **Request size:** bodies over 25 MB are rejected with `413 {"detail": "Request body too large (max 25 MB)"}` (`main.py` `limit_body`). The check uses `Content-Length`.
- **CORS:** allowed only for `http://localhost:5173` and `http://127.0.0.1:5173`, with credentials.
- **Errors** use FastAPI's shape: `{"detail": "..."}`.
- **Times** are ISO 8601 with a fixed `+05:30` (IST) offset.

The examples below were captured on 2026-11-28 from a fresh DB with `VERIDION_LLM=off`. The session, queue and graph examples were captured just before the login system was added; their response bodies did not change, only who may call them.

`main.py` is still being edited, so references below name the handler function rather than line numbers. Long strings and arrays are shortened with `...`.

## Contents

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | public | Status of LLM, models, OCR |
| POST | `/api/auth/login` | public | Sign in; sets the `veridion_token` cookie |
| POST | `/api/auth/logout` | public (uses the token if present) | Sign out; deletes the token |
| GET | `/api/auth/me` | any login | Who is signed in |
| GET | `/api/me/case` | applicant | The applicant's own KYC case, friendly wording only |
| POST | `/api/admin/applicants` | admin | Create a KYC case and applicant login |
| GET | `/api/admin/applicants` | admin | List cases with status and session outcome |
| POST | `/api/admin/applicants/{case_id}/reset-password` | admin | New password for an applicant login |
| DELETE | `/api/admin/applicants/{case_id}` | admin | Deactivate an applicant login |
| POST | `/api/sessions/start` | applicant | Issue a session id and random challenge for the applicant's case |
| POST | `/api/sessions/{sid}/submit` | applicant | Submit a live capture; runs all agents; returns only the friendly outcome |
| GET | `/api/sessions/{sid}` | admin | Session result |
| POST | `/api/sessions/{sid}/decision` | admin | Reviewer decision |
| GET | `/api/sessions/{sid}/report.pdf` | admin | Audit PDF |
| GET | `/api/queue` | admin | Reviewer queue + stats |
| GET | `/api/graph` | admin | Ring graph (nodes, edges, clusters) |
| GET | `/api/scenarios` | admin | List red-team scenarios |
| POST | `/api/scenarios/{name}/run` | admin | Run a scenario end to end |
| GET | `/api/samples` | any login | List specimen ID variants |
| GET | `/api/samples/{variant}.jpg` | any login | Specimen ID image |
| POST | `/api/samples/custom` | any login | Specimen ID with the applicant's own photo |
| POST | `/api/me/read-id` | any login | OCR an ID image to pre-fill the form (last 4 Aadhaar digits only) |
| GET | `/api/datasets` | admin | Dataset Lab registry and availability |
| POST | `/api/datasets/{ds}/run` | admin | Run a detector on a random dataset sample |
| POST | `/api/datasets/run-all` | admin | Metrics for every available dataset |
| GET | `/{path}` | public | SPA fallback to `frontend/dist` (only if it exists) |

---

## Auth

Source: `backend/app/auth.py` (router included by `main.py`). Storage is in `db.py`: tables `users`, `cases` and `auth_tokens`.

**How it works**

| Part | Detail |
|---|---|
| Roles | `admin` (bank staff) and `applicant`. Each applicant login is tied to one KYC case (`K-1001`, `K-1002`, ...). |
| Admin account | Created at startup by `ensure_admin()`. Username from `VERIDION_ADMIN_USER` (default `admin`). The password comes from `VERIDION_ADMIN_PASSWORD`; setting it again later resets the password. If it is unset, a random 16-character password is generated on first start, printed once to the server log and written to `backend/data/admin_password.txt` (mode 600, gitignored). |
| Passwords | `hashlib.scrypt` (n=2^14, r=8, p=1, 32 bytes) with a random 16-byte salt per user, stored as `scrypt$<salt>$<hash>`. Generated applicant passwords are 12 characters, without the look-alikes 0/O/1/l/I. |
| Tokens | 32 random bytes (URL-safe), valid for **12 h**. Only the SHA-256 of the token is stored. The browser gets it as the cookie `veridion_token` (HttpOnly, SameSite=Lax, path `/`). The cookie is marked `Secure` when the request is HTTPS or `VERIDION_COOKIE_SECURE=1`. API clients may send `Authorization: Bearer <token>` instead. |
| Throttle | 10 failed logins for one username within 300 s blocks that username with `429`. The counter is in memory, so it resets on restart and is per process. |
| Applicant privacy | Applicants never receive scores, signals or reviewer notes; only a friendly title and message. |

**Case lifecycle**

1. `invited`: the admin has created the login.
2. `in_progress`: the applicant called `/api/sessions/start`.
3. `submitted`: the applicant submitted.

The applicant-facing `outcome` is derived from the session (`auth._session_outcome`). A reviewer's decision wins over the automatic recommendation.

| Session decision | `outcome` |
|---|---|
| approve | `approve` |
| recapture | `recapture`: the applicant may start again (`can_start: true`); the case then points to the new session |
| reject, live_call, pending review | `call` |

### POST /api/auth/login

```json
{"username": "admin", "password": "..."}
```

The username is lower-cased before lookup.

**Response 200** (and `Set-Cookie: veridion_token=...; HttpOnly; Max-Age=43200; Path=/; SameSite=lax`):

```json
{"username": "admin", "role": "admin", "case": null}
```

For an applicant, `case` is the applicant case view:

```json
{"username": "kyc-priya-8494", "role": "applicant",
 "case": {"id": "K-1001", "applicant_name": "Priya Sharma", "phone": "+91 90000 00001", "product": "Savings account",
          "status": "invited", "outcome": null, "title": "Ready to start",
          "message": "Your bank has set up your video KYC. It takes about five minutes.", "can_start": true}}
```

**Errors**

| Status | Detail |
|---|---|
| `400` | `"Enter your username and password"` |
| `401` | `"That username and password do not match"` (also for deactivated logins) |
| `429` | `"Too many failed attempts. Wait a few minutes and try again."` |

### POST /api/auth/logout

Deletes the token (cookie or Bearer) and clears the cookie. Response: `{"ok": true}`.

### GET /api/auth/me

Same shape as the login response. `401` if not signed in.

### GET /api/me/case

Applicant only. Returns the case view shown above. Example after a submit that was routed to re-capture:

```json
{"id": "K-1001", "applicant_name": "Priya Sharma", "phone": "+91 90000 00001", "product": "Savings account",
 "status": "submitted", "outcome": "recapture", "title": "Please try the live check again",
 "message": "We could not see your face clearly enough. Face a window or a lamp and try once more.", "can_start": true}
```

`404 {"detail": "No KYC case is linked to this login"}` if the case is missing.

### POST /api/admin/applicants

Admin only. Creates a case and an applicant login.

**Request:** `{"name": "Priya Sharma", "phone": "+91 90000 00001", "product": "Savings account"}`

- `name` is required, at most 120 characters (`422` otherwise).
- `phone` is optional; characters other than digits, `+` and spaces are dropped, and it is cut to 20.
- `product` is optional and defaults to "Savings account".

**Response.** The password appears **only here**; it is not stored in clear.

```json
{"case": {"id": "K-1001", "applicant_name": "Priya Sharma", "phone": "+91 90000 00001", "product": "Savings account",
          "username": "kyc-priya-8494", "active": true, "status": "invited", "created_by": "admin",
          "created_at": "2026-11-28T00:49:21+05:30", "last_login_at": null, "session_id": null, "session": null},
 "username": "kyc-priya-8494", "password": "<12 characters, shown once>"}
```

The username is `kyc-<first name, ASCII, up to 12 letters>-<4 digits>`.

### GET /api/admin/applicants

Admin only. The admin page polls this every 10 s.

```json
{"items": [{"id": "K-1001", "applicant_name": "Priya Sharma", "...": "...", "status": "submitted",
            "session_id": "A-5060",
            "session": {"id": "A-5060", "status": "rejected", "recommendation": "recapture", "score": 0.081,
                        "submitted_at": "2026-11-28T00:49:21+05:30", "decision": "reject", "reviewer": "R. Iyer"}}],
 "counts": {"invited": 0, "in_progress": 0, "submitted": 1, "deactivated": 0, "total": 1}}
```

The `session` object in this example is assembled from the same capture run rather than copied as one response; `counts` puts a deactivated case under `deactivated` only.

### POST /api/admin/applicants/{case_id}/reset-password

Admin only. Sets a new random password, signs the applicant out everywhere (deletes their tokens) and returns:

```json
{"case_id": "K-1001", "username": "kyc-priya-8494", "password": "<new password, shown once>"}
```

`404` for an unknown case or a case without a login; `409 {"detail": "This login is deactivated"}`.

### DELETE /api/admin/applicants/{case_id}

Admin only. Deactivates the applicant login and deletes its tokens:

```json
{"case_id": "K-1001", "username": "kyc-priya-8494", "active": false}
```

There is no endpoint to re-activate a login or to delete a case.

---

## GET /api/health

Public: `main.py` `health()`. The LLM status is cached for 30 s (`explainer.llm_status`).

- `face_model` reports whether the YuNet file exists.
- `ocr` reports whether `rapidocr_onnxruntime` is importable.
- MiniFASNet presence is **not** reported here.

```json
{
  "ok": true,
  "llm": {"available": false, "model": null},
  "face_model": true,
  "ocr": true,
  "model": {
    "name": "XGBoost gradient-boosted trees + isotonic calibration",
    "trained": true,
    "trained_in_s": 0.64,
    "training_data": "synthetic, hand-specified per-class distributions (see risk.py)",
    "note": "Trained on synthetic data only; probabilities reflect analyst priors, not measured fraud rates. No accuracy is claimed."
  },
  "startup_s": 1.61
}
```

---

## POST /api/sessions/start

**Applicant only:** `main.py` `start_session()`.

- It is refused with `409 {"detail": "Your video KYC is already submitted"}` unless the case is `invited` or `in_progress`, or the last outcome was `recapture`.
- It creates a session row with status `started` and sets the case to `in_progress`, pointing at the new session.
- An admin calling it gets `403 "This needs an applicant login"`.

- **Query:** `language=en|hi|ta`. It is optional; an invalid or missing value gets a random language.
- **Challenge** (`orchestrator.make_challenge`):
  - 8 flashes, with no colour twice in a row and each lasting 200–350 ms;
  - 3 digits;
  - head direction `left` or `right`.

```http
POST /api/sessions/start?language=ta
```

```json
{
  "session_id": "A-2801",
  "challenge": {
    "flash": [
      {"color": [255, 0, 0], "ms": 262}, {"color": [0, 255, 0], "ms": 312},
      {"color": [0, 255, 255], "ms": 349}, {"color": [255, 0, 0], "ms": 210},
      {"color": [255, 255, 0], "ms": 259}, {"color": [0, 255, 255], "ms": 243},
      {"color": [255, 0, 255], "ms": 230}, {"color": [0, 0, 255], "ms": 334}
    ],
    "digits": [7, 3, 3],
    "language": "ta",
    "digit_words": ["ஏழு", "மூன்று", "மூன்று"],
    "head": "right"
  }
}
```

---

## POST /api/sessions/{sid}/submit

**Applicant only:** `main.py` `submit()`. This runs `orchestrator.run_session` synchronously. With OCR on CPU, expect roughly 0.5–1.5 s or more.

**Behaviour**

- `sid` must be the session currently linked to the applicant's case.
- After the run, the case status becomes `submitted`.
- `device.ip`, when null, is filled from the client socket address. `X-Forwarded-For` is used **only** when `VERIDION_TRUST_PROXY=1` (set it only behind your own reverse proxy). Loopback and unspecified addresses become `null`.
- The `_sim` key is always stripped from client input.

**Errors**

| Status | When |
|---|---|
| `403` | `{"detail": "This session does not belong to your KYC case"}` |
| `404` | `{"detail": "Session not found"}` |
| `409` | `{"detail": "Session already submitted"}` |
| `413` | body over 25 MB |

**Request** (shape from `docs/CONTRACT.md`, as sent by `frontend/src/pages/Applicant.jsx` and `LiveCheck.jsx`)

```json
{
  "applicant": {"name": "Priya Sharma", "dob": "14/03/1992", "aadhaar": "951376259973", "pan": "ABCPS1234K",
                "phone": "9000000001", "address": "12 Lake View Road, Adyar, Chennai 600020",
                "product": "Savings account", "language": "en"},
  "behaviour": {"started_at": 1764300000000, "submitted_at": 1764300190000,
                "fields": {"name": {"keys": 13, "pastes": 0, "backspaces": 1, "focus_ms": 5300,
                                    "first_input_ms": 1764300004000, "last_input_ms": 1764300009000,
                                    "intervals": [182, 143, 201, "..."]}}},
  "device": {"track_label": "FaceTime HD Camera", "devices": ["FaceTime HD Camera"],
             "settings": {"width": 1280, "height": 720, "frameRate": 30}, "has_capabilities": true,
             "frame_intervals": [33.1, 33.4, "..."], "user_agent": "...", "platform": "macOS",
             "screen": "1512x982", "timezone": "Asia/Kolkata", "language": "en-IN", "cores": 8,
             "webdriver": false, "fingerprint": "sha256hex", "ip": null},
  "geo": {"lat": 13.04, "lon": 80.23, "accuracy": 30},
  "flash": {"schedule": [{"t0": 5123.4, "t1": 5385.6, "color": [255, 0, 0]}, "..."],
            "samples": [{"t": 4630.2, "r": 141.2, "g": 102.9, "b": 88.4}, "..."]},
  "frames": {"neutral": ["data:image/jpeg;base64,...", "x4"],
             "turn": ["data:image/jpeg;base64,...", "x6"],
             "speak": ["data:image/jpeg;base64,...", "x6"]},
  "document": {"type": "aadhaar", "image": "data:image/jpeg;base64,..." , "sample": null}
}
```

**Field notes**

- `flash.samples` hold the mean RGB of the central face region per video frame, on the **same `performance.now()` clock** as `flash.schedule`.
- `document.sample` may be `genuine|tampered|ai_generated|copy_move` instead of an image. The server then renders that specimen for the sample person whose name matches the typed name, or otherwise the first sample person.
- **Missing parts:**
  - with no frames, the 4 liveness features are treated as missing (filled with 0.2) and capture quality is 0, so the policy routes to `recapture`;
  - with no document, the document features are missing.

**Response:** only the applicant-safe outcome. Scores, signals and the explanation stay with the bank and are read by admins through `GET /api/sessions/{sid}`.

```json
{"id": "A-5060", "outcome": "recapture",
 "case": {"id": "K-1001", "applicant_name": "Priya Sharma", "phone": "+91 90000 00001", "product": "Savings account",
          "status": "submitted", "outcome": "recapture", "title": "Please try the live check again",
          "message": "We could not see your face clearly enough. Face a window or a lamp and try once more.", "can_start": true}}
```

That example submitted only `{"applicant": {"name": "Priya Sharma"}}`: with no frames, capture quality is 0 and the policy routes to re-capture.

---

## GET /api/sessions/{sid}

**Admin only:** `main.py` `get_session()`. `404 {"detail": "Session not found"}` if the session is unknown.

- `cluster` is recomputed from the link graph on every read.
- For a session that was started but not submitted, the response has the same keys with empty values, plus `challenge`.

Example: the `genuine` red-team scenario, shortened.

```json
{
  "id": "A-6601",
  "created_at": "2026-11-28T00:38:48+05:30",
  "status": "approved",
  "applicant": {"name": "Priya Sharma", "dob": "14/03/1992", "aadhaar": "XXXX XXXX 9973", "pan": "MUFPS7605E",
                "phone": "+91 9982718138", "address": "12 Lake View Road, Adyar, Chennai 600020",
                "product": "Savings account", "language": "hi"},
  "scenario": "genuine",
  "recommendation": {"decision": "approve", "score": 0.012, "interval": [0.0, 0.02], "confidence": 0.75,
                     "reason": "Risk 0.01 is low and capture quality 0.86 is good; auto-approved, queued for fast-track concurrent audit.",
                     "rule": "R2", "label": "Approve", "auto": true, "fast_track_audit": true},
  "signals": [
    {"id": "S1", "agent": "behaviour", "name": "Form behaviour", "score": 0.03, "confidence": 0.85,
     "summary": "Form typed by hand at a human pace",
     "details": [{"k": "Pasted fields", "v": "none (typed by hand)", "level": "ok"},
                 {"k": "Time to complete", "v": "3.6 min", "level": "ok"},
                 {"k": "Keystroke rhythm", "v": "human-like variation (CV 0.43)", "level": "ok"},
                 {"k": "Corrections", "v": "7 backspaces in 105 keystrokes", "level": "ok"}],
     "method": "Rule-based keystroke telemetry: paste events in identity fields, completion time, inter-key interval coefficient of variation, correction count",
     "simulated": false, "features": {"behaviour": 0.03},
     "evidence": {"total_s": 217.3, "pasted": [], "keys": 105, "backspaces": 7}},
    {"id": "S2", "agent": "camera", "name": "Camera provenance", "score": 0.05, "confidence": 0.95,
     "summary": "Physical camera 'Front Camera' with normal frame timing", "simulated": true, "...": "..."},
    {"id": "S3", "agent": "flash", "name": "Flash-response timing", "score": 0.08, "confidence": 0.856,
     "summary": "Skin follows the screen flashes after 117 ms with 4 ms jitter, as a live camera does",
     "evidence": {"lag_ms": 116.8, "jitter_ms": 4.4, "amplitude": 0.914, "consistent_transitions": [7, 7],
                  "null_p95": 0.508, "schedule": ["..."], "response": ["..."], "correlation": ["..."]},
     "...": "..."},
    "... S4 deepfake, S5 replay, S6 challenge, S7 document, S8 device, S9 links"
  ],
  "contributions": [{"feature": "doc_tamper", "label": "Document tampering", "value": -0.1376, "input": 0.071,
                     "shap_logodds": -1.1245}, "..."],
  "features": {"behaviour": 0.03, "camera": 0.05, "flash": 0.08, "...": "..."},
  "missing_features": 0,
  "base_rate": 0.481,
  "capture": {"quality": 0.86, "brightness": 132.0, "face_rate": 1.0, "blur": 160.0, "frames": 0,
              "simulated": true, "notes": ["Capture quality is good"]},
  "timeline": [{"t": "00:38:48", "agent": "behaviour", "name": "Form behaviour",
                "what": "Form typed by hand at a human pace", "confidence": 0.85, "level": "ok"}, "...",
               {"t": "00:38:49", "agent": "policy", "name": "Routing policy", "what": "Approve (rule R2): Risk 0.01 is low ...",
                "confidence": 0.75, "level": "ok"}],
  "explanation": {"text": "Estimated identity risk is 0.01 (interval 0.00-0.02); no feature pushed it materially above the baseline. No agent raised a strong flag; the highest was randomised challenge [S6] at 0.09. Supporting this, camera provenance [S2] and document forensics [S7] looked normal. Signals [S2], [S3], [S4], [S5] and [S6] were computed on simulated demo telemetry, not a live capture.",
                  "source": "template", "counterfactual": "If document tampering [S7] had looked fraud-like, estimated risk would rise from 0.01 to 0.98.",
                  "fallback_reason": "LLM not running"},
  "frames": {"id_face": "data:image/jpeg;base64,...", "selfie": null, "challenge": null},
  "cluster": null,
  "decision": null,
  "due_at": "2026-11-28T04:38:48+05:30",
  "evidence_hashes": [{"item": "ID document image", "sha256": "2b50511fa8f0eee55e04f2003252a573f3e0f9d5f7b8c75cf8a8f28abd2b5216"}],
  "models": [{"agent": "behaviour", "name": "Form behaviour", "method": "...", "simulated": false}, "...",
             {"agent": "risk", "name": "Risk fusion", "method": "XGBoost ...; synthetic, ...", "simulated": false}],
  "challenge": {"flash": ["..."], "digits": [8, 4, 1], "language": "hi", "digit_words": ["आठ", "चार", "एक"], "head": "right"}
}
```

**Field reference**

| Field | Meaning |
|---|---|
| `status` | `approved` (auto-approved or reviewer-approved), `pending` (awaiting reviewer), `rejected`, `recapture`, `live_call`, `started` (not submitted) |
| `recommendation.rule` | `R1`, `R2`, `R3`, `R4`, `HARD` or `HOLD` (`policy.py`) |
| `contributions[].value` | TreeSHAP contribution in probability points; together they sum to `score − base_rate`. At most 8 are kept, each with `abs(value) ≥ 0.005`. |
| `explanation.source` | `"template"`, or the Ollama model name, for example `"gemma3:4b"` |
| `due_at` | `created_at` + SLA: reject 30 min, live_call 45, recapture 90, approve 240 |
| `evidence_hashes` | SHA-256 of every submitted frame and the document image (raw frames are not stored) |

---

## POST /api/sessions/{sid}/decision

**Admin only:** `main.py` `decide()`. This records a reviewer decision and returns the updated session view.

**Request**

```json
{"decision": "approve", "reviewer": "R. Iyer", "note": "ok"}
```

- `decision` is one of `approve | reject | recapture | live_call`.
- `reviewer` is a display name. It defaults to the admin's username; the frontend currently always sends `R. Iyer` (`frontend/src/api.js`). The signed-in admin's username is recorded separately as `login`.

**Response:** the session view with `status` updated (`approve` → `approved`, `reject` → `rejected`, and so on) and:

```json
"decision": {"decision": "reject", "reviewer": "R. Iyer", "login": "admin", "at": "2026-11-28T00:49:21+05:30", "note": "", "signed": true}
```

**Errors**

| Status | When |
|---|---|
| `404` | `"Session not found or not yet submitted"` |
| `422` | `"decision must be approve, reject, recapture or live_call"` |

`signed: true` is a flag only: there is no cryptographic signature.

---

## GET /api/sessions/{sid}/report.pdf

**Admin only:** `main.py` `report()`, built by `report.build_pdf`. It returns `application/pdf` with `Content-Disposition: inline; filename="veridion-{sid}.pdf"`; the sample was about 8 KB.

The A4 report covers:

- the recommendation box: decision, risk, interval, confidence, reason;
- the applicant;
- the signals and contributions;
- the explanation;
- the evidence hashes;
- the methods used.

If the session is unknown or not submitted, the response is `404`.

---

## GET /api/queue

**Admin only:** `main.py` `queue()`.

- **Query:** `filter=all|reject|live_call|recapture`, default `all`.
- **Items:** only sessions with `status == "pending"`, sorted by `due_minutes` ascending.
- **`stats.auto_approved_today`:** sessions that were auto-approved today (IST) with no reviewer decision.
- **`top_cluster`:** the highest-risk cluster in the link graph.

```json
{
  "stats": {"pending": 25, "reject": 14, "live_call": 6, "recapture": 5, "auto_approved_today": 1},
  "items": [
    {"id": "A-1733", "name": "Kamala Prabhakar", "product": "Postpaid SIM", "score": 0.846,
     "top_signal": "Device and network risk: device seen in 5 applications", "top_agent": "device",
     "recommendation": "reject", "due_minutes": 25, "status": "pending",
     "created_at": "2026-11-27T20:48:24+05:30", "scenario": null},
    "..."
  ],
  "top_cluster": {"id": "C-7", "size": 12, "risk": 0.838,
                  "links": [{"kind": "device", "label": "Device D-77", "count": 12},
                            {"kind": "ip", "label": "IP 49.36.112.0/24", "count": 5},
                            {"kind": "photo", "label": "ID photo 04a2d4", "count": 5}, "..."],
                  "members": ["A-1733", "A-3163", "..."], "opened": 3}
}
```

`due_minutes` may be negative, which means overdue, or `null`.

---

## GET /api/graph

**Admin only:** `main.py` `graph()`, built by `links.graph_payload()`. The graph is recomputed on every call.

- Node coordinates are laid out for an 820×600 canvas: clusters in the top 470 px, unclustered applications in a band below.
- Node `kind` is one of `app | device | ip | phone | photo`.

```json
{
  "nodes": [
    {"id": "A-9699", "x": 24.0, "y": 500, "cluster": null, "kind": "app", "label": "A-9699",
     "status": "approved", "risk": 0.012, "name": "Eshana Hora"},
    {"id": "device:D-77", "x": 215.9, "y": 104.4, "cluster": "C-7", "kind": "device", "label": "Device D-77",
     "status": null, "risk": null, "name": null, "count": 12},
    "..."
  ],
  "edges": [{"source": "A-8676", "target": "device:D-77", "kind": "device"},
            {"source": "A-8676", "target": "photo:04a2d4aa0909170f", "kind": "photo"}, "..."],
  "clusters": [
    {"id": "C-7", "size": 12, "risk": 0.838, "links": ["..."], "members": ["..."], "opened": 3},
    {"id": "C-2", "size": 3, "risk": 0.589,
     "links": [{"kind": "device", "label": "Device 15d0ba", "count": 3}, {"kind": "photo", "label": "ID photo 9a3c5e", "count": 3}],
     "members": ["A-3589", "A-4481", "A-5155"], "opened": 0},
    {"id": "C-1", "size": 4, "risk": 0.379,
     "links": [{"kind": "ip", "label": "IP 157.48.201.0/24", "count": 4}, {"kind": "phone", "label": "Phone +91 70XXX X8804", "count": 4}],
     "members": ["..."], "opened": 1}
  ]
}
```

In the capture there were 88 nodes, 38 edges and 3 clusters, after the seed plus one run of each scenario.

---

## GET /api/scenarios

**Admin only:** `main.py` `scenarios()`.

```json
[
  {"name": "genuine", "label": "Genuine applicant", "description": "Real person, physical camera, genuine specimen ID, typed by hand on an Indian mobile network."},
  {"name": "low_light", "label": "Genuine, poor light", "description": "Same genuine applicant in a dark room: ..."},
  {"name": "replay", "label": "Screen replay", "description": "A recorded video of the applicant held up to the camera: flashes produce no skin response."},
  {"name": "injection_swap", "label": "Injected face-swap", "description": "Live face-swap piped through OBS Virtual Camera from a VPN, form fields pasted in 20 seconds."},
  {"name": "tampered_doc", "label": "Tampered ID", "description": "Genuine person, but the ID's name and date of birth were edited."},
  {"name": "ai_generated_doc", "label": "AI-generated ID", "description": "A fully synthetic ID image (generator artefacts, no camera EXIF)."},
  {"name": "ring_member", "label": "Mule-ring member", "description": "New name on device D-77, IP block 49.36.112.x and the ring's reused ID photo: joins cluster C-7."}
]
```

## POST /api/scenarios/{name}/run

**Admin only:** `main.py` `run_scenario()`, `scenarios.run_scenario`. Scenario sessions are not linked to any KYC case.

- It builds a synthetic submission with a random seed, creates a new session, runs the real orchestrator and returns the **session result**, the same shape as `GET /api/sessions/{sid}` with `scenario` set.
- An unknown name returns `404 {"detail": "Unknown scenario 'x'"}`.
- Each run adds a row to the DB. Runs other than `ring_member` use fresh random device and IP values, so they do not link to each other.

---

## GET /api/samples

**Any login:** `main.py` `samples()`. This lists the 4 specimen variants, all rendered for sample person 0.

```json
[
  {"id": "genuine", "label": "Genuine specimen",
   "person": {"name": "Priya Sharma", "dob": "14/03/1992", "gender": "Female",
              "address": "12 Lake View Road, Adyar, Chennai 600020", "aadhaar": "951376259973", "photo_seed": 11},
   "url": "/api/samples/genuine.jpg"},
  {"id": "tampered", "label": "Tampered specimen (edited name and DOB)", "person": {"...": "..."}, "url": "/api/samples/tampered.jpg"},
  {"id": "ai_generated", "label": "AI-generated specimen", "person": {"...": "..."}, "url": "/api/samples/ai_generated.jpg"},
  {"id": "copy_move", "label": "Copy-move forged specimen", "person": {"...": "..."}, "url": "/api/samples/copy_move.jpg"}
]
```

The Aadhaar numbers are fictional but Verhoeff-valid. Despite its label, the `tampered` variant actually edits the name and the number (`specimens.py:269-281`).

## GET /api/samples/{variant}.jpg

**Any login:** `main.py` `sample_image()`. It returns `image/jpeg`; the image is cached in memory per variant. An unknown variant returns `404 {"detail": "Unknown sample"}`.

## POST /api/samples/custom

**Any login:** `main.py` `custom_sample()`. This is a demo helper: it makes a **genuine SPECIMEN card** carrying the applicant's typed details and their own webcam face, so that a real person can pass the ID-vs-selfie face match in a live demo.

- The largest YuNet face is cropped at about 1.9× width and 2.5× height around the face.
- If the typed Aadhaar is not 12 digits or fails Verhoeff, a valid fictional number is generated from a CRC of the name.
- Nothing is stored server-side by this call.

**Request**

```json
{"name": "Priya Sharma", "dob": "14/03/1992", "aadhaar": "951376259973", "gender": "Female",
 "address": "12 Lake View Road, Adyar, Chennai 600020", "photo": "data:image/jpeg;base64,..."}
```

- **Required:** `name`, `dob` (`DD/MM/YYYY`) and `photo` (an image data URL).
- **Optional:** `aadhaar`, `gender` (default "Not stated") and `address` (default "Address not given"). The frontend sends all typed form values.

**Response**

```json
{"image": "data:image/jpeg;base64,...",
 "person": {"name": "Priya Sharma", "dob": "14/03/1992", "aadhaar": "951376259973",
            "address": "12 Lake View Road, Adyar, Chennai 600020"}}
```

**Errors**

| Status | Detail |
|---|---|
| `400` | `"Enter your name and date of birth (DD/MM/YYYY) first"` |
| `400` | `"No photo received from the camera"` |
| `422` | `"No face found in the photo. Face the camera in good light and try again."` |

## POST /api/me/read-id

**Any login:** `main.py` `read_id()`. Reads the details printed on an ID image so the applicant only has to confirm them (the Confirm step of the applicant flow calls it).

- The image is decoded, downscaled to at most 1400 px wide, OCR'd with RapidOCR and parsed with the document agent's `_parse_fields`.
- **The full Aadhaar number is never returned**, only the last 4 digits and whether the 12 digits pass the Verhoeff checksum.
- **The image is not stored.** The full forensics run later, on submit.

**Request**

```json
{"image": "data:image/jpeg;base64,..."}
```

**Response**, captured on 2026-11-28 for the genuine specimen card (`/api/samples/genuine.jpg`). Note that OCR dropped some spaces in the address; the applicant corrects that on the Confirm step.

```json
{"name": "Priya Sharma", "dob": "14/03/1992", "gender": "Female",
 "address": "12LakeViewRoad,Adyar, Chennai600020", "pan": null,
 "aadhaar_last4": "9973", "aadhaar_valid": true,
 "found": ["name", "dob", "gender", "address", "aadhaar"], "quality": "good"}
```

| Field | Meaning |
|---|---|
| `aadhaar_last4`, `aadhaar_valid` | `null` unless exactly 12 digits were read |
| `found` | which of `name`, `dob`, `gender`, `address`, `aadhaar` were read |
| `quality` | `good` (≥ 3 fields found), `partial` (1–2), `unreadable` (none) |

**Errors:** `400 {"detail": "No readable image received"}`; `401` if not signed in.

---

## GET /api/datasets

**Admin only:** `main.py` `datasets_list()`, `datasets.list_datasets()`. This lists the Dataset Lab registry and what is on disk under `VERIDION_DATA` (default `data/datasets/`).

```json
[
  {"id": "replay_axon", "title": "Axon Labs replay attacks", "tests": "Screen-replay detection",
   "detector": "MiniFASNet-V2 spoof model (replay agent)",
   "source": "Kaggle axondata/liveness-detection-real-and-display-attacks-5k + AxonData Selfie-ID selfies as extra genuine faces",
   "licence": "CC BY-NC 4.0 (public sample of a paid set)",
   "url": "https://www.kaggle.com/datasets/axondata/liveness-detection-real-and-display-attacks-5k",
   "unit": "image", "genuine_label": "Real selfie", "attack_label": "Screen replay",
   "note": "Replay frames come from 5 videos, so attack frames are correlated: indicative, not a benchmark.",
   "available": true, "counts": {"genuine": 125, "attack": 30}},
  {"id": "selfie_id", "...": "...", "unit": "pair", "available": true, "counts": {"genuine": 150, "attack": 156}},
  {"id": "lfw", "...": "...", "unit": "pair", "available": true, "counts": {"genuine": 3000, "attack": 3000}},
  {"id": "sidtd", "...": "...", "unit": "document", "available": true, "counts": {"genuine": 1000, "attack": 1222}},
  {"id": "aadhaar_synth", "...": "...", "unit": "document", "available": true, "counts": {"genuine": 500, "attack": 500}},
  {"id": "wilddeepfake", "...": "...", "unit": "image", "available": true, "counts": {"genuine": 6591, "attack": 1818}}
]
```

## POST /api/datasets/{ds}/run

**Admin only:** `main.py` `datasets_run()`, `datasets.run`.

**Request:** `{"n": 24, "seed": 1}`, both optional.

- `n` is clamped to 4–60 (default 24); half the items are genuine and half attack.
- With no `seed`, a random one is used and returned.

**Response:** metrics plus per-item verdicts, each with base64 thumbnails.

```json
{
  "dataset": {"id": "lfw", "title": "Labeled Faces in the Wild", "...": "...", "available": true,
              "counts": {"genuine": 3000, "attack": 3000}},
  "seed": 1,
  "elapsed_s": 0.09,
  "threshold_label": "match if similarity ≥ 0.363 (SFace)",
  "metrics": {"n": 4, "attacks": 2, "genuine": 2, "accuracy": 1.0, "catch_rate": 1.0, "false_flag_rate": 0.0, "auc": 1.0},
  "items": [
    {"id": "lfw-0", "truth": "attack", "truth_label": "Different person", "verdict": "flag",
     "verdict_label": "No match", "score": 1.0, "score_label": "similarity 0.09 (match ≥ 0.363)", "correct": true,
     "thumbs": ["data:image/jpeg;base64,...", "data:image/jpeg;base64,..."], "summary": "Different people",
     "details": [{"k": "Cosine similarity", "v": "0.088", "level": "bad"}]},
    "..."
  ]
}
```

**Thresholds** (`threshold_label`)

| Unit | Rule |
|---|---|
| pair | match if SFace cosine ≥ 0.363 |
| document | flag if `doc_tamper` ≥ 0.50 |
| image | flag if risk ≥ 0.50 |

**Metrics**

| Metric | Definition |
|---|---|
| `catch_rate` | share of attack items that were flagged |
| `false_flag_rate` | share of genuine items that were flagged |
| `auc` | Mann-Whitney AUC of the item scores |

Items that fail to load are skipped, so `n` can be below the request.

**Errors**

| Status | Detail |
|---|---|
| `404` | `"Unknown dataset"` |
| `409` | `"Dataset not downloaded on this machine"` |

## POST /api/datasets/run-all

**Admin only:** `main.py` `datasets_run_all()`, `datasets.run_all`.

- **Request:** `{"n": 16}`, optional (default 16).
- It runs every available dataset with seed 7 and returns metrics only. Missing datasets are skipped.

```json
{"results": [{"dataset": {"id": "replay_axon", "...": "..."}, "metrics": {"n": 16, "accuracy": 0.938, "...": "..."}, "elapsed_s": 2.1}, "..."]}
```

The numbers in the run-all example are illustrative of the shape only; see `EVALUATION.md` for results.

---

## SPA fallback

Public: `main.py` `spa()`. This applies only if `frontend/dist` exists:

- `GET /{path}` serves the file from `dist` when it exists;
- any other path serves `index.html`, for client-side routes such as `/review/A-1234`;
- paths under `api/` that match no route return 404.
