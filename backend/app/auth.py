"""Logins for the two portals: admins (bank staff) and KYC applicants.

- Passwords: hashlib.scrypt with a per-user random salt, stored as "scrypt$<salt hex>$<hash hex>".
- Tokens: 32 random bytes (urlsafe), 12 h expiry. Only the SHA-256 of a token is stored. The browser gets
  it as an HttpOnly SameSite=Lax cookie; API clients and tests may send `Authorization: Bearer <token>`.
- The admin account comes from env VERIDION_ADMIN_USER / VERIDION_ADMIN_PASSWORD. Without a password env,
  a random one is generated on first start, printed once and written to <db dir>/admin_password.txt.
- Admins create applicant logins; each applicant login is tied to one KYC case.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, deque

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response

from app import db
from app.util import iso_now

COOKIE = "veridion_token"
TOKEN_TTL_S = 12 * 3600
PW_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"  # no 0/O, 1/l/I
LOGIN_FAIL_LIMIT = 10
LOGIN_FAIL_WINDOW_S = 300
CASE_STATUSES = ("invited", "in_progress", "submitted")

router = APIRouter()


# ------------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        algo, salt_hex, hash_hex = (stored or "").split("$")
        if algo != "scrypt":
            return False
        h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(h.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def random_password(n: int = 12) -> str:
    while True:
        pw = "".join(secrets.choice(PW_ALPHABET) for _ in range(n))
        # at least one lower, upper and digit so it reads as a "real" password
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------ admin bootstrap
def ensure_admin() -> None:
    """Create the admin account if missing. An env password always wins (and resets a changed one)."""
    username = (os.environ.get("VERIDION_ADMIN_USER") or "admin").strip() or "admin"
    env_pw = os.environ.get("VERIDION_ADMIN_PASSWORD")
    user = db.get_user(username)
    if env_pw:
        if user is None:
            db.insert_user(username, hash_password(env_pw), "admin", iso_now())
        elif not verify_password(env_pw, user["password_hash"]) or not user["active"]:
            db.update_user(user["id"], password_hash=hash_password(env_pw), active=1)
        return
    if user is not None:
        return
    pw = random_password(16)
    db.insert_user(username, hash_password(pw), "admin", iso_now())
    path = db.db_path().parent / "admin_password.txt"
    try:
        path.write_text(f"username: {username}\npassword: {pw}\n", encoding="utf-8")
        os.chmod(path, 0o600)
    except OSError:
        pass
    print(f"Veridion admin login created: username '{username}', password '{pw}' (also saved to {path}). "
          "Set VERIDION_ADMIN_PASSWORD to choose your own.", flush=True)


# ------------------------------------------------------------------ login throttle (in memory)
_fails: dict[str, deque] = defaultdict(deque)
_fails_lock = threading.Lock()


def _throttled(username: str) -> bool:
    now = time.monotonic()
    with _fails_lock:
        q = _fails[username]
        while q and now - q[0] > LOGIN_FAIL_WINDOW_S:
            q.popleft()
        return len(q) >= LOGIN_FAIL_LIMIT


def _record_fail(username: str) -> None:
    with _fails_lock:
        _fails[username].append(time.monotonic())


def reset_throttle() -> None:
    with _fails_lock:
        _fails.clear()


# ------------------------------------------------------------------ dependencies
def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(COOKIE)


def current_user(request: Request) -> dict:
    token = _token_from(request)
    user = db.user_for_token(_token_hash(token), int(time.time())) if token else None
    if user is None:
        raise HTTPException(401, "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "This needs a bank staff (admin) login")
    return user


def require_applicant(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "applicant" or not user.get("case_id"):
        raise HTTPException(403, "This needs an applicant login")
    return user


def require_any(user: dict = Depends(current_user)) -> dict:
    return user


# ------------------------------------------------------------------ case views
def _session_outcome(session: dict | None) -> str | None:
    """Applicant-safe outcome: approve | recapture | call (anything a reviewer must look at)."""
    if not session or not session.get("result"):
        return None
    # A reviewer's signed decision wins; otherwise the automatic recommendation applies.
    dec = (session.get("decision") or {}).get("decision")
    if not dec:
        dec = ((session.get("result") or {}).get("recommendation") or {}).get("decision")
    if dec == "approve":
        return "approve"
    if dec == "recapture":
        return "recapture"
    return "call"


def can_start(case: dict) -> bool:
    if case["status"] in ("invited", "in_progress"):
        return True
    sess = db.get_session(case["session_id"]) if case.get("session_id") else None
    return _session_outcome(sess) == "recapture"


_FRIENDLY = {
    "invited": ("Ready to start", "Your bank has set up your video KYC. It takes about five minutes."),
    "in_progress": ("In progress", "You started your video KYC but have not finished it yet."),
    "approve": ("You're verified", "Your video KYC is complete. Your bank will send the next steps to your mobile number."),
    "recapture": ("Please try the live check again",
                  "We could not see your face clearly enough. Face a window or a lamp and try once more."),
    "call": ("Submitted", "Thank you. A bank officer may finish your verification on a short video call, "
                          "usually within one working day. Nothing else is needed from you right now."),
}


def applicant_case_view(case: dict) -> dict:
    """What an applicant may see about their own case: friendly wording only, no risk details."""
    outcome = None
    if case["status"] == "submitted" and case.get("session_id"):
        outcome = _session_outcome(db.get_session(case["session_id"]))
    key = outcome or case["status"]
    title, message = _FRIENDLY.get(key, _FRIENDLY["call"])
    return {"id": case["id"], "applicant_name": case["applicant_name"], "phone": case.get("phone"),
            "product": case.get("product"), "status": case["status"], "outcome": outcome,
            "title": title, "message": message, "can_start": can_start(case)}


def _me(user: dict) -> dict:
    case = None
    if user["role"] == "applicant" and user.get("case_id"):
        c = db.get_case(user["case_id"])
        case = applicant_case_view(c) if c else None
    return {"username": user["username"], "role": user["role"], "case": case}


# ------------------------------------------------------------------ auth endpoints
@router.post("/api/auth/login")
def login(response: Response, request: Request, body: dict = Body(...)):
    username = str(body.get("username") or "").strip().lower()
    password = str(body.get("password") or "")
    if not username or not password:
        raise HTTPException(400, "Enter your username and password")
    if _throttled(username):
        raise HTTPException(429, "Too many failed attempts. Wait a few minutes and try again.")
    user = db.get_user(username)
    if user is None or not user["active"] or not verify_password(password, user["password_hash"]):
        _record_fail(username)
        raise HTTPException(401, "That username and password do not match")
    with _fails_lock:
        _fails.pop(username, None)
    token = secrets.token_urlsafe(32)
    db.insert_token(_token_hash(token), user["id"], int(time.time()) + TOKEN_TTL_S)
    if user["role"] == "applicant" and user.get("case_id"):
        db.update_case(user["case_id"], last_login_at=iso_now())
    response.set_cookie(COOKIE, token, max_age=TOKEN_TTL_S, httponly=True, samesite="lax", path="/",
                        secure=os.environ.get("VERIDION_COOKIE_SECURE") == "1" or request.url.scheme == "https")
    return _me(user)


@router.post("/api/auth/logout")
def logout(request: Request, response: Response):
    token = _token_from(request)
    if token:
        db.delete_token(_token_hash(token))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/api/auth/me")
def me(user: dict = Depends(current_user)):
    return _me(user)


@router.get("/api/me/case")
def my_case(user: dict = Depends(require_applicant)):
    case = db.get_case(user["case_id"])
    if case is None:
        raise HTTPException(404, "No KYC case is linked to this login")
    return applicant_case_view(case)


# ------------------------------------------------------------------ admin endpoints
def _username_for(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    first = (re.findall(r"[a-z]+", ascii_name) or ["user"])[0][:12]
    for _ in range(200):
        u = f"kyc-{first}-{secrets.randbelow(9000) + 1000}"
        if db.get_user(u) is None:
            return u
    return f"kyc-{first}-{secrets.token_hex(4)}"


def _admin_case_view(c: dict) -> dict:
    sess = db.get_session(c["session_id"]) if c.get("session_id") else None
    s_view = None
    if sess:
        rec = (sess.get("result") or {}).get("recommendation") or {}
        dec = sess.get("decision") or None
        s_view = {"id": sess["id"], "status": sess["status"], "recommendation": rec.get("decision"),
                  "score": rec.get("score"), "submitted_at": sess["created_at"] if sess.get("result") else None,
                  "decision": dec.get("decision") if dec else None,
                  "reviewer": dec.get("reviewer") if dec else None}
    return {"id": c["id"], "applicant_name": c["applicant_name"], "phone": c.get("phone"), "product": c.get("product"),
            "username": c.get("username"), "active": bool(c.get("active", 1)), "status": c["status"],
            "created_by": c.get("created_by"), "created_at": c["created_at"], "last_login_at": c.get("last_login_at"),
            "session_id": c.get("session_id"), "session": s_view}


@router.post("/api/admin/applicants")
def create_applicant(body: dict = Body(...), admin: dict = Depends(require_admin)):
    name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()
    if not name or len(name) > 120:
        raise HTTPException(422, "Enter the applicant's name (up to 120 characters)")
    phone = re.sub(r"[^\d+ ]", "", str(body.get("phone") or "")).strip()[:20] or None
    product = str(body.get("product") or "").strip()[:60] or "Savings account"
    for _ in range(5):
        cid = db.next_case_id()
        try:
            db.insert_case({"id": cid, "applicant_name": name, "phone": phone, "product": product,
                            "created_by": admin["username"], "created_at": iso_now(), "status": "invited"})
            break
        except Exception:  # id collision under concurrency: retry with the next id
            continue
    else:
        raise HTTPException(500, "Could not allocate a case id")
    username, password = _username_for(name), random_password(12)
    db.insert_user(username, hash_password(password), "applicant", iso_now(), case_id=cid)
    c = next(x for x in db.list_cases() if x["id"] == cid)
    return {"case": _admin_case_view(c), "username": username, "password": password}


@router.get("/api/admin/applicants")
def list_applicants(admin: dict = Depends(require_admin)):
    cases = [_admin_case_view(c) for c in db.list_cases()]
    counts = {s: 0 for s in CASE_STATUSES}
    counts["deactivated"] = 0
    for c in cases:
        if not c["active"]:
            counts["deactivated"] += 1
        else:
            counts[c["status"]] += 1
    return {"items": cases, "counts": {**counts, "total": len(cases)}}


def _applicant_user(case_id: str) -> dict:
    if db.get_case(case_id) is None:
        raise HTTPException(404, "Unknown case")
    user = db.get_user_by_case(case_id)
    if user is None:
        raise HTTPException(404, "No login is linked to this case")
    return user


@router.post("/api/admin/applicants/{case_id}/reset-password")
def reset_password(case_id: str, admin: dict = Depends(require_admin)):
    user = _applicant_user(case_id)
    if not user["active"]:
        raise HTTPException(409, "This login is deactivated")
    password = random_password(12)
    db.update_user(user["id"], password_hash=hash_password(password))
    db.delete_user_tokens(user["id"])
    return {"case_id": case_id, "username": user["username"], "password": password}


@router.delete("/api/admin/applicants/{case_id}")
def deactivate(case_id: str, admin: dict = Depends(require_admin)):
    user = _applicant_user(case_id)
    db.update_user(user["id"], active=0)
    db.delete_user_tokens(user["id"])
    return {"case_id": case_id, "username": user["username"], "active": False}
