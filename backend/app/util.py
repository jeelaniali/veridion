"""Image / time helpers shared by the backend (data URL <-> OpenCV BGR)."""
from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np

# Fixed offset instead of ZoneInfo: Windows has no tz database without the tzdata package.
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def now_ist() -> datetime:
    return datetime.now(IST)


def iso_now() -> str:
    return now_ist().isoformat(timespec="seconds")


def hms_ist(dt: datetime | None = None) -> str:
    return (dt or now_ist()).astimezone(IST).strftime("%H:%M:%S")


def parse_iso(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt


def data_url_to_bytes(data_url: str | None) -> bytes | None:
    if not data_url or not isinstance(data_url, str):
        return None
    payload = data_url.split(",", 1)[1] if data_url.startswith("data:") and "," in data_url else data_url
    try:
        return base64.b64decode(payload, validate=False)
    except Exception:
        return None


def bytes_to_bgr(raw: bytes | None):
    if not raw:
        return None
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return img


def data_url_to_bgr(data_url: str | None):
    return bytes_to_bgr(data_url_to_bytes(data_url))


def bgr_to_jpeg(img, max_side: int | None = None, quality: int = 85) -> bytes:
    if max_side:
        img = resize_max(img, max_side)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise ValueError("JPEG encode failed")
    return buf.tobytes()


def bgr_to_data_url(img, max_side: int | None = 320, quality: int = 80) -> str | None:
    if img is None:
        return None
    raw = bgr_to_jpeg(img, max_side=max_side, quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def resize_max(img, max_side: int):
    h, w = img.shape[:2]
    s = max(h, w)
    if s <= max_side:
        return img
    f = max_side / float(s)
    return cv2.resize(img, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)


def thumb_data_url(data_url: str | None, max_side: int = 320) -> str | None:
    """Re-encode any image data URL as a small JPEG data URL (<= max_side px)."""
    img = data_url_to_bgr(data_url)
    return bgr_to_data_url(img, max_side=max_side) if img is not None else None


def sha256_hex(raw: bytes | None) -> str | None:
    return hashlib.sha256(raw).hexdigest() if raw else None


def mask_aadhaar(a: str | None) -> str:
    digits = "".join(ch for ch in str(a or "") if ch.isdigit())
    if len(digits) < 4:
        return "XXXX XXXX XXXX"
    return "XXXX XXXX " + digits[-4:]
