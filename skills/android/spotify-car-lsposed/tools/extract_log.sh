#!/usr/bin/env bash
# SpotifyCarBridge diagnostic log extractor (portable).
# Collects installed versions + module log lines. Filters common auth token shapes.
# Does NOT claim completeness of privacy scrubbing.
# Usage: ./extract_log.sh [--adb PATH] [--serial SERIAL] [--out FILE]
set -euo pipefail
ADB_BIN=${ADB_BIN:-adb}
SERIAL=""
OUT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --adb) ADB_BIN=${2:?}; shift 2 ;;
    --serial|-s) SERIAL=${2:?}; shift 2 ;;
    --out) OUT=${2:?}; shift 2 ;;
    *)
      # positional serial for backward compatibility
      if [[ -z "$SERIAL" && "$1" != -* ]]; then SERIAL=$1; shift; else
        echo "usage: $0 [--adb PATH] [--serial SERIAL] [--out FILE]" >&2; exit 1
      fi ;;
  esac
done
command -v "$ADB_BIN" >/dev/null || { echo "ERROR: adb not found: $ADB_BIN" >&2; exit 1; }
ADB=("$ADB_BIN")
[[ -n "$SERIAL" ]] && ADB+=(-s "$SERIAL")
if [[ -z "$OUT" ]]; then
  OUT="spotifycarbridge_$(date +%Y%m%d_%H%M%S).log"
fi
# refuse empty OUT path
[[ -n "$OUT" ]] || { echo "ERROR: empty --out" >&2; exit 1; }

ver() { "${ADB[@]}" shell dumpsys package "$1" 2>/dev/null | grep -m2 -E "versionName|versionCode" | tr -s ' ' ; }
{
  echo "== device =="
  "${ADB[@]}" shell getprop ro.build.version.release | sed 's/^/android=/'
  "${ADB[@]}" shell getprop ro.build.display.id | sed 's/^/build=/'
  for p in com.oplus.ocar com.spotify.music com.droidforge.spotifycarbridge; do
    echo "== $p =="; ver "$p" || echo "not installed"
  done
  echo "== module log (SpotifyCarBridge / LSPosed) =="
  "${ADB[@]}" logcat -d -v time 2>/dev/null \
    | grep -E "SpotifyCarBridge|LSPosed.*(spotifycarbridge|ocar|spotify)" \
    | sed -E 's/(token|auth|bearer|session)[=: ]+[A-Za-z0-9._-]+/\1=<redacted>/Ig' \
    || true
} > "$OUT"
[[ -s "$OUT" ]] || { echo "ERROR: empty output written: $OUT" >&2; exit 2; }
echo "wrote $OUT"
