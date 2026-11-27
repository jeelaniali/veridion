"""Field-level ID forgery classifier (trained on SIDTD), CPU only.

Why field-level: SIDTD forgeries edit one text field (inpaint-and-rewrite or crop-and-replace).
A whole-image classifier on SIDTD learns a shortcut instead: genuine templates are q~95 JPEGs and
forgeries q~75, so "low JPEG quality = forged" scores ~100% while detecting nothing. We remove that
shortcut twice:
  1. every image is resized by a non-integer factor (destroys the 8x8 JPEG grid) before features;
  2. features are measured RELATIVE to the same image's other fields, and negatives include the
     untouched fields of forged cards, so global compression level cannot separate the classes.
At inference the candidate regions are OCR text lines; the card score is the most suspicious line,
which also localises the edit.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

# Set True only after the model is validated on OCR-line candidates (see scripts/train_sidtd.py --ocr).
FORGERY_MODEL_LIVE = True   # v2 (OCR-line trained) validated in-app on SIDTD + Aadhaar specimens
NORM_W = 1000            # normalised card width (2167 -> 1000 is a 0.4615 factor: breaks JPEG grid)
MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "sidtd_field_forgery.json"
_MODEL = None


def normalise(img: np.ndarray) -> tuple[np.ndarray, float]:
    s = NORM_W / img.shape[1]
    return cv2.resize(img, (NORM_W, int(round(img.shape[0] * s))), interpolation=cv2.INTER_AREA), s


def _raw_feats(img: np.ndarray, box) -> np.ndarray | None:
    """Absolute texture/noise features of one box (x0, y0, x1, y1) in normalised coordinates."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0, x1, y1 = max(0, x0 - 3), max(0, y0 - 3), min(W, x1 + 3), min(H, y1 + 3)
    if x1 - x0 < 8 or y1 - y0 < 6:
        return None
    patch = img[y0:y1, x0:x1].astype(np.float32)
    g = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    r_med = g - cv2.medianBlur(g.astype(np.uint8), 3).astype(np.float32)
    r_gau = g - cv2.GaussianBlur(g, (0, 0), 1.0)
    lap = cv2.Laplacian(g, cv2.CV_32F)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    gm = np.sqrt(gx * gx + gy * gy)
    # background vs ink split (Otsu): edits change ink sharpness and background noise differently
    _, ink = cv2.threshold(g.astype(np.uint8), 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    bg = ink == 0
    bg_noise = float(r_gau[bg].std()) if bg.sum() > 20 else float(r_gau.std())
    ink_frac = float(ink.mean())
    lab = cv2.cvtColor(patch.astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    chroma_res = np.sqrt((lab[..., 1] - cv2.GaussianBlur(lab[..., 1], (0, 0), 1.0)) ** 2 +
                         (lab[..., 2] - cv2.GaussianBlur(lab[..., 2], (0, 0), 1.0)) ** 2)
    k = lambda x: float(((x - x.mean()) ** 4).mean() / (x.var() ** 2 + 1e-6))
    # surrounding ring (context): noise just outside the box
    rx0, ry0 = max(0, x0 - (x1 - x0) // 3), max(0, y0 - (y1 - y0))
    rx1, ry1 = min(W, x1 + (x1 - x0) // 3), min(H, y1 + (y1 - y0))
    ring = cv2.cvtColor(img[ry0:ry1, rx0:rx1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    ring_noise = float((ring - cv2.GaussianBlur(ring, (0, 0), 1.0)).std())
    return np.array([
        r_med.std(), np.abs(r_med).mean(), k(r_med), np.percentile(np.abs(r_med), 99),
        float((np.abs(r_gau) < 0.5).mean()), r_gau.std(), lap.var() ** 0.5,
        np.percentile(gm, 50), np.percentile(gm, 90), np.percentile(gm, 99),
        bg_noise, bg_noise / (ring_noise + 1e-3), ink_frac,
        float(np.percentile(g, 5)), float(np.percentile(g, 95)), chroma_res.mean(), chroma_res.std(),
        float(lab[..., 1].std()), float(lab[..., 2].std()),
    ], dtype=np.float32)


FEATURE_NAMES = ["res_med_std", "res_med_mad", "res_med_kurt", "res_med_p99", "flat_frac", "res_gau_std",
                 "lap_rms", "grad_p50", "grad_p90", "grad_p99", "bg_noise", "bg_vs_ring_noise", "ink_frac",
                 "dark_p5", "light_p95", "chroma_res_mean", "chroma_res_std", "a_std", "b_std"]


def field_features(img: np.ndarray, boxes: list) -> tuple[np.ndarray, list[int]]:
    """Features of each box, made relative to the median over all boxes on the same card."""
    raws, keep = [], []
    for i, b in enumerate(boxes):
        f = _raw_feats(img, b)
        if f is not None:
            raws.append(f)
            keep.append(i)
    if len(raws) < 2:
        return np.zeros((0, 2 * len(FEATURE_NAMES)), np.float32), []
    R = np.stack(raws)
    med = np.median(R, axis=0)
    rel = (R - med) / (np.abs(med) + 1e-3)
    return np.hstack([R, rel]).astype(np.float32), keep


def load_model():
    global _MODEL
    if _MODEL is None:
        if not MODEL_PATH.exists():
            _MODEL = False
        else:
            import xgboost as xgb
            b = xgb.Booster()
            b.load_model(str(MODEL_PATH))
            meta_p = MODEL_PATH.with_suffix(".meta.json")
            meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
            _MODEL = (b, meta)
    return _MODEL or None


def score_card(img_bgr: np.ndarray, ocr_boxes: list) -> dict | None:
    """ocr_boxes in ORIGINAL image coordinates (x0, y0, x1, y1). Returns None if model missing."""
    m = load_model()
    if m is None or img_bgr is None or len(ocr_boxes) < 2:
        return None
    import xgboost as xgb
    booster, meta = m
    img, s = normalise(img_bgr)
    boxes = [[v * s for v in b] for b in ocr_boxes]
    X, keep = field_features(img, boxes)
    if not keep:
        return None
    p = booster.predict(xgb.DMatrix(X, feature_names=[f"{n}" for n in FEATURE_NAMES] + [f"rel_{n}" for n in FEATURE_NAMES]))
    order = np.argsort(-p)
    top = [int(keep[i]) for i in order[:3]]
    card = float(np.mean(np.sort(p)[-2:])) if len(p) >= 2 else float(p.max())
    return {"score": card, "top_boxes": top, "top_probs": [round(float(p[i]), 3) for i in order[:3]],
            "threshold": meta.get("threshold", 0.5), "meta": meta}
