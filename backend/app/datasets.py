"""Dataset Lab: run Veridion's real detectors on public research datasets, live.

Datasets live under VERIDION_DATA (default <repo>/data/datasets), downloaded separately and never
committed. Each run draws a fresh stratified random sample, runs the detector that matches the
dataset, and returns per-item verdicts plus metrics. Real faces are biometric data: the API only
serves small thumbnails to the local UI and nothing is stored.
"""
from __future__ import annotations

import base64
import csv
import io
import math
import os
import random
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("VERIDION_DATA", REPO / "data" / "datasets"))
MODELS = Path(__file__).resolve().parents[1] / "models"
SFACE_T = 0.363  # OpenCV SFace cosine threshold
IMG_EXT = {".jpg", ".jpeg", ".png"}

DATASETS = {
    "replay_axon": {
        "title": "Axon Labs replay attacks",
        "tests": "Screen-replay detection",
        "detector": "MiniFASNet-V2 spoof model (replay agent)",
        "source": "Kaggle axondata/liveness-detection-real-and-display-attacks-5k + AxonData Selfie-ID selfies as extra genuine faces",
        "licence": "CC BY-NC 4.0 (public sample of a paid set)",
        "url": "https://www.kaggle.com/datasets/axondata/liveness-detection-real-and-display-attacks-5k",
        "unit": "image", "genuine_label": "Real selfie", "attack_label": "Screen replay",
        "note": "Replay frames come from 5 videos, so attack frames are correlated: indicative, not a benchmark.",
    },
    "selfie_id": {
        "title": "Selfie vs ID photo",
        "tests": "Face match (selfie vs ID)",
        "detector": "YuNet + SFace face match (document agent)",
        "source": "HuggingFace AxonData/Selfie_and_Official_ID_Photo_Dataset (incl. South Asia folder)",
        "licence": "Treat as CC BY-NC (sample of a paid set)",
        "url": "https://huggingface.co/datasets/AxonData/Selfie_and_Official_ID_Photo_Dataset",
        "unit": "pair", "genuine_label": "Same person", "attack_label": "Different person",
        "note": "Impostor pairs are ID photo of one person vs selfie of another (a stolen-ID attempt).",
    },
    "lfw": {
        "title": "Labeled Faces in the Wild",
        "tests": "Face match (standard benchmark)",
        "detector": "YuNet + SFace face match",
        "source": "Kaggle jessicali9530/lfw-dataset (official pairs.csv)",
        "licence": "Research use",
        "url": "https://www.kaggle.com/datasets/jessicali9530/lfw-dataset",
        "unit": "pair", "genuine_label": "Same person", "attack_label": "Different person",
        "note": "Mostly Western celebrities: says little about South Asian faces.",
    },
    "sidtd": {
        "title": "SIDTD forged ID documents",
        "tests": "Document forgery detection",
        "detector": "Document forensics agent (ELA, copy-move, font, noise, EXIF, QR)",
        "source": "SIDTD templates (forged versions of MIDV-2020 IDs, 10 countries)",
        "licence": "Research use (licence differs across sources)",
        "url": "https://github.com/Oriolrt/SIDTD_Dataset",
        "unit": "document", "genuine_label": "Genuine ID", "attack_label": "Forged ID",
        "note": "Forgeries are crop-and-replace and inpainting edits of field text; faces are AI-generated.",
    },
    "aadhaar_synth": {
        "title": "Synthetic Aadhaar cards",
        "tests": "Aadhaar reading + copy-move on an unseen layout",
        "detector": "Document forensics agent (OCR fields, Verhoeff, copy-move)",
        "source": "Mendeley wk6n8fhx3c (200 synthetic Aadhaar fronts/backs, 5 augmentations)",
        "licence": "CC BY 4.0",
        "url": "https://data.mendeley.com/datasets/wk6n8fhx3c",
        "unit": "document", "genuine_label": "Clean card", "attack_label": "Copy-move edit",
        "note": "Attacks are made on the fly: a block of the card is duplicated elsewhere, as a forger would.",
    },
    "wilddeepfake": {
        "title": "WildDeepfake",
        "tests": "Face-swap deepfake detection",
        "detector": "Deepfake agent (heuristic artifact detector)",
        "source": "HuggingFace xingjunm/WildDeepfake (small test subset)",
        "licence": "Research use (internet-sourced videos)",
        "url": "https://huggingface.co/datasets/xingjunm/WildDeepfake",
        "unit": "image", "genuine_label": "Real face", "attack_label": "Deepfake face",
        "note": "Our deepfake check is a heuristic placeholder; this dataset shows how far it is from a trained model.",
    },
}


# ------------------------------------------------------------------ helpers

def _imgs(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in IMG_EXT and not p.name.startswith("."))


def _load(p: Path, maxw: int = 1280):
    img = cv2.imread(str(p))
    if img is None:
        return None
    h, w = img.shape[:2]
    if w > maxw:
        img = cv2.resize(img, (maxw, int(h * maxw / w)), interpolation=cv2.INTER_AREA)
    return img


def _thumb(img, side: int = 220) -> str | None:
    if img is None:
        return None
    h, w = img.shape[:2]
    s = side / max(h, w)
    if s < 1:
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode() if ok else None


def _video_frames(p: Path, n: int = 6) -> list:
    cap = cv2.VideoCapture(str(p))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    out = []
    for i in range(n):
        if total:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((i + 0.5) * total / n))
        ok, f = cap.read()
        if ok:
            h, w = f.shape[:2]
            if w > 1280:
                f = cv2.resize(f, (1280, int(h * 1280 / w)))
            out.append(f)
    cap.release()
    return out


def _auc(pos: list[float], neg: list[float]) -> float | None:
    if not pos or not neg:
        return None
    tot = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return round(tot / (len(pos) * len(neg)), 3)


@lru_cache(maxsize=1)
def _face_models():
    det = cv2.FaceDetectorYN.create(str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.7)
    rec = cv2.FaceRecognizerSF.create(str(MODELS / "face_recognition_sface_2021dec.onnx"), "")
    return det, rec


def _embed(img):
    if img is None:
        return None
    det, rec = _face_models()
    h, w = img.shape[:2]
    det.setInputSize((w, h))
    _, faces = det.detect(img)
    if faces is None or len(faces) == 0:
        return None
    f = max(faces, key=lambda r: r[2] * r[3])
    return rec.feature(rec.alignCrop(img, f))


def _cos(a, b) -> float:
    _, rec = _face_models()
    return float(rec.match(a, b, cv2.FaceRecognizerSF_FR_COSINE))


# ------------------------------------------------------------------ pools (what exists on disk)

def _pool(ds: str) -> tuple[list, list]:
    """(genuine, attack) lists of item specs. Cheap: paths only."""
    if ds == "replay_axon":
        root = DATA / "replay_axon"
        gen = [("img", p) for p in _imgs(root) if p.parent.name == "Real"]
        gen += [("img", p) for p in _imgs(DATA / "selfie_id")
                if p.stem.lower().startswith(("phone", "webcam")) and "public sample" not in str(p)]
        vids = sorted(p for p in root.rglob("*") if p.parent.name == "Screen" and p.suffix.lower() in (".mp4", ".mov"))
        att = [("vid", v, i) for v in vids for i in range(6)]
        return gen, att
    if ds == "selfie_id":
        people = []
        for d in sorted((DATA / "selfie_id").glob("*/*")):
            if not d.is_dir() or "public sample" in str(d):
                continue
            ids = [p for p in d.iterdir() if p.stem in ("National_ID", "Passport")]
            sel = [p for p in d.iterdir() if p.stem.lower().startswith(("phone", "webcam"))]
            if ids and sel:
                people.append((ids, sel))
        gen = [("pair", i, s) for ids, sel in people for i in ids for s in sel]
        att = [("pair", a[0][0], b[1][0]) for ai, a in enumerate(people) for bi, b in enumerate(people) if ai != bi]
        return gen, att
    if ds == "lfw":
        root = DATA / "lfw"
        pairs = root / "pairs.csv"
        imgdir = root / "lfw-deepfunneled" / "lfw-deepfunneled"
        if not imgdir.is_dir():
            imgdir = root / "lfw-deepfunneled"
        if not pairs.exists() or not imgdir.is_dir():
            return [], []
        gen, att = [], []
        ip = lambda n, k: imgdir / n / f"{n}_{int(k):04d}.jpg"
        with open(pairs, newline="") as fh:
            for r in list(csv.reader(fh))[1:]:
                r = [x for x in r if x]
                if len(r) == 3:
                    gen.append(("pair", ip(r[0], r[1]), ip(r[0], r[2])))
                elif len(r) == 4:
                    att.append(("pair", ip(r[0], r[1]), ip(r[2], r[3])))
        return gen, att
    if ds == "sidtd":
        root = DATA / "sidtd" / "templates" / "Images"
        return [("doc", p) for p in _imgs(root / "reals")], [("doc", p) for p in _imgs(root / "fakes")]
    if ds == "aadhaar_synth":
        fronts = [p for p in _imgs(DATA / "aadhaar_synth") if "front" in p.name]
        return [("doc", p) for p in fronts], [("copymove", p) for p in fronts]
    if ds == "wilddeepfake":
        root = DATA / "wilddeepfake"
        gen = [("img", p) for p in _imgs(root / "real_test")]
        att = [("img", p) for p in _imgs(root / "fake_test")]
        return gen, att
    return [], []


def list_datasets() -> list[dict]:
    out = []
    for k, meta in DATASETS.items():
        g, a = _pool(k)
        out.append({"id": k, **meta, "available": bool(g and a),
                    "counts": {"genuine": len(g), "attack": len(a)}})
    return out


# ------------------------------------------------------------------ scoring one item

def _copy_move(img, rng: random.Random):
    h, w = img.shape[:2]
    bw, bh = w // 5, h // 6
    x0, y0 = rng.randint(w // 10, w // 2 - bw), rng.randint(h // 4, h - bh - 10)
    x1, y1 = min(w - bw - 1, x0 + w // 3 + rng.randint(0, w // 10)), rng.randint(h // 6, h - bh - 10)
    out = img.copy()
    out[y1:y1 + bh, x1:x1 + bw] = img[y0:y0 + bh, x0:x0 + bw]
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return out, buf.tobytes()


def _score(ds: str, spec, rng: random.Random) -> dict:
    kind = spec[0]
    if ds in ("replay_axon", "wilddeepfake"):
        from app.agents.liveness import deepfake_check, replay_check
        img = _video_frames(spec[1], 6)[spec[2]] if kind == "vid" else _load(spec[1])
        if img is None:
            return {"error": "unreadable"}
        sig = (replay_check if ds == "replay_axon" else deepfake_check)([img])
        risk = float(sig["score"])
        label = next((d["v"] for d in sig["details"] if "live probability" in d["k"].lower()), f"risk {risk:.2f}")
        return {"thumbs": [_thumb(img)], "score": risk, "score_label": f"risk {risk:.2f} · {label}" if ds == "replay_axon" else f"risk {risk:.2f}",
                "flag": risk >= 0.5, "summary": sig["summary"], "details": sig["details"][:6],
                "low_conf": sig["confidence"] < 0.2}
    if kind == "pair":
        a, b = _load(spec[1], 900), _load(spec[2], 900)
        ea, eb = _embed(a), _embed(b)
        if ea is None or eb is None:
            return {"thumbs": [_thumb(a), _thumb(b)], "score": 0.5, "score_label": "no face found",
                    "flag": True, "summary": "A face was not found in one of the images", "details": [],
                    "no_face": True}
        c = _cos(ea, eb)
        risk = float(np.clip(1 - (c - 0.2) / 0.33, 0, 1))
        return {"thumbs": [_thumb(a), _thumb(b)], "score": risk, "score_label": f"similarity {c:.2f} (match ≥ {SFACE_T})",
                "flag": c < SFACE_T, "summary": "Same person" if c >= SFACE_T else "Different people",
                "details": [{"k": "Cosine similarity", "v": f"{c:.3f}", "level": "ok" if c >= SFACE_T else "bad"}]}
    # documents
    from app.agents.document import analyze_document
    if kind == "copymove":
        img0 = _load(spec[1], 1400)
        img, raw = _copy_move(img0, rng)
    else:
        raw = spec[1].read_bytes()
        img = _load(spec[1], 1400)
    sig = analyze_document(raw, {}, None, "aadhaar")
    ev = sig["evidence"]
    tamper = float(sig["features"]["doc_tamper"])
    flags = [f"{r['k']}" for r in ev.get("forensics", []) if r["r"] == "Flag"]
    fields = ev.get("fields") or {}
    det = [{"k": r["k"], "v": r["v"], "level": r["level"]} for r in ev.get("forensics", [])]
    if ds == "aadhaar_synth":
        det = [{"k": "Read from card", "v": ", ".join(f"{k}: {v}" for k, v in fields.items() if v and k in ("name", "dob", "gender", "aadhaar")) or "nothing parsed",
                "level": "info"}] + det
    return {"thumbs": [_thumb(img, 300)], "score": tamper, "score_label": f"tamper {tamper:.2f}",
            "flag": tamper >= 0.5, "summary": ("Forensic flags: " + ", ".join(flags)) if flags else "No forensic flags",
            "details": det}


# ------------------------------------------------------------------ run

def run(ds: str, n: int = 24, seed: int | None = None, with_items: bool = True) -> dict:
    if ds not in DATASETS:
        raise KeyError(ds)
    gen, att = _pool(ds)
    if not gen or not att:
        raise FileNotFoundError(ds)
    n = int(max(4, min(int(n or 24), 60)))
    seed = int(seed) if seed is not None else random.randrange(1 << 30)
    rng = random.Random(seed)
    half = n // 2
    picks = [("genuine", s) for s in rng.sample(gen, min(half, len(gen)))] + \
            [("attack", s) for s in rng.sample(att, min(n - half, len(att)))]
    rng.shuffle(picks)
    meta = {"id": ds, **DATASETS[ds]}
    t0 = time.time()
    items = []
    for i, (truth, spec) in enumerate(picks):
        try:
            r = _score(ds, spec, rng)
        except Exception as e:  # one bad file must not kill the run
            r = {"error": str(e)[:120]}
        if r.get("error"):
            continue
        flag = bool(r["flag"])
        items.append({
            "id": f"{ds}-{i}", "truth": truth,
            "truth_label": meta["genuine_label"] if truth == "genuine" else meta["attack_label"],
            "verdict": "flag" if flag else "pass",
            "verdict_label": ("Flagged" if flag else "Passed") if meta["unit"] != "pair" else ("No match" if flag else "Match"),
            "score": round(float(r["score"]), 3), "score_label": r["score_label"],
            "correct": flag == (truth == "attack"),
            "thumbs": [t for t in r["thumbs"] if t], "summary": r["summary"], "details": r["details"],
        })
    pos = [it["score"] for it in items if it["truth"] == "attack"]
    neg = [it["score"] for it in items if it["truth"] == "genuine"]
    attacks, genuine = len(pos), len(neg)
    metrics = {
        "n": len(items), "attacks": attacks, "genuine": genuine,
        "accuracy": round(sum(it["correct"] for it in items) / len(items), 3) if items else None,
        "catch_rate": round(sum(1 for it in items if it["truth"] == "attack" and it["verdict"] == "flag") / attacks, 3) if attacks else None,
        "false_flag_rate": round(sum(1 for it in items if it["truth"] == "genuine" and it["verdict"] == "flag") / genuine, 3) if genuine else None,
        "auc": _auc(pos, neg),
    }
    out = {"dataset": {**meta, "available": True, "counts": {"genuine": len(gen), "attack": len(att)}},
           "seed": seed, "elapsed_s": round(time.time() - t0, 2),
           "threshold_label": ("match if similarity ≥ 0.363 (SFace)" if meta["unit"] == "pair" else
                               "flag if tamper ≥ 0.50" if meta["unit"] == "document" else "flag if risk ≥ 0.50"),
           "metrics": metrics}
    if with_items:
        out["items"] = items
    return out


def run_all(n: int = 16) -> dict:
    results = []
    for k in DATASETS:
        try:
            r = run(k, n, seed=7, with_items=False)
            results.append({"dataset": r["dataset"], "metrics": r["metrics"], "elapsed_s": r["elapsed_s"]})
        except FileNotFoundError:
            continue
    return {"results": results}
