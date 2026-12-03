#!/usr/bin/env python3
"""Fail-closed structural Spotify MBS hook locator (parity with Java resolver).

Pure Python; no cwd dependence beyond the APK path argument.
Exit 0 only when configurator and trust each resolve to exactly one method.
"""
from __future__ import annotations

import argparse
import struct
import sys
import zipfile

AA_ROOT = "spotify_media_browser_root_android_auto"
GEARHEAD = "com.google.android.projection.gearhead"
IGNORING = "MBS: onGetRoot: IGNORING request from untrusted package %s"
SVC = "Lcom/spotify/mediabrowserservice/mediabrowserservice/SpotifyMediaBrowserService;"
ONGET = "MBS: onGetRoot string=%s"

FMT = {
    0x01: 1, 0x04: 1, 0x07: 1, 0x0A: 1, 0x0B: 1, 0x0C: 1, 0x0D: 1, 0x0E: 1, 0x0F: 1,
    0x10: 1, 0x11: 1, 0x12: 1, 0x1D: 1, 0x1E: 1, 0x21: 1, 0x27: 1, 0x28: 1,
    0x02: 2, 0x05: 2, 0x08: 2, 0x13: 2, 0x15: 2, 0x19: 2, 0x1A: 2, 0x1C: 2, 0x1F: 2,
    0x20: 2, 0x22: 2, 0x23: 2, 0x29: 2, 0x2D: 2, 0x2E: 2, 0x2F: 2, 0x30: 2, 0x31: 2,
    0x32: 2, 0x33: 2, 0x34: 2, 0x35: 2, 0x36: 2, 0x37: 2, 0x38: 2, 0x39: 2, 0x3A: 2,
    0x3B: 2, 0x3C: 2, 0x3D: 2,
    0x03: 3, 0x06: 3, 0x09: 3, 0x14: 3, 0x16: 3, 0x17: 3, 0x1B: 3, 0x24: 3, 0x25: 3,
    0x2A: 3, 0x6E: 3, 0x6F: 3, 0x70: 3, 0x71: 3, 0x72: 3, 0x74: 3, 0x75: 3, 0x76: 3,
    0x77: 3, 0x78: 3, 0x18: 5,
}


def uleb(data: bytes, i: int):
    n = s = 0
    while True:
        b = data[i]
        i += 1
        n |= (b & 0x7F) << s
        if b < 0x80:
            return n, i
        s += 7


def parse_and_scan(dex: bytes):
    def u32(o):
        return struct.unpack_from("<I", dex, o)[0]

    def u16(o):
        return struct.unpack_from("<H", dex, o)[0]

    strings = []
    ss, so = u32(56), u32(60)
    for i in range(ss):
        off = u32(so + 4 * i)
        _, p = uleb(dex, off)
        end = dex.index(b"\x00", p)
        strings.append(dex[p:end].decode("utf-8", "replace"))
    ts, to = u32(64), u32(68)
    types = [strings[u32(to + 4 * i)] for i in range(ts)]
    ps, po = u32(72), u32(76)
    protos = []
    for i in range(ps):
        o = po + 12 * i
        shorty = strings[u32(o)]
        ret = types[u32(o + 4)]
        params_off = u32(o + 8)
        params = []
        if params_off:
            sz = u32(params_off)
            params = [types[u16(params_off + 4 + 2 * j)] for j in range(sz)]
        protos.append((shorty, ret, tuple(params)))
    ms, mo = u32(88), u32(92)
    methods = []
    for i in range(ms):
        o = mo + 8 * i
        methods.append((types[u16(o)], strings[u32(o + 4)], protos[u16(o + 2)]))
    try:
        gear = strings.index(GEARHEAD)
        aa = strings.index(AA_ROOT)
        ign = strings.index(IGNORING)
    except ValueError:
        gear = aa = ign = None
    onget = strings.index(ONGET) if ONGET in strings else None
    svc = types.index(SVC) if SVC in types else None
    cds, cdo = u32(96), u32(100)
    class_aa = set()
    class_ign = set()
    cfg = []
    trust = []
    ongets = []

    def refs(code_off):
        if not code_off:
            return set(), set()
        insns = u32(code_off + 12)
        start = code_off + 16
        end = start + insns * 2
        srefs = set()
        trefs = set()
        pos = start
        while pos + 2 <= end:
            op = dex[pos]
            if op == 0x1A and pos + 4 <= end:
                srefs.add(u16(pos + 2))
                pos += 4
                continue
            if op == 0x1B and pos + 6 <= end:
                srefs.add(u32(pos + 2))
                pos += 6
                continue
            if op == 0x1C and pos + 4 <= end:
                trefs.add(u16(pos + 2))
                pos += 4
                continue
            if op in (0x26, 0x2B, 0x2C):
                pos += 6
                continue
            w = FMT.get(op)
            if w is None:
                if 0x44 <= op <= 0x6D or 0x90 <= op <= 0xAF or 0xD0 <= op <= 0xE2:
                    w = 2
                elif 0x7B <= op <= 0x8F or 0xB0 <= op <= 0xCF:
                    w = 1
                else:
                    w = 1
            pos += w * 2
        return srefs, trefs

    for ci in range(cds):
        o = cdo + 32 * ci
        class_idx = u32(o)
        class_data = u32(o + 24)
        if not class_data:
            continue
        cls = types[class_idx]
        p = class_data
        sf, p = uleb(dex, p)
        iff, p = uleb(dex, p)
        dm, p = uleb(dex, p)
        vm, p = uleb(dex, p)
        for _ in range(sf + iff):
            _, p = uleb(dex, p)
            _, p = uleb(dex, p)

        def walk(count):
            nonlocal p
            idx = 0
            out = []
            for _ in range(count):
                d, p = uleb(dex, p)
                idx += d
                _, p = uleb(dex, p)
                code, p = uleb(dex, p)
                out.append((idx, code))
            return out

        for midx, code in walk(dm) + walk(vm):
            srefs, trefs = refs(code)
            if aa is not None and aa in srefs:
                class_aa.add(cls)
            if ign is not None and ign in srefs:
                class_ign.add(cls)
            cname, mname, (shorty, ret, params) = methods[midx]
            bin_name = cls[1:-1].replace("/", ".") if cls.startswith("L") else cls
            if gear is not None and gear in srefs and ret == "Z" and params == ("Ljava/lang/String;",):
                cfg.append((bin_name, mname, cls))
            if svc is not None and svc in trefs and ret == "Z" and params == ("I", "Ljava/lang/String;"):
                trust.append((bin_name, mname, cls))
            if (
                onget is not None
                and onget in srefs
                and len(params) == 3
                and params[0] == "Ljava/lang/String;"
                and params[1] == "I"
            ):
                ongets.append((bin_name, mname, cls))

    cfg = [c for c in cfg if c[2] in class_aa]
    trust = [t for t in trust if t[2] in class_ign]
    ongets = [g for g in ongets if g[2] in class_ign]
    return cfg, trust, ongets


def resolve(apk: str):
    cfg, trust, ongets = [], [], []
    with zipfile.ZipFile(apk) as z:
        for n in z.namelist():
            if not (n.startswith("classes") and n.endswith(".dex")):
                continue
            data = z.read(n)
            if (
                AA_ROOT.encode() not in data
                and b"MBS: onGetRoot" not in data
                and GEARHEAD.encode() not in data
            ):
                continue
            c, t, g = parse_and_scan(data)
            cfg += c
            trust += t
            ongets += g
    return cfg, trust, ongets


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("apk", help="Spotify base APK path")
    args = ap.parse_args(argv)
    cfg, trust, ongets = resolve(args.apk)
    print("configurator", cfg)
    print("trust", trust)
    print("onGetRoot", ongets)
    ok = len(cfg) == 1 and len(trust) == 1
    print("STATUS", "OK" if ok else ("AMBIGUOUS" if (cfg or trust) else "NO_MATCH"))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
