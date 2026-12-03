#!/usr/bin/env python3
"""Static safety checks for a KSU/Magisk module directory (fail-closed).

Checks:
  - relative path safety (no abs, no .., no backslash, symlink escape)
  - optional bash -n on *.sh when bash is available
  - warn (do not print contents) on secret-like filenames
  - warn on large binary/APK assets that look like original blobs
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

SECRET_SUFFIXES = (
    ".jks",
    ".keystore",
    ".p12",
    ".pfx",
    ".pem",
    ".pk8",
    ".pk12",
    ".key",
    ".priv",
)
SECRET_NAMES = {
    "keystore.properties",
    "local.properties",
    "id_rsa",
    "id_ed25519",
    "private.key",
}
BINARY_WARN_SUFFIXES = (".apk", ".so", ".dex", ".jar", ".aab")


def _rel_ok(root: Path, path: Path) -> str | None:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return f"outside root: {path}"
    s = str(rel).replace("\\", "/")
    if s.startswith("/") or s.startswith("../") or "/../" in f"/{s}/":
        return f"path escape: {s}"
    if "\\" in str(rel):
        return f"backslash in path: {rel}"
    parts = Path(s).parts
    if any(p == ".." for p in parts):
        return f"dotdot segment: {s}"
    return None


def check_symlink(root: Path, path: Path) -> str | None:
    if not path.is_symlink():
        return None
    target = os.readlink(path)
    if target.startswith("/") or target.startswith("\\"):
        return f"absolute symlink: {path.relative_to(root)} -> {target}"
    # resolve relative to link parent, must stay under root
    resolved = (path.parent / target).resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        return f"symlink escapes root: {path.relative_to(root)} -> {target}"
    if ".." in Path(target).parts:
        # still OK if resolved stays inside; we already checked resolve
        pass
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("module_dir", help="unpacked module directory")
    ap.add_argument("--allow-apk", action="store_true", help="do not warn on .apk assets")
    ap.add_argument("--strict-secrets", action="store_true", help="treat secret filenames as errors")
    args = ap.parse_args(argv)

    root = Path(args.module_dir).resolve()
    if not root.is_dir():
        print(f"ERROR: not a directory: {root}", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    sh_files: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dp = Path(dirpath)
        # reject symlink dirs in walk by not following; still flag them
        for d in list(dirnames):
            p = dp / d
            err = _rel_ok(root, p)
            if err:
                errors.append(err)
            if p.is_symlink():
                e = check_symlink(root, p)
                if e:
                    errors.append(e)
        for name in filenames:
            p = dp / name
            err = _rel_ok(root, p)
            if err:
                errors.append(err)
                continue
            if p.is_symlink():
                e = check_symlink(root, p)
                if e:
                    errors.append(e)
            rel = str(p.relative_to(root)).replace("\\", "/")
            low = name.lower()
            if low in SECRET_NAMES or low.endswith(SECRET_SUFFIXES):
                msg = f"secret-like filename present: {rel}"
                if args.strict_secrets:
                    errors.append(msg)
                else:
                    warnings.append(msg)
            if not args.allow_apk and low.endswith(BINARY_WARN_SUFFIXES):
                try:
                    sz = p.stat().st_size
                except OSError:
                    sz = -1
                warnings.append(f"binary asset: {rel} size={sz}")
            if low.endswith(".sh"):
                sh_files.append(p)

    bash = shutil.which("bash")
    if bash and sh_files:
        for sh in sh_files:
            r = subprocess.run(
                [bash, "-n", str(sh)],
                capture_output=True,
                text=True,
            )
            if r.returncode != 0:
                errors.append(f"bash -n failed: {sh.relative_to(root)}: {r.stderr.strip()}")
    elif sh_files and not bash:
        warnings.append("bash not available; skipped shell syntax checks")

    for w in warnings:
        print(f"WARN: {w}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)

    print(
        f"checked root={root} files_sh={len(sh_files)} warnings={len(warnings)} errors={len(errors)}"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
