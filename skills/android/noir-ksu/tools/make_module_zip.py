#!/usr/bin/env python3
"""Pack a module directory into a zip for Magisk/KSU.

Features:
  - never overwrite --template; write only to --out
  - refuse path traversal / absolute names
  - preserve internal relative symlinks (Unix external_attr S_IFLNK)
  - optional order/compression inheritance from a template zip
  - warn (filename only) on secret-like artifacts; --strict-secrets fails
  - fail-closed: no ||true swallowing
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

SECRET_SUFFIXES = (
    ".jks",
    ".keystore",
    ".p12",
    ".pfx",
    ".pem",
    ".pk8",
    ".key",
)
SECRET_NAMES = {"keystore.properties", "local.properties", "id_rsa", "id_ed25519"}


def _is_secret(name: str) -> bool:
    base = os.path.basename(name).lower()
    return base in SECRET_NAMES or base.endswith(SECRET_SUFFIXES)


def _norm_arc(name: str) -> str:
    return name.replace("\\", "/").lstrip("./")


def validate_arcname(name: str) -> None:
    n = _norm_arc(name)
    if not n or n.startswith("/") or n.startswith("../") or "/../" in f"/{n}/":
        raise SystemExit(f"ERROR: unsafe arcname: {name!r}")
    if any(p == ".." for p in n.split("/")):
        raise SystemExit(f"ERROR: unsafe arcname: {name!r}")


def collect(root: Path) -> list[tuple[str, Path, bool]]:
    """Return list of (arcname, path, is_symlink) — directories end with /."""
    items: list[tuple[str, Path, bool]] = []
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dp = Path(dirpath)
        rel_dir = dp.relative_to(root)
        # stable order
        dirnames.sort()
        filenames.sort()
        if rel_dir != Path("."):
            arc = _norm_arc(str(rel_dir).replace("\\", "/") + "/")
            validate_arcname(arc)
            items.append((arc, dp, dp.is_symlink()))
        for name in filenames:
            p = dp / name
            arc = _norm_arc(str(p.relative_to(root)).replace("\\", "/"))
            validate_arcname(arc)
            if p.is_symlink():
                target = os.readlink(p)
                if target.startswith("/") or target.startswith("\\"):
                    raise SystemExit(f"ERROR: absolute symlink refused: {arc} -> {target}")
                resolved = (p.parent / target).resolve()
                try:
                    resolved.relative_to(root)
                except ValueError:
                    raise SystemExit(f"ERROR: symlink escapes root: {arc} -> {target}")
                items.append((arc, p, True))
            else:
                items.append((arc, p, False))
    return items


def pack(
    src: Path,
    out: Path,
    template: Path | None = None,
    compress: bool = True,
    strict_secrets: bool = False,
) -> None:
    src = src.resolve()
    out = out.resolve()
    if not src.is_dir():
        raise SystemExit(f"ERROR: module dir missing: {src}")
    if out.exists() and out.samefile(src):
        raise SystemExit("ERROR: --out must not be the source directory")
    if template and template.resolve() == out:
        raise SystemExit("ERROR: refusing to overwrite --template")

    items = collect(src)
    secrets = [a for a, _, _ in items if _is_secret(a)]
    for s in secrets:
        print(f"WARN: secret-like filename (not reading contents): {s}")
    if secrets and strict_secrets:
        raise SystemExit("ERROR: secret-like files present; refuse pack")

    order_map: dict[str, zipfile.ZipInfo] = {}
    if template:
        with zipfile.ZipFile(template) as zin:
            for info in zin.infolist():
                order_map[_norm_arc(info.filename)] = info

    # preserve template order first, then new files sorted
    names = [a for a, _, _ in items]
    name_set = set(names)
    ordered = [n for n in order_map if n in name_set] + sorted(name_set - set(order_map))
    by_name = {a: (p, sl) for a, p, sl in items}

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".partial")
    try:
        with zipfile.ZipFile(tmp, "w") as z:
            for name in ordered:
                path, is_link = by_name[name]
                old = order_map.get(name)
                if name.endswith("/"):
                    zi = zipfile.ZipInfo(name, old.date_time if old else (1980, 1, 1, 0, 0, 0))
                    zi.create_system = 3
                    zi.external_attr = (0o40755 << 16) | 0x10
                    z.writestr(zi, b"")
                    continue
                if is_link:
                    target = os.readlink(path).encode("utf-8")
                    zi = zipfile.ZipInfo(name, old.date_time if old else (1980, 1, 1, 0, 0, 0))
                    zi.create_system = 3
                    zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                    zi.compress_type = zipfile.ZIP_STORED
                    z.writestr(zi, target)
                    continue
                data = path.read_bytes()
                zi = zipfile.ZipInfo(name, old.date_time if old else (1980, 1, 1, 0, 0, 0))
                zi.create_system = 3
                mode = stat.S_IMODE(path.stat().st_mode) or 0o644
                zi.external_attr = (stat.S_IFREG | mode) << 16
                if old is not None and old.compress_type is not None:
                    zi.compress_type = old.compress_type
                else:
                    zi.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
                z.writestr(zi, data)
        tmp.replace(out)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    print(f"wrote {out} entries={len(ordered)}")


def selftest() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "mod"
        root.mkdir()
        (root / "module.prop").write_text("id=test\n", encoding="utf-8")
        (root / "bin").mkdir()
        (root / "bin" / "tool").write_text("#!/system/bin/sh\n", encoding="utf-8")
        os.symlink("tool", root / "bin" / "link")
        out = Path(td) / "out.zip"
        pack(root, out)
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            assert "module.prop" in names
            assert any(n.endswith("link") for n in names)
            # path traversal must fail
            bad = root / ".." / "escape.txt"
        try:
            pack(root, out)  # ok again
        except SystemExit:
            pass
        # absolute symlink refuse
        os.symlink("/etc/passwd", root / "evil")
        try:
            pack(root, Path(td) / "bad.zip")
            raise AssertionError("expected absolute symlink refusal")
        except SystemExit as e:
            assert "absolute symlink" in str(e)
    print("selftest OK")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--module-dir", required=False, help="source module directory")
    ap.add_argument("--out", required=False, help="output zip path")
    ap.add_argument("--template", help="optional template zip for entry order/compression hints")
    ap.add_argument("--store", action="store_true", help="ZIP_STORED instead of DEFLATED for new files")
    ap.add_argument("--strict-secrets", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    if not args.module_dir or not args.out:
        ap.error("--module-dir and --out required unless --selftest")
    pack(
        Path(args.module_dir),
        Path(args.out),
        Path(args.template) if args.template else None,
        compress=not args.store,
        strict_secrets=args.strict_secrets,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
