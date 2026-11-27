"""Document agent: OCR, checksum, cross-check, image forensics and ID-photo match.

All checks run on CPU with OpenCV / RapidOCR. Forensic detectors here are
classical heuristics (error-level analysis, SIFT copy-move, stroke-width font
consistency, noise-residual "AI-generated" test); each reports its method and
none of them has a measured accuracy.
"""
from __future__ import annotations

import base64
import io
import json
import re
import threading
from pathlib import Path

import cv2
import numpy as np
from rapidfuzz import fuzz

MODELS = Path(__file__).resolve().parents[2] / "models"
YUNET = MODELS / "face_detection_yunet_2023mar.onnx"
SFACE = MODELS / "face_recognition_sface_2021dec.onnx"

# ------------------------------------------------------------------ tunables
ELA_QUALITY = 90
ELA_BLOCK = 16
ELA_COLD, ELA_HOT = 0.4, 3.0      # flat-block ELA vs image median that counts as inconsistent
COPY_MOVE_MIN_MATCHES = 14        # compact matches sharing one offset needed to flag copy-move
COPY_MOVE_MIN_SHIFT = 40          # px; ignore near-self matches
FONT_DEVIATION = 1.2              # stroke/height ratio vs same-size median (or inverse) that flags a field
AI_RESIDUAL_LOW = 0.45            # residual std (grey levels) below this = no sensor noise
SFACE_COS_THRESHOLD = 0.363       # OpenCV SFace published cosine threshold

_lock = threading.Lock()
_ocr_engine = None
_recognizer = None
_recognizer_tried = False


# ================================================================== checksums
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
PAN_RE = re.compile(r"^[A-Z]{3}[PCHFATBLJG][A-Z][0-9]{4}[A-Z]$")


def verhoeff_valid(number: str) -> bool:
    """True if `number` (spaces allowed) is a 12-digit Aadhaar-format number passing Verhoeff."""
    digits = re.sub(r"[\s-]", "", str(number or ""))
    if not re.fullmatch(r"[2-9]\d{11}", digits):
        return False
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def pan_valid(pan: str) -> bool:
    """PAN format: 5 letters (4th = holder type), 4 digits, 1 letter."""
    return bool(PAN_RE.fullmatch(str(pan or "").strip().upper()))


def mask_aadhaar(number: str | None) -> str | None:
    d = re.sub(r"\D", "", str(number or ""))
    if len(d) < 4:
        return None
    return f"XXXX XXXX {d[-4:]}"


# ================================================================== helpers
def _data_url(img: np.ndarray, ext: str = ".png", quality: int = 85) -> str:
    params = [cv2.IMWRITE_JPEG_QUALITY, quality] if ext == ".jpg" else []
    ok, buf = cv2.imencode(ext, img, params)
    mime = "image/jpeg" if ext == ".jpg" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(buf.tobytes()).decode()


def _norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _ocr():
    global _ocr_engine
    with _lock:
        if _ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
    return _ocr_engine


def detect_faces(img_bgr: np.ndarray) -> list[tuple[int, int, int, int]]:
    """(x, y, w, h) boxes, largest first. YuNet, Haar cascade fallback."""
    return [f[:4] for f in _detect_faces_full(img_bgr)[0]]


def _detect_faces_full(img_bgr):
    """Returns (boxes, yunet_rows|None)."""
    h, w = img_bgr.shape[:2]
    if YUNET.exists() and hasattr(cv2, "FaceDetectorYN"):
        try:
            det = cv2.FaceDetectorYN.create(str(YUNET), "", (w, h), 0.6, 0.3, 50)
            _, faces = det.detect(img_bgr)
            if faces is not None and len(faces):
                faces = sorted(faces, key=lambda f: -f[2] * f[3])
                boxes = [tuple(int(round(v)) for v in f[:4]) for f in faces]
                return boxes, faces
        except cv2.error:
            pass
    # Haar fallback (absent in OpenCV 5.x builds: no CascadeClassifier / empty cascade folder)
    try:
        xml = Path(getattr(getattr(cv2, "data", None), "haarcascades", "")) / "haarcascade_frontalface_default.xml"
        if not hasattr(cv2, "CascadeClassifier") or not xml.exists():
            return [], None
        casc = cv2.CascadeClassifier(str(xml))
        if casc.empty():
            return [], None
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        found = casc.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
    except (cv2.error, AttributeError, TypeError):
        return [], None
    boxes = sorted([tuple(int(v) for v in b) for b in found], key=lambda b: -b[2] * b[3])
    return boxes, None


def _sface():
    global _recognizer, _recognizer_tried
    with _lock:
        if not _recognizer_tried:
            _recognizer_tried = True
            if SFACE.exists() and hasattr(cv2, "FaceRecognizerSF"):
                try:
                    _recognizer = cv2.FaceRecognizerSF.create(str(SFACE), "")
                except cv2.error:
                    _recognizer = None
    return _recognizer


def _dhash(gray: np.ndarray) -> str:
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


# ================================================================== OCR + parsing
def _run_ocr(img: np.ndarray) -> list[dict]:
    res, _ = _ocr()(img)
    items = []
    for box, text, conf in res or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({"text": str(text), "conf": round(float(conf), 3),
                      "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]})
    return items


# Labels may follow a Hindi label that OCR reads as noise ("नाम / Name:"), so search, not match.
LABELS = {"name": r"(?<![a-z])name(?![a-z])", "dob": r"(?<![a-z])(dob|date\s*of\s*birth|d\.o\.b\.?|year\s*of\s*birth|yob)(?![a-z])",
          "gender": r"(?<![a-z])(gender|sex)(?![a-z])", "address": r"(?<![a-z])address(?![a-z])"}
NOISE = re.compile(r"(government|specimen|scan|sample|aadhaar|format|india|document|verify)", re.I)


def _rows(items: list[dict]) -> list[list[dict]]:
    """Group OCR boxes into visual rows (by vertical overlap), each sorted left->right."""
    rows: list[list[dict]] = []
    for it in sorted(items, key=lambda i: (i["box"][1] + i["box"][3]) / 2):
        cy = (it["box"][1] + it["box"][3]) / 2
        for row in rows:
            ry = np.mean([(r["box"][1] + r["box"][3]) / 2 for r in row])
            rh = np.mean([r["box"][3] - r["box"][1] for r in row])
            if abs(cy - ry) < 0.5 * rh:
                row.append(it)
                break
        else:
            rows.append([it])
    return [sorted(r, key=lambda i: i["box"][0]) for r in rows]


def _parse_fields(items: list[dict]) -> tuple[dict, dict]:
    """Returns (fields, field_boxes). field_boxes maps field -> list of OCR items for the value."""
    fields: dict = {"name": None, "dob": None, "gender": None, "address": None, "aadhaar": None, "pan": None}
    boxes: dict = {}
    rows = _rows(items)
    current = None
    pending = None
    value_x0 = None
    for row in rows:
        label_key, values = None, []
        row = [it for it in row if not NOISE.search(it["text"])]
        rh = float(np.mean([it["box"][3] - it["box"][1] for it in row])) if row else 0
        for it in row:
            t = it["text"].strip()
            if values and it["box"][0] - values[-1]["box"][2] > 3 * rh:
                break                      # far-right box (e.g. QR caption): not part of this field
            m = None
            for k, pat in LABELS.items():
                if re.search(pat, t.lower()):
                    m = k
                    break
            if m and label_key is None:
                label_key = m
                lm = re.search(LABELS[m], t.lower())
                rest = t[lm.end():].lstrip(" :.-") if lm else ""
                if rest:
                    values.append(dict(it, text=rest))
            else:
                values.append(it)
        if label_key and not values and label_key in ("name", "address", "dob"):
            pending = label_key            # real Aadhaar layout: value sits on the line below the label
            current = label_key
            continue
        if not label_key and pending and values:
            label_key, pending = pending, None
        else:
            pending = None
        if label_key:
            current = label_key
        elif (current == "address" and values and value_x0 is not None
              and abs(values[0]["box"][0] - value_x0) < 2 * rh):
            # continuation line of the address (directly below, no label)
            if not re.fullmatch(r"[\d\s]{12,14}", " ".join(v["text"] for v in values)):
                fields["address"] = ((fields["address"] or "") + " " + " ".join(v["text"] for v in values)).strip()
                boxes.setdefault("address", []).extend(values)
                continue
            current = None
        else:
            current = None
        if label_key and values:
            value_x0 = values[0]["box"][0]
            text = " ".join(v["text"] for v in values).strip(" :")
            if label_key in ("name", "gender", "address"):
                fields[label_key] = text
                boxes.setdefault(label_key, []).extend(values)
            elif label_key == "dob":
                m = re.search(r"\d{2}[/\-.]\d{2}[/\-.]\d{4}", text)
                fields["dob"] = m.group(0).replace("-", "/").replace(".", "/") if m else text
                boxes.setdefault("dob", []).extend(values)

    alltext = [it["text"] for it in items]
    # Aadhaar number: 12 digits on a line (OCR may drop or keep the spaces)
    best = None
    for it in items:
        d = re.sub(r"[\s]", "", it["text"])
        if re.fullmatch(r"\d{12}", d):
            h = it["box"][3] - it["box"][1]
            if best is None or h > best[1]:
                best = (d, h, it)
    if best is None:
        # OCR often splits "9876 5432 1007" into three boxes: join digit groups on one visual row
        for row in rows:
            groups = [it for it in row if re.fullmatch(r"\d{4}", re.sub(r"\s", "", it["text"]))]
            if len(groups) >= 3:
                d = "".join(re.sub(r"\s", "", g["text"]) for g in groups[:3])
                h = max(g["box"][3] - g["box"][1] for g in groups)
                if best is None or h > best[1]:
                    best = (d, h, groups[0], groups[:3])
    if best:
        fields["aadhaar"] = best[0]
        boxes["aadhaar"] = list(best[3]) if len(best) > 3 else [best[2]]
    if not fields["dob"]:
        for t in alltext:
            m = re.search(r"\b\d{2}[/\-.]\d{2}[/\-.]\d{4}\b", t)
            if m:
                fields["dob"] = re.sub(r"[\-.]", "/", m.group(0))
                break
    if not fields["gender"]:
        for t in alltext:
            m = re.search(r"\b(female|male|transgender)\b", t, re.I)
            if m:
                fields["gender"] = m.group(1).title()
                break
    for t in alltext:
        m = re.search(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", t.upper().replace(" ", ""))
        if m:
            fields["pan"] = m.group(0)
            break
    return fields, boxes


def _crosscheck(fields: dict, typed: dict) -> tuple[list[dict], float]:
    rows, risks = [], []

    def add(label, idv, typedv, score, kind="text"):
        if not typedv:
            rows.append({"field": label, "id": idv or "—", "typed": "—", "result": "Not provided", "level": "info"})
            return
        if idv is None:
            rows.append({"field": label, "id": "Not read", "typed": typedv, "result": "Unreadable", "level": "warn"})
            risks.append(0.5)
            return
        if score >= 90:
            res, lvl, r = "Match", "ok", 0.0
        elif score >= 75:
            res, lvl, r = "Close match", "warn", 0.35
        else:
            res, lvl, r = "Mismatch", "bad", 1.0
        rows.append({"field": label, "id": idv, "typed": typedv, "result": res, "level": lvl, "similarity": round(score, 1)})
        risks.append(r)

    tname = typed.get("name")
    add("Name", fields.get("name"), tname,
        fuzz.ratio(_norm(fields.get("name")), _norm(tname)) if fields.get("name") else 0)
    tdob = typed.get("dob")
    add("Date of birth", fields.get("dob"), tdob,
        100.0 if _norm(fields.get("dob")) == _norm(tdob) else fuzz.ratio(_norm(fields.get("dob")), _norm(tdob)) * 0.7)
    ta = re.sub(r"\D", "", str(typed.get("aadhaar") or ""))
    ia = fields.get("aadhaar")
    add("Aadhaar", mask_aadhaar(ia) if ia else None, mask_aadhaar(ta) if ta else None,
        100.0 if ia and ia == ta else 0.0)
    taddr = typed.get("address")
    add("Address", fields.get("address"), taddr,
        max(fuzz.ratio(_norm(fields.get("address")), _norm(taddr)),
            fuzz.token_set_ratio(_norm_words(fields.get("address")), _norm_words(taddr))) if fields.get("address") else 0)
    tpan = (typed.get("pan") or "").strip().upper()
    if tpan:
        ok = pan_valid(tpan)
        rows.append({"field": "PAN (format)", "id": fields.get("pan") or "—", "typed": tpan,
                     "result": "Valid format" if ok else "Invalid format", "level": "ok" if ok else "bad"})
        if not ok:
            risks.append(0.7)
    return rows, (max(risks) * 0.7 + float(np.mean(risks)) * 0.3) if risks else 0.0


def _norm_words(s):
    return " ".join(re.findall(r"[a-z0-9]+", str(s or "").lower()))


# ================================================================== forensics
def _ela(img: np.ndarray) -> tuple[float, str, dict]:
    """Error-level analysis. A genuine single-capture photo has a roughly uniform
    error floor in flat areas (sensor noise re-quantised). A pasted, uncompressed
    patch has a markedly lower (or higher) floor than its surroundings, so we
    count flat blocks whose ELA level is inconsistent with the image's own median."""
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, ELA_QUALITY])
    re_img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    diff = cv2.absdiff(img, re_img).max(axis=2).astype(np.float32)
    h, w = diff.shape
    B = ELA_BLOCK
    bh, bw = h // B, w // B

    def blocks(a, red):
        v = a[:bh * B, :bw * B].reshape(bh, B, bw, B)
        return v.max(axis=(1, 3)) if red == "max" else v.mean(axis=(1, 3))

    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 2)
    gmag = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    E, G, L = blocks(diff, "mean"), blocks(gmag, "max"), blocks(g, "mean")
    flat = (G < 8) & (L > 8) & (L < 247)          # textureless, not clipped
    if flat.sum() < 20:
        flat = G <= np.percentile(G, 30)
    med = float(np.median(E[flat]))
    if med < 0.08:
        # no error floor at all: image never carried sensor noise (synthetic or heavily
        # denoised) - ELA cannot localise anything; the AI-generated detector covers this.
        inconsistent = np.zeros_like(flat)
    else:
        inconsistent = flat & ((E < ELA_COLD * med) | (E > ELA_HOT * med))
    n_bad = int(inconsistent.sum())
    n, _, stats, _ = cv2.connectedComponentsWithStats(inconsistent.astype(np.uint8), connectivity=8)
    big = max([int(s[cv2.CC_STAT_AREA]) for s in stats[1:]] or [0])
    score = float(np.clip((n_bad - 2) / 8.0, 0, 1) * 0.6 + np.clip((big - 1) / 4.0, 0, 1) * 0.4)

    vis = cv2.GaussianBlur(diff, (0, 0), 1.5)
    vis = np.clip(vis * (255.0 / max(3.0, float(np.percentile(vis, 99.5)))), 0, 255).astype(np.uint8)
    heat = cv2.applyColorMap(vis, cv2.COLORMAP_INFERNO)
    base = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    heat = cv2.addWeighted(base, 0.35, heat, 0.65, 0)
    for y, x in zip(*np.nonzero(inconsistent)):
        cv2.rectangle(heat, (int(x * B), int(y * B)), (int(x * B + B - 1), int(y * B + B - 1)), (255, 255, 0), 2)
    if w > 400:
        heat = cv2.resize(heat, (400, int(h * 400 / w)), interpolation=cv2.INTER_AREA)
    return score, _data_url(heat, ".jpg", 80), {"flat_error_floor": round(med, 3), "inconsistent_blocks": n_bad,
                                             "largest_cluster": big}


def _copy_move(gray: np.ndarray, text_boxes: list) -> tuple[float, dict]:
    """Keypoint self-matching. Pairs whose both ends sit inside OCR text boxes are
    ignored (documents legitimately repeat letters and words). A copy-move leaves
    many matches sharing one displacement whose sources are spatially compact."""
    mask = np.zeros(gray.shape, np.uint8)
    for x0, y0, x1, y1 in text_boxes:
        mask[max(0, y0 - 4):y1 + 4, max(0, x0 - 4):x1 + 4] = 1
    det = cv2.SIFT_create(nfeatures=6000, contrastThreshold=0.02)
    kps, des = det.detectAndCompute(gray, None)
    info = {"keypoints": len(kps), "best_offset_matches": 0, "offset_px": None}
    if des is None or len(kps) < 10:
        return 0.0, info
    knn = cv2.BFMatcher(cv2.NORM_L2).knnMatch(des, des, k=3)
    recs, seen = [], set()
    for ms in knn:
        if len(ms) < 3:
            continue
        m, nxt = ms[1], ms[2]                     # ms[0] is the trivial self match
        if m.trainIdx == m.queryIdx or m.distance > 0.5 * nxt.distance:
            continue
        i, j = sorted((m.queryIdx, m.trainIdx))
        if (i, j) in seen:
            continue
        seen.add((i, j))
        a, b = kps[i].pt, kps[j].pt
        if mask[int(a[1]), int(a[0])] and mask[int(b[1]), int(b[0])]:
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        if dx * dx + dy * dy < COPY_MOVE_MIN_SHIFT ** 2:
            continue
        if dx < 0 or (dx == 0 and dy < 0):
            dx, dy, a = -dx, -dy, b
        recs.append((dx, dy, a[0], a[1]))
    if not recs:
        return 0.0, info
    R = np.array(recs)
    q = np.round(R[:, :2] / 6).astype(int)
    keys, counts = np.unique(q, axis=0, return_counts=True)
    best, best_k = 0, None
    for k in keys[np.argsort(-counts)][:15]:
        sel = (np.abs(q[:, 0] - k[0]) <= 1) & (np.abs(q[:, 1] - k[1]) <= 1)
        pts = R[sel, 2:]
        compact = int((np.abs(pts - np.median(pts, axis=0)).max(axis=1) < 90).sum())
        if compact > best:
            best, best_k = compact, k
    info.update(best_offset_matches=best, offset_px=[int(best_k[0] * 6), int(best_k[1] * 6)] if best_k is not None else None)
    score = float(np.clip((best - COPY_MOVE_MIN_MATCHES / 2) / COPY_MOVE_MIN_MATCHES, 0, 1))
    return score, info


def _stroke_metrics(gray: np.ndarray, box, up: int = 3) -> tuple[float, float] | None:
    """(stroke width, glyph height) in original px. Stroke = 2*ink area / contour
    perimeter after Otsu; glyph height = 80th pct of character component heights."""
    x0, y0, x1, y1 = box
    crop = gray[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2]
    if crop.size < 100 or crop.shape[0] < 10:
        return None
    crop = cv2.resize(crop, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    _, bw = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if bw.mean() > 127:          # light text on dark: flip
        bw = 255 - bw
    contours, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    per = sum(cv2.arcLength(c, True) for c in contours)
    if per <= 0:
        return None
    stroke = 2.0 * float((bw > 0).sum()) / per
    _, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    hs = [s[cv2.CC_STAT_HEIGHT] for s in stats[1:] if s[cv2.CC_STAT_AREA] > 5 * up * up and s[cv2.CC_STAT_HEIGHT] > 6 * up]
    if len(hs) < 2:
        return None
    return stroke / up, float(np.percentile(hs, 80)) / up


def _font_consistency(gray: np.ndarray, boxes: dict) -> tuple[float, dict]:
    m = {}
    for field, its in boxes.items():
        vals = [r for r in (_stroke_metrics(gray, it["box"]) for it in its) if r]
        if vals:
            m[field] = (float(np.median([v[0] / v[1] for v in vals])), float(np.median([v[1] for v in vals])))
    hmed = float(np.median([v[1] for v in m.values()])) if m else 0
    # only fields printed at a comparable size are compared (hinting/blur shift the ratio with size)
    same = {k: v[0] for k, v in m.items() if 0.75 <= v[1] / hmed <= 1.33} if m else {}
    other = sorted(set(m) - set(same))
    info = {"ratios": {k: round(v[0], 3) for k, v in m.items()}, "not_compared": other, "flagged": []}
    if len(same) < 3:
        info["note"] = "too few same-size fields"
        return 0.0, info
    med = float(np.median(list(same.values())))
    dev = {k: max(v / med, med / v) for k, v in same.items()}
    info["deviation"] = {k: round(v, 2) for k, v in dev.items()}
    info["flagged"] = [k for k, d in dev.items() if d >= FONT_DEVIATION]
    worst = max(dev.values())
    return float(np.clip((worst - 1.1) / (2 * (FONT_DEVIATION - 1.1)), 0, 1)), info


def _noise_residual(gray: np.ndarray) -> float:
    g = gray.astype(np.float32)
    resid = g - cv2.medianBlur(gray, 3).astype(np.float32)
    blur = cv2.GaussianBlur(g, (0, 0), 2)
    mean = cv2.blur(blur, (9, 9))
    var = cv2.blur(blur * blur, (9, 9)) - mean * mean
    flat = var < 4.0
    flat &= cv2.erode(flat.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    if flat.sum() < 2000:
        flat = var < np.percentile(var, 20)
    return float(np.std(resid[flat]))


def _read_exif(raw: bytes | None) -> dict | None:
    if not raw:
        return None
    try:
        from PIL import Image
        ex = Image.open(io.BytesIO(raw)).getexif()
        return {"make": ex.get(0x010F), "model": ex.get(0x0110), "software": ex.get(0x0131)}
    except Exception:
        return None


EDITORS = re.compile(r"(photoshop|gimp|lightroom|snapseed|picsart|canva|affinity|pixlr|paint\.net|illustrator)", re.I)


def _qr(img: np.ndarray, fields: dict) -> tuple[float | None, str, str, dict | None]:
    try:
        data, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    except cv2.error:
        data = ""
    if not data:
        return None, "No QR decoded", "Check", None
    try:
        payload = json.loads(data)
    except ValueError:
        return 0.2, "QR present, non-JSON payload", "Check", {"raw": data[:80]}
    problems = []
    if payload.get("n") and fields.get("name") and fuzz.ratio(_norm(payload["n"]), _norm(fields["name"])) < 85:
        problems.append("name")
    if payload.get("d") and fields.get("dob") and _norm(payload["d"]) != _norm(fields["dob"]):
        problems.append("DOB")
    if payload.get("a") and fields.get("aadhaar") and str(payload["a"]) != fields["aadhaar"][-4:]:
        problems.append("number")
    safe = {"n": payload.get("n"), "d": payload.get("d"), "a_last4": payload.get("a")}
    if problems:
        return 1.0, "QR disagrees with printed " + ", ".join(problems), "Flag", safe
    return 0.0, "QR matches printed name/DOB/number", "Pass", safe


# ================================================================== face
def _id_face(img: np.ndarray, selfie: np.ndarray | None):
    boxes, rows = _detect_faces_full(img)
    if not boxes:
        return None, None, None, None, "No face found on document"
    x, y, w, h = boxes[0]
    H, W = img.shape[:2]
    m = int(0.25 * max(w, h))
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(W, x + w + m), min(H, y + h + m)
    crop = img[y0:y1, x0:x1]
    if crop.shape[1] > 160:
        crop = cv2.resize(crop, (160, int(crop.shape[0] * 160 / crop.shape[1])), interpolation=cv2.INTER_AREA)
    face_url = _data_url(crop, ".jpg", 85)
    tight = img[max(0, y):y + h, max(0, x):x + w]
    phash = _dhash(cv2.cvtColor(tight, cv2.COLOR_BGR2GRAY)) if tight.size else None

    rec = _sface()
    if selfie is None or rec is None or rows is None:
        why = "no selfie supplied" if selfie is None else "face recogniser unavailable"
        return face_url, phash, None, None, why
    s_boxes, s_rows = _detect_faces_full(selfie)
    if not s_boxes or s_rows is None:
        return face_url, phash, None, None, "no face found in selfie"
    try:
        f_id = rec.feature(rec.alignCrop(img, rows[0]))
        f_se = rec.feature(rec.alignCrop(selfie, s_rows[0]))
        cos = float(rec.match(f_id, f_se, cv2.FaceRecognizerSF_FR_COSINE))
    except cv2.error as e:
        return face_url, phash, None, None, f"face match failed ({e.__class__.__name__})"
    emb = [round(float(v), 5) for v in f_id.flatten()]
    return face_url, phash, cos, emb, "ok"


# ================================================================== main entry
def analyze_document(image_bgr, typed: dict, selfie_bgr=None, doc_type: str = "aadhaar",
                     raw_bytes: bytes | None = None) -> dict:
    """Analyse an ID-document image. `image_bgr` may be a BGR ndarray or the raw
    encoded bytes (preferred: keeps EXIF). `raw_bytes` optionally supplies the
    original file bytes when a decoded array is passed."""
    typed = typed or {}
    if isinstance(image_bgr, (bytes, bytearray)):
        raw_bytes = bytes(image_bgr)
        image_bgr = cv2.imdecode(np.frombuffer(raw_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
        return _signal(0.5, 0.1, "Document image could not be decoded", [], {"doc_tamper": 0.5, "field_mismatch": 0.5,
                       "face_mismatch": 0.2}, {}, "Image decode failed")
    img = image_bgr
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[1] > 1400:   # bound runtime
        s = 1400 / img.shape[1]
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        raw_for_ela = False
    else:
        raw_for_ela = True
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # OCR + fields
    items = _run_ocr(img)
    fields, fboxes = _parse_fields(items)
    verhoeff = verhoeff_valid(fields["aadhaar"]) if fields["aadhaar"] else None
    crosscheck, xrisk = _crosscheck(fields, typed)
    if verhoeff is False:
        xrisk = max(xrisk, 0.9)
    elif verhoeff is None:
        xrisk = max(xrisk, 0.5)
    field_mismatch = float(np.clip(xrisk, 0, 1))

    # forensics
    ela_s, heatmap, ela_info = _ela(img)
    if not raw_for_ela:
        ela_s *= 0.6     # resampling partly erases JPEG history
    cm_s, cm_info = _copy_move(gray, [it["box"] for it in items])
    font_boxes = {k: v for k, v in fboxes.items() if k in ("name", "dob", "gender", "address", "aadhaar")}
    font_s, font_info = _font_consistency(gray, font_boxes)
    resid = _noise_residual(gray)
    if resid < AI_RESIDUAL_LOW * 1.6:
        # Digital-native image (template, e-Aadhaar PDF, screenshot): no camera noise floor, so ELA's
        # 'inconsistent error level' fires on clean graphics. On SIDTD, real and forged templates had
        # identical ELA distributions, so ELA alone may only ask for a check here, never flag.
        ela_s = min(ela_s, 0.4)
    exif = _read_exif(raw_bytes)
    has_camera = bool(exif and (exif.get("make") or exif.get("model")))
    noise_s = float(np.clip((AI_RESIDUAL_LOW * 1.6 - resid) / (AI_RESIDUAL_LOW * 1.2), 0, 1))
    # No sensor noise + no EXIF at all is also what an honest e-Aadhaar PDF/screenshot looks like,
    # so that case is capped at 'Check' (0.4). Tested on 100 synthetic digital Aadhaar renders (Mendeley):
    # the old 0.6 weight flagged all 100.
    meta = bool(exif and any(exif.values()))   # an empty EXIF block tells us nothing
    ai_s = noise_s * (0.4 if not has_camera else 0.35)
    ai_s = float(np.clip(ai_s, 0, 1))
    editor = bool(exif and exif.get("software") and EDITORS.search(str(exif["software"])))
    exif_s = 0.9 if editor else 0.0
    qr_s, qr_v, qr_r, qr_payload = _qr(img, fields)

    # Trained field-level forgery model (SIDTD). Scores each OCR text line; card = mean of top 2 lines.
    fm_s, fm_v, fm_r = 0.0, "Model not installed", "Check"
    try:
        from app.forgery_model import score_card
        fm = score_card(img, [it["box"] for it in items])
    except Exception:
        fm = None
    if fm is not None:
        thr = float(fm["threshold"]) or 0.5
        sc = float(fm["score"])
        fm_s = 0.5 + 0.5 * (sc - thr) / max(1e-6, 1 - thr) if sc >= thr else 0.5 * sc / thr
        top_txt = items[fm["top_boxes"][0]]["text"] if fm["top_boxes"] else ""
        if re.fullmatch(r"[\d\s]{12,14}", top_txt):
            top_txt = mask_aadhaar(top_txt)
        digital = resid < AI_RESIDUAL_LOW * 1.6
        if digital:
            # No camera noise (e-Aadhaar PDF/screenshot-like): v2 wrongly flagged 63% of clean digital Aadhaar
            # renders (Mendeley set), so here it may only ask for a human check.
            fm_s = min(fm_s, 0.4)
        fm_r = "Flag" if fm_s >= 0.5 else "Check" if fm_s >= 0.35 else "Pass"
        fm_v = (f"Card score {sc:.2f} (flag at {thr:.2f}); most suspicious line: \u201c{top_txt[:40]}\u201d "
                f"(p={fm['top_probs'][0]:.2f})" + ("; digital image, capped at Check" if digital and sc >= thr else ""))
    # The model only joins the decision once it is calibrated for OCR text lines (FORGERY_MODEL_LIVE in
    # forgery_model.py). Trained on annotated SIDTD field boxes it flagged every card when fed OCR lines.
    from app.forgery_model import FORGERY_MODEL_LIVE
    if fm is not None and FORGERY_MODEL_LIVE:
        # (ela row label is computed below from the capped value)
        # Measured on SIDTD: ELA was at chance (AUC ~0.5) and flagged ~70% of genuine cards, while the trained
        # field model reached AUC 0.96. With the model present, ELA is advisory: it may ask for a check, never flag.
        ela_s = min(ela_s, 0.4)
    parts = [0.85 * ela_s, cm_s, 0.9 * font_s, 0.85 * ai_s, exif_s, 0.9 * (qr_s or 0),
             fm_s if FORGERY_MODEL_LIVE else 0.0]
    # Strongest single check leads; the others only nudge. A plain noisy-OR let two inconclusive
    # 'Check' results (e.g. 0.34 + 0.34) add up to a fraud flag: on SIDTD that flagged ~80% of genuine IDs.
    _noisy_or = float(1 - np.prod([1 - p for p in parts]))
    doc_tamper = float(max(parts) + 0.25 * (_noisy_or - max(parts)))

    # face
    id_face, photo_hash, cos, emb, face_note = _id_face(img, selfie_bgr)
    if cos is not None:
        match_norm = float(np.clip((cos - 0.2) / 0.33, 0, 1))      # 0.363 (SFace threshold) -> ~0.5
        face_mismatch = 1.0 - match_norm
    else:
        face_mismatch = 0.2

    # rows
    def lvl(r):
        return {"Pass": "ok", "Flag": "bad", "Check": "warn"}[r]

    ela_r = "Flag" if ela_s >= 0.5 else "Check" if ela_s >= 0.3 else "Pass"
    cm_r = "Flag" if cm_s >= 0.5 else "Check" if cm_s >= 0.25 else "Pass"
    font_r = "Flag" if font_info.get("flagged") else ("Check" if font_info.get("note") else "Pass")
    ai_r = "Flag" if ai_s >= 0.5 else "Check" if ai_s >= 0.3 else "Pass"
    if exif is None:
        exif_v, exif_r = "Not available (decoded pixels only)", "Check"
    elif editor:
        exif_v, exif_r = f"Edited with {exif['software']}", "Flag"
    elif has_camera:
        exif_v, exif_r = f"{exif.get('make') or ''} {exif.get('model') or ''}".strip(), "Pass"
    else:
        exif_v, exif_r = "No camera make/model", "Check"
    flagged_names = ", ".join(font_info.get("flagged", []))
    forensics = [
        {"k": "Font consistency", "v": (f"Stroke/height outlier: {flagged_names}" if flagged_names else
                                        font_info.get("note") or "Field strokes consistent"), "r": font_r, "level": lvl(font_r)},
        {"k": "AI-generated ID detector", "v": f"Noise residual {resid:.2f}" + (": no camera noise or camera EXIF; a digital original (e.g. e-Aadhaar) or generated, this heuristic cannot tell" if noise_s > 0.5 and not has_camera else ""),
         "r": ai_r, "level": lvl(ai_r)},
        {"k": "Error-level analysis", "v": (f"{ela_info['inconsistent_blocks']} blocks with inconsistent error level"
                                        if ela_info["inconsistent_blocks"] else "Uniform error level") + f" (score {ela_s:.2f})", "r": ela_r, "level": lvl(ela_r)},
        {"k": "Copy-move", "v": (f"{cm_info['best_offset_matches']} keypoints repeat at offset {cm_info['offset_px']}"
                              if cm_s >= 0.5 else f"No duplicated region (largest cluster {cm_info['best_offset_matches']})"), "r": cm_r, "level": lvl(cm_r)},
        {"k": "EXIF", "v": exif_v, "r": exif_r, "level": lvl(exif_r)},
        {"k": "QR code", "v": qr_v, "r": qr_r, "level": lvl(qr_r)},
        {"k": "Field forgery model", "v": fm_v if __import__("app.forgery_model", fromlist=["x"]).FORGERY_MODEL_LIVE
            else "Experimental, not used in the decision yet: " + fm_v,
         "r": fm_r if __import__("app.forgery_model", fromlist=["x"]).FORGERY_MODEL_LIVE else "Info",
         "level": lvl(fm_r) if __import__("app.forgery_model", fromlist=["x"]).FORGERY_MODEL_LIVE else "info"},
    ]

    # summary + details
    issues = [f["k"] for f in forensics if f["r"] == "Flag"]
    mism = [c["field"] for c in crosscheck if c["level"] == "bad"]
    if verhoeff is False:
        mism.append("Aadhaar checksum")
    bits = []
    if issues:
        bits.append("forensic flags: " + ", ".join(issues))
    if mism:
        bits.append("mismatch: " + ", ".join(mism))
    if cos is not None and cos < SFACE_COS_THRESHOLD:
        bits.append("ID photo does not match selfie")
    summary = ("Document " + "; ".join(bits)) if bits else "Document consistent with typed details; no forensic flags"
    details = [
        {"k": "Aadhaar number", "v": mask_aadhaar(fields["aadhaar"]) or "Not read", "level": "info" if fields["aadhaar"] else "warn"},
        {"k": "Verhoeff checksum", "v": {True: "Valid", False: "Invalid", None: "Not checked"}[verhoeff],
         "level": {True: "ok", False: "bad", None: "warn"}[verhoeff]},
    ] + [{"k": f"{c['field']} vs typed", "v": c["result"], "level": c["level"]} for c in crosscheck] + [
        {"k": f["k"], "v": f"{f['r']}: {f['v']}", "level": f["level"]} for f in forensics
    ] + [{"k": "ID photo vs selfie", "v": (f"cosine {cos:.2f} ({'match' if cos >= SFACE_COS_THRESHOLD else 'no match'})"
                                          if cos is not None else f"Not compared ({face_note})"),
          "level": ("ok" if cos >= SFACE_COS_THRESHOLD else "bad") if cos is not None else "info"}]

    found = sum(1 for k in ("name", "dob", "aadhaar", "gender", "address") if fields.get(k))
    confidence = 0.45 + 0.08 * found + (0.05 if exif is not None else 0) + (0.05 if cos is not None else 0)
    confidence = float(np.clip(confidence, 0.2, 0.95))

    shown_fields = dict(fields)
    shown_fields["aadhaar"] = mask_aadhaar(fields["aadhaar"])
    evidence = {
        "ela_heatmap": heatmap, "id_face": id_face,
        "ocr": [{"text": (mask_aadhaar(it["text"]) if re.fullmatch(r"[\d\s]{12,14}", it["text"]) else it["text"]),
                 "conf": it["conf"]} for it in items],
        "fields": shown_fields, "crosscheck": crosscheck, "forensics": forensics,
        "photo_hash": photo_hash, "face_match": round(cos, 4) if cos is not None else None, "id_embedding": None,  # biometric: never stored
        "verhoeff_valid": verhoeff, "qr": qr_payload,
        "scores": {"ela": round(ela_s, 3), "copy_move": round(cm_s, 3), "font": round(font_s, 3),
                   "ai_generated": round(ai_s, 3), "exif": exif_s, "qr": qr_s, "noise_residual": round(resid, 3),
                   "forgery_model": round(fm_s, 3)},
        "diagnostics": {"ela": ela_info, "copy_move": cm_info, "font": font_info},
    }
    method = ("RapidOCR text + label/regex parsing; Verhoeff checksum; rapidfuzz cross-check; "
              "error-level analysis (JPEG q90 re-save, flat-block error-floor consistency); SIFT keypoint self-matching copy-move (text regions excluded); "
              "stroke-width/glyph-height font consistency; XGBoost field-level forgery model trained on SIDTD; noise-residual heuristic (stand-in for a CLIP-based "
              "AI-generated-ID detector); EXIF; QR decode; YuNet face + SFace cosine match")
    features = {"doc_tamper": round(doc_tamper, 4), "field_mismatch": round(field_mismatch, 4),
                "face_mismatch": round(face_mismatch, 4)}
    score = float(np.clip(max(doc_tamper, field_mismatch, face_mismatch if cos is not None else 0) * 0.85
                          + 0.15 * np.mean([doc_tamper, field_mismatch]), 0, 1))
    return _signal(score, confidence, summary, details, features, evidence, method)


def _signal(score, confidence, summary, details, features, evidence, method) -> dict:
    return {"id": "", "agent": "document", "name": "Document forensics", "score": round(float(score), 4),
            "confidence": round(float(confidence), 3), "summary": summary, "details": details,
            "method": method, "simulated": False, "features": features, "evidence": evidence}
