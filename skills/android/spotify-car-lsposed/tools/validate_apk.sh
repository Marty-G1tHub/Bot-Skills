#!/usr/bin/env bash
# Wrapper: validate Spotify APK / split zip via validate_apk.py
# Usage: ./validate_apk.sh <apk|zip> [--expected-version VER]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
INPUT=${1:?usage: $0 <apk|zip> [--expected-version VER]}
shift || true
command -v python3 >/dev/null || { echo "ERROR: python3 required" >&2; exit 1; }
if [[ -z "${ANDROID_HOME:-}${ANDROID_SDK_ROOT:-}" ]]; then
  # still OK if aapt is on PATH
  if ! command -v aapt >/dev/null && ! command -v aapt2 >/dev/null; then
    echo "WARN: ANDROID_HOME unset and aapt not on PATH; validate_apk.py will fail-closed" >&2
  fi
fi
exec python3 "$ROOT/validate_apk.py" "$INPUT" "$@"
