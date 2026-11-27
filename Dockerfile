# Veridion: one image = FastAPI backend + built React SPA (served by main.py at /).
# Multi-arch: every base image here is published for linux/amd64 and linux/arm64.
# No GPU anywhere. Build from the repo root:  docker compose build   (or docker build -t veridion .)

ARG PYTHON_IMAGE=python:3.12-slim
ARG NODE_IMAGE=node:22-alpine

# --------------------------------------------------------------------------- 1. frontend
FROM ${NODE_IMAGE} AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --------------------------------------------------------------------------- 2. model gate
# Fails fast (in parallel with the slow pip stage) if the face models were not fetched.
FROM ${PYTHON_IMAGE} AS backend-src
COPY backend/ /src/backend/
RUN set -e; cd /src/backend; missing=""; \
    for f in face_detection_yunet_2023mar.onnx face_recognition_sface_2021dec.onnx minifasnet_v2.onnx; do \
      [ -s "models/$f" ] || missing="$missing $f"; \
    done; \
    if [ -n "$missing" ]; then \
      echo "" >&2; \
      echo "ERROR: required model file(s) missing from backend/models/:$missing" >&2; \
      echo "  Run deploy/fetch_models.sh (macOS/Linux/WSL) or deploy\\fetch_models.ps1 (Windows)" >&2; \
      echo "  from the repo root, then rebuild." >&2; \
      echo "" >&2; exit 1; \
    fi; \
    [ -f models/sidtd_field_forgery.json ] || echo "NOTE: models/sidtd_field_forgery.json not present (optional)."; \
    ls -la models

# --------------------------------------------------------------------------- 3. python deps
FROM ${PYTHON_IMAGE} AS pydeps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY backend/requirements.txt /tmp/requirements.txt
# pytest is dev-only. Then two size/compat fixes:
#  * xgboost declares nvidia-nccl-cu12/cu13 (~200 MB, GPU-only, dlopen'ed lazily for multi-GPU
#    training). Install xgboost with --no-deps (its real deps numpy/scipy come via scikit-learn).
#  * rapidocr-onnxruntime pulls in the GUI opencv-python (needs libGL). Both wheels own the
#    same cv2 package, so remove it and force-reinstall the headless build at the same version.
# The pip cache mount only speeds up rebuilds; it is not part of the image.
RUN --mount=type=cache,target=/root/.cache/pip \
    grep -viE '^\s*(pytest|xgboost)' /tmp/requirements.txt > /tmp/req.txt \
 && XGB="$(grep -iE '^\s*xgboost' /tmp/requirements.txt | tr -d ' \r')" \
 && pip install -r /tmp/req.txt \
 && pip install --no-deps "${XGB:-xgboost}" \
 && { pip uninstall -y opencv-python || true; } \
 && CV_VER="$(pip show opencv-python-headless | sed -n 's/^Version: //p')" \
 && pip install --force-reinstall --no-deps "opencv-python-headless==${CV_VER}" \
 && python -c "import cv2, onnxruntime, xgboost, sklearn, scipy, rapidocr_onnxruntime; print('cv2', cv2.__version__, '| onnxruntime', onnxruntime.__version__, '| xgboost', xgboost.__version__)"

# --------------------------------------------------------------------------- 4. runtime
FROM ${PYTHON_IMAGE} AS runtime
LABEL org.opencontainers.image.title="Veridion" \
      org.opencontainers.image.description="KYC deepfake-defence prototype (FastAPI + React), CPU only"

# libgomp1: OpenMP for onnxruntime / xgboost / scikit-learn. libglib: opencv-headless.
# (Debian trixie renamed libglib2.0-0 -> libglib2.0-0t64; try both so bookworm bases still work.)
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && (apt-get install -y --no-install-recommends libglib2.0-0t64 || apt-get install -y --no-install-recommends libglib2.0-0) \
 && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 veridion \
 && useradd --system --uid 10001 --gid veridion --home-dir /app --no-create-home --shell /usr/sbin/nologin veridion

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VERIDION_DB=/app/backend/data/veridion.db \
    VERIDION_DATA=/app/data/datasets \
    VERIDION_OLLAMA_URL=http://ollama:11434 \
    VERIDION_LLM_MODEL=gemma3:1b

COPY --from=pydeps /opt/venv /opt/venv
# Code and models are root-owned (read-only for the app user); only data/ is writable.
COPY --from=backend-src /src/backend /app/backend
COPY --from=frontend /src/frontend/dist /app/frontend/dist
RUN mkdir -p /app/backend/data /app/data/datasets \
 && chown -R veridion:veridion /app/backend/data

WORKDIR /app/backend
USER veridion
EXPOSE 8000
VOLUME ["/app/backend/data"]

# Startup trains the risk model and seeds the DB (a few seconds on CPU), hence start-period.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=8).status == 200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
