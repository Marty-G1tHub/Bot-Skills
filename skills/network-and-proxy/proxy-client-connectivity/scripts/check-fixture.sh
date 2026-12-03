#!/usr/bin/env bash
# Local-only sanity: fixture exists, no real-looking secrets, no live endpoints called.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
f="$ROOT/fixtures/dns-snippet.fake.yaml"
[[ -f "$f" ]] || { echo "FAIL missing fixture"; exit 1; }
if grep -Eiq 'uuid:|password:|private-key:|https?://[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' "$f"; then
  echo "FAIL fixture looks sensitive"
  exit 1
fi
if grep -Eiq 'rithmic\.com|googleapis\.com|google\.com' "$f"; then
  echo "FAIL fixture should not embed live business domains for this check"
  exit 1
fi
echo "PASS fixture-desense"
