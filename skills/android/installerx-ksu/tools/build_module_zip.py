#!/usr/bin/env python3
"""Rebuild a Magisk/KSU zip from a template: copy unchanged entries' raw bytes,
replace module.prop version fields and one APK path. Generic paths via CLI.

Does NOT sign APKs, does NOT touch private keys, does NOT overwrite --template.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import re
import struct
import sys
import time
import zlib
from pathlib import Path


def parse_cd(raw: bytes):
    eo = raw.rfind(b"PK\x05\x06")
    if eo < 0:
        raise SystemExit("ERROR: EOCD not found")
    (_, _, _, _, n, cdsize, cdoff, clen) = struct.unpack("<IHHHHIIH", raw[eo : eo + 22])
    if clen != 0:
        raise SystemExit("ERROR: zip comment must be empty for this rewriter")
    ents = []
    p = cdoff
    for _ in range(n):
        h = struct.unpack("<IHHHHHHIIIHHHHHII", raw[p : p + 46])
        if h[0] != 0x02014B50:
            raise SystemExit("ERROR: bad central directory signature")
        fl, el, cl = h[10], h[11], h[12]
        name = raw[p + 46 : p + 46 + fl]
        extra = raw[p + 46 + fl : p + 46 + fl + el]
        ents.append({"h": list(h), "name": name, "cextra": extra})
        p += 46 + fl + el + cl
    return ents


def dos(dt: datetime.datetime):
    return ((dt.hour << 11) | (dt.minute << 5) | (dt.second // 2)), (
        ((dt.year - 1980) << 9) | (dt.month << 5) | dt.day
    )


def ntfs_extra(old: bytes, ntft: int) -> bytes:
    if not old:
        return old
    if old[:2] != b"\x0a\x00" or len(old) != 36:
        return old
    atime, ctime = struct.unpack("<QQ", old[20:36])
    return old[:12] + struct.pack("<QQQ", ntft, atime, ctime)


def update_module_prop(data: bytes, version: str, version_code: str) -> bytes:
    text = zlib.decompressobj(-15).decompress(data)
    text2, n1 = re.subn(
        rb"(?m)^version=.*$", f"version={version}".encode(), text, count=1
    )
    text2, n2 = re.subn(
        rb"(?m)^versionCode=.*$", f"versionCode={version_code}".encode(), text2, count=1
    )
    if n1 != 1 or n2 != 1:
        raise SystemExit("ERROR: module.prop version/versionCode fields not uniquely found")
    return text2


def build(template: Path, apk: Path, out: Path, version: str, version_code: str, apk_entry: str):
    if template.resolve() == out.resolve():
        raise SystemExit("ERROR: refusing to overwrite template")
    raw = template.read_bytes()
    ents = parse_cd(raw)
    now = datetime.datetime.now().replace(microsecond=0)
    ntft = int((time.time() + 11644473600) * 1e7)
    new_apk = apk.read_bytes()
    out_buf = bytearray()
    cd = bytearray()
    unchanged = 0
    replaced = 0
    for e in ents:
        h = e["h"]
        name = e["name"].decode("utf-8", "replace")
        lo = h[16]
        lh = struct.unpack("<IHHHHHIIIHH", raw[lo : lo + 30])
        if lh[0] != 0x04034B50:
            raise SystemExit(f"ERROR: bad local header for {name}")
        lname = raw[lo + 30 : lo + 30 + lh[9]]
        lextra = raw[lo + 30 + lh[9] : lo + 30 + lh[9] + lh[10]]
        data = raw[lo + 30 + lh[9] + lh[10] : lo + 30 + lh[9] + lh[10] + h[8]]
        method = h[4]
        crc, csz, usz = h[7], h[8], h[9]
        t, d = h[5], h[6]
        cextra = e["cextra"]
        newdata = None
        if name == "module.prop":
            newdata = update_module_prop(data, version, version_code)
        elif name == apk_entry:
            newdata = new_apk
        if newdata is not None:
            c = zlib.compressobj(9, 8, -15)
            data = c.compress(newdata) + c.flush()
            crc = zlib.crc32(newdata) & 0xFFFFFFFF
            csz = len(data)
            usz = len(newdata)
            t, d = dos(now)
            lextra = ntfs_extra(lextra, ntft)
            cextra = ntfs_extra(cextra, ntft)
            replaced += 1
        else:
            unchanged += 1
        off = len(out_buf)
        out_buf += (
            struct.pack(
                "<IHHHHHIIIHH",
                0x04034B50,
                lh[1],
                lh[2],
                method,
                t,
                d,
                crc,
                csz,
                usz,
                len(lname),
                len(lextra),
            )
            + lname
            + lextra
            + data
        )
        cd += (
            struct.pack(
                "<IHHHHHHIIIHHHHHII",
                0x02014B50,
                h[1],
                h[2],
                h[3],
                method,
                t,
                d,
                crc,
                csz,
                usz,
                len(e["name"]),
                len(cextra),
                0,
                h[13],
                h[14],
                h[15],
                off,
            )
            + e["name"]
            + cextra
        )
    cdo = len(out_buf)
    out_buf += cd
    out_buf += struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, len(ents), len(ents), len(cd), cdo, 0)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(out_buf)
    digest = hashlib.sha256(out_buf).hexdigest()
    print(f"wrote {out} bytes={len(out_buf)} sha256={digest}")
    print(f"entries total={len(ents)} replaced={replaced} unchanged_raw={unchanged}")
    if replaced != 2:
        raise SystemExit(f"ERROR: expected exactly 2 replacements, got {replaced}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--template", required=True, help="input template zip (not overwritten)")
    ap.add_argument("--apk", required=True, help="replacement PackageInstaller.apk")
    ap.add_argument("--version", required=True, help="module.prop version= value")
    ap.add_argument("--version-code", required=True, help="module.prop versionCode= value")
    ap.add_argument("--out", required=True, help="output zip path")
    ap.add_argument(
        "--apk-entry",
        default="system/priv-app/PackageInstaller/PackageInstaller.apk",
        help="zip entry path to replace",
    )
    args = ap.parse_args(argv)
    build(
        Path(args.template),
        Path(args.apk),
        Path(args.out),
        args.version,
        args.version_code,
        args.apk_entry,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
