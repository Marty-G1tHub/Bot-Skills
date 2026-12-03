#!/usr/bin/env bash
# Cold-start bootstrap for local CPU audio transcription (SenseVoice-Small int8 + silero VAD).
# Usage: WORK_DIR=/path/to/workdir bash scripts/setup.sh
# Env vars:
#   WORK_DIR   Target workspace directory (default: parent of scripts/)
#   KEEP_FP32  Set to 1 to keep the 895MB full-precision model.onnx (default: 0)
set -euo pipefail

BASE="${WORK_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
KEEP_FP32="${KEEP_FP32:-0}"

SV_URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17.tar.bz2"
SV_DIR_NAME="sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
VAD_URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"

for cmd in python3 ffmpeg ffprobe curl tar; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Missing required command: $cmd" >&2
    exit 1
  fi
done

mkdir -p "$BASE/models/sensevoice" "$BASE/outputs/timestamps" "$BASE/outputs/final" "$BASE/logs" "$BASE/tmp"

if [ ! -x "$BASE/venv/bin/python" ]; then
  echo "[1/4] Creating Python venv at $BASE/venv ..."
  python3 -m venv "$BASE/venv"
fi

echo "[2/4] Installing Python dependencies ..."
"$BASE/venv/bin/pip" install --upgrade pip >/dev/null
"$BASE/venv/bin/pip" install -r "$BASE/requirements.txt"

echo "[3/4] Downloading models if missing ..."
if [ ! -f "$BASE/models/sensevoice/model.int8.onnx" ] || [ ! -f "$BASE/models/sensevoice/tokens.txt" ]; then
  TARBALL="$BASE/tmp/${SV_DIR_NAME}.tar.bz2"
  trap 'rm -f "$TARBALL"' EXIT
  curl -fL --retry 3 -o "$TARBALL" "$SV_URL"
  tar -xjf "$TARBALL" -C "$BASE/tmp"
  cp -f "$BASE/tmp/${SV_DIR_NAME}/model.int8.onnx" "$BASE/models/sensevoice/"
  cp -f "$BASE/tmp/${SV_DIR_NAME}/tokens.txt" "$BASE/models/sensevoice/"
  if [ "$KEEP_FP32" = "1" ] && [ -f "$BASE/tmp/${SV_DIR_NAME}/model.onnx" ]; then
    cp -f "$BASE/tmp/${SV_DIR_NAME}/model.onnx" "$BASE/models/sensevoice/"
  fi
  rm -rf "$BASE/tmp/${SV_DIR_NAME}" "$TARBALL"
fi

if [ ! -f "$BASE/models/silero_vad.onnx" ]; then
  curl -fL --retry 3 -o "$BASE/models/silero_vad.onnx" "$VAD_URL"
fi

echo "[4/4] Running smoke test ..."
WORK_DIR="$BASE" "$BASE/venv/bin/python" - <<'PY'
import os, sherpa_onnx
base = os.environ["WORK_DIR"]
sv = os.path.join(base, "models", "sensevoice")
vad_path = os.path.join(base, "models", "silero_vad.onnx")
rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
    model=os.path.join(sv, "model.int8.onnx"),
    tokens=os.path.join(sv, "tokens.txt"),
    num_threads=2,
    use_itn=True,
    language="auto",
)
cfg = sherpa_onnx.VadModelConfig()
cfg.silero_vad.model = vad_path
cfg.sample_rate = 16000
_ = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=10)
print("OK: SenseVoice-Small int8 + silero_vad loaded successfully.")
PY
