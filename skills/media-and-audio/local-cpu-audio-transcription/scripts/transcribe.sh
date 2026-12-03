#!/usr/bin/env bash
# Usage: transcribe.sh <input_media_path> [output_name]
# Outputs:
#   <BASE>/outputs/timestamps/<name>_raw.txt
#   <BASE>/outputs/final/<name>.txt
#   <BASE>/logs/<name>.log
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <input_media_path> [output_name]" >&2
  exit 1
fi

BASE="${WORK_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
SRC="$1"
NAME="${2:-$(basename "${SRC%.*}")}"
PYTHON_BIN="${PYTHON_BIN:-$BASE/venv/bin/python}"

mkdir -p "$BASE/tmp" "$BASE/logs" "$BASE/outputs/timestamps" "$BASE/outputs/final"

WAV="$BASE/tmp/${NAME}.wav"
trap 'rm -f "$WAV"' EXIT

ffmpeg -v error -y -i "$SRC" -ar 16000 -ac 1 "$WAV"
"$PYTHON_BIN" "$BASE/scripts/asr.py" "$WAV" "$BASE/outputs/timestamps/${NAME}_raw.txt" \
  | tee "$BASE/logs/${NAME}.log"
cp "$BASE/outputs/timestamps/${NAME}_raw.txt" "$BASE/outputs/final/${NAME}.txt"
echo "done: $BASE/outputs/final/${NAME}.txt"
