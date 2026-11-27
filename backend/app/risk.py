"""Risk fusion model: XGBoost on the 13 agent features, isotonic-calibrated.

HONESTY NOTE: there is no labelled real-world video-KYC fraud data in this project. The model
is trained at startup on a SYNTHETIC labelled set whose per-class distributions are written
below by hand (they encode analyst priors, not measurements). Its probabilities are therefore
"calibrated to the synthetic priors", not to real fraud rates, and no accuracy is claimed.

Per-class feature distributions (Beta with the given mean, concentration K; unlisted = BASE):
  genuine              (38%) everything low (~0.08-0.15)
  genuine_poor_capture (14%) noisy liveness: deepfake .30 replay .25 flash .40 challenge .35,
                             face_mismatch .35 field_mismatch .30 doc_tamper .20  -> label 0
  replay               (9%)  replay .80 flash .75 challenge .60 deepfake .35
  injection_swap       (9%)  camera .85 deepfake .75 flash .70 challenge .40 network .55 behaviour .60
  tampered_document    (8%)  doc_tamper .80 field_mismatch .60 face_mismatch .45
  ai_document          (8%)  doc_tamper .75 field_mismatch .35 face_mismatch .50
  synthetic_ring_mule  (14%) device_reuse .85 velocity .70 ring .85 network .40 behaviour .45
Overlap/noise: 20% of fraud rows are "stealthy" (their tell-tale features shrunk by half),
6% of genuine rows get one spurious high feature, Gaussian jitter, 1.5% label noise.

Contributions: exact TreeSHAP from xgboost (`pred_contribs=True`, no shap library), in log-odds,
then converted to probability points by distributing (p - base) in proportion to each feature's
contribution. Interval: 12 bootstrap models (each isotonic-calibrated on its out-of-bag rows),
5th-95th percentile, widened to contain p.
"""
from __future__ import annotations

import threading
import time

import numpy as np
import xgboost as xgb
from sklearn.calibration import CalibratedClassifierCV
from sklearn.isotonic import IsotonicRegression

from app.schemas import FEATURE_LABELS, FEATURES

SEED = 20261127
N_ROWS = 6000
N_TREES = 150
DEPTH = 3
N_BOOT = 12
K = 8.0
BASE = {"camera": .06, "deepfake": .12, "replay": .10, "flash": .14, "challenge": .12, "doc_tamper": .10,
        "field_mismatch": .12, "face_mismatch": .15, "device_reuse": .08, "velocity": .06, "network": .12,
        "behaviour": .12, "ring": .06}
CLASSES = [
    # name, share, label, overrides
    ("genuine", .38, 0, {}),
    ("genuine_poor_capture", .14, 0, {"deepfake": .30, "replay": .25, "flash": .40, "challenge": .35,
                                      "face_mismatch": .35, "field_mismatch": .30, "doc_tamper": .20}),
    ("replay", .09, 1, {"replay": .80, "flash": .75, "challenge": .60, "deepfake": .35}),
    ("injection_swap", .09, 1, {"camera": .85, "deepfake": .75, "flash": .70, "challenge": .40,
                                "network": .55, "behaviour": .60, "face_mismatch": .30}),
    ("tampered_document", .08, 1, {"doc_tamper": .80, "field_mismatch": .60, "face_mismatch": .45}),
    ("ai_document", .08, 1, {"doc_tamper": .75, "field_mismatch": .35, "face_mismatch": .50}),
    ("synthetic_ring_mule", .14, 1, {"device_reuse": .85, "velocity": .70, "ring": .85, "network": .40,
                                     "behaviour": .45, "face_mismatch": .25}),
]

MODEL_INFO: dict = {
    "name": "XGBoost gradient-boosted trees + isotonic calibration",
    "trees": N_TREES, "depth": DEPTH, "features": FEATURES, "monotone": "non-decreasing in every feature",
    "calibration": "isotonic regression, CalibratedClassifierCV(cv=3)",
    "explanations": "exact TreeSHAP via xgboost pred_contribs (log-odds), converted to probability points",
    "interval": f"{N_BOOT} bootstrap models, 5th-95th percentile",
    "training_rows": N_ROWS, "training_data": "synthetic, hand-specified per-class distributions (see risk.py)",
    "classes": [c[0] for c in CLASSES],
    "note": "Trained on synthetic data only; probabilities reflect analyst priors, not measured fraud rates. No accuracy is claimed.",
    "trained": False,
}

_lock = threading.Lock()
_state: dict = {}


def make_training_set(n: int = N_ROWS, seed: int = SEED):
    rng = np.random.default_rng(seed)
    shares = np.array([c[1] for c in CLASSES])
    counts = np.floor(shares / shares.sum() * n).astype(int)
    counts[0] += n - counts.sum()
    X, y, cls = [], [], []
    for (name, _, label, over), cnt in zip(CLASSES, counts):
        means = np.array([over.get(f, BASE[f]) for f in FEATURES])
        tell = np.array([f in over for f in FEATURES])
        a = np.clip(means * K, 0.3, None)
        b = np.clip((1 - means) * K, 0.3, None)
        rows = rng.beta(a, b, size=(cnt, len(FEATURES)))
        if label == 1:
            stealth = rng.random(cnt) < 0.20
            rows[np.ix_(stealth, tell)] *= 0.5
        else:
            spur = np.where(rng.random(cnt) < 0.06)[0]
            cols = rng.integers(0, len(FEATURES), size=len(spur))
            rows[spur, cols] = rng.beta(0.6 * K, 0.4 * K, size=len(spur))
        rows += rng.normal(0, 0.03, rows.shape)
        X.append(np.clip(rows, 0, 1))
        y.append(np.full(cnt, label))
        cls += [name] * cnt
    X = np.vstack(X).astype(np.float32)
    y = np.concatenate(y)
    flip = rng.random(len(y)) < 0.015
    y[flip] = 1 - y[flip]
    perm = rng.permutation(len(y))
    return X[perm], y[perm], np.array(cls)[perm]


def _clf(seed: int, n_trees: int = N_TREES) -> xgb.XGBClassifier:
    return xgb.XGBClassifier(n_estimators=n_trees, max_depth=DEPTH, learning_rate=0.1, subsample=0.9,
                             colsample_bytree=0.9, min_child_weight=3, random_state=seed, n_jobs=2,
                             tree_method="hist", eval_metric="logloss",
                             monotone_constraints="(" + ",".join("1" for _ in FEATURES) + ")")


def train() -> dict:
    with _lock:
        if _state.get("ready"):
            return MODEL_INFO
        t0 = time.perf_counter()
        X, y, _ = make_training_set()
        full = _clf(SEED).fit(X, y)
        cal = CalibratedClassifierCV(_clf(SEED + 1), method="isotonic", cv=3).fit(X, y)
        rng = np.random.default_rng(SEED + 2)
        boots = []
        n = len(y)
        for i in range(N_BOOT):
            idx = rng.integers(0, n, n)
            oob = np.setdiff1d(np.arange(n), idx)
            m = _clf(SEED + 10 + i, n_trees=100).fit(X[idx], y[idx])
            iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(m.predict_proba(X[oob])[:, 1], y[oob])
            boots.append((m, iso))
        p_train = np.clip(cal.predict_proba(X)[:, 1], 0.01, 0.99)
        _state.update(full=full, booster=full.get_booster(), cal=cal, boots=boots,
                      base=float(p_train.mean()), ready=True)
        MODEL_INFO.update(trained=True, trained_in_s=round(time.perf_counter() - t0, 2),
                          base_rate=round(float(p_train.mean()), 3), fraud_share=round(float(y.mean()), 3))
        return MODEL_INFO


def _vec(features: dict) -> np.ndarray:
    return np.array([[float(np.clip(features.get(f, 0.2), 0, 1)) for f in FEATURES]], dtype=np.float32)


def predict_p(features: dict) -> float:
    train()
    return float(np.clip(_state["cal"].predict_proba(_vec(features))[0, 1], 0.01, 0.99))


def contributions(features: dict, p: float | None = None) -> list[dict]:
    """All features, sorted by |value|; values are probability points summing to (p - base)."""
    train()
    x = _vec(features)
    p = predict_p(features) if p is None else p
    raw = _state["booster"].predict(xgb.DMatrix(x, feature_names=FEATURES), pred_contribs=True)[0][:-1]
    delta = p - _state["base"]
    total = float(raw.sum())
    if abs(total) > 1e-6 and total * delta > 0:
        vals = raw * (delta / total)
    else:  # signs disagree (calibration plateau): spread by magnitude, keep each feature's direction
        mag = np.abs(raw).sum()
        vals = raw / mag * abs(delta) if mag > 1e-9 else np.zeros_like(raw)
    out = [{"feature": f, "label": FEATURE_LABELS[f], "value": round(float(v), 4),
            "input": round(float(x[0, i]), 3), "shap_logodds": round(float(raw[i]), 4)}
           for i, (f, v) in enumerate(zip(FEATURES, vals))]
    out.sort(key=lambda d: -abs(d["value"]))
    return out


def interval(features: dict, p: float | None = None) -> list[float]:
    train()
    x = _vec(features)
    p = predict_p(features) if p is None else p
    ps = [float(iso.predict(m.predict_proba(x)[:, 1])[0]) for m, iso in _state["boots"]]
    lo, hi = np.percentile(ps, [5, 95])
    lo, hi = min(float(lo), p), max(float(hi), p)
    return [round(max(0.0, lo), 3), round(min(1.0, hi), 3)]


def score(features: dict) -> dict:
    p = predict_p(features)
    return {"p": round(p, 3), "interval": interval(features, p), "contributions": contributions(features, p),
            "base": round(_state["base"], 3)}


def counterfactual(features: dict, feature: str, value: float = 0.05) -> float:
    f2 = dict(features)
    f2[feature] = value
    return round(predict_p(f2), 3)
