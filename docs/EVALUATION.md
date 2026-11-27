# Evaluation

This document covers how each detector was evaluated, what the results are, and how much weight they can bear.

**Ground rules** (`PRODUCT.md`, `README.md`):

- No number here is a production accuracy figure.
- Every sample is a small public dataset, or synthetic.
- Where a result comes only from the team's earlier offline runs, and the script was not committed, this document says so.

There are two kinds of result below:

- **Team results:** reported by the team from earlier runs over the datasets, using the same scoring code as `app/datasets.py` and the agents. Those ad-hoc evaluation scripts are **not in the repo**; only `backend/scripts/train_sidtd.py` is.
- **Reproduction, 2026-11-28:** this handoff re-ran the Dataset Lab code path (`datasets.run(ds, n=60, seed)` for seeds 1, 2 and 3) on the original MacBook, to give the next team a reproducible check. n = 60 is the API maximum: 30 genuine and 30 attack items per run.

---

## 1. How the Dataset Lab measures

Code: `backend/app/datasets.py`.

- **Sampling:** each run draws a stratified random sample (half genuine, half attack) with a seed, and scores each item with the production detector.
- **Verdict thresholds** (`datasets.py:249-293`):

| Unit | Detector | Flag rule |
|---|---|---|
| image | replay, deepfake | signal score ≥ 0.5 |
| pair | face match | "no match" if SFace cosine < 0.363 |
| document | document agent | `doc_tamper` ≥ 0.5 |

  For face pairs, **a pair where either image has no detectable face counts as "no match" (flagged)**, with score 0.5.
- **Metrics** (`run`, `:331-340`):

| Metric | Definition |
|---|---|
| accuracy | share of items whose verdict was correct |
| catch rate | flagged attacks ÷ attacks |
| false-flag rate | flagged genuine ÷ genuine |
| AUC | Mann-Whitney over the raw scores (ties count ½), so it does not depend on the threshold |

- **To reproduce:**
  - in the UI, open `/lab`, pick a dataset, choose a sample size and set the seed;
  - from the API, `POST /api/datasets/{id}/run {"n": 60, "seed": 1}`;
  - from Python (in `backend/`, with the venv active): `from app import datasets; datasets.run("lfw", 60, 1, with_items=False)["metrics"]`.

---

## 2. Results summary

| Detector | Data | Team result | Reproduction (n = 60 × 3 seeds) | Verdict |
|---|---|---|---|---|
| Replay: MiniFASNet-V2 | Axon replay (5 videos) + genuine selfies | AUC 0.96–0.99; about 95% accuracy; 5–10% of genuine flagged | AUC 0.970 / 0.984 / 0.999; accuracy 0.917–0.983; catch 96.7%; false-flag 0–13.3% | Good, on a small, correlated attack sample |
| Replay: old FFT/glare heuristic | same | AUC 0.26 | not re-run | Worse than chance; replaced |
| Face match: SFace, selfie vs ID | AxonData Selfie & ID | AUC 0.99; 96.6% of genuine pairs accepted; 0% of impostors accepted; South Asia subset 91.7% of genuine pairs accepted | AUC 0.970–0.995; impostors caught 96.7–100%; genuine flagged 10–23% (mostly no-face pairs, see §4) | Good on pairs with detectable faces |
| Face match: SFace | LFW pairs | AUC 0.99; 97.7% of same-person pairs accepted; 0% of different-person pairs accepted | AUC 0.983–1.000; accuracy 0.983–1.0; false-flag 0–3.3% | Good (Western-celebrity-heavy benchmark) |
| Aadhaar field parser | Mendeley synthetic Aadhaar | name 0% → 89%, DOB 0% → 90%, number 57% → 66% (before → after the parser fix) | not re-run | Better; number reading still weak |
| "AI-generated ID" heuristic | Mendeley synthetic Aadhaar (honest digital renders) | Flagged 100% of these cards | n/a (now capped at "Check") | Cannot tell e-Aadhaar from generated → HOLD rule |
| Hand-made document forensics (before the field model) | SIDTD | Near chance, AUC about 0.5; ELA distributions identical for real and forged cards | AUC 0.491–0.588; catch 67–73%; **false-flag 63–70%** | Superseded; now advisory |
| Document agent with the live field model (v2) | SIDTD | 85–93% accuracy, 90–100% caught, 15–20% of genuine flagged, AUC 0.84–0.998 (3 seeds × 40) | accuracy 0.850–0.900; catch 93–97%; false-flag 17–23%; AUC 0.914–0.990 (§8.1) | Much better; still about 1 in 5 genuine flagged |
| Copy-move | Mendeley Aadhaar + synthetic copy-move | n/a | AUC 0.498–0.761; catch 33–53%; false-flag 7–30%. With the field model live: AUC 0.568–0.799, catch 37–57% (§8.1) | Weak and unstable; the field model does not help with block copies |
| Deepfake heuristic | WildDeepfake (subset) | AUC 0.55–0.60 | AUC 0.520–0.621; catch 7–20%; false-flag 0% | Placeholder, near chance |
| SIDTD field forgery model v2 (XGBoost on OCR lines) | SIDTD, 545 held-out cards | Card AUC 0.961; 90% caught, 4% of genuine flagged; localisation 96% | n/a (offline training metric) | Live; see §6 |
| Risk fusion (XGBoost) | synthetic only | none claimed | n/a | Encodes priors |
| Flash-response timing | 1 real MacBook camera; attacks simulated | real lag 199 ms | genuine scenario (simulated samples): lag 117 ms | Unvalidated against real attacks |

The complete reproduction output is in §8.

---

## 3. Replay detection: MiniFASNet-V2

- **Detector:** `agents/liveness.py` `replay_check` (`:841-882`).
  - 2.7× face crop, 80×80, raw 0–255 BGR;
  - softmax, with index 1 = live;
  - risk = 1 − p_live (median over frames);
  - flagged at risk ≥ 0.5.
- **Data:**
  - **Genuine:** 5 real photos from the Axon sample, plus 120 phone and webcam selfies from AxonData Selfie & ID, excluding its "public sample" folder. 125 in total.
  - **Attack:** 6 frames from each of **5 screen-replay videos**, so 30 frames.
- **Team result:** AUC 0.96–0.99, about 95% accuracy, 5–10% of genuine selfies flagged.
  - The docstring at `liveness.py:843-846` records one run: 122 real selfies vs 40 replay frames, AUC 0.989; at p_live ≥ 0.5 it accepted 94% of real faces and caught 95% of replays.
- **Reproduction:**

| Seed | AUC | Accuracy | Catch | False-flag |
|---|---|---|---|---|
| 1 | 0.984 | 0.950 | 0.967 | 0.067 |
| 2 | 0.970 | 0.917 | 0.967 | 0.133 |
| 3 | 0.999 | 0.983 | 0.967 | 0.000 |

- **Caveats:**
  - Only 5 attack videos: frames from one video are strongly correlated, so the effective attack sample is about 5.
  - The genuine faces are a different population (posed dataset selfies), not webcam captures in this app's pipeline.
  - No printed-photo attacks and no high-quality OLED replays.
  - The same frames have been viewed repeatedly while developing the detector, so these numbers are not held out.
- **Old heuristic:** `_heuristic_replay` (FFT moiré, glare, straight edges, colourfulness) scored **AUC 0.26** on the same data, worse than chance. It is now only a fallback and "context" rows.

## 4. Face match: YuNet + SFace

- **Detector:**
  - YuNet detection;
  - SFace `alignCrop` → 128-d feature → cosine similarity;
  - match at **0.363**, OpenCV's published SFace threshold (`document.py:33`, `datasets.py:26`).
- **Selfie vs ID** (`selfie_id`):
  - genuine pairs: each person's ID or passport photo × each of their selfies;
  - impostor pairs: one person's ID vs another person's first selfie.

  **Team result:** AUC 0.99; 96.6% of genuine pairs accepted; 0% of impostors accepted; **South Asia subset: 91.7% of genuine pairs accepted.**
- **LFW** (`lfw`): the official `pairs.csv`, 3000 same-person and 3000 different-person pairs.

  **Team result:** AUC 0.99; 97.7% of same-person pairs accepted; 0% of different-person pairs accepted.
- **Reproduction:**

| Dataset | Seed | AUC | Accuracy | Impostors caught | Genuine flagged |
|---|---|---|---|---|---|
| selfie_id | 1 | 0.995 | 0.950 | 1.000 | 0.100 |
| selfie_id | 2 | 0.985 | 0.933 | 1.000 | 0.133 |
| selfie_id | 3 | 0.970 | 0.867 | 0.967 | 0.233 |
| lfw | 1 | 0.983 | 0.983 | 1.000 | 0.033 |
| lfw | 2 | 1.000 | 0.983 | 1.000 | 0.033 |
| lfw | 3 | 1.000 | 1.000 | 1.000 | 0.000 |

- **Why the Lab's genuine-flag rate on `selfie_id` is higher than the team's 96.6% acceptance:**
  - in the Lab, a pair where YuNet finds no face in one image counts as "no match";
  - inspecting the flagged genuine pairs: seed 1 had 3 of 3 with no face found; seed 2, 3 of 4; seed 3, 6 of 7;
  - the remaining true misses scored a cosine of 0.35, just under 0.363.

  So the matcher is fine on detected faces, but **face detection on ID-card photos fails for some images.** In the live flow that would show as "Not compared (no face found ...)" and `face_mismatch` = 0.2, not as a mismatch.
- **Caveats:**
  - LFW is mostly Western public figures.
  - The South Asia subset is small (2 people's folders were visible in the listing). The 91.7% figure is the most relevant one for India, and the weakest statistically.
  - The threshold was not tuned for Indian ID print quality.

## 5. Documents

### 5.1 Aadhaar field parsing (Mendeley synthetic Aadhaar)

- **What was measured:** how often the parser (`document.py` `_parse_fields`) reads the name, DOB and 12-digit number from the synthetic front images.
- **Team result:**

| Field | Before the fix | After the fix |
|---|---|---|
| Name | 0% | 89% |
| DOB | 0% | 90% |
| Number | 57% | 66% |

- **The fix:**
  - labels are searched, not anchored, because OCR reads the Hindi label as noise;
  - the parser handles the real-Aadhaar layout, where the value sits on the line below its label;
  - a split number is joined from three 4-digit OCR boxes on one row (`document.py:167-287`).
- The ground-truth comparison script is not in the repo.
- **Remaining weakness:** the number. OCR often misreads or splits digits on blurred or scaled augmentations.

### 5.2 "AI-generated ID" heuristic

- **Method:** `document.py:607-621` (lines as of 2026-11-28). A low median-filter noise residual in flat areas means no camera sensor noise.
- **Result on 100 synthetic digital Aadhaar renders:** with the old weight (0.6) it **flagged 100%** of them.
  - These are honest digital renders, the same as an e-Aadhaar PDF or screenshot.
  - The heuristic cannot distinguish "digital original" from "generated".
- **Change:**
  - the weight is now 0.4, so the score is at most 0.4: it can say **"Check"** but never "Flag" (`:615-621`);
  - the policy's **HOLD** rule turns a would-be auto-approval with an AI-generated "Check" into a live agent call (`policy.py:44-47`, `orchestrator.py:114-116`). The `ai_generated_doc` scenario now routes to `live_call` via HOLD.

### 5.3 Hand-made forensics on SIDTD

- **Detector:** the whole document agent: ELA, copy-move, font consistency, noise residual, EXIF and QR, aggregated into `doc_tamper`, flagged at ≥ 0.5.
- **Data:** SIDTD templates, 1000 real and 1222 forged images. Each forgery edits one text field by crop-and-replace or inpainting.
- **Team result:** **near chance, AUC about 0.5.**
  - ELA's distribution of "inconsistent blocks" is **identical for real and forged cards**.
  - A plain noisy-OR of the sub-checks let two inconclusive "Check" results add up to a flag, which flagged about 80% of genuine IDs.
  - Aggregation was changed to **max + 0.25 × (noisy-OR − max)** (`document.py:656-661`), and ELA is capped at 0.4 on digital-native images (`:608-612`).
- **Reproduction** (heuristics only, before the field forgery model went live):

| Seed | AUC | Accuracy | Catch | False-flag |
|---|---|---|---|---|
| 1 | 0.535 | 0.517 | 0.733 | 0.700 |
| 2 | 0.588 | 0.517 | 0.667 | 0.633 |
| 3 | 0.491 | 0.517 | 0.700 | 0.667 |

  **At the 0.5 threshold the agent still flags about two-thirds of genuine SIDTD cards.** The aggregation change did not fix this on SIDTD. Do not demo document forensics on SIDTD as a success.

  Possible contributors, not investigated:
  - the large SIDTD images are resized to 1400 px;
  - other sub-checks, such as font consistency and copy-move on repeated card patterns, fire on genuine templates.

  **Since then:** the trained field model (§6) went live and ELA became advisory. The coordinator's Lab runs on SIDTD with the model give 85–93% accuracy and 15–20% of genuine cards flagged; this handoff's re-run (§8.1) gives 85–90% accuracy and 17–23% flagged.
- **Also note** the SIDTD JPEG-quality shortcut (genuine ≈ q95, forged ≈ q75; see `MODELS_AND_DATASETS.md`). Any compression-sensitive feature can look good on SIDTD for the wrong reason.

### 5.4 Copy-move on synthetic Aadhaar

- **Attack:** `datasets._copy_move` pastes a random block (1/5 of the width × 1/6 of the height) to another location, then re-saves the image as JPEG q90.
- **Reproduction:**

| Seed | AUC | Catch | False-flag |
|---|---|---|---|
| 1 | 0.582 | 0.400 | 0.300 |
| 2 | 0.498 | 0.333 | 0.267 |
| 3 | 0.761 | 0.533 | 0.067 |

  Weak and unstable. The SIFT self-matching excludes OCR text boxes, so a copied block that is mostly text or flat background is missed.

---

## 6. SIDTD field-level forgery classifier (XGBoost)

**Status: v2 is live** in the document agent (`FORGERY_MODEL_LIVE = True`, `backend/app/forgery_model.py:22`). Model file `backend/models/sidtd_field_forgery.json` + `.meta.json`; the earlier v1 is kept as `sidtd_field_forgery.v1.json` + `.v1.meta.json`.

### The shortcut it has to avoid

In SIDTD, **genuine cards are JPEG quality ≈ 95 and forgeries ≈ 75** (the PIL `quality=75` quantisation table). Whole-image features separate the two classes at **AUC 0.97–0.99 even after resizing**, while detecting nothing about the edit. Both versions counter this in three ways:

1. features are measured per text region and also **relative to the median of the same card's regions** (`field_features`), after a non-integer resize to 1000 px width that breaks the 8×8 JPEG grid;
2. **negatives include the untouched regions of forged cards**, so a card's overall compression level cannot separate edited from unedited text;
3. v2 adds **JPEG re-compression augmentation** (quality 60–95) on half of the training cards, and reports an "equalised compression" test where genuine test cards are re-saved at q75 like the forgeries.

**Features** (both versions, `_raw_feats`): 19 texture and noise statistics per region (median and Gaussian residuals, Laplacian, gradient percentiles, background vs surrounding-ring noise, ink fraction, Lab chroma residuals), plus the same 19 relative to the card median: 38 features. **Classifier:** XGBoost, 400 trees, depth 4, learning rate 0.05, `scale_pos_weight` for class balance. **Card score:** mean of the top 2 region probabilities; the threshold is the 90th percentile of genuine *training* card scores.

### v1: annotated field boxes (`backend/scripts/train_sidtd.py`)

Trained on the hand-annotated SIDTD field boxes; split by original card with `GroupShuffleSplit` 75/25.

| Metric (held-out cards) | Value |
|---|---|
| Within forged cards, AUC (edited field vs untouched fields) | 0.992 |
| Localisation: the top-scored field is the edited one | 96% |
| Equalised-compression card AUC | 0.966 |

**Why it was never used for decisions:** at runtime the candidates are RapidOCR text lines, not annotated boxes. Fed OCR lines, v1 **flagged every card**, a training/serving mismatch.

### v2: RapidOCR lines (`backend/scripts/train_sidtd_ocr.py`), the live model

- Every SIDTD card goes through the app's own OCR (`document._run_ocr`, image downscaled to at most 1400 px, as in `analyze_document`). An OCR line counts as "edited" if it overlaps the annotated edited field by ≥ 0.4.
- OCR output is cached in `backend/data/sidtd_ocr_cache.json` (gitignored with `backend/data/`), so re-runs are fast.
- **Split:** by original card, test if `crc32(original card id) % 4 == 0`, so a forgery and its source never fall on different sides. **545 held-out cards.**
- Augmentation: half of the training cards are re-compressed at a random JPEG quality from 60 to 95.

| Metric (545 held-out cards) | Value |
|---|---|
| Card AUC | **0.961** |
| At threshold 0.257: forgeries caught | **90%** |
| At threshold 0.257: genuine cards flagged | **4%** |
| Within forged cards, line AUC | 0.994 |
| Localisation: top-scored line is the edited one | 96% (chance about 8%) |
| Equalised compression (genuine re-saved at q75): card AUC | 0.925 |
| Equalised compression: genuine flagged at the threshold | 18% |

The drop under equalised compression (AUC 0.961 → 0.925, genuine flagged 4% → 18%) shows that some compression sensitivity remains.

### In the app (`analyze_document`), reported by the coordinator

| Test | Result |
|---|---|
| SIDTD sample through the full document agent | 29/30 forgeries caught, 2/30 genuine flagged |
| Our Aadhaar specimen cards | genuine field-model score 0.01–0.04; tampered 0.93–0.96 |
| Clean digital Aadhaar renders (Mendeley) | **over-flagged 63%** |
| Dataset Lab on SIDTD (whole document agent), 3 seeds × 40 | 85–93% accuracy, 90–100% caught, 15–20% genuine flagged, AUC 0.84–0.998. Before the model: about 50% accuracy, 60–70% genuine flagged (§5.3). |

**How it is wired** (`agents/document.py:626-661`):

- a "Field forgery model" forensics row names the most suspicious OCR line (Aadhaar numbers masked);
- its score is mapped so the threshold lands at 0.5 and enters `doc_tamper` at full weight;
- **digital-native images** (noise residual < `AI_RESIDUAL_LOW × 1.6`) are capped at 0.4, "Check", because of the 63% over-flagging of clean digital Aadhaar renders;
- when the model is present, **ELA is capped at 0.4** (advisory), because ELA was at chance on SIDTD.

**Caveats:**

- Trained only on SIDTD's 10 MIDV-2020 templates. On Aadhaar it has been checked only on our specimens and on digital renders; **real photographed Aadhaar cards are unmeasured.**
- The in-app SIDTD numbers use small samples (30 + 30; 3 × 40).
- The digital-image cap means a forged *digital* e-Aadhaar can at most reach "Check" from this model.
- The forgeries in SIDTD are one kind (crop-and-replace and inpainting of one field); other edit types are untested.

## 7. Deepfake heuristic on WildDeepfake

- **Detector:** `liveness.deepfake_check`: blend-seam sharpness ratio, cheek-vs-forehead colour, and face-box flicker. With a single image, flicker is not available.
- **Data:** a subset of the WildDeepfake test split, as face-crop frames:
  - real_test archives 12, 13 and 104, for 6591 frames;
  - fake_test archives 1, 10 and 100, for 1818 frames.
- **Team result:** AUC 0.55–0.60.
- **Reproduction:**

| Seed | AUC | Catch | False-flag |
|---|---|---|---|
| 1 | 0.621 | 0.200 | 0.000 |
| 2 | 0.584 | 0.100 | 0.000 |
| 3 | 0.520 | 0.067 | 0.000 |

- **Verdict:** a placeholder. It almost never flags anything at 0.5 and has near-chance ranking. Frames come from a few videos, so the samples are correlated.

## 8. Reproduction output (2026-11-28)

**The document rows (`sidtd`, `aadhaar_synth`) were measured before the SIDTD field forgery model went live**, so they show the hand-made heuristics only. Re-runs with the live model are in §8.1.

Run with `datasets.run(ds, 60, seed, with_items=False)` on a MacBook (CPU), from `backend/.venv` (Python 3.12.0, OpenCV 5.1.0, onnxruntime 1.32.0). Datasets as listed in `MODELS_AND_DATASETS.md`.

| Dataset | Seed | n | AUC | Accuracy | Catch | False-flag |
|---|---|---|---|---|---|---|
| replay_axon | 1 | 60 | 0.984 | 0.950 | 0.967 | 0.067 |
| replay_axon | 2 | 60 | 0.970 | 0.917 | 0.967 | 0.133 |
| replay_axon | 3 | 60 | 0.999 | 0.983 | 0.967 | 0.000 |
| selfie_id | 1 | 60 | 0.995 | 0.950 | 1.000 | 0.100 |
| selfie_id | 2 | 60 | 0.985 | 0.933 | 1.000 | 0.133 |
| selfie_id | 3 | 60 | 0.970 | 0.867 | 0.967 | 0.233 |
| lfw | 1 | 60 | 0.983 | 0.983 | 1.000 | 0.033 |
| lfw | 2 | 60 | 1.000 | 0.983 | 1.000 | 0.033 |
| lfw | 3 | 60 | 1.000 | 1.000 | 1.000 | 0.000 |
| sidtd | 1 | 60 | 0.535 | 0.517 | 0.733 | 0.700 |
| sidtd | 2 | 60 | 0.588 | 0.517 | 0.667 | 0.633 |
| sidtd | 3 | 60 | 0.491 | 0.517 | 0.700 | 0.667 |
| aadhaar_synth | 1 | 60 | 0.582 | 0.550 | 0.400 | 0.300 |
| aadhaar_synth | 2 | 60 | 0.498 | 0.533 | 0.333 | 0.267 |
| aadhaar_synth | 3 | 60 | 0.761 | 0.733 | 0.533 | 0.067 |
| wilddeepfake | 1 | 60 | 0.621 | 0.600 | 0.200 | 0.000 |
| wilddeepfake | 2 | 60 | 0.584 | 0.550 | 0.100 | 0.000 |
| wilddeepfake | 3 | 60 | 0.520 | 0.533 | 0.067 | 0.000 |

For face pairs, "Catch" means impostor pairs rejected, and "False-flag" means genuine pairs rejected, including pairs where no face was detected.

---

### 8.1 Re-run with the v2 field forgery model live (2026-11-28, after 01:25)

Same call (`datasets.run(ds, 60, seed, with_items=False)`, seeds 1–3), after `FORGERY_MODEL_LIVE = True`.

| Dataset | Seed | n | AUC | Accuracy | Catch | False-flag |
|---|---|---|---|---|---|---|
| sidtd | 1 | 60 | 0.990 | 0.900 | 0.967 | 0.167 |
| sidtd | 2 | 60 | 0.939 | 0.883 | 0.933 | 0.167 |
| sidtd | 3 | 60 | 0.914 | 0.850 | 0.933 | 0.233 |
| aadhaar_synth | 1 | 60 | 0.568 | 0.550 | 0.400 | 0.300 |
| aadhaar_synth | 2 | 60 | 0.579 | 0.550 | 0.367 | 0.267 |
| aadhaar_synth | 3 | 60 | 0.799 | 0.750 | 0.567 | 0.067 |

- **SIDTD:** consistent with the coordinator's runs. Compared with the heuristics-only rows above, accuracy rises from about 0.52 to 0.85–0.90 and genuine cards flagged fall from 63–70% to 17–23%. About one genuine SIDTD card in five is still flagged at the 0.5 threshold, more than the 4% the model alone shows in §6: other sub-checks (font, copy-move) still contribute.
- **aadhaar_synth:** almost unchanged. The attack here is a pasted image block on a digital card; the field model looks for edited text lines and is capped at "Check" on digital-native images, so it is not expected to help. Copy-move detection remains weak.

## 9. Components without a dataset evaluation

### Flash-response timing

**Real measurement:** one live run on a MacBook built-in camera in Chrome gave a lag of **199 ms**, recorded at `liveness.py:495`. The lag-risk ramp starts at 215 ms, so a genuine camera sits only 16 ms below it.

**Unit tests** (`tests/test_liveness.py`) run the real analyser on simulated samples:

- **genuine profile:** 110 ms lag, 8 ms jitter → low risk;
- **swap profile:** 300 ms lag, 70 ms jitter → elevated;
- **replay profile:** no response → high;
- not enough samples → "not enough data".

**No real face-swap or replay attack has been measured** against flash timing yet. This is the most important gap for the signature feature (`HANDOFF.md` §15).

### Camera provenance, behaviour, device/network, links

These are rule-based. Unit tests cover the rules, for example a virtual-camera label, pasted fields, and ring clustering. There is no dataset evaluation.

### Risk fusion

- Trained on 6000 synthetic rows from hand-written class distributions (`risk.py`).
- Unit tests check:
  - monotonicity;
  - that the interval contains p;
  - that contributions sum to p − base;
  - the expected ordering on archetypal inputs.
- **No accuracy is claimed;** there is no real labelled data.

### End-to-end scenarios

All 7 red-team scenarios route as expected. The observed routes are in `HANDOFF.md` §12.

| Scenario | Route |
|---|---|
| genuine | approve (R2) |
| low_light | recapture (R3) |
| replay | reject (R1) |
| injection_swap | reject (R1) |
| tampered_doc | reject (R1) |
| ai_generated_doc | live_call (HOLD) |
| ring_member | reject (R1) |

Their liveness inputs are simulated, so this shows that the pipeline wiring is right, not that detection works.

## 10. Unit tests

```bash
cd backend && .venv/bin/python -m pytest -q        # Windows: .venv\Scripts\python -m pytest -q
```

Results on 2026-11-28, as the code changed during the day:

| When | Result |
|---|---|
| Before the login system | 93 passed in 16.78 s |
| After the login system | 100 passed in 26.40 s |
| Mid-change, while the v1 field model was briefly wired in (about 00:50) | 17 failed, 83 passed (genuine specimens flagged; fixed by v2) |
| **Final, with v2 live and the read-id endpoint** | **101 passed in 21.71 s** |

| Test file | Functions | Notes |
|---|---|---|
| `test_api.py` | 15 | some parametrised; includes the login, role, applicant-case and read-id tests |
| `test_device_behaviour.py` | 7 | |
| `test_document.py` | 13 | some parametrised |
| `test_liveness.py` | 15 | some parametrised |
| `test_risk.py` | 6 | |

The tests use a temporary DB via `VERIDION_DB`, set `VERIDION_LLM=off` and a fixed test admin password (`tests/conftest.py`), and do not need the datasets.
