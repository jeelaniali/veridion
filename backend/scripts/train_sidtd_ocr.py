"""Retrain the field-forgery model on OCR text lines: the same candidates the app scores at runtime.
v1 (train_sidtd.py) learned on hand-annotated field boxes and flagged every card when fed OCR lines.
Here every SIDTD card goes through the app's own OCR (RapidOCR via app.agents.document._run_ocr, image
downscaled to <=1400 px like analyze_document). An OCR line is "edited" if it overlaps the annotated
edited field. Split by original card; JPEG re-compression augmentation on training cards.
Usage (from backend/): .venv/bin/python -I scripts/train_sidtd_ocr.py ../data/datasets/sidtd/templates
OCR results are cached in backend/data/sidtd_ocr_cache.json so re-runs are fast."""
import io
import json
import random
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import cv2
import numpy as np
import xgboost as xgb
from PIL import Image
from sklearn.metrics import roc_auc_score

from app.agents.document import _run_ocr
from app.forgery_model import FEATURE_NAMES, MODEL_PATH, field_features, normalise

ROOT = Path(sys.argv[1]).resolve()
CACHE = HERE / "data" / "sidtd_ocr_cache.json"
NONTEXT = {"photo", "signature", "face", "image", "picture", "ghost", "hologram"}
t0 = time.time()
rng = random.Random(0)


def bbox(sh):
    if sh["name"] == "rect":
        return [sh["x"], sh["y"], sh["x"] + sh["width"], sh["y"] + sh["height"]]
    xs, ys = sh.get("all_points_x", []), sh.get("all_points_y", [])
    return [min(xs), min(ys), max(xs), max(ys)] if xs else None


fields = {}
for jf in sorted((ROOT / "Annotations" / "reals").glob("*.json")):
    for v in json.loads(jf.read_text())["_via_img_metadata"].values():
        d = {r["region_attributes"].get("field_name", ""): bbox(r["shape_attributes"]) for r in v["regions"]}
        fields[f"{jf.stem}_{Path(v['filename']).stem}"] = {k: b for k, b in d.items() if k and b and k.lower() not in NONTEXT}

samples = [(ROOT / "Images" / "reals" / f"{s}.jpg", s, 0, None) for s in fields]
for jf in sorted((ROOT / "Annotations" / "fakes").glob("*.json")):
    j = json.loads(jf.read_text())
    base = Path(j["src"]).stem
    if base in fields and j["field"] in fields[base]:
        samples.append((ROOT / "Images" / "fakes" / f"{j['name']}.jpg", base, 1, j["field"]))
samples = [s for s in samples if s[0].exists()]
print(f"{len(samples)} cards", flush=True)

cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}


def load_1400(path, q=None):
    img = cv2.imread(str(path))
    if q:
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(q)])
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    s = min(1.0, 1400 / img.shape[1])
    if s < 1:
        img = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    return img, s


def overlap(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    return ix * iy / area                       # fraction of the OCR line inside the field


def card(path, base, tampered, q=None):
    key = str(path.name) + (f"@q{q}" if q else "")
    img, s = load_1400(path, q)
    if key not in cache:
        cache[key] = [it["box"] for it in _run_ocr(img)]
    boxes = cache[key]
    if len(boxes) < 3:
        return None
    nimg, ns = normalise(img)
    X, keep = field_features(nimg, [[v * ns for v in b] for b in boxes])
    if not keep:
        return None
    y = np.zeros(len(keep), int)
    if tampered:
        fb = [v * s for v in fields[base][tampered]]
        y = np.array([1 if overlap(boxes[i], fb) >= 0.4 else 0 for i in keep])
    return X, y


rows = []
for i, (p, base, fake, tf) in enumerate(samples):
    test = zlib.crc32(base.encode()) % 4 == 0
    q = rng.randint(60, 95) if (not test and rng.random() < 0.5) else None
    r = card(p, base, tf, q)
    if r is not None and (not fake or r[1].sum() > 0 or test):
        rows.append((base, fake, test, r[0], r[1]))
    if i % 200 == 0:
        print(f"  ocr+features {i}/{len(samples)} {time.time() - t0:.0f}s", flush=True)
        CACHE.write_text(json.dumps(cache))
CACHE.write_text(json.dumps(cache))

tr = [r for r in rows if not r[2]]
te = [r for r in rows if r[2]]
Xtr = np.vstack([r[3] for r in tr]); ytr = np.concatenate([r[4] for r in tr])
print(f"train lines {len(ytr)} ({ytr.sum()} edited) from {len(tr)} cards; test cards {len(te)}", flush=True)
fnames = list(FEATURE_NAMES) + [f"rel_{n}" for n in FEATURE_NAMES]
clf = xgb.XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                        scale_pos_weight=(len(ytr) - ytr.sum()) / max(1, ytr.sum()), n_jobs=4, random_state=0)
clf.fit(Xtr, ytr)


def cscore(X):
    p = clf.predict_proba(X)[:, 1]
    return float(np.mean(np.sort(p)[-2:])), p


# card threshold: 90th percentile of training genuine cards
thr = float(np.percentile([cscore(r[3])[0] for r in tr if not r[1]], 90))
te_s = [(cscore(r[3])[0], r[1]) for r in te]
auc = roc_auc_score([f for _, f in te_s], [s for s, _ in te_s])
catch = np.mean([s >= thr for s, f in te_s if f]); ff = np.mean([s >= thr for s, f in te_s if not f])
yw, pw, hit, n = [], [], 0, 0
for r in te:
    if r[1] and r[4].sum():
        _, p = cscore(r[3]); yw += list(r[4]); pw += list(p); n += 1; hit += int(r[4][int(np.argmax(p))] == 1)
within = roc_auc_score(yw, pw)
# equalised compression: genuine test cards re-saved at q75 like the forgeries
eq = []
for r in te:
    if not r[1]:
        c = card(ROOT / "Images" / "reals" / f"{r[0]}.jpg", r[0], None, 75)
        if c is not None:
            eq.append(cscore(c[0])[0])
eq_auc = roc_auc_score([0] * len(eq) + [1] * sum(1 for _, f in te_s if f), eq + [s for s, f in te_s if f])
eq_ff = float(np.mean(np.array(eq) >= thr))
CACHE.write_text(json.dumps(cache))
print(f"OCR-LINE model | card AUC {auc:.3f}; thr {thr:.3f}: caught {catch:.0%}, genuine flagged {ff:.0%}")
print(f"STRICT within forged cards AUC {within:.3f}; localisation {hit}/{n} = {hit / max(1, n):.0%}")
print(f"STRICT equalised compression: card AUC {eq_auc:.3f}, genuine flagged {eq_ff:.0%}")

clf.get_booster().feature_names = fnames
clf.get_booster().save_model(str(MODEL_PATH))
meta = {"version": 2, "candidates": "OCR text lines (RapidOCR, as at runtime)", "trained_on": "SIDTD templates",
        "split": "by original card (crc32 % 4 == 0 is test)", "threshold": round(thr, 4),
        "card_auc": round(auc, 3), "catch_rate": round(float(catch), 3), "false_flag_rate": round(float(ff), 3),
        "within_forged_auc": round(within, 3), "localisation_top1": round(hit / max(1, n), 3),
        "equalised_compression_card_auc": round(eq_auc, 3), "equalised_false_flag_rate": round(eq_ff, 3),
        "n_test_cards": len(te), "features": fnames}
MODEL_PATH.with_suffix(".meta.json").write_text(json.dumps(meta, indent=1))
print(f"saved in {time.time() - t0:.0f}s")
