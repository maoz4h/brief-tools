#!/bin/bash
# One-time setup for group-digest: a private Python env and the two face models, in the person's
# data folder (settings.py: GROUP_DIGEST_DATA, else the saved folder, else ~/.local/share/brief-group-digest).
# Nothing is written inside the plugin. Needs network; about a minute.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DATA="$(/usr/bin/python3 -I "$SRC/scripts/settings.py" where | sed -n 's/^DATA=//p')"
[ -n "$DATA" ] || { echo "ERROR: no data folder (see settings.py where)"; exit 1; }
/usr/bin/python3 -I "$SRC/scripts/settings.py" mark-data || exit 1   # makes it (mode 700) and marks it as ours
cd "$DATA"

if [ ! -x venv/bin/python ]; then
  command -v uv >/dev/null || { echo "ERROR: uv not found (brew install uv)"; exit 1; }
  uv venv -q -p 3.14 venv
fi
VIRTUAL_ENV="$DATA/venv" uv pip install -q -r "$SRC/requirements.txt"

mkdir -p models private
chmod 700 private
fetch() { # name url sha256: the upstream file, kept only if its hash matches the pinned one
  local f="models/$1"
  if [ -f "$f" ] && [ "$(shasum -a 256 "$f" | cut -d' ' -f1)" = "$3" ]; then return; fi
  curl -fsSL -o "$f.part" "$2"
  if [ "$(shasum -a 256 "$f.part" | cut -d' ' -f1)" != "$3" ]; then
    rm -f "$f.part"; echo "ERROR: checksum mismatch for $1"; exit 1
  fi
  mv "$f.part" "$f"
}
# Upstream: OpenCV Zoo (Apache 2.0), YuNet face detector and SFace face recognizer.
Z=https://github.com/opencv/opencv_zoo/raw/main/models
fetch face_detection_yunet_2023mar.onnx "$Z/face_detection_yunet/face_detection_yunet_2023mar.onnx" \
  8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
fetch face_recognition_sface_2021dec.onnx "$Z/face_recognition_sface/face_recognition_sface_2021dec.onnx" \
  0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79
venv/bin/python -I -c "import cv2, numpy; print('OK: opencv', cv2.__version__)"
echo "DATA=$DATA"
