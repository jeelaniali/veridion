#!/usr/bin/env sh
# Download the ONNX models Veridion needs into backend/models/ (they are gitignored).
# Run from anywhere:  sh deploy/fetch_models.sh        Re-download: FORCE=1 sh deploy/fetch_models.sh
# Skip checksum verification (e.g. upstream re-published a file): VERIFY=0 sh deploy/fetch_models.sh
# NOTE: this file must have LF line endings. If you see "$'\r': command not found" or
#       "set: Illegal option -", run:  sed -i 's/\r$//' deploy/fetch_models.sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/backend/models"
FORCE="${FORCE:-0}"
VERIFY="${VERIFY:-1}"
mkdir -p "$DEST"

if command -v curl >/dev/null 2>&1; then
  dl() { curl -fsSL --retry 3 --connect-timeout 20 -o "$2" "$1"; }
elif command -v wget >/dev/null 2>&1; then
  dl() { wget -q -O "$2" "$1"; }
else
  echo "ERROR: need curl or wget" >&2; exit 1
fi

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
  else echo ""; fi
}

fail=0
# name | url | sha256
while IFS='|' read -r name url sum; do
  [ -n "$name" ] || continue
  out="$DEST/$name"
  if [ -s "$out" ] && [ "$FORCE" != "1" ]; then
    echo "ok       $name (already present)"
  else
    echo "download $name"
    if ! dl "$url" "$out.part"; then
      echo "ERROR: download failed: $url" >&2; rm -f "$out.part"; fail=1; continue
    fi
    mv "$out.part" "$out"
  fi
  if [ "$VERIFY" = "1" ]; then
    got="$(sha256 "$out")"
    if [ -z "$got" ]; then
      echo "         (no sha256 tool; skipping checksum)"
    elif [ "$got" != "$sum" ]; then
      echo "ERROR: checksum mismatch for $name" >&2
      echo "       expected $sum" >&2
      echo "       got      $got" >&2
      echo "       Delete it and retry, or run with VERIFY=0 if upstream changed the file." >&2
      fail=1
    fi
  fi
done <<'EOF'
face_detection_yunet_2023mar.onnx|https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx|8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
face_recognition_sface_2021dec.onnx|https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx|0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79
minifasnet_v2.onnx|https://huggingface.co/garciafido/minifasnet-v2-anti-spoofing-onnx/resolve/main/minifasnet_v2.onnx|d7b3cd9ba8a7ceb13baa8c4720902e27ca3112eff52f926c08804af6b6eecc7b
EOF

if [ -f "$DEST/sidtd_field_forgery.json" ]; then
  echo "ok       sidtd_field_forgery.json (optional, present)"
else
  echo "note     sidtd_field_forgery.json not found (optional; produced by backend/scripts/train_sidtd.py)"
fi

if [ "$fail" != "0" ]; then echo "Some models are missing or invalid." >&2; exit 1; fi
echo "All required models are in $DEST"
