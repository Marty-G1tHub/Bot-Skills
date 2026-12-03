#!/usr/bin/env bash
# Inspect a Magisk/KSU template zip safely (no modification of the input file).
# Usage: ./inspect_template.sh /path/to/template.zip [/path/to/extract_dir]
set -euo pipefail
T="${1:?usage: $0 /path/template.zip [extract_dir]}"
OUT="${2:-./template_inspect}"
[[ -f "$T" ]] || { echo "ERROR: not a file: $T" >&2; exit 1; }
mkdir -p "$OUT"
cp -f "$T" "$OUT/template.zip"
(
  cd "$OUT"
  sha256sum template.zip
  unzip -t template.zip
  # zip-slip / symlink refusal
  if zipinfo -1 template.zip | awk '/^\/|(^|\/)\.\.(\/|$)|\\/{print "UNSAFE: "$0; bad=1} END{exit bad}'; then
    :
  else
    echo "ERROR: unsafe paths in zip" >&2
    exit 2
  fi
  if zipinfo template.zip | awk '$1 ~ /^l/ {print "SYMLINK: "$NF; bad=1} END{exit bad}'; then
    :
  else
    echo "ERROR: symlinks present (inspect refused by default)" >&2
    exit 2
  fi
  zipinfo -v template.zip > template.zipinfo.txt
  rm -rf unpacked && mkdir unpacked && unzip -q template.zip -d unpacked
  find unpacked -type f -exec file {} + || true
  find unpacked -name '*.apk' -exec sha256sum {} + || true
)
echo "OK inspected under $OUT"
