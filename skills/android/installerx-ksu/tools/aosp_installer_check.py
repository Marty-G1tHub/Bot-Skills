#!/usr/bin/env python3
"""Fail-closed package-identity checks before replacing a system PackageInstaller.

Requires badging (aapt/aapt2) or a source-derived manifest text that includes
package name. Refuses when --new-apk package != intended system package.
Warns on sharedUserId / system-ish permission signals without inventing policy.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PKG_RE = re.compile(r"package:\s*name='([^']+)'")
VNAME_RE = re.compile(r"versionName='([^']+)'")
VCODE_RE = re.compile(r"versionCode='([^']+)'")
SDK_RE = re.compile(r"^sdkVersion:'?(\d+)'?", re.M)
TSDK_RE = re.compile(r"^targetSdkVersion:'?(\d+)'?", re.M)
SHARED_RE = re.compile(r"sharedUserId\s*=\s*['\"]?([^'\"\s>]+)", re.I)
MANIFEST_PKG_RE = re.compile(
    r"(?:^|\n)\s*package(?:Name)?\s*[:=]\s*['\"]?([A-Za-z0-9._]+)",
    re.I,
)


def android_home() -> str:
    return os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or ""


def find_aapt() -> str | None:
    env = shutil.which("aapt2") or shutil.which("aapt")
    if env:
        return env
    home = Path(android_home())
    if home.is_dir():
        bts = sorted((home / "build-tools").glob("*"), reverse=True)
        for bt in bts:
            for name in ("aapt2", "aapt"):
                p = bt / name
                if p.is_file():
                    return str(p)
    return None


def badging(aapt: str, apk: Path) -> str:
    r = subprocess.run(
        [aapt, "dump", "badging", str(apk)], capture_output=True, text=True
    )
    if r.returncode != 0:
        raise SystemExit(f"ERROR: aapt badging failed for {apk}: {r.stderr.strip()}")
    return r.stdout


def parse_badge(text: str) -> dict:
    pkg = PKG_RE.search(text)
    if not pkg:
        raise SystemExit("ERROR: cannot parse package name from badging")
    out = {
        "package": pkg.group(1),
        "versionName": "",
        "versionCode": "",
        "minSdk": "",
        "targetSdk": "",
    }
    m = VNAME_RE.search(text)
    out["versionName"] = m.group(1) if m else ""
    m = VCODE_RE.search(text)
    out["versionCode"] = m.group(1) if m else ""
    m = SDK_RE.search(text)
    out["minSdk"] = m.group(1) if m else ""
    m = TSDK_RE.search(text)
    out["targetSdk"] = m.group(1) if m else ""
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def package_from_manifest_text(path: Path) -> str | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'package(?:Name)?="([A-Za-z0-9._]+)"', text)
    if m:
        return m.group(1)
    m = MANIFEST_PKG_RE.search(text)
    return m.group(1) if m else None


def warn_shared_and_perms(apk: Path, badge: str) -> None:
    if "sharedUserId" in badge:
        print("WARN: sharedUserId mentioned in badging output")
    aapt = find_aapt()
    if not aapt:
        return
    r = subprocess.run(
        [aapt, "dump", "xmltree", str(apk), "AndroidManifest.xml"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return
    m = SHARED_RE.search(r.stdout)
    if m:
        print(f"WARN: AndroidManifest sharedUserId={m.group(1)}")
    sysish = [
        ln.strip()
        for ln in r.stdout.splitlines()
        if "android.permission." in ln
        and any(
            k in ln
            for k in (
                "INSTALL_PACKAGES",
                "DELETE_PACKAGES",
                "CLEAR_APP_USER_DATA",
                "FORCE_STOP_PACKAGES",
            )
        )
    ]
    if sysish:
        print(f"WARN: system-signed-style permissions present ({len(sysish)} hits)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--official-apk", help="reference / template APK (expected package)")
    ap.add_argument("--template-zip", help="optional; recorded for operator context")
    ap.add_argument("--new-apk", required=True, help="candidate replacement APK")
    ap.add_argument(
        "--intended-package",
        default="com.android.packageinstaller",
        help="required package name for system replacement",
    )
    ap.add_argument(
        "--source-manifest",
        help="source-derived manifest dump proving build used intended package",
    )
    ap.add_argument("--online-apk", help="known online/wrong package APK to contrast")
    args = ap.parse_args(argv)

    new_apk = Path(args.new_apk)
    if not new_apk.is_file():
        print(f"ERROR: --new-apk missing: {new_apk}", file=sys.stderr)
        return 1

    aapt = find_aapt()
    if not aapt:
        print("ERROR: aapt/aapt2 not found; set ANDROID_HOME or PATH", file=sys.stderr)
        return 1

    intended = args.intended_package
    badge = badging(aapt, new_apk)
    info = parse_badge(badge)
    print(
        f"new-apk package={info['package']} versionName={info['versionName']} "
        f"versionCode={info['versionCode']} minSdk={info['minSdk']} "
        f"targetSdk={info['targetSdk']} sha256={sha256(new_apk)}"
    )
    warn_shared_and_perms(new_apk, badge)

    if info["package"] != intended:
        print(
            f"ERROR: package mismatch: got {info['package']!r} want {intended!r}",
            file=sys.stderr,
        )
        print(
            "Refusing system installer replacement. Build with APP_ID / applicationId "
            "equal to the system package, or keep the online package as a normal user app.",
            file=sys.stderr,
        )
        return 2

    if args.source_manifest:
        mp = Path(args.source_manifest)
        if not mp.is_file():
            print(f"ERROR: --source-manifest missing: {mp}", file=sys.stderr)
            return 1
        pkg = package_from_manifest_text(mp)
        if pkg != intended:
            print(
                f"ERROR: source manifest package {pkg!r} != intended {intended!r}",
                file=sys.stderr,
            )
            return 2
        print(f"OK source-manifest package={pkg}")

    if args.official_apk:
        off = Path(args.official_apk)
        if not off.is_file():
            print(f"ERROR: --official-apk missing: {off}", file=sys.stderr)
            return 1
        ob = parse_badge(badging(aapt, off))
        print(
            f"official-apk package={ob['package']} versionName={ob['versionName']} "
            f"sha256={sha256(off)}"
        )
        if ob["package"] != intended:
            print(
                f"WARN: official/template APK package is {ob['package']!r}, "
                f"not {intended!r} — confirm you passed the system template APK"
            )

    if args.online_apk:
        on = Path(args.online_apk)
        if on.is_file():
            onb = parse_badge(badging(aapt, on))
            print(f"online-apk package={onb['package']} sha256={sha256(on)}")
            if onb["package"] == intended:
                print("WARN: online APK already uses intended package")
            elif onb["package"] == info["package"]:
                print(
                    "ERROR: new APK package equals online/wrong package — not a system build",
                    file=sys.stderr,
                )
                return 2

    if args.template_zip:
        tz = Path(args.template_zip)
        if not tz.is_file():
            print(f"ERROR: --template-zip missing: {tz}", file=sys.stderr)
            return 1
        print(f"template-zip sha256={sha256(tz)} (not modified by this check)")

    print("OK package identity checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
