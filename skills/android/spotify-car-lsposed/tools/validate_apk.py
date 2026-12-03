#!/usr/bin/env python3
"""Validate a Spotify APK or split zip: package/version badge + structural resolve.

Prefer aapt from PATH / ANDROID_HOME; fall back to zip AndroidManifest heuristics
only for selecting base.apk among splits (still requires aapt for final badge).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from resolve_spotify_hooks import resolve

PKG_RE = re.compile(r"package:\s*name='([^']+)'")
VNAME_RE = re.compile(r"versionName='([^']+)'")
VCODE_RE = re.compile(r"versionCode='([^']+)'")


def find_aapt() -> str | None:
    env = shutil.which("aapt2") or shutil.which("aapt")
    if env:
        return env
    home = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or "")
    if home.is_dir():
        for bt in sorted((home / "build-tools").glob("*"), reverse=True):
            for name in ("aapt2", "aapt"):
                p = bt / name
                if p.is_file():
                    return str(p)
    return None


def badging(aapt: str, apk: Path) -> dict:
    r = subprocess.run([aapt, "dump", "badging", str(apk)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"ERROR: aapt badging failed: {r.stderr.strip()}")
    text = r.stdout
    pkg = PKG_RE.search(text)
    if not pkg:
        raise SystemExit("ERROR: cannot parse package from badging")
    return {
        "package": pkg.group(1),
        "versionName": (VNAME_RE.search(text) or [None, ""])[1] if False else (m.group(1) if (m := VNAME_RE.search(text)) else ""),
        "versionCode": (m.group(1) if (m := VCODE_RE.search(text)) else ""),
        "raw": text,
    }


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pick_apk(dir_path: Path, aapt: str, expect_pkg: str, expect_ver: str | None) -> Path:
    apks = sorted(dir_path.rglob("*.apk"))
    bases = [p for p in apks if p.name == "base.apk"]
    if len(bases) == 1:
        return bases[0]
    if len(bases) > 1:
        raise SystemExit("ERROR: multiple base.apk — refuse")
    matches = []
    for p in apks:
        info = badging(aapt, p)
        if info["package"] != expect_pkg:
            continue
        if expect_ver is not None and info["versionName"] != expect_ver:
            continue
        matches.append(p)
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise SystemExit(f"ERROR: no APK is {expect_pkg}" + (f" versionName={expect_ver}" if expect_ver else ""))
    raise SystemExit("ERROR: multiple matching APKs — refuse")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", help="spotify.apk or split zip")
    ap.add_argument("--expected-version", help="required versionName")
    ap.add_argument("--expected-package", default="com.spotify.music")
    ap.add_argument("--skip-resolve", action="store_true")
    args = ap.parse_args(argv)

    inp = Path(args.input)
    if not inp.is_file():
        print(f"ERROR: not a file: {inp}", file=sys.stderr)
        return 1
    aapt = find_aapt()
    if not aapt:
        print("ERROR: aapt/aapt2 not found; set ANDROID_HOME or PATH", file=sys.stderr)
        return 1

    tmp = None
    try:
        if inp.suffix.lower() == ".zip":
            tmp = tempfile.mkdtemp(prefix="spotify_validate_")
            with zipfile.ZipFile(inp) as z:
                for n in z.namelist():
                    if n.startswith("/") or ".." in n.split("/"):
                        raise SystemExit(f"ERROR: unsafe zip entry {n}")
                z.extractall(tmp)
            apk = pick_apk(Path(tmp), aapt, args.expected_package, args.expected_version)
        elif inp.suffix.lower() == ".apk":
            apk = inp
        else:
            print("ERROR: expected .apk or .zip", file=sys.stderr)
            return 1

        print("== selected ==")
        print(apk)
        info = badging(aapt, apk)
        print("== badging ==")
        line = next((ln for ln in info["raw"].splitlines() if ln.startswith("package: ")), "")
        print(line)
        for ln in info["raw"].splitlines():
            if ln.startswith("sdkVersion:") or ln.startswith("targetSdkVersion:"):
                print(ln)
        if info["package"] != args.expected_package:
            print(f"ERROR: package={info['package']!r} want {args.expected_package!r}", file=sys.stderr)
            return 3
        if args.expected_version and info["versionName"] != args.expected_version:
            print(
                f"ERROR: versionName={info['versionName']!r} want {args.expected_version!r}",
                file=sys.stderr,
            )
            return 3
        print(
            f"OK badge: package={info['package']} versionName={info['versionName']} "
            f"versionCode={info['versionCode']}"
        )
        print("== sha256 ==")
        print(f"{sha256(apk)}  {apk}")
        if args.skip_resolve:
            return 0
        print("== structural resolve ==")
        cfg, trust, ongets = resolve(str(apk))
        print("configurator", cfg)
        print("trust", trust)
        print("onGetRoot", ongets)
        ok = len(cfg) == 1 and len(trust) == 1
        print("STATUS", "OK" if ok else ("AMBIGUOUS" if (cfg or trust) else "NO_MATCH"))
        print("resolver_exit=" + ("0" if ok else "2"))
        return 0 if ok else 2
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
