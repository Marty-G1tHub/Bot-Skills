#!/usr/bin/env python3
"""Extract hostnames from a NOIR report.json for hosts-file / KSU module use.

Fail-closed: skips IPs by default, rejects bad labels, never invents hosts.
Outputs a deduped domain list and an evidence CSV (domain,package,endpoint,category).
"""
from __future__ import annotations

import argparse
import csv
import ipaddress
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", re.I)
HOST_RE = re.compile(
    r"^(?:\*\.)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$",
    re.I,
)


def load_excludes(path: Path | None) -> set[str]:
    if not path:
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip().lower()
        if not s or s.startswith("#"):
            continue
        out.add(s.lstrip("*.").rstrip("."))
    return out


def is_ip(host: str) -> bool:
    h = host.strip("[]")
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return False


def normalize_host(raw: str, allow_wildcard: bool = True) -> str | None:
    if not raw:
        return None
    s = raw.strip().lower()
    if "://" in s or s.startswith("//"):
        try:
            parts = urlsplit(s if "://" in s else "http:" + s)
            s = parts.hostname or ""
        except Exception:
            return None
    s = s.split("/")[0].split("?")[0].split("#")[0]
    if ":" in s and not s.startswith("["):
        # strip :port for host:port (not IPv6)
        host, _, port = s.rpartition(":")
        if host and port.isdigit():
            s = host
    s = s.strip(".")
    if not s:
        return None
    if is_ip(s):
        return None  # never emit bare IPs by default
    wildcard = False
    if s.startswith("*."):
        if not allow_wildcard:
            return None
        wildcard = True
        s = s[2:]
    if not s or ".." in s or s.startswith(".") or s.endswith("."):
        return None
    labels = s.split(".")
    if len(labels) < 2:
        return None
    for lab in labels:
        if not LABEL.match(lab):
            return None
    if not HOST_RE.match(("*." if wildcard else "") + s):
        # HOST_RE already covers non-wildcard; re-check base
        if not HOST_RE.match(s):
            return None
    return ("*." if wildcard else "") + s


def host_from_endpoint(ep: str) -> str | None:
    ep = (ep or "").strip()
    if not ep:
        return None
    if "://" not in ep and not ep.startswith("//"):
        # bare host or host/path
        if "/" in ep or "?" in ep:
            return normalize_host("http://" + ep)
        return normalize_host(ep)
    return normalize_host(ep)


def excluded(host: str, excludes: set[str]) -> bool:
    base = host.lstrip("*.").lower()
    if base in excludes:
        return True
    parts = base.split(".")
    for i in range(len(parts)):
        if ".".join(parts[i:]) in excludes:
            return True
    return False


def extract(report: dict, excludes: set[str]) -> tuple[list[str], list[dict]]:
    rows: list[dict] = []
    seen: dict[str, None] = {}
    apps = report.get("apps") or []
    if not isinstance(apps, list):
        raise SystemExit("ERROR: report.apps must be a list")
    for app in apps:
        if not isinstance(app, dict):
            continue
        pkg = str(app.get("package") or "")
        cat = str(app.get("category") or "")
        for ep in app.get("endpoints") or []:
            if not isinstance(ep, str):
                continue
            host = host_from_endpoint(ep)
            if not host:
                continue
            if excluded(host, excludes):
                continue
            if host not in seen:
                seen[host] = None
            rows.append(
                {
                    "domain": host,
                    "package": pkg,
                    "endpoint": ep,
                    "category": cat,
                }
            )
    return list(seen.keys()), rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report", required=True, help="NOIR report.json path")
    ap.add_argument("--out", required=True, help="output domains.txt")
    ap.add_argument("--evidence", help="optional evidence CSV path")
    ap.add_argument("--exclude-file", help="safe.list / functional domains to skip")
    ap.add_argument("--no-wildcard", action="store_true", help="reject *.example.com")
    args = ap.parse_args(argv)

    report_path = Path(args.report)
    if not report_path.is_file():
        print(f"ERROR: report not found: {report_path}", file=sys.stderr)
        return 1
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"ERROR: invalid JSON: {e}", file=sys.stderr)
        return 1
    if not isinstance(data, dict):
        print("ERROR: report root must be object", file=sys.stderr)
        return 1
    if "apps" not in data:
        print("ERROR: report missing apps[] (unexpected schema)", file=sys.stderr)
        return 1

    excludes = load_excludes(Path(args.exclude_file) if args.exclude_file else None)
    # temporarily honor --no-wildcard via monkey patch of normalize
    global HOST_RE  # noqa: PLW0603 — keep simple
    domains, rows = extract(data, excludes)
    if args.no_wildcard:
        domains = [d for d in domains if not d.startswith("*.")]
        rows = [r for r in rows if not r["domain"].startswith("*.")]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# domains extracted from NOIR report.json",
        f"# count={len(domains)}",
        "# IPs omitted; wildcards kept only if present in source",
        "",
    ] + domains
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if args.evidence:
        ev = Path(args.evidence)
        ev.parent.mkdir(parents=True, exist_ok=True)
        with ev.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["domain", "package", "endpoint", "category"])
            w.writeheader()
            w.writerows(rows)
        print(f"wrote evidence {ev} rows={len(rows)}")

    print(f"wrote {out} domains={len(domains)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
