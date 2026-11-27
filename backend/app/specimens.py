"""Specimen ID-card generator (Aadhaar *format*, clearly fake).

Every image says "SPECIMEN - NOT A REAL DOCUMENT" and uses no UIDAI logo,
emblem or branding. Four variants exercise the document agent:

* genuine      - "photographed" card: sensor-like noise, mild blur, JPEG q88,
                 phone-camera EXIF Make/Model.
* tampered     - genuine card whose name and number were overwritten with a
                 pasted, heavier, 10 % larger patch and re-saved; EXIF
                 Software = "Adobe Photoshop 25.0". The QR still holds the
                 original holder's data.
* ai_generated - perfectly clean, bilateral-smoothed render, no sensor noise,
                 no camera EXIF, saved at high quality.
* copy_move    - genuine card with a block of the photo duplicated elsewhere.
"""
from __future__ import annotations

import io
import json
import random

import cv2
import numpy as np
import qrcode
from PIL import Image, ImageDraw, ImageFilter, ImageFont

VARIANTS = ["genuine", "tampered", "ai_generated", "copy_move"]

W, H = 1000, 630
PHOTO_BOX = (40, 165, 240, 415)          # x0, y0, x1, y1
LABEL_X, VALUE_X = 270, 400
QR_BOX = (790, 175, 960, 345)
NUMBER_Y = 470
FIELD_SIZE = 28
NUMBER_SIZE = 54
INK = (25, 25, 30)
LABEL_INK = (70, 70, 85)

# ---------------------------------------------------------------- Verhoeff
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def _verhoeff_check_digit(body: str) -> int:
    c = 0
    for i, ch in enumerate(reversed(body)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return _INV[c]


def _verhoeff_ok(number: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def valid_aadhaar(seed: int) -> str:
    """Verhoeff-valid 12-digit number, first digit 2-9 (deterministic per seed)."""
    rng = random.Random(f"aadhaar-{seed}")
    body = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(10))
    return body + str(_verhoeff_check_digit(body))


def sample_people() -> list[dict]:
    """Four fixed sample people (fictional) with Verhoeff-valid numbers."""
    people = [
        ("Priya Sharma", "14/03/1992", "Female", "12 Lake View Road, Adyar, Chennai 600020", 11),
        ("Rahul Verma", "02/11/1988", "Male", "45 MG Road, Indiranagar, Bengaluru 560038", 22),
        ("Ananya Iyer", "27/07/1996", "Female", "8 Park Street, Salt Lake, Kolkata 700091", 33),
        ("Mohammed Khan", "09/01/1985", "Male", "221 Link Road, Andheri West, Mumbai 400053", 44),
    ]
    return [
        {"name": n, "dob": d, "gender": g, "address": a, "aadhaar": valid_aadhaar(s), "photo_seed": s}
        for n, d, g, a, s in people
    ]


# ---------------------------------------------------------------- drawing
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def _fmt_number(n: str) -> str:
    d = "".join(c for c in str(n) if c.isdigit())
    return f"{d[0:4]} {d[4:8]} {d[8:12]}"


def _background(rng: random.Random) -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    base = np.zeros((H, W, 3), np.float32)
    base[..., 0] = 246 - 10 * yy / H        # R
    base[..., 1] = 244 - 4 * xx / W         # G
    base[..., 2] = 232 + 8 * yy / H         # B
    # faint generic guilloche (sine waves), not any real security pattern
    ph = rng.random() * 6
    for k in range(6):
        wave = np.sin(xx / (38 + 7 * k) + ph + k) * 18 + 60 + k * 85
        mask = np.abs(yy - wave) < 0.8
        base[mask] -= (14, 8, 4)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def _avatar(seed: int, size: tuple[int, int]) -> Image.Image:
    rng = random.Random(f"avatar-{seed}")
    w, h = size
    im = Image.new("RGB", (w, h), (198, 208, 220))
    d = ImageDraw.Draw(im)
    skin = rng.choice([(224, 172, 135), (198, 140, 105), (170, 115, 85), (141, 94, 68)])
    hair = rng.choice([(25, 20, 18), (45, 32, 25), (60, 45, 35)])
    shirt = rng.choice([(40, 70, 120), (120, 40, 50), (50, 100, 70), (90, 90, 95)])
    cx = w // 2
    d.ellipse([cx - 95, h - 70, cx + 95, h + 90], fill=shirt)                 # shoulders
    d.rectangle([cx - 22, h - 105, cx + 22, h - 55], fill=tuple(int(c * .9) for c in skin))
    d.ellipse([cx - 62, 28, cx + 62, 120], fill=hair)                          # hair back
    d.ellipse([cx - 52, 45, cx + 52, 178], fill=skin)                          # face
    d.chord([cx - 56, 32, cx + 56, 112], 180, 360, fill=hair)                  # fringe
    ey = 103
    for ex in (cx - 22, cx + 22):
        d.ellipse([ex - 11, ey - 6, ex + 11, ey + 6], fill=(245, 245, 240))
        d.ellipse([ex - 5, ey - 5, ex + 5, ey + 5], fill=(40, 28, 22))
        d.line([ex - 13, ey - 15, ex + 12, ey - 17], fill=hair, width=4)        # brows
    d.line([cx, ey + 6, cx - 6, ey + 30], fill=tuple(int(c * .75) for c in skin), width=3)
    d.line([cx - 6, ey + 30, cx + 5, ey + 31], fill=tuple(int(c * .75) for c in skin), width=3)
    d.arc([cx - 20, ey + 30, cx + 20, ey + 55], 20, 160, fill=(130, 60, 60), width=4)
    return im.filter(ImageFilter.GaussianBlur(1.2))


def _photo(photo_bgr, seed: int) -> Image.Image:
    w, h = PHOTO_BOX[2] - PHOTO_BOX[0], PHOTO_BOX[3] - PHOTO_BOX[1]
    if photo_bgr is None:
        return _avatar(seed, (w, h))
    src = cv2.cvtColor(np.asarray(photo_bgr), cv2.COLOR_BGR2RGB)
    sh, sw = src.shape[:2]
    scale = max(w / sw, h / sh)
    rs = cv2.resize(src, (int(round(sw * scale)), int(round(sh * scale))), interpolation=cv2.INTER_AREA)
    y0 = (rs.shape[0] - h) // 2
    x0 = (rs.shape[1] - w) // 2
    return Image.fromarray(rs[y0:y0 + h, x0:x0 + w])


def _qr(person: dict) -> Image.Image:
    digits = "".join(c for c in person["aadhaar"] if c.isdigit())
    payload = json.dumps({"n": person["name"], "d": person["dob"], "a": digits[-4:]}, separators=(",", ":"))
    q = qrcode.QRCode(border=2, box_size=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(payload)
    q.make(fit=True)
    img = q.make_image(fill_color="black", back_color="white").convert("RGB")
    side = QR_BOX[2] - QR_BOX[0]
    return img.resize((side, side), Image.NEAREST)


def _address_lines(addr: str) -> list[str]:
    parts = [p.strip() for p in addr.split(",")]
    if len(parts) <= 2:
        return [addr]
    cut = (len(parts) + 1) // 2
    return [", ".join(parts[:cut]) + ",", ", ".join(parts[cut:])]


def _field_rows(person: dict) -> list[tuple[str, str, int]]:
    rows = [("Name:", person["name"], 190), ("DOB:", person["dob"], 245), ("Gender:", person["gender"], 300)]
    for i, line in enumerate(_address_lines(person["address"])):
        rows.append(("Address:" if i == 0 else "", line, 355 + i * 40))
    return rows


def render_card(person: dict, photo_bgr=None, seed: int = 0) -> Image.Image:
    """Clean (pre-capture) specimen card as a PIL RGB image."""
    rng = random.Random(f"card-{seed}-{person.get('photo_seed', 0)}")
    im = _background(rng)
    d = ImageDraw.Draw(im)
    # header (generic tricolour stripes, no emblem/logo)
    d.rectangle([0, 0, W, 22], fill=(240, 140, 50))
    d.rectangle([0, 22, W, 82], fill=(255, 255, 255))
    d.rectangle([0, 82, W, 92], fill=(30, 130, 70))
    d.text((W // 2, 52), "Government of India ID (Aadhaar format)", font=_font(32), fill=(20, 30, 90), anchor="mm")
    # red specimen band
    d.rectangle([0, 104, W, 146], fill=(200, 25, 30))
    d.text((W // 2, 125), "SPECIMEN - NOT A REAL DOCUMENT", font=_font(26), fill=(255, 255, 255), anchor="mm")
    # photo
    im.paste(_photo(photo_bgr, person.get("photo_seed", seed)), PHOTO_BOX[:2])
    d.rectangle(PHOTO_BOX, outline=(90, 90, 100), width=2)
    # fields
    lf, vf = _font(24), _font(FIELD_SIZE)
    for label, value, y in _field_rows(person):
        if label:
            d.text((LABEL_X, y), label, font=lf, fill=LABEL_INK, anchor="lm")
        d.text((VALUE_X, y), value, font=vf, fill=INK, anchor="lm")
    # QR
    im.paste(_qr(person), QR_BOX[:2])
    d.text(((QR_BOX[0] + QR_BOX[2]) // 2, QR_BOX[3] + 16), "Scan to verify", font=_font(16), fill=LABEL_INK, anchor="mm")
    # number
    d.line([60, NUMBER_Y - 48, W - 60, NUMBER_Y - 48], fill=(200, 60, 50), width=2)
    d.text((W // 2, NUMBER_Y), _fmt_number(person["aadhaar"]), font=_font(NUMBER_SIZE), fill=INK, anchor="mm")
    d.rectangle([0, H - 40, W, H], fill=(200, 25, 30))
    d.text((W // 2, H - 20), "Sample data for software testing only", font=_font(18), fill=(255, 255, 255), anchor="mm")
    return im


def _photographed(im: Image.Image, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed + 1000)
    arr = np.asarray(im.filter(ImageFilter.GaussianBlur(0.7))).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    light = 1.0 - 0.06 * (((xx - W * .4) / W) ** 2 + ((yy - H * .4) / H) ** 2) * 4   # vignetting
    arr = arr * light[..., None]
    arr += rng.normal(0, 3.2, (H, W, 1))          # luminance noise
    arr += rng.normal(0, 1.8, arr.shape)          # chroma noise
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _exif(make=None, model=None, software=None) -> Image.Exif:
    ex = Image.Exif()
    if make:
        ex[0x010F] = make
    if model:
        ex[0x0110] = model
    if software:
        ex[0x0131] = software
    ex[0x0132] = "2026:11:27 10:15:00"
    return ex


def _jpeg(im: Image.Image, quality: int, exif: Image.Exif | None = None) -> bytes:
    buf = io.BytesIO()
    kw = {"quality": quality}
    if exif is not None:
        kw["exif"] = exif
    im.save(buf, "JPEG", **kw)
    return buf.getvalue()


def _paste_text_patch(im: Image.Image, text: str, center_or_left: tuple[int, int], anchor: str,
                      size: int, cover: tuple[int, int, int, int]) -> None:
    """Cover a region with a flat fill sampled from the card, then draw heavier text."""
    arr = np.asarray(im)
    x0, y0, x1, y1 = cover
    ring = np.concatenate([arr[max(0, y0 - 4):y0, x0:x1].reshape(-1, 3), arr[y1:y1 + 4, x0:x1].reshape(-1, 3)])
    fill = tuple(int(v) for v in np.median(ring, axis=0)) if len(ring) else (240, 240, 230)
    d = ImageDraw.Draw(im)
    d.rectangle(cover, fill=fill)
    d.text(center_or_left, text, font=_font(size), fill=INK, anchor=anchor, stroke_width=1, stroke_fill=INK)


def make_specimen(person: dict, variant: str = "genuine", photo_bgr=None, seed: int = 0) -> bytes:
    """Return JPEG bytes of a specimen card in the given variant."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}; expected one of {VARIANTS}")
    phone = random.Random(seed).choice([("samsung", "SM-A146B"), ("Xiaomi", "Redmi Note 12"), ("vivo", "V2207")])

    if variant == "genuine":
        return _jpeg(_photographed(render_card(person, photo_bgr, seed), seed), 88, _exif(*phone))

    if variant == "ai_generated":
        clean = np.asarray(render_card(person, photo_bgr, seed))
        smooth = cv2.bilateralFilter(clean, 9, 60, 9)
        smooth = cv2.bilateralFilter(smooth, 9, 40, 7)
        return _jpeg(Image.fromarray(smooth), 97, None)

    if variant == "tampered":
        # Original holder's card (different name/number), genuinely photographed...
        orig = dict(person)
        orig["name"] = "Suresh Kumar" if person["name"] != "Suresh Kumar" else "Kavita Rao"
        orig["aadhaar"] = valid_aadhaar(seed + 7919)
        base = _jpeg(_photographed(render_card(orig, photo_bgr, seed), seed), 88, _exif(*phone))
        im = Image.open(io.BytesIO(base)).convert("RGB")
        # ...then the name and number are overwritten with uncompressed, heavier patches.
        nf = _font(int(FIELD_SIZE * 1.1))
        name_w = max(ImageDraw.Draw(im).textlength(s, font=nf) for s in (person["name"], orig["name"]))
        _paste_text_patch(im, person["name"], (VALUE_X, 190), "lm", int(FIELD_SIZE * 1.1),
                          (VALUE_X - 4, 190 - 20, int(VALUE_X + name_w + 8), 190 + 20))
        _paste_text_patch(im, _fmt_number(person["aadhaar"]), (W // 2, NUMBER_Y), "mm", int(NUMBER_SIZE * 1.1),
                          (W // 2 - 245, NUMBER_Y - 36, W // 2 + 245, NUMBER_Y + 36))
        return _jpeg(im, 88, _exif(*phone, software="Adobe Photoshop 25.0"))

    # copy_move: duplicate a block of the photo (pre-compression) onto the card background
    noisy = np.array(_photographed(render_card(person, photo_bgr, seed), seed))
    sx, sy, bw, bh = PHOTO_BOX[0] + 40, PHOTO_BOX[1] + 60, 120, 110
    block = noisy[sy:sy + bh, sx:sx + bw].copy()
    tx, ty = 615, 222                            # empty area right of DOB/Gender, left of the QR
    noisy[ty:ty + bh, tx:tx + bw] = block
    return _jpeg(Image.fromarray(noisy), 88, _exif(*phone))
