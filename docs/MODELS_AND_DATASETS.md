# Models and datasets

This lists every model file and dataset Veridion uses. For each one it gives the source, the licence, the size on the original machine, how it was downloaded, where it lives, and what uses it.

**Licences:** the entries below record what the team noted at download time, or what the source page or README says. **Check each licence yourself before any non-hackathon use.** Where a value is unverified, it says so.

**Locations**

| What | Path |
|---|---|
| Models | `backend/models/` (`*.onnx` is gitignored) |
| Datasets | `data/datasets/` (all of `data/` is gitignored); override with `VERIDION_DATA` |

All commands below are run from the repo root unless stated.

---

## 1. Models

| File | What it is | Source | Licence | Size | Used by |
|---|---|---|---|---|---|
| `backend/models/face_detection_yunet_2023mar.onnx` | YuNet face detector, 5 landmarks | OpenCV Zoo `models/face_detection_yunet` | MIT (OpenCV Zoo listing; verify) | 228 KB | `agents/liveness.py` (`_get_yunet`, threshold 0.7), `agents/document.py` (`_detect_faces_full`, threshold 0.6), `datasets.py` (`_face_models`) |
| `backend/models/face_recognition_sface_2021dec.onnx` | SFace face recognition, 128-d embedding, cosine threshold 0.363 | OpenCV Zoo `models/face_recognition_sface` | Apache-2.0 (OpenCV Zoo listing; verify) | 37 MB | `agents/document.py` (`_sface`, ID-vs-selfie), `datasets.py` (pair matching) |
| `backend/models/minifasnet_v2.onnx` | MiniFASNet-V2 anti-spoofing CNN (Silent-Face-Anti-Spoofing), ONNX export | Hugging Face `garciafido/minifasnet-v2-anti-spoofing-onnx`; original by minivision-ai | Apache-2.0 (the original project) | 1.7 MB | `agents/liveness.py` `replay_check` |
| `backend/models/sidtd_field_forgery.json` + `.meta.json` | **v2, live.** XGBoost field-level ID forgery classifier on RapidOCR text lines: 400 trees, depth 4, 38 features, threshold 0.257 | Trained locally by `backend/scripts/train_sidtd_ocr.py` on SIDTD | Derived from SIDTD (research use) | 800 KB + 1 KB | `app/forgery_model.py` (`FORGERY_MODEL_LIVE = True`), called by `agents/document.py` |
| `backend/models/sidtd_field_forgery.v1.json` + `.v1.meta.json` | v1 backup: same features, trained on annotated field boxes | `backend/scripts/train_sidtd.py` | Derived from SIDTD | 760 KB + 1 KB | Not loaded. Kept for reference: it flagged every card when fed OCR lines |
| *(in memory)* risk model | XGBoost 150 trees, depth 3, isotonic calibration | Trained at every startup by `risk.train()` on synthetic data | n/a | n/a | `risk.py` |
| RapidOCR detection and recognition models | PP-OCR ONNX models bundled inside the pip wheel | `rapidocr-onnxruntime` 1.4.4 (PyPI) | Apache-2.0 | inside site-packages | `agents/document.py` `_ocr` |
| Gemma (optional) | `gemma3:1b` by default (CPU-friendly, about 1 GB); `gemma3:4b` (about 3 GB) writes better text but is slow on CPU; any installed model whose name contains "gemma" is accepted | Ollama library | Gemma Terms of Use | sizes from `deploy/README.md`, not measured here | `explainer.py` |

`data/datasets/minifasnet/minifasnet_v2.onnx` is the original download location. It is byte-identical to `backend/models/minifasnet_v2.onnx` (MD5 `7321f110415479d142776483b154c37a`).

### MiniFASNet: the model card is wrong

Verified on the public replay data (`liveness.py:817-819`, `:860-863`):

- **Input:**
  - raw **0–255** BGR pixels as float32, **not** divided by 255;
  - shape `(1, 3, 80, 80)`;
  - the crop is the face box scaled by **2.7×** (`_crop27`).
- **Output:** 3 logits; apply softmax. **Class index 1 = live.** Index 0 = print, index 2 = replay.
- The Hugging Face model card's `[live, print, replay]` order is wrong. Using it inverts the detector.

### Download commands for the models

The simplest route is the fetch script added with the Docker deployment. It downloads the three ONNX files into `backend/models/`, skips files already present, and checks SHA-256:

```bash
sh deploy/fetch_models.sh                                          # macOS / Linux / WSL / Git Bash
powershell -ExecutionPolicy Bypass -File deploy\fetch_models.ps1   # Windows
```

SHA-256 values in the script: YuNet `8f2383e4...52fa4`, SFace `0ba9fbfa...34e79`, MiniFASNet `d7b3cd9b...ecc7b` (full values in `deploy/fetch_models.sh`). The MiniFASNet value matches the Hugging Face cache metadata on the original machine.

The same downloads by hand:

```bash
cd backend/models
curl -sL -o face_detection_yunet_2023mar.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl -sL -o face_recognition_sface_2021dec.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
curl -sL -o minifasnet_v2.onnx \
  https://huggingface.co/garciafido/minifasnet-v2-anti-spoofing-onnx/resolve/main/minifasnet_v2.onnx
```

The OpenCV Zoo files are stored with Git LFS. If `curl` returns a tiny text pointer file instead of the model, use the "download raw file" link on GitHub, or clone with `git lfs`.

On Windows PowerShell, `curl` is an alias. Use `curl.exe` with the same arguments, or `Invoke-WebRequest -Uri <url> -OutFile <file>`.

Then check the sizes against the table above. MD5 of `minifasnet_v2.onnx`: `7321f110415479d142776483b154c37a`.

### Retraining the SIDTD forgery model

The live model is **v2**, trained on the same candidates the app scores at runtime (RapidOCR text lines):

```bash
cd backend
.venv/bin/python -I scripts/train_sidtd_ocr.py ../data/datasets/sidtd/templates    # Windows: .venv\Scripts\python -I ...
```

- Every SIDTD card is OCR'd with the app's own `_run_ocr` (image downscaled to at most 1400 px). OCR results are cached in `backend/data/sidtd_ocr_cache.json`, so re-runs are fast; the first run OCRs about 2,200 cards.
- An OCR line is labelled "edited" if it overlaps the annotated edited field by ≥ 0.4.
- Split: by original card, test if `crc32(card id) % 4 == 0` (545 test cards). Half of the training cards are re-compressed at a random JPEG quality from 60 to 95.
- Output: `backend/models/sidtd_field_forgery.json` and `.meta.json` (**overwrites the live model**). It prints card AUC, catch and false-flag rate at the threshold, within-card AUC, localisation, and the equalised-compression check.

v1, for reference: `scripts/train_sidtd.py` trains on annotated field boxes (split `GroupShuffleSplit` 75/25) and also writes to `sidtd_field_forgery.json`, so **running it replaces the live v2 model** with one that flags every card at runtime. The v1 result is backed up as `sidtd_field_forgery.v1.json`.

Results for both versions are in `EVALUATION.md` §6.

### Gemma

```bash
ollama pull gemma3:1b    # the default; or gemma3:4b with VERIDION_LLM_MODEL=gemma3:4b
ollama serve          # http://127.0.0.1:11434
```

On the original machine Ollama is installed, but `ollama list` is empty.

---

## 2. Datasets

None of these are committed. Several contain **real people's faces**: keep them local (see `HANDOFF.md` §14). On-disk sizes were measured with `du -sh` on the original machine.

| Lab id | Dataset | Source URL | Licence (as noted) | Size on disk | Location | Used for |
|---|---|---|---|---|---|---|
| `replay_axon` | Axon Labs "Liveness detection: real and display attacks" public sample: 5 real photos + 5 screen-replay videos | https://www.kaggle.com/datasets/axondata/liveness-detection-real-and-display-attacks-5k | CC BY-NC 4.0 (public sample of a paid set) | 156 MB, 10 files | `data/datasets/replay_axon/Axon Labs Replay Display sample/{Real,Screen}/` | Replay detector (MiniFASNet) evaluation. The genuine side also uses selfies from `selfie_id`. |
| `selfie_id` | AxonData "Selfie and Official ID Photo Dataset" sample: per person a `National_ID`/`Passport` photo + `Phone_*`/`Webcam_*` selfies; folders by region, including `South Asia` | https://huggingface.co/datasets/AxonData/Selfie_and_Official_ID_Photo_Dataset | The README front-matter says `cc-by-4.0`; `datasets.py` records "treat as CC BY-NC (sample of a paid set)". Use it non-commercially. | 207 MB, 960 files | `data/datasets/selfie_id/<Region>/<Person>/` | Face match (selfie vs ID); extra genuine faces for replay |
| `lfw` | Labeled Faces in the Wild (deep-funneled) + official `pairs.csv` | https://www.kaggle.com/datasets/jessicali9530/lfw-dataset | Research use | 139 MB, 13,243 files | `data/datasets/lfw/{pairs.csv, lfw-deepfunneled/lfw-deepfunneled/<Name>/<Name>_NNNN.jpg}` | Face match benchmark: 3000 same-person and 3000 different-person pairs |
| `sidtd` | SIDTD "templates": forged versions of MIDV-2020 ID cards and passports, 10 countries. Fakes are crop-and-replace and inpainting edits of one text field; faces are AI-generated. | https://github.com/Oriolrt/SIDTD_Dataset (download host `datasets.cvc.uab.es`) | Research use; the licence differs across the underlying sources | 1.2 GB, 3,454 files (1000 real, 1222 fake images + VIA JSON annotations) | `data/datasets/sidtd/templates/{Images,Annotations}/{reals,fakes}/` | Document forensics evaluation; training the field forgery model |
| `aadhaar_synth` | Synthetic Aadhaar cards: 100 fronts + 100 backs × 5 augmentations (blurred, contrast adjusted, hue/sat adjusted, scaled down, scaled up) | https://data.mendeley.com/datasets/wk6n8fhx3c | CC BY 4.0 | 58 MB, 1000 files | `data/datasets/aadhaar_synth/new_generated_aadharcard_images/` | Aadhaar field parsing; copy-move on an unseen layout (attacks are generated on the fly); a false-positive check for the "AI-generated ID" heuristic. Only `*front*` images are used (500). |
| `wilddeepfake` | WildDeepfake test subset: real_test archives 12, 13, 104 and fake_test archives 1, 10, 100 (face-crop frame sequences) | https://huggingface.co/datasets/xingjunm/WildDeepfake | Research use (internet-sourced videos) | 518 MB, 8,412 files (6,591 real, 1,818 fake frames) | `data/datasets/wilddeepfake/{real_test,fake_test}/<n>/...` | Deepfake heuristic evaluation |

### SIDTD JPEG-quality shortcut

In SIDTD the **genuine template images are JPEG quality ≈ 95 and the forgeries ≈ 75** (the PIL `quality=75` quantisation table). Whole-image features separate the classes at **AUC 0.97–0.99 even after resizing**, so a whole-image classifier learns "low JPEG quality = forged" while detecting nothing about the edit.

`forgery_model.py` (docstring) and the training scripts counter this shortcut in four ways:

1. Every image is resized by a **non-integer factor**: card width normalised to 1000 px, a factor of 0.4615 from 2167 px. This destroys the 8×8 JPEG grid.
2. Features are measured on **text-field boxes, relative to the same card's other fields** (`field_features`).
3. **Negatives include the untouched fields of forged cards.** A card's global compression level therefore cannot separate the classes.
4. v2 only: **JPEG re-compression augmentation** (quality 60–95) on training cards, and an "equalised compression" test in which genuine test cards are re-saved at q75 like the forgeries. v2 keeps card AUC 0.925 there (vs 0.961), but flags 18% of genuine cards, so some compression sensitivity remains.

Any new SIDTD experiment must control for this shortcut.

The same shortcut matters for the heuristic document agent: re-compression and ELA respond to JPEG history, not to edits.

### Download commands

**Kaggle needs an API token.** Create your own:

1. kaggle.com → Settings → API → "Create New Token".
2. Install the CLI with `pip install kaggle`.
3. Put the token where the CLI looks for it: `~/.kaggle/kaggle.json` (classic) or `~/.kaggle/access_token` (newer CLI). On Windows that is `%USERPROFILE%\.kaggle\`.

**Do not reuse or copy the original machine's token** (see `HANDOFF.md` §16).

```bash
mkdir -p data/datasets && cd data/datasets

# replay_axon (Kaggle)
kaggle datasets download -d axondata/liveness-detection-real-and-display-attacks-5k -p replay_axon --unzip
#  -> replay_axon/Axon Labs Replay Display sample/{Real,Screen}/   (code finds any folder named Real / Screen)

# lfw (Kaggle)
kaggle datasets download -d jessicali9530/lfw-dataset -p lfw --unzip
#  -> lfw/pairs.csv and lfw/lfw-deepfunneled/lfw-deepfunneled/

# selfie_id (Hugging Face, public)
pip install -U huggingface_hub
huggingface-cli download AxonData/Selfie_and_Official_ID_Photo_Dataset --repo-type dataset --local-dir selfie_id

# sidtd (CVC-UAB host, ~1.2 GB)
mkdir -p sidtd && curl -sSL -o sidtd/templates.zip http://datasets.cvc.uab.es/SIDTD/templates.zip \
  && (cd sidtd && unzip -q -o templates.zip && rm templates.zip)

# aadhaar_synth (Mendeley, public)
mkdir -p aadhaar_synth && curl -sSL -o aadhaar_synth/aadhaar.zip \
  "https://data.mendeley.com/public-files/datasets/wk6n8fhx3c/files/82705509-d955-41d0-be5e-a03e180f5079/file_downloaded" \
  && (cd aadhaar_synth && unzip -q -o aadhaar.zip && rm aadhaar.zip)
#  -> aadhaar_synth/new_generated_aadharcard_images/

# wilddeepfake (Hugging Face): only a few test archives, then extract
python -I - <<'EOF'
from pathlib import Path
import tarfile
from huggingface_hub import hf_hub_download
out = Path("wilddeepfake")
for split, nums in (("real_test", [12, 13, 104]), ("fake_test", [1, 10, 100])):
    for n in nums:
        p = hf_hub_download("xingjunm/WildDeepfake", f"deepfake_in_the_wild/{split}/{n}.tar.gz",
                            repo_type="dataset", local_dir=str(out / "_dl"))
        with tarfile.open(p) as t:
            t.extractall(out / split)
EOF
```

**Notes**

- The exact provenance of each command:
  - **Recorded:** the Kaggle, SIDTD, Mendeley and model-file commands are the ones the team ran (taken from the session log), with output paths adapted to `data/datasets/`.
  - **Reconstructed:** the `selfie_id` and WildDeepfake commands are rebuilt from the Hugging Face cache metadata left in those folders and from the `hf_hub_download` calls in the log. Check the folder layout against the table above after downloading.
- `datasets.py` `_pool` (`:173-224`) is the source of truth for the layout each Lab dataset expects. The Lab marks a dataset "not available" (HTTP 409 on run) if either side's pool is empty.
- WildDeepfake on Hugging Face may require accepting terms on the dataset page. If so, log in with `huggingface-cli login`. Not verified for this account.
- On Windows, run the same commands in Git Bash or WSL, or translate them: `curl.exe`, `tar -xf` (built into Windows 10) and `Expand-Archive`.

### Datasets considered and not used

These appear in the planning notes and were **not downloaded**:

| Dataset | Why not |
|---|---|
| CASIA 2.0 image tampering (Kaggle `divg07/casia-20-image-tampering-detection-dataset`) | Generic photos, not IDs |
| DocTamper (Kaggle `dinmkeljiame/doctamper`) | No ID data |
| AIForge-Doc (HF `Scam-AI/AIForge-Doc-v1`) | Not used |

Candidate deepfake classifiers looked at but not integrated: `prithivMLmods/Deep-Fake-Detector-v2-Model` and `Deressa/GenConViT` on Hugging Face.
