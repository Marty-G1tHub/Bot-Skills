#!/usr/bin/env bash
# Local read-only Linux host triage. No installs, no SSH, no sysctl/tc/firewall/service changes, no sudo.
set -u

VERSION=1.1.0

usage() {
  cat <<'USAGE'
Usage: linux-readonly-triage.sh [options]

Read-only snapshot of a Linux host for proxy/VPS triage. Run it on the machine
you care about (or ask the user to). Prints to stdout by default.

Options:
  --services LIST        Comma-separated systemd unit names (whitelist). Default: skip.
  --mask-ifaces          Hash-mask interface names in output
  --output-dir DIR       Write triage.txt under DIR (explicit only).
                         Refuses symlinks and refuses to overwrite existing files.
  --target IP            Enable ping to a literal IP only (default: ping OFF).
                         Hostnames / DNS names are rejected. Example: 127.0.0.1
  --count N              Ping count (required with --target), 1..20
  --sample-seconds N     Optional second /proc/stat + iface counter sample after N
                         seconds (0..60, default 0 = skipped). Read-only; no sysctl/tc.
  --no-redact            Include listen sockets and unhashed target token.
                         Default output is metrics-oriented and redacted.
  -h, --help             Show this help

CPU steal: boot-cumulative steal_share is NOT proof of current contention.
Use --sample-seconds N for interval_steal_share over that window.

Does not: install packages, SSH, change kernel/tc/iptables/firewall/services,
use sudo, or invent zeros when a command fails (marks unavailable instead).

Privacy: default output avoids raw IPs in target lines, usernames, cmdline, MAC,
and listen port lists. Redaction is best-effort — always review before sharing.
USAGE
}

have() { command -v "$1" >/dev/null 2>&1; }

hash_token() {
  printf '%s' "$1" | sha256sum 2>/dev/null | awk '{print substr($1,1,12)}'
}

mask_if_token() {
  local name=$1
  if [[ "$MASK_IFACES" -eq 1 ]]; then
    printf 'if-%s' "$(hash_token "$name")"
  else
    printf '%s' "$name"
  fi
}

# Accept only literal IPv4 or IPv6. Reject hostnames.
validate_literal_ip() {
  local t=$1
  if have python3; then
    python3 - "$t" <<'PY'
import ipaddress, sys
try:
    ipaddress.ip_address(sys.argv[1])
except Exception:
    sys.exit(1)
sys.exit(0)
PY
    return $?
  fi
  # Fallback: strict IPv4 only when python3 missing
  [[ "$t" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || return 1
  local o IFS=.
  # shellcheck disable=SC2086
  set -- $t
  for o in "$@"; do
    (( o >= 0 && o <= 255 )) || return 1
  done
  return 0
}

read_cpu_steal_line() {
  # prints: total steal
  awk '/^cpu / {
    total=0; for(i=2;i<=NF;i++) total+=$i;
    print total, $9;
    exit
  }' /proc/stat 2>/dev/null
}

read_iface_counters() {
  # prints: name rx_bytes rx_dropped rx_errors tx_bytes tx_dropped tx_errors
  local npath base rb rd re tb td te
  for npath in /sys/class/net/*; do
    [[ -e "$npath" ]] || continue
    base=$(basename "$npath")
    [[ "$base" == "lo" ]] && continue
    rb=unavailable; rd=unavailable; re=unavailable
    tb=unavailable; td=unavailable; te=unavailable
    [[ -r "$npath/statistics/rx_bytes" ]] && rb=$(cat "$npath/statistics/rx_bytes" 2>/dev/null || echo unavailable)
    [[ -r "$npath/statistics/rx_dropped" ]] && rd=$(cat "$npath/statistics/rx_dropped" 2>/dev/null || echo unavailable)
    [[ -r "$npath/statistics/rx_errors" ]] && re=$(cat "$npath/statistics/rx_errors" 2>/dev/null || echo unavailable)
    [[ -r "$npath/statistics/tx_bytes" ]] && tb=$(cat "$npath/statistics/tx_bytes" 2>/dev/null || echo unavailable)
    [[ -r "$npath/statistics/tx_dropped" ]] && td=$(cat "$npath/statistics/tx_dropped" 2>/dev/null || echo unavailable)
    [[ -r "$npath/statistics/tx_errors" ]] && te=$(cat "$npath/statistics/tx_errors" 2>/dev/null || echo unavailable)
    printf '%s %s %s %s %s %s %s\n' "$base" "$rb" "$rd" "$re" "$tb" "$td" "$te"
  done
}

iface_flags_logical() {
  # UP/DOWN candidate from operstate + carrier; no MAC, no ip -o dump
  local npath=$1
  local op=unavailable car=unavailable
  [[ -r "$npath/operstate" ]] && op=$(cat "$npath/operstate" 2>/dev/null || echo unavailable)
  [[ -r "$npath/carrier" ]] && car=$(cat "$npath/carrier" 2>/dev/null || echo unavailable)
  local logical=down
  if [[ "$op" == "up" ]]; then
    logical=up
  elif [[ "$op" == "unknown" && "$car" == "1" ]]; then
    logical=up_candidate
  elif [[ "$op" == "unknown" ]]; then
    logical=unknown
  fi
  printf '%s' "$logical"
}

run_with_timeout() {
  # run_with_timeout SECONDS CMD...
  local secs=$1
  shift
  if have timeout; then
    timeout --signal=TERM "$secs" "$@"
  else
    "$@"
  fi
}

SERVICES=()
MASK_IFACES=0
OUTPUT_DIR=""
PING_TARGET=""
PING_COUNT=""
SAMPLE_SECONDS=0
REDACT=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --services)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      IFS=',' read -r -a SERVICES <<< "$2"
      shift 2
      ;;
    --mask-ifaces) MASK_IFACES=1; shift ;;
    --output-dir)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      OUTPUT_DIR=$2
      shift 2
      ;;
    --target)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      PING_TARGET=$2
      shift 2
      ;;
    --count)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      PING_COUNT=$2
      shift 2
      ;;
    --sample-seconds)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      SAMPLE_SECONDS=$2
      shift 2
      ;;
    --no-redact) REDACT=0; shift ;;
    *) echo "ERROR: unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ -n "$PING_TARGET" && -z "$PING_COUNT" ]]; then
  echo "ERROR: --target requires --count" >&2
  exit 2
fi
if [[ -n "$PING_COUNT" && -z "$PING_TARGET" ]]; then
  echo "ERROR: --count requires --target" >&2
  exit 2
fi
if [[ -n "$PING_COUNT" ]]; then
  [[ "$PING_COUNT" =~ ^[0-9]+$ ]] && (( PING_COUNT >= 1 && PING_COUNT <= 20 )) || {
    echo "ERROR: --count must be 1..20" >&2
    exit 2
  }
fi
if [[ ! "$SAMPLE_SECONDS" =~ ^[0-9]+$ ]] || (( SAMPLE_SECONDS < 0 || SAMPLE_SECONDS > 60 )); then
  echo "ERROR: --sample-seconds must be 0..60" >&2
  exit 2
fi
if [[ -n "$PING_TARGET" ]]; then
  if ! validate_literal_ip "$PING_TARGET"; then
    echo "ERROR: --target must be a literal IPv4/IPv6 address (no hostnames)" >&2
    exit 2
  fi
fi

OUT_FILE=""
if [[ -n "$OUTPUT_DIR" ]]; then
  if [[ -L "$OUTPUT_DIR" ]]; then
    echo "ERROR: --output-dir must not be a symlink" >&2
    exit 1
  fi
  if [[ -e "$OUTPUT_DIR" && ! -d "$OUTPUT_DIR" ]]; then
    echo "ERROR: --output-dir exists and is not a directory" >&2
    exit 1
  fi
  mkdir -p "$OUTPUT_DIR" || exit 1
  if [[ -L "$OUTPUT_DIR" ]]; then
    echo "ERROR: --output-dir resolved to symlink" >&2
    exit 1
  fi
  OUT_FILE="$OUTPUT_DIR/triage.txt"
  if [[ -e "$OUT_FILE" || -L "$OUT_FILE" ]]; then
    echo "ERROR: refusing to overwrite existing $OUT_FILE" >&2
    exit 1
  fi
fi

# First samples (for optional interval)
STAT1=""
STAT2=""
INTERVAL_RAN=0
IFACE1_FILE=$(mktemp)
IFACE2_FILE=$(mktemp)
TMP_OUT=$(mktemp)
trap 'rm -f "$TMP_OUT" "${TMP_OUT}.r" "$IFACE1_FILE" "$IFACE2_FILE"' EXIT
if [[ -r /proc/stat ]]; then
  STAT1=$(read_cpu_steal_line)
fi
read_iface_counters >"$IFACE1_FILE" 2>/dev/null || true

if (( SAMPLE_SECONDS > 0 )); then
  sleep "$SAMPLE_SECONDS"
  if [[ -r /proc/stat ]]; then
    STAT2=$(read_cpu_steal_line)
  fi
  read_iface_counters >"$IFACE2_FILE" 2>/dev/null || true
  INTERVAL_RAN=1
fi

{
  echo "# linux-readonly-triage $VERSION"
  echo "# generated_local=$(date -Iseconds 2>/dev/null || date)"
  echo "# redact=$REDACT mask_ifaces=$MASK_IFACES sample_seconds=$SAMPLE_SECONDS"
  echo "# note: redaction is best-effort; review before sharing externally"
  echo

  echo "### host"
  if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    echo "os=${PRETTY_NAME:-unknown}"
  else
    echo "os=unavailable"
  fi
  echo "kernel=$(uname -r 2>/dev/null || echo unavailable)"
  echo "arch=$(uname -m 2>/dev/null || echo unavailable)"
  if [[ -r /proc/uptime ]]; then
    awk '{printf "uptime_s=%.0f\n", $1}' /proc/uptime
  else
    echo "uptime_s=unavailable"
  fi
  if [[ -r /proc/loadavg ]]; then
    awk '{print "loadavg="$1" "$2" "$3}' /proc/loadavg
  else
    echo "loadavg=unavailable"
  fi
  echo

  echo "### cpu_steal"
  if [[ -n "$STAT1" ]]; then
    # shellcheck disable=SC2086
    set -- $STAT1
    total1=$1; steal1=$2
    if [[ -n "$total1" && "$total1" -gt 0 ]]; then
      awk -v s="$steal1" -v t="$total1" 'BEGIN { printf "boot_steal_share=%.4f\n", s/t }'
    else
      echo "boot_steal_share=unavailable"
    fi
    echo "boot_steal_jiffies=${steal1:-unavailable}"
    echo "boot_total_jiffies=${total1:-unavailable}"
    echo "note=boot_steal_share_is_cumulative_since_boot_not_instant_contention"
  else
    echo "status=unavailable"
  fi
  if (( INTERVAL_RAN == 0 )); then
    echo "interval=skipped"
  elif [[ -z "$STAT1" || -z "$STAT2" ]]; then
    echo "interval_steal_share=unavailable"
    echo "interval_seconds=$SAMPLE_SECONDS"
  else
    # shellcheck disable=SC2086
    set -- $STAT2
    total2=$1; steal2=$2
    dt=$((total2 - total1))
    ds=$((steal2 - steal1))
    echo "interval_seconds=$SAMPLE_SECONDS"
    if (( dt > 0 && ds >= 0 )); then
      awk -v s="$ds" -v t="$dt" 'BEGIN { printf "interval_steal_share=%.4f\n", s/t }'
      echo "interval_steal_jiffies=$ds"
      echo "interval_total_jiffies=$dt"
    else
      echo "interval_steal_share=unavailable"
    fi
  fi
  echo

  echo "### memory"
  if [[ -r /proc/meminfo ]]; then
    awk '
      /^MemTotal:/ {t=$2}
      /^MemAvailable:/ {a=$2}
      /^SwapTotal:/ {st=$2}
      /^SwapFree:/ {sf=$2}
      END {
        if (t!="") printf "MemTotal_kB=%s\n", t; else print "MemTotal_kB=unavailable";
        if (a!="") printf "MemAvailable_kB=%s\n", a; else print "MemAvailable_kB=unavailable";
        if (st!="") printf "SwapTotal_kB=%s\n", st; else print "SwapTotal_kB=unavailable";
        if (sf!="") printf "SwapFree_kB=%s\n", sf; else print "SwapFree_kB=unavailable";
      }' /proc/meminfo
  else
    echo "status=unavailable"
  fi
  echo

  echo "### disk"
  if have df; then
    if [[ "$REDACT" -eq 1 ]]; then
      df -P -x tmpfs -x devtmpfs -x squashfs 2>/dev/null | awk 'NR==1 || /^\// {print $2,$3,$4,$5,$6}' | sed 's#/home/[^/]*#/home/<user>#g' || echo "status=unavailable"
    else
      df -Ph -x tmpfs -x devtmpfs 2>/dev/null || echo "status=unavailable"
    fi
  else
    echo "status=unavailable"
  fi
  echo

  echo "### reboot_hint"
  if [[ -r /proc/sys/kernel/random/boot_id ]]; then
    echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"
  else
    echo "boot_id=unavailable"
  fi
  if have last; then
    # Only shutdown/reboot event time summaries — no login users/hostnames.
    # last -x lines often: "shutdown system down  ... date" / "reboot   system boot ..."
    if last_out=$(last -x 2>/dev/null | head -n 40); then
      filtered=$(printf '%s\n' "$last_out" | awk '
        BEGIN { IGNORECASE=1 }
        $1 ~ /^(shutdown|reboot|runlevel)$/ {
          # print event + trailing date-ish fields; drop mid columns that hold host
          ev=$1
          # take last 5 fields as rough time window
          n=NF; start=n-4; if(start<2) start=2
          printf "event=%s", ev
          for(i=start;i<=n;i++) printf " %s", $i
          printf "\n"
        }
      ')
      if [[ -n "$filtered" ]]; then
        printf '%s\n' "$filtered" | head -n 8
      else
        echo "last_events=unavailable"
      fi
    else
      echo "last_events=unavailable"
    fi
  else
    echo "last_events=unavailable"
  fi
  echo "journal_boot_details=not_read"
  echo

  echo "### net_ifaces"
  any_iface=0
  while read -r name rb rd re tb td te; do
    [[ -z "${name:-}" ]] && continue
    any_iface=1
    npath="/sys/class/net/$name"
    mname=$(mask_if_token "$name")
    logical=unavailable
    [[ -d "$npath" ]] && logical=$(iface_flags_logical "$npath")
    echo "iface=$mname logical=$logical rx_bytes=$rb rx_dropped=$rd rx_errors=$re tx_bytes=$tb tx_dropped=$td tx_errors=$te"
  done <"$IFACE1_FILE"
  if [[ "$any_iface" -eq 0 ]]; then
    echo "status=unavailable_or_empty"
  fi
  if (( INTERVAL_RAN == 1 )) && [[ -s "$IFACE2_FILE" ]]; then
    echo "# iface_interval_deltas sample_seconds=$SAMPLE_SECONDS"
    while read -r name2 rb2 rd2 re2 tb2 td2 te2; do
      [[ -z "${name2:-}" ]] && continue
      line1=$(awk -v n="$name2" '$1==n {print; exit}' "$IFACE1_FILE")
      if [[ -z "$line1" ]]; then
        mname=$(mask_if_token "$name2")
        echo "iface=$mname delta=unavailable"
        continue
      fi
      # shellcheck disable=SC2086
      set -- $line1
      # $1 name $2 rb $3 rd $4 re $5 tb $6 td $7 te
      mname=$(mask_if_token "$name2")
      delta_or_unavail() {
        local a=$1 b=$2
        if [[ "$a" =~ ^[0-9]+$ && "$b" =~ ^[0-9]+$ ]]; then
          echo $((b - a))
        else
          echo unavailable
        fi
      }
      drb=$(delta_or_unavail "$2" "$rb2")
      drd=$(delta_or_unavail "$3" "$rd2")
      dre=$(delta_or_unavail "$4" "$re2")
      dtb=$(delta_or_unavail "$5" "$tb2")
      dtd=$(delta_or_unavail "$6" "$td2")
      dte=$(delta_or_unavail "$7" "$te2")
      echo "iface=$mname d_rx_bytes=$drb d_rx_dropped=$drd d_rx_errors=$dre d_tx_bytes=$dtb d_tx_dropped=$dtd d_tx_errors=$dte"
    done <"$IFACE2_FILE"
  fi
  echo

  echo "### qdisc"
  if have tc; then
    raw=$(tc -s qdisc show 2>/dev/null || true)
    if [[ -z "$raw" ]]; then
      echo "status=unavailable_or_empty"
    else
      if [[ "$MASK_IFACES" -eq 1 ]]; then
        while read -r line; do
          if [[ "$line" =~ dev[[:space:]]+([^[:space:]]+) ]]; then
            d=${BASH_REMATCH[1]}
            md=$(mask_if_token "$d")
            echo "${line//dev $d/dev $md}"
          else
            echo "$line"
          fi
        done <<<"$raw"
      else
        printf '%s\n' "$raw"
      fi
    fi
  else
    echo "status=unavailable"
  fi
  echo

  echo "### sockets_summary"
  if have ss; then
    ss_out=$(ss -s 2>/dev/null || true)
    if [[ -z "$ss_out" ]]; then
      echo "status=unavailable"
    else
      printf '%s\n' "$ss_out"
    fi
    if [[ "$REDACT" -eq 0 ]]; then
      echo "# listen (no-redact only)"
      ss -lntu 2>/dev/null | head -n 50 || echo "listen=unavailable"
    else
      echo "listen_ports=omitted_default_redact"
    fi
  else
    echo "status=unavailable"
  fi
  echo

  echo "### snmp_counters"
  if [[ -r /proc/net/snmp ]]; then
    awk '
      $1=="Tcp:" && $2 ~ /^[A-Za-z]/ { for(i=1;i<=NF;i++) th[i]=$i; next }
      $1=="Tcp:" && $2 ~ /^[0-9]/ {
        for(i=2;i<=NF;i++) if(th[i] ~ /Retrans|InErrs|AttemptFails|OutRsts/) print "Tcp." th[i] "=" $i
        next
      }
      $1=="Udp:" && $2 ~ /^[A-Za-z]/ { for(i=1;i<=NF;i++) uh[i]=$i; next }
      $1=="Udp:" && $2 ~ /^[0-9]/ {
        for(i=2;i<=NF;i++) if(uh[i] ~ /InDatagrams|NoPorts|InErrors|OutDatagrams|RcvbufErrors|SndbufErrors/) print "Udp." uh[i] "=" $i
        next
      }
    ' /proc/net/snmp 2>/dev/null || echo "status=unavailable"
  else
    echo "status=unavailable"
  fi
  echo

  echo "### systemd_services"
  if [[ ${#SERVICES[@]} -eq 0 ]]; then
    echo "status=skipped_no_services_whitelist"
  elif have systemctl; then
    for s in "${SERVICES[@]}"; do
      s=${s// /}
      [[ -z "$s" ]] && continue
      if [[ ! "$s" =~ ^[A-Za-z0-9@_.\\-]+$ ]]; then
        echo "unit=$s status=rejected_name"
        continue
      fi
      if out=$(systemctl show "$s" -p Id -p ActiveState -p SubState -p Result -p NRestarts -p ActiveEnterTimestamp -p MainPID --no-page 2>/dev/null); then
        echo "unit=$s"
        # Print allowed fields except raw MainPID value for privacy; keep presence via mem block
        printf '%s\n' "$out" | awk -F= '
          $1=="MainPID" { pid=$2; next }
          { print }
          END { }
        '
        mainpid=$(printf '%s\n' "$out" | awk -F= '$1=="MainPID"{print $2; exit}')
        if [[ "$mainpid" =~ ^[0-9]+$ ]] && (( mainpid > 0 )); then
          status_file="/proc/$mainpid/status"
          if [[ -r "$status_file" ]]; then
            awk '
              /^VmRSS:/ { print "VmRSS_kB="$2 }
              /^VmSwap:/ { print "VmSwap_kB="$2 }
              /^OomScoreAdj:/ { print "OomScoreAdj="$2 }
            ' "$status_file" || echo "proc_status=unavailable"
          else
            echo "VmRSS_kB=unavailable"
            echo "VmSwap_kB=unavailable"
            echo "OomScoreAdj=unavailable"
          fi
        else
          echo "VmRSS_kB=unavailable"
          echo "VmSwap_kB=unavailable"
          echo "OomScoreAdj=unavailable"
        fi
      else
        echo "unit=$s status=unavailable"
      fi
    done
  else
    echo "status=unavailable"
  fi
  echo

  echo "### ping"
  if [[ -z "$PING_TARGET" ]]; then
    echo "status=skipped_default_off"
  else
    thash=$(hash_token "$PING_TARGET")
    if [[ "$REDACT" -eq 1 ]]; then
      echo "target=hash:$thash count=$PING_COUNT"
    else
      echo "target=$PING_TARGET target_hash=$thash count=$PING_COUNT"
    fi
    if ! have ping; then
      echo "status=unavailable"
    else
      ptimeout=$(( PING_COUNT * 3 + 5 ))
      (( ptimeout < 8 )) && ptimeout=8
      (( ptimeout > 90 )) && ptimeout=90
      ping_out=""
      if ping_out=$(run_with_timeout "$ptimeout" ping -n -c "$PING_COUNT" -W 2 "$PING_TARGET" 2>&1); then
        if [[ "$REDACT" -eq 1 ]]; then
          printf '%s
' "$ping_out" | sed -E \
            -e 's/([0-9]{1,3}\.){3}[0-9]{1,3}/<ipv4>/g' \
            -e 's/([0-9a-fA-F]{1,4}:){5,7}[0-9a-fA-F]{1,4}/<ipv6>/g' \
            -e 's/PING [^ ]+/PING <target>/'
        else
          printf '%s
' "$ping_out"
        fi
      else
        echo "status=unavailable"
      fi
    fi
  fi
  echo

  echo "### end"
} >"$TMP_OUT"

if [[ -n "$OUT_FILE" ]]; then
  cp "$TMP_OUT" "$OUT_FILE"
  chmod 600 "$OUT_FILE" 2>/dev/null || true
  echo "wrote $OUT_FILE" >&2
else
  cat "$TMP_OUT"
fi
