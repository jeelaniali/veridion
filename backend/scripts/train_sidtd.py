"""Train the field-level forgery classifier on SIDTD (CPU, ~5-10 min).
Usage (from backend/):  .venv/bin/python -I scripts/train_sidtd.py ../data/datasets/sidtd/templates
Writes backend/models/sidtd_field_forgery.json (+ .meta.json). Splits by ORIGINAL card (a forged card
and its genuine source never fall on different sides of the split)."""
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import cv2
import numpy as np
import xgboost as xgb
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

from app.forgery_model import FEATURE_NAMES, MODEL_PATH, _raw_feats, field_features, normalise

ROOT = Path(sys.argv[1]).resolve()
NONTEXT = {"photo", "signature", "face", "image", "picture", "ghost", "hologram"}
t_start = time.time()


def bbox(shape):
    if shape["name"] == "rect":
        return [shape["x"], shape["y"], shape["x"] + shape["width"], shape["y"] + shape["height"]]
    xs, ys = shape.get("all_points_x", []), shape.get("all_points_y", [])
    return [min(xs), min(ys), max(xs), max(ys)] if xs else None


# 1. field boxes of every genuine card
fields = {}                                   # "alb_id_00" -> {field_name: box}
for jf in sorted((ROOT / "Annotations" / "reals").glob("*.json")):
    tmpl = jf.stem
    md = json.loads(jf.read_text())["_via_img_metadata"]
    for v in md.values():
        stem = f"{tmpl}_{Path(v['filename']).stem}"
        d = {}
        for r in v["regions"]:
            name = r["region_attributes"].get("field_name", "")
            b = bbox(r["shape_attributes"])
            if b and name and name.lower() not in NONTEXT:
                d[name] = b
        if d:
            fields[stem] = d
print(f"genuine cards with field boxes: {len(fields)}")

# scale check: annotation coordinates vs actual image size
probe = next(iter(fields))
img0 = cv2.imread(str(ROOT / "Images" / "reals" / f"{probe}.jpg"))
mx = max(b[2] for b in fields[probe].values())
print(f"scale check {probe}: image width {img0.shape[1]}, max annotated x {mx}")

# 2. samples
samples = []        # (path, base_id, is_fake, tampered_field or None)
for stem in fields:
    p = ROOT / "Images" / "reals" / f"{stem}.jpg"
    if p.exists():
        samples.append((p, stem, 0, None))
for jf in sorted((ROOT / "Annotations" / "fakes").glob("*.json")):
    j = json.loads(jf.read_text())
    base = Path(j["src"]).stem
    p = ROOT / "Images" / "fakes" / f"{j['name']}.jpg"
    if base in fields and p.exists() and j["field"] in fields[base]:
        samples.append((p, base, 1, j["field"]))
print(f"samples: {sum(1 for s in samples if not s[2])} genuine, {sum(1 for s in samples if s[2])} forged")


# 3. features
def card_rows(path, base, tampered, rng, requal=None):
    img = cv2.imread(str(path))
    if img is None:
        return None
    if requal:   # augmentation: random JPEG re-compression so compression level carries no label signal
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(requal)])
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    nimg, s = normalise(img)
    names = list(fields[base])
    boxes = [[v * s for v in fields[base][n]] for n in names]
    X, keep = field_features(nimg, boxes)
    if not keep:
        return None
    kept = [names[i] for i in keep]
    y = np.array([1 if n == tampered else 0 for n in kept])
    glob = _raw_feats(nimg, [0, 0, nimg.shape[1] - 1, nimg.shape[0] - 1])
    glob_raw = _raw_feats(img, [0, 0, img.shape[1] - 1, img.shape[0] - 1])
    return X, y, kept, glob, glob_raw


rng = random.Random(0)
rows = []
for i, (p, base, fake, tf) in enumerate(samples):
    import zlib as _z
    in_test = _z.crc32(base.encode()) % 4 == 0
    rq = rng.randint(60, 95) if (not in_test and rng.random() < 0.6) else None
    r = card_rows(p, base, tf, rng, rq)
    if r is not None:
        rows.append((base, fake) + r)
    if i % 400 == 0:
        print(f"  features {i}/{len(samples)}  {time.time() - t_start:.0f}s", flush=True)

import zlib
groups = np.array([r[0] for r in rows])
is_test = np.array([zlib.crc32(g.encode()) % 4 == 0 for g in groups])     # deterministic split by original card
tr_idx, te_idx = np.nonzero(~is_test)[0], np.nonzero(is_test)[0]
tr_set, te_set = set(tr_idx), set(te_idx)


def stack(idx, rng):
    X, y = [], []
    for i in idx:
        _, fake, Xi, yi, kept, *_ = rows[i]
        sel = list(range(len(yi)))
        if fake:
            pos = [k for k in sel if yi[k] == 1]
            neg = [k for k in sel if yi[k] == 0]
            sel = pos + rng.sample(neg, min(4, len(neg)))
        else:
            sel = rng.sample(sel, min(3, len(sel)))
        X.append(Xi[sel])
        y.append(yi[sel])
    return np.vstack(X), np.concatenate(y)


Xtr, ytr = stack(tr_idx, rng)
Xte, yte = stack(te_idx, rng)
fnames = list(FEATURE_NAMES) + [f"rel_{n}" for n in FEATURE_NAMES]
print(f"field rows: train {len(ytr)} ({ytr.sum()} edited), test {len(yte)} ({yte.sum()} edited)")

clf = xgb.XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                        scale_pos_weight=(len(ytr) - ytr.sum()) / max(1, ytr.sum()), eval_metric="auc",
                        n_jobs=4, random_state=0)
clf.fit(Xtr, ytr)
p_te = clf.predict_proba(Xte)[:, 1]
field_auc = roc_auc_score(yte, p_te)
print(f"FIELD-level test AUC: {field_auc:.3f}")


# 4. card-level on held-out cards, using annotated field boxes as candidates
def card_score(i):
    p = clf.predict_proba(rows[i][2])[:, 1]
    return float(np.mean(np.sort(p)[-2:]))


cs_te = [(card_score(i), rows[i][1]) for i in te_idx]
card_auc = roc_auc_score([f for _, f in cs_te], [s for s, _ in cs_te])
real_tr = sorted(card_score(i) for i in tr_idx if rows[i][1] == 0)
thr = float(np.percentile(real_tr, 90))        # aim ~10% genuine flagged
te_real = [s for s, f in cs_te if f == 0]
te_fake = [s for s, f in cs_te if f == 1]
ff = float(np.mean(np.array(te_real) >= thr))
catch = float(np.mean(np.array(te_fake) >= thr))
print(f"CARD-level test AUC (annotated fields): {card_auc:.3f}; threshold {thr:.3f}: "
      f"caught {catch:.0%} forged, wrongly flagged {ff:.0%} genuine (n={len(te_real)} genuine, {len(te_fake)} forged)")

# 5. shortcut sanity check: whole-image features, with and without our normalisation
yy = np.array([r[1] for r in rows])
for label, col in (("ORIGINAL images (JPEG history intact)", 6), ("NORMALISED images", 5)):
    G = np.stack([r[col] for r in rows])
    lr = LogisticRegression(max_iter=2000).fit(G[tr_idx], yy[tr_idx])
    print(f"shortcut check, whole-image features on {label}: AUC {roc_auc_score(yy[te_idx], lr.predict_proba(G[te_idx])[:, 1]):.3f}")


# 6. STRICT, shortcut-free checks on held-out cards
#  a) within forged cards only: edited field vs the untouched fields of the SAME card (same compression)
pw, yw, loc_hits, loc_n = [], [], 0, 0
for i in te_idx:
    if rows[i][1] != 1:
        continue
    p = clf.predict_proba(rows[i][2])[:, 1]
    yv = rows[i][3]
    pw += list(p); yw += list(yv)
    if yv.sum():
        loc_n += 1
        loc_hits += int(yv[int(np.argmax(p))] == 1)
within_auc = roc_auc_score(yw, pw)
n_fields = np.mean([len(rows[i][3]) for i in te_idx if rows[i][1] == 1])
print(f"STRICT a) within forged cards, edited vs untouched field AUC: {within_auc:.3f}")
print(f"STRICT b) localisation: top field is the edited one in {loc_hits}/{loc_n} = {loc_hits / loc_n:.0%} (chance ~{1 / n_fields:.0%})")
#  c) genuine test cards re-saved at the forgeries' JPEG quality (75) -> identical compression history
import io
from PIL import Image
eq_real = []
for i in te_idx:
    if rows[i][1] != 0:
        continue
    base = rows[i][0]
    pth = ROOT / "Images" / "reals" / f"{base}.jpg"
    buf = io.BytesIO(); Image.open(pth).convert("RGB").save(buf, "JPEG", quality=75)
    img = cv2.imdecode(np.frombuffer(buf.getvalue(), np.uint8), cv2.IMREAD_COLOR)
    nimg, s_ = normalise(img)
    names = list(fields[base])
    X, keep = field_features(nimg, [[v * s_ for v in fields[base][n]] for n in names])
    if keep:
        eq_real.append(float(np.mean(np.sort(clf.predict_proba(X)[:, 1])[-2:])))
eq_auc = roc_auc_score([0] * len(eq_real) + [1] * len(te_fake), eq_real + te_fake)
eq_ff = float(np.mean(np.array(eq_real) >= thr))
print(f"STRICT c) genuine cards re-saved at q75 (same compression as forgeries): card AUC {eq_auc:.3f}; "
      f"wrongly flagged {eq_ff:.0%} at threshold {thr:.3f}")

# importance
imp = sorted(zip(fnames, clf.feature_importances_), key=lambda t: -t[1])[:8]
print("top features:", ", ".join(f"{n} {v:.3f}" for n, v in imp))

MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
clf.get_booster().feature_names = fnames
clf.get_booster().save_model(str(MODEL_PATH))
meta = {"trained_on": "SIDTD templates (forged versions of MIDV-2020 IDs)", "split": "by original card, 75/25",
        "field_auc": round(field_auc, 3), "card_auc_annotated_fields": round(card_auc, 3),
        "threshold": round(thr, 4), "test_catch_rate": round(catch, 3), "test_false_flag_rate": round(ff, 3),
        "n_train_rows": int(len(ytr)), "strict_within_forged_auc": round(within_auc, 3),
        "strict_localisation_top1": round(loc_hits / loc_n, 3), "strict_equalised_compression_card_auc": round(eq_auc, 3),
        "strict_equalised_false_flag_rate": round(eq_ff, 3), "n_test_cards": len(cs_te), "model": "XGBoost 400 trees depth 4",
        "features": fnames, "note": "Shortcut removed: non-integer resize + per-card relative features; "
                                    "negatives include untouched fields of forged cards."}
MODEL_PATH.with_suffix(".meta.json").write_text(json.dumps(meta, indent=1))
print(f"saved {MODEL_PATH} in {time.time() - t_start:.0f}s")
