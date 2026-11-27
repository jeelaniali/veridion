"""SQLite persistence (stdlib only). One connection per call, so it is safe under uvicorn threads.

Path: env VERIDION_DB, else backend/data/veridion.db (created automatically).
JSON columns (applicant, result, decision, challenge) are stored as text.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = BACKEND_DIR / "data" / "veridion.db"
JSON_COLS = ("applicant", "result", "decision", "challenge")
COLS = ("id", "created_at", "status", "name", "product", "phone", "ip", "device_fp", "photo_hash",
        "aadhaar_last4", "scenario", "applicant", "result", "decision", "challenge")

_write_lock = threading.Lock()


def db_path() -> Path:
    p = Path(os.environ.get("VERIDION_DB") or DEFAULT_DB)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


@contextmanager
def connect():
    con = sqlite3.connect(str(db_path()), timeout=30)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db() -> None:
    with _write_lock, connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'started',
            name TEXT, product TEXT, phone TEXT, ip TEXT, device_fp TEXT, photo_hash TEXT,
            aadhaar_last4 TEXT, scenario TEXT, applicant TEXT, result TEXT, decision TEXT, challenge TEXT)""")
        con.execute("CREATE INDEX IF NOT EXISTS ix_sessions_device ON sessions(device_fp)")
        con.execute("CREATE INDEX IF NOT EXISTS ix_sessions_created ON sessions(created_at)")
        con.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
        # Logins (admin + applicant), KYC cases created by an admin, and bearer/cookie tokens.
        con.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'applicant')), created_at TEXT NOT NULL,
            case_id TEXT, active INTEGER NOT NULL DEFAULT 1)""")
        con.execute("""CREATE TABLE IF NOT EXISTS cases (
            id TEXT PRIMARY KEY, applicant_name TEXT NOT NULL, phone TEXT, product TEXT, created_by TEXT,
            created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'invited'
                CHECK (status IN ('invited', 'in_progress', 'submitted')),
            session_id TEXT, last_login_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS auth_tokens (
            token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at INTEGER NOT NULL)""")
        con.execute("CREATE INDEX IF NOT EXISTS ix_tokens_user ON auth_tokens(user_id)")


def _enc(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if k not in COLS:
            continue
        out[k] = json.dumps(v, ensure_ascii=False) if k in JSON_COLS and v is not None else v
    return out


def _dec(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS:
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (TypeError, ValueError):
                d[k] = None
    return d


def insert_session(row: dict) -> None:
    enc = _enc(row)
    keys = ",".join(enc)
    qs = ",".join("?" for _ in enc)
    with _write_lock, connect() as con:
        con.execute(f"INSERT OR REPLACE INTO sessions ({keys}) VALUES ({qs})", list(enc.values()))


def insert_many(rows: list[dict]) -> None:
    with _write_lock, connect() as con:
        for row in rows:
            enc = _enc(row)
            con.execute(f"INSERT OR REPLACE INTO sessions ({','.join(enc)}) VALUES ({','.join('?' for _ in enc)})",
                        list(enc.values()))


def update_session(sid: str, **fields) -> None:
    enc = _enc(fields)
    if not enc:
        return
    sets = ",".join(f"{k}=?" for k in enc)
    with _write_lock, connect() as con:
        con.execute(f"UPDATE sessions SET {sets} WHERE id=?", [*enc.values(), sid])


def get_session(sid: str) -> dict | None:
    with connect() as con:
        return _dec(con.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())


def exists(sid: str) -> bool:
    with connect() as con:
        return con.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone() is not None


def list_sessions(include_started: bool = False) -> list[dict]:
    q = "SELECT * FROM sessions" + ("" if include_started else " WHERE status != 'started'") + " ORDER BY created_at"
    with connect() as con:
        return [_dec(r) for r in con.execute(q).fetchall()]


def count_sessions() -> int:
    with connect() as con:
        return con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]


def by_device(fp: str, exclude_id: str | None = None) -> list[dict]:
    """Earlier applications that used this device fingerprint (light columns only)."""
    if not fp:
        return []
    with connect() as con:
        rows = con.execute(
            "SELECT id, created_at, status, ip, name FROM sessions WHERE device_fp=? AND status != 'started' AND id != ?",
            (fp, exclude_id or "")).fetchall()
    return [dict(r) for r in rows]


def get_meta(k: str, default=None):
    with connect() as con:
        r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return json.loads(r[0]) if r else default


def set_meta(k: str, v) -> None:
    with _write_lock, connect() as con:
        con.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, json.dumps(v)))


# ------------------------------------------------------------------ users, cases, tokens
def _row(r: sqlite3.Row | None) -> dict | None:
    return dict(r) if r is not None else None


def get_user(username: str) -> dict | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone())


def get_user_by_id(uid: int) -> dict | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())


def get_user_by_case(case_id: str) -> dict | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM users WHERE case_id=? AND role='applicant'", (case_id,)).fetchone())


def insert_user(username: str, password_hash: str, role: str, created_at: str, case_id: str | None = None) -> int:
    with _write_lock, connect() as con:
        cur = con.execute("INSERT INTO users (username, password_hash, role, created_at, case_id) VALUES (?,?,?,?,?)",
                          (username, password_hash, role, created_at, case_id))
        return int(cur.lastrowid)


def update_user(uid: int, **fields) -> None:
    allowed = {k: v for k, v in fields.items() if k in ("password_hash", "active")}
    if not allowed:
        return
    with _write_lock, connect() as con:
        con.execute(f"UPDATE users SET {','.join(f'{k}=?' for k in allowed)} WHERE id=?", [*allowed.values(), uid])


def next_case_id() -> str:
    with connect() as con:
        r = con.execute("SELECT MAX(CAST(SUBSTR(id, 3) AS INTEGER)) FROM cases WHERE id LIKE 'K-%'").fetchone()
    return f"K-{max(int(r[0] or 0), 1000) + 1}"


def insert_case(case: dict) -> None:
    keys = ("id", "applicant_name", "phone", "product", "created_by", "created_at", "status")
    with _write_lock, connect() as con:
        con.execute(f"INSERT INTO cases ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})",
                    [case.get(k) for k in keys])


def get_case(case_id: str) -> dict | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone())


def update_case(case_id: str, **fields) -> None:
    allowed = {k: v for k, v in fields.items() if k in ("status", "session_id", "last_login_at")}
    if not allowed:
        return
    with _write_lock, connect() as con:
        con.execute(f"UPDATE cases SET {','.join(f'{k}=?' for k in allowed)} WHERE id=?", [*allowed.values(), case_id])


def list_cases() -> list[dict]:
    """Cases newest first, joined with the applicant login (username, active)."""
    with connect() as con:
        rows = con.execute("""SELECT c.*, u.username AS username, u.active AS active FROM cases c
                              LEFT JOIN users u ON u.case_id = c.id AND u.role = 'applicant'
                              ORDER BY c.created_at DESC, c.id DESC""").fetchall()
    return [dict(r) for r in rows]


def insert_token(token_hash: str, uid: int, expires_at: int) -> None:
    with _write_lock, connect() as con:
        con.execute("DELETE FROM auth_tokens WHERE expires_at < strftime('%s','now')")
        con.execute("INSERT INTO auth_tokens (token, user_id, expires_at) VALUES (?,?,?)", (token_hash, uid, expires_at))


def user_for_token(token_hash: str, now: int) -> dict | None:
    with connect() as con:
        return _row(con.execute("""SELECT u.* FROM auth_tokens t JOIN users u ON u.id = t.user_id
                                   WHERE t.token=? AND t.expires_at > ? AND u.active = 1""",
                                (token_hash, now)).fetchone())


def delete_token(token_hash: str) -> None:
    with _write_lock, connect() as con:
        con.execute("DELETE FROM auth_tokens WHERE token=?", (token_hash,))


def delete_user_tokens(uid: int) -> None:
    with _write_lock, connect() as con:
        con.execute("DELETE FROM auth_tokens WHERE user_id=?", (uid,))
