#!/usr/bin/env bash
# Offline port / range conflict precheck. Never SSHs or runs remote commands.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: port-precheck.sh [options]

Offline conflict check for proposed TCP/UDP ports and ranges against an optional
local listen snapshot (e.g. redacted `ss -lntup` / `ss -lnup` export). Does not
contact any host, does not SSH, and does not change the system.

Options:
  --tcp LIST          Comma-separated TCP ports (e.g. 443,8443)
  --udp LIST          Comma-separated UDP ports
  --tcp-range A-B     Inclusive TCP range (repeatable)
  --udp-range A-B     Inclusive UDP range (repeatable)
  --reserve LIST      Extra reserved ports (any proto); default includes 22
  --snapshot FILE     Local file with listen lines (ss-like). Optional.
  --json              Machine-readable summary on stdout
  -h, --help          Show this help

Exit codes:
  0  no conflicts
  1  conflicts found or bad input
  2  usage error
USAGE
}

is_port() {
  local p=$1
  [[ "$p" =~ ^[0-9]+$ ]] || return 1
  (( p >= 1 && p <= 65535 ))
}

parse_list() {
  local raw=$1
  local IFS=,
  local x
  for x in $raw; do
    x=${x// /}
    [[ -z "$x" ]] && continue
    is_port "$x" || { echo "ERROR: invalid port: $x" >&2; return 1; }
    printf '%s\n' "$x"
  done
}

expand_range() {
  local spec=$1
  local a b i
  [[ "$spec" =~ ^([0-9]+)-([0-9]+)$ ]] || { echo "ERROR: bad range: $spec" >&2; return 1; }
  a=${BASH_REMATCH[1]}
  b=${BASH_REMATCH[2]}
  is_port "$a" && is_port "$b" || return 1
  (( a <= b )) || { echo "ERROR: range start > end: $spec" >&2; return 1; }
  (( b - a <= 10000 )) || { echo "ERROR: range too large (>10000): $spec" >&2; return 1; }
  for (( i=a; i<=b; i++ )); do
    printf '%s\n' "$i"
  done
}

parse_snapshot() {
  local file=$1
  [[ -f "$file" ]] || { echo "ERROR: snapshot not a file: $file" >&2; return 1; }
  [[ -L "$file" ]] && { echo "ERROR: snapshot must not be a symlink: $file" >&2; return 1; }
  awk '
    {
      line=tolower($0)
      proto=""
      if (line ~ /(^|[ \t])tcp([46])?([ \t:]|$)/) proto="tcp"
      else if (line ~ /(^|[ \t])udp([46])?([ \t:]|$)/) proto="udp"
      if (match(line, /^[0-9]+\/tcp/)) {
        split(line, t, "/")
        print "tcp|" t[1]+0
        next
      }
      if (match(line, /^[0-9]+\/udp/)) {
        split(line, t, "/")
        print "udp|" t[1]+0
        next
      }
      n = split($0, a, /[ \t]+/)
      for (i=1; i<=n; i++) {
        tok=a[i]
        sub(/%[^:]*$/, "", tok)
        if (match(tok, /:([0-9]+)$/)) {
          port=substr(tok, RSTART+1, RLENGTH-1)+0
          if (port>=1 && port<=65535 && proto!="") print proto "|" port
        }
      }
    }
  ' "$file" | sort -u
}

TCP_PORTS=()
UDP_PORTS=()
RESERVE=(22)
SNAPSHOT=""
JSON=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --tcp)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      while IFS= read -r _p; do TCP_PORTS+=("$_p"); done < <(parse_list "$2")
      shift 2
      ;;
    --udp)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      while IFS= read -r _p; do UDP_PORTS+=("$_p"); done < <(parse_list "$2")
      shift 2
      ;;
    --tcp-range)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      while IFS= read -r _p; do TCP_PORTS+=("$_p"); done < <(expand_range "$2")
      shift 2
      ;;
    --udp-range)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      while IFS= read -r _p; do UDP_PORTS+=("$_p"); done < <(expand_range "$2")
      shift 2
      ;;
    --reserve)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      while IFS= read -r _p; do RESERVE+=("$_p"); done < <(parse_list "$2")
      shift 2
      ;;
    --snapshot)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      SNAPSHOT=$2
      shift 2
      ;;
    --json) JSON=1; shift ;;
    *) echo "ERROR: unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ ${#TCP_PORTS[@]} -eq 0 && ${#UDP_PORTS[@]} -eq 0 ]]; then
  echo "ERROR: provide at least one --tcp/--udp/--tcp-range/--udp-range" >&2
  usage >&2
  exit 2
fi

declare -A WANT_TCP=()
declare -A WANT_UDP=()
for p in "${TCP_PORTS[@]+"${TCP_PORTS[@]}"}"; do
  [[ -n "$p" ]] && WANT_TCP["$p"]=1
done
for p in "${UDP_PORTS[@]+"${UDP_PORTS[@]}"}"; do
  [[ -n "$p" ]] && WANT_UDP["$p"]=1
done

CONFLICTS=()

for p in "${RESERVE[@]}"; do
  if [[ -n "${WANT_TCP[$p]+x}" ]]; then
    CONFLICTS+=("tcp:$p reserved")
  fi
  if [[ -n "${WANT_UDP[$p]+x}" ]]; then
    CONFLICTS+=("udp:$p reserved")
  fi
done

if [[ -n "$SNAPSHOT" ]]; then
  while IFS='|' read -r proto port; do
    [[ -z "${proto:-}" ]] && continue
    if [[ "$proto" == "tcp" && -n "${WANT_TCP[$port]+x}" ]]; then
      CONFLICTS+=("tcp:$port snapshot-listen")
    fi
    if [[ "$proto" == "udp" && -n "${WANT_UDP[$port]+x}" ]]; then
      CONFLICTS+=("udp:$port snapshot-listen")
    fi
  done < <(parse_snapshot "$SNAPSHOT")
fi

DEDUPED=()
if [[ ${#CONFLICTS[@]} -gt 0 ]]; then
  while IFS= read -r line; do
    [[ -n "$line" ]] && DEDUPED+=("$line")
  done < <(printf '%s\n' "${CONFLICTS[@]}" | sort -u)
fi
CONFLICTS=("${DEDUPED[@]+"${DEDUPED[@]}"}")

tcp_count=${#WANT_TCP[@]}
udp_count=${#WANT_UDP[@]}
c_count=${#CONFLICTS[@]}

if [[ "$JSON" -eq 1 ]]; then
  echo -n '{"tcp_proposed":'"$tcp_count"',"udp_proposed":'"$udp_count"',"conflicts":['
  first=1
  for c in "${CONFLICTS[@]+"${CONFLICTS[@]}"}"; do
    [[ -z "$c" ]] && continue
    [[ $first -eq 1 ]] || echo -n ','
    first=0
    esc=$(printf '%s' "$c" | sed 's/"/\\"/g')
    printf '"%s"' "$esc"
  done
  echo ']}'
else
  echo "proposed_tcp=$tcp_count proposed_udp=$udp_count conflicts=$c_count"
  if [[ "$c_count" -gt 0 ]]; then
    printf 'CONFLICT %s\n' "${CONFLICTS[@]}"
  else
    echo "OK no conflicts against reserves/snapshot"
  fi
fi

[[ "$c_count" -eq 0 ]]
