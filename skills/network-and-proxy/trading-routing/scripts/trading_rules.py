#!/usr/bin/env python3
"""交易行情分流规则生成 / 只读检查（Rithmic 与 dxFeed 两路独立策略）。

只生成文件、只读检查；不连接网络、不改任何客户端/路由器/服务器配置、不改 DNS/hosts。

子命令：
  generate   生成 mihomo 规则行、mihomo JS 覆写、v2rayN 规则数组、sing-box route.rules 片段
  lint-rules 只读检查 mihomo 规则文本：FAIL=确定问题(退出1)，WARN=无法证明安全的位置(退出3)
  show       打印生效的域名/网段清单（含 manifest 合并结果）

示例：
  python3 trading_rules.py generate --mode direct
  python3 trading_rules.py generate --mode named-proxy --rithmic-policy RITHMIC-SELECTED \
      --dxfeed-policy skip --out-dir ./out-preview
  python3 trading_rules.py lint-rules exported-rules.txt
"""
from __future__ import annotations

import argparse
import datetime as _dt
import ipaddress
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field

VERSION = "0.1.0-draft"
FEEDS = ("rithmic", "dxfeed", "atas")
DEFAULT_PROXY_LABEL = "RITHMIC-SELECTED"
RESERVED = {"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE", "GLOBAL", "SKIP", "MATCH", "FINAL"}

# ---------------------------------------------------------------------------
# 内置公开清单（厂商公开端点，来源见 README / RithmExpress lists/SOURCES.md）。
# 这里只有厂商公开域名与网段，没有任何代理服务器 / VPS 地址。
# ---------------------------------------------------------------------------
BUILTIN = {
    "rithmic": {
        "domain_suffix": ["rithmic.com", "rithmic.net", "theomne.com", "theomne.net"],
        "domain": [],
        "ip_cidr": [
            "38.79.0.80/28", "38.65.202.192/27", "38.98.144.224/27", "38.65.210.64/28",
            "130.117.187.64/28", "216.57.156.160/28", "184.105.22.224/27", "184.104.190.16/28",
            "69.166.6.224/28", "208.97.247.96/28", "128.177.47.160/28", "38.65.1.112/28",
            "216.66.0.130/32", "216.66.0.137/32", "216.66.0.138/32",
            # AWS 亚洲网关：弹性 IP，可能变化，以域名规则为准
            "54.255.167.53/32", "18.183.109.168/32", "43.198.248.244/32", "43.201.64.150/32",
        ],
    },
    # dxFeed 只内置官方主域；券商/prop 专用入口请写进 manifest
    "dxfeed": {"domain_suffix": ["dxfeed.com"], "domain": [], "ip_cidr": []},
    # ATAS 平台自身（登录/更新/配置），不是行情
    "atas": {"domain_suffix": ["atas.net", "orderflowtrading.net"], "domain": [], "ip_cidr": []},
}

UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
LABEL_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9_\-\u4e00-\u9fff]{0,47}$")
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
FAKEIP_NETS = [ipaddress.ip_network("198.18.0.0/15"), ipaddress.ip_network("fc00::/7")]
MANAGED_TYPES = {"DOMAIN", "DOMAIN-SUFFIX", "IP-CIDR", "IP-CIDR6"}


class UsageError(Exception):
    pass


# ---------------------------------------------------------------------------
# 策略
# ---------------------------------------------------------------------------
def validate_label(label: str, what: str, allow_reserved: bool = False) -> str:
    """校验代理组名：只允许简短中英文/数字/-/_，拒绝 IP、uuid、域名、URL 样式，避免把真实节点名写进输出。"""
    s = (label or "").strip()
    if not s:
        raise UsageError(f"{what}: 代理组名为空")
    if UUID_RE.search(s) or re.search(r"[0-9a-fA-F]{24,}", s):
        raise UsageError(f"{what}: 组名像 uuid / 密钥，拒绝写入输出")
    if not LABEL_RE.match(s):
        raise UsageError(
            f"{what}: 组名只允许中英文、数字、- 和 _（≤48 字符），不能含空格、点、冒号、@、/、逗号；"
            "请用一个中性的组名（例如 RITHMIC-SELECTED），不要直接用节点名")
    if not allow_reserved and s.upper() in RESERVED:
        raise UsageError(f"{what}: {s} 是保留字，不能当代理组名")
    return s


def parse_policy(raw: str | None, feed: str, mode: str) -> str:
    """返回 'DIRECT'、'SKIP' 或经过校验的代理组名。"""
    if feed == "rithmic":
        if mode == "direct":
            if raw is None or raw.strip().upper() == "DIRECT":
                return "DIRECT"
            raise UsageError("--mode direct 时 --rithmic-policy 只能是 DIRECT；要走代理请用 --mode named-proxy")
        # named-proxy
        if raw is None:
            raw = DEFAULT_PROXY_LABEL
        if raw.strip().upper() in ("DIRECT", "SKIP"):
            raise UsageError("--mode named-proxy 需要一个代理组名（默认 RITHMIC-SELECTED），不能是 DIRECT/skip")
        return validate_label(raw, "--rithmic-policy")
    # dxfeed / atas
    if raw is None or raw.strip().lower() == "skip":
        return "SKIP"
    if raw.strip().upper() == "DIRECT":
        return "DIRECT"
    return validate_label(raw, f"--{feed}-policy")


# ---------------------------------------------------------------------------
# 清单
# ---------------------------------------------------------------------------
@dataclass
class FeedSet:
    domain_suffix: list[str] = field(default_factory=list)
    domain: list[str] = field(default_factory=list)
    ip_cidr: list[str] = field(default_factory=list)

    def empty(self) -> bool:
        return not (self.domain_suffix or self.domain or self.ip_cidr)


def norm_host(h: str, where: str) -> str:
    s = str(h).strip().lower().lstrip("+.").lstrip("*.").rstrip(".")
    if not HOST_RE.match(s):
        raise UsageError(f"{where}: 非法域名 {h!r}")
    return s


def norm_cidr(c: str, where: str) -> str:
    try:
        net = ipaddress.ip_network(str(c).strip(), strict=False)
    except ValueError:
        raise UsageError(f"{where}: 非法网段 {c!r}") from None
    if net.is_private or net.is_loopback or net.is_link_local or net.is_multicast or net.is_unspecified \
            or net.is_reserved or any(net.overlaps(f) for f in FAKEIP_NETS if f.version == net.version):
        raise UsageError(f"{where}: {net} 是私网/保留/Fake-IP 段，不能写进交易分流")
    if net.prefixlen < (16 if net.version == 4 else 32):
        raise UsageError(f"{where}: {net} 太大，会误伤其他流量（IPv4 至少 /16）")
    return str(net)


def dedup(seq):
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def load_sets(manifest_path: str | None, replace: bool, no_ip: bool) -> dict[str, FeedSet]:
    raw: dict = {}
    if manifest_path:
        with open(manifest_path, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raise UsageError("manifest 顶层必须是 JSON 对象")
        unknown = set(raw) - set(FEEDS) - {"version", "comment", "_comment"}
        if unknown:
            raise UsageError(f"manifest 有未知键: {sorted(unknown)}（只认 rithmic / dxfeed / atas）")
    sets: dict[str, FeedSet] = {}
    for feed in FEEDS:
        base = {k: [] for k in ("domain_suffix", "domain", "ip_cidr")} if replace and feed in raw \
            else {k: list(v) for k, v in BUILTIN[feed].items()}
        extra = raw.get(feed, {}) or {}
        if not isinstance(extra, dict):
            raise UsageError(f"manifest.{feed} 必须是对象")
        bad = set(extra) - {"domain_suffix", "domain", "ip_cidr"}
        if bad:
            raise UsageError(f"manifest.{feed} 有未知键: {sorted(bad)}")
        for k in base:
            v = extra.get(k, [])
            if not isinstance(v, list):
                raise UsageError(f"manifest.{feed}.{k} 必须是数组")
            base[k] += v
        fs = FeedSet(
            domain_suffix=dedup(norm_host(x, f"{feed}.domain_suffix") for x in base["domain_suffix"]),
            domain=dedup(norm_host(x, f"{feed}.domain") for x in base["domain"]),
            ip_cidr=[] if no_ip else dedup(norm_cidr(x, f"{feed}.ip_cidr") for x in base["ip_cidr"]),
        )
        # 已被后缀覆盖的精确域名去掉
        fs.domain = [d for d in fs.domain if not any(d == s or d.endswith("." + s) for s in fs.domain_suffix)]
        sets[feed] = fs
    check_cross_conflicts(sets)
    return sets


def _covers(suffix: str, host: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def check_cross_conflicts(sets: dict[str, FeedSet]) -> None:
    """不同通道之间不得重叠（否则规则顺序决定命中，两路就不再独立）。"""
    feeds = list(sets)
    for i, a in enumerate(feeds):
        for b in feeds[i + 1:]:
            A, B = sets[a], sets[b]
            for x in A.domain_suffix + A.domain:
                for y in B.domain_suffix + B.domain:
                    if _covers(x, y) or _covers(y, x):
                        raise UsageError(f"通道冲突：{a} 的 {x} 与 {b} 的 {y} 重叠，两路无法独立")
            for x in A.ip_cidr:
                for y in B.ip_cidr:
                    nx, ny = ipaddress.ip_network(x), ipaddress.ip_network(y)
                    if nx.version == ny.version and nx.overlaps(ny):
                        raise UsageError(f"通道冲突：{a} 的 {x} 与 {b} 的 {y} 重叠")


# ---------------------------------------------------------------------------
# 规则构建
# ---------------------------------------------------------------------------
@dataclass
class Plan:
    mode: str
    policies: dict[str, str]
    sets: dict[str, FeedSet]
    singbox_direct_tag: str = "direct"
    v2rayn_proxy_tag: str = "proxy"
    allow_direct_fallback: bool = False

    def active(self):
        for feed in FEEDS:
            pol = self.policies[feed]
            if pol != "SKIP" and not self.sets[feed].empty():
                yield feed, pol, self.sets[feed]

    def proxy_labels(self) -> list[str]:
        return dedup(p for _, p, _ in self.active() if p != "DIRECT")


def mihomo_rules(plan: Plan) -> list[str]:
    out = []
    for _feed, pol, fs in plan.active():
        out += [f"DOMAIN-SUFFIX,{d},{pol}" for d in fs.domain_suffix]
        out += [f"DOMAIN,{d},{pol}" for d in fs.domain]
        for c in fs.ip_cidr:
            t = "IP-CIDR6" if ":" in c else "IP-CIDR"
            out.append(f"{t},{c},{pol},no-resolve")
    return out


def render_mihomo_text(plan: Plan) -> str:
    lines = [
        f"# trading-routing {VERSION} · mode={plan.mode} · " +
        " · ".join(f"{f}={plan.policies[f]}" for f in FEEDS),
        "# 粘到 rules: 的最前面（必须在任何 GEOSITE / GEOIP / RULE-SET / MATCH 之前）。",
        "# 不包含 dns / hosts / tun / sniffer 改动；不要把这些域名加入 fake-ip-filter。",
        "# 粘贴前删掉订阅里同一域名/网段的旧交易规则；导入后用 lint-rules 和连接日志核对。",
    ]
    if plan.proxy_labels():
        lines.append("# 预览：引用的代理组 " + ", ".join(plan.proxy_labels()) +
                     " 必须已存在于 proxy-groups，否则不要导入。")
    rules = mihomo_rules(plan)
    if not rules:
        lines.append("# （所有通道都是 skip：没有规则）")
    lines += [f"  - {r}" for r in rules]
    return "\n".join(lines) + "\n"


JS_TEMPLATE = r"""// trading-routing __VERSION__ · mihomo 订阅覆写（function main(config)）
// mode=__MODE__ · __SUMMARY__
// 只做一件事：把交易行情规则放到 rules 最前面。
// 不改 dns / hosts / tun / sniffer / proxies / proxy-groups，不创建任何代理组。
//
// 引用的代理组不存在时（大写 WARN 日志）：
//   - 默认：该通道整体跳过——不插入规则、也不清理订阅里的同键旧规则，订阅原分流保持不变；
//     不会悄悄改成 DIRECT。其他通道照常处理。
//   - 仅当生成时显式加了 --allow-direct-fallback：Rithmic 改为 DIRECT（dxFeed / ATAS 始终只跳过）。
//
// 清理范围有限：只删除与本脚本条目“类型+值完全相同”的 DOMAIN / DOMAIN-SUFFIX / IP-CIDR / IP-CIDR6 旧规则。
// DOMAIN-KEYWORD / DOMAIN-REGEX / RULE-SET / GEOSITE / GEOIP / 更宽的后缀或网段 / AND/OR 等不会删除；
// 它们排在本脚本规则之后，通常不再先命中，但不保证无残留，导入后请看连接日志核对。
function main(config) {
  var FEEDS = __FEEDS__;
  var MANAGED_TYPES = { "DOMAIN": 1, "DOMAIN-SUFFIX": 1, "IP-CIDR": 1, "IP-CIDR6": 1 };
  if (!config || typeof config !== "object") return config;

  function warn(msg) {
    if (typeof console !== "undefined" && console.log) console.log("[trading-routing][WARN] " + msg);
  }

  var groupNames = {};
  var groups = Array.isArray(config["proxy-groups"]) ? config["proxy-groups"] : [];
  for (var g = 0; g < groups.length; g++) {
    if (groups[g] && typeof groups[g].name === "string") groupNames[groups[g].name] = true;
  }

  var head = [];
  var managed = {};
  for (var f = 0; f < FEEDS.length; f++) {
    var feed = FEEDS[f];
    var target = feed.policy;
    if (target !== "DIRECT" && !groupNames[target]) {
      if (feed.fallback === "DIRECT") {
        warn("REQUIRED GROUP MISSING: " + target + " 不存在；" + feed.name +
             " 按 --allow-direct-fallback 改为 DIRECT（不是所选代理）");
        target = "DIRECT";
      } else {
        warn("REQUIRED GROUP MISSING: " + target + " 不存在；" + feed.name +
             " 未改写（不插入、不清理旧规则），仍按订阅原分流——不是所选代理");
        continue;
      }
    }
    for (var r = 0; r < feed.rules.length; r++) {
      var p = feed.rules[r];
      managed[p[0] + "|" + p[1]] = true;
      if (p[0] === "IP-CIDR" || p[0] === "IP-CIDR6") {
        head.push(p[0] + "," + p[1] + "," + target + ",no-resolve");
      } else {
        head.push(p[0] + "," + p[1] + "," + target);
      }
    }
  }

  var old = Array.isArray(config.rules) ? config.rules : [];
  var kept = [];
  for (var i = 0; i < old.length; i++) {
    var rule = old[i];
    if (typeof rule === "string") {
      var parts = rule.split(",");
      var type = (parts[0] || "").trim().toUpperCase();
      var val = (parts[1] || "").trim().toLowerCase();
      if (MANAGED_TYPES[type] && managed[type + "|" + val]) continue; // 仅删除完全同键的旧规则
    }
    kept.push(rule);
  }
  config.rules = head.concat(kept);
  return config;
}
"""


def render_mihomo_js(plan: Plan) -> str:
    feeds = []
    for feed, pol, fs in plan.active():
        rules = [["DOMAIN-SUFFIX", d] for d in fs.domain_suffix] + [["DOMAIN", d] for d in fs.domain]
        rules += [["IP-CIDR6" if ":" in c else "IP-CIDR", c] for c in fs.ip_cidr]
        fb = "DIRECT" if (feed == "rithmic" and plan.allow_direct_fallback) else "SKIP"
        feeds.append({"name": feed, "policy": pol, "fallback": fb, "rules": rules})
    summary = " · ".join(f"{f}={plan.policies[f]}" for f in FEEDS)
    return (JS_TEMPLATE.replace("__VERSION__", VERSION).replace("__MODE__", plan.mode)
            .replace("__SUMMARY__", summary)
            .replace("__FEEDS__", json.dumps(feeds, ensure_ascii=False, indent=2).replace("\n", "\n  ")))


def render_v2rayn(plan: Plan) -> str:
    """v2rayN 路由规则数组片段（不是完整配置）。v2rayN 只有一个“代理”出口，多个不同代理组无法区分。"""
    if len(plan.proxy_labels()) > 1:
        raise UsageError("v2rayN 只有一个代理出口（当前活动节点），无法同时表达多个不同代理组；"
                         "去掉 v2rayn 格式或让各通道使用同一个组")
    rules = []
    for feed, pol, fs in plan.active():
        tag = "direct" if pol == "DIRECT" else plan.v2rayn_proxy_tag
        doms = [f"domain:{d}" for d in fs.domain_suffix] + [f"full:{d}" for d in fs.domain]
        if doms:
            rules.append({"remarks": f"trading-{feed}-domain", "outboundTag": tag, "domain": doms, "enabled": True})
        if fs.ip_cidr:
            rules.append({"remarks": f"trading-{feed}-ip", "outboundTag": tag, "ip": list(fs.ip_cidr), "enabled": True})
    return json.dumps(rules, ensure_ascii=False, indent=2) + "\n"


def render_singbox(plan: Plan) -> str:
    """sing-box route.rules 片段（数组），插到 route.rules 中 sniff / hijack-dns 之后、其他路由规则之前。"""
    rules = []
    for _feed, pol, fs in plan.active():
        out = plan.singbox_direct_tag if pol == "DIRECT" else pol
        if fs.domain_suffix or fs.domain:
            r = {}
            if fs.domain_suffix:
                r["domain_suffix"] = list(fs.domain_suffix)
            if fs.domain:
                r["domain"] = list(fs.domain)
            r["outbound"] = out
            rules.append(r)
        if fs.ip_cidr:
            rules.append({"ip_cidr": list(fs.ip_cidr), "outbound": out})
    return json.dumps(rules, ensure_ascii=False, indent=2) + "\n"


def render_usage(plan: Plan, formats: list[str]) -> str:
    labels = plan.proxy_labels()
    L = [f"# 生成结果说明（trading-routing {VERSION}）", "",
         f"- 生成时间（本机时区）：{_dt.datetime.now().strftime('%Y-%m-%d %H:%M %Z').strip()}",
         f"- 模式：`{plan.mode}`", ""]
    L += ["| 通道 | 策略 | 域名后缀 | 精确域名 | 网段 |", "|---|---|---|---|---|"]
    for feed in FEEDS:
        fs = plan.sets[feed]
        L.append(f"| {feed} | {plan.policies[feed]} | {len(fs.domain_suffix)} | {len(fs.domain)} | {len(fs.ip_cidr)} |")
    L += ["", "SKIP = 不生成规则，交给订阅原有分流。", ""]
    if labels:
        L += ["## ⚠ 预览状态", "",
              f"引用的代理组：{', '.join('`'+x+'`' for x in labels)}。",
              "这些组必须由用户在客户端里**已经建好**并指向选定的行情 VPS 入口；本脚本不会也不能创建节点。",
              "组不存在时：规则文本 / v2rayN / sing-box 片段**只能预览，不得导入**（mihomo 会拒绝加载引用不存在组的规则）。",
              ("mihomo JS 覆写：组不存在时 Rithmic 按 --allow-direct-fallback 改为 DIRECT，并打印 WARN 日志。"
               if plan.allow_direct_fallback else
               "mihomo JS 覆写：组不存在时该通道**不改写**（不插入、不清理旧规则），并打印 "
               "`[trading-routing][WARN] REQUIRED GROUP MISSING`；不会悄悄改成直连。"), ""]
    if "v2rayn" in formats and labels:
        L += [f"- v2rayN：代理通道写成 outboundTag=`{plan.v2rayn_proxy_tag}`。v2rayN 的 `proxy` 通常等于“当前活动节点”，"
              "不是独立分组；若当前节点不是行情 VPS，会走错。只有确认标签对应选定节点时才导入。", ""]
    L += ["## 文件", ""]
    names = {"mihomo": "mihomo-rules.txt：粘到 rules: 最前", "mihomo-js": "mihomo-override.js：订阅覆写脚本 main(config)",
             "v2rayn": "v2rayn-rules.json：v2rayN 规则数组片段（不是完整配置）",
             "sing-box": "sing-box-route-rules.json：route.rules 片段（数组）"}
    L += [f"- {names[f]}" for f in formats]
    if "mihomo-js" in formats:
        L += ["", "## JS 清理范围", "",
              "只删除与本脚本条目类型+值完全相同的 DOMAIN / DOMAIN-SUFFIX / IP-CIDR(6) 旧规则；"
              "DOMAIN-KEYWORD、RULE-SET、GEOSITE、GEOIP、更宽的后缀/网段等不会删除。这些规则排在交易规则之后，"
              "但不能保证没有残留，导入后请看连接日志。"]
    L += ["", "## 未验证", "", "本目录只经过离线文件生成与格式检查，**未**在任何真实客户端里导入验证。"
          "导入前先备份当前配置；导入后看连接日志确认命中规则与出口。", ""]
    return "\n".join(L)


FILENAMES = {"mihomo": "mihomo-rules.txt", "mihomo-js": "mihomo-override.js",
             "v2rayn": "v2rayn-rules.json", "sing-box": "sing-box-route-rules.json"}
RENDER = {"mihomo": render_mihomo_text, "mihomo-js": render_mihomo_js,
          "v2rayn": render_v2rayn, "sing-box": render_singbox}


def write_outputs(plan: Plan, out_dir: str, formats: list[str]) -> list[str]:
    """输出目录必须不存在。先在同级隐藏临时目录写完，再一次性改名为目标目录；
    中途被打断时只会留下 .trading-rules-staging-* 临时目录，目标目录不会出现半成品。"""
    out_dir = os.path.abspath(out_dir)
    if os.path.lexists(out_dir):
        raise UsageError(f"输出目录 {out_dir} 已存在（包括空目录）：不覆盖，请换一个不存在的新路径")
    parent = os.path.dirname(out_dir)
    if not os.path.isdir(parent):
        raise UsageError(f"上级目录 {parent} 不存在")
    files = {FILENAMES[f]: RENDER[f](plan) for f in formats}
    files["USAGE.md"] = render_usage(plan, formats)
    staging = tempfile.mkdtemp(prefix=".trading-rules-staging-", dir=parent)
    for name, content in files.items():
        with open(os.path.join(staging, name), "x", encoding="utf-8") as fh:
            fh.write(content)
    if os.path.lexists(out_dir):  # 写入期间被别的进程抢先创建
        raise UsageError(f"输出目录 {out_dir} 在写入期间出现；结果留在 {staging}，未覆盖任何内容")
    os.rename(staging, out_dir)
    return [os.path.join(out_dir, n) for n in files]


# ---------------------------------------------------------------------------
# 只读检查：mihomo 规则文本
# ---------------------------------------------------------------------------
def parse_rule_lines(text: str) -> list[tuple[int, list[str]]]:
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("#") or not s:
            continue
        if s.startswith("- "):
            s = s[2:].strip()
        s = s.strip("'\"")
        parts = [p.strip() for p in s.split(",")]
        if len(parts) >= 2 and re.match(r"^[A-Z][A-Z0-9-]+$", parts[0]):
            out.append((n, parts))
    return out


def _rule_risk(t: str, parts: list[str], dom_keys: list[tuple[str, str]], nets) -> str | None:
    """判断一条排在交易规则之前的非交易规则能否被证明“不会抢先命中交易流量”。
    返回 None = 可证明不相交；否则返回原因。按 mihomo 规则自上而下、首条命中即停的语义判断。"""
    v = parts[1].strip().lower() if len(parts) > 1 else ""
    opts = [p.strip().lower() for p in parts[3:]]
    if t in ("DOMAIN", "DOMAIN-SUFFIX"):
        for kt, kv in dom_keys:
            if t == "DOMAIN" and (_covers(kv, v) if kt == "DOMAIN-SUFFIX" else v == kv):
                return f"精确域名 {v} 属于交易域名"
            if t == "DOMAIN-SUFFIX" and (_covers(v, kv) or (kt == "DOMAIN-SUFFIX" and _covers(kv, v))):
                return f"后缀 {v} 与交易域名 {kv} 重叠"
        return None
    if t in ("IP-CIDR", "IP-CIDR6"):
        try:
            n = ipaddress.ip_network(v, strict=False)
        except ValueError:
            return "无法解析的网段"
        for tn in nets:
            if tn.version == n.version and tn.overlaps(n):
                return f"网段 {n} 与交易网段 {tn} 重叠"
        if "no-resolve" in opts or n.is_private or n.is_loopback or n.is_link_local:
            return None
        return f"网段 {n} 未带 no-resolve，交易域名解析后的地址可能落入"
    if t == "MATCH":
        return "MATCH 兜底一定先命中"
    return f"{t} 规则的命中范围无法离线证明与交易流量不相交（如 GEOIP/GEOSITE/RULE-SET/KEYWORD/REGEX/逻辑规则/端口/进程等）"


def lint_rules(text: str, sets: dict[str, FeedSet]) -> tuple[list[str], list[str]]:
    """只看规则行，不解析整个 YAML。返回 (FAIL 列表, WARN 列表)。
    FAIL：确定有问题（交易规则排在 MATCH 之后、同键重复/冲突、IP 规则缺 no-resolve、没有交易规则）。
    WARN：排在交易规则之前、无法证明不会抢先命中的规则——不代表一定出错，需要看连接日志确认。"""
    fails, warns = [], []
    trading_keys: dict[tuple[str, str], str] = {}
    for feed, fs in sets.items():
        for d in fs.domain_suffix:
            trading_keys[("DOMAIN-SUFFIX", d)] = feed
        for d in fs.domain:
            trading_keys[("DOMAIN", d)] = feed
        for c in fs.ip_cidr:
            trading_keys[("IP-CIDR6" if ":" in c else "IP-CIDR", c)] = feed
    dom_keys = [k for k in trading_keys if k[0].startswith("DOMAIN")]
    nets = [ipaddress.ip_network(k[1]) for k in trading_keys if k[0].startswith("IP-CIDR")]
    seen: dict[tuple[str, str], tuple[int, str]] = {}
    risky: list[tuple[int, str, str]] = []   # (行号, 规则文本, 原因)
    affected: dict[int, int] = {}           # 风险规则行号 → 其后交易规则数
    hits = 0
    for n, parts in parse_rule_lines(text):
        t = parts[0].upper()
        key = (t, parts[1].strip().lower()) if len(parts) >= 2 else (t, "")
        if t in MANAGED_TYPES and len(parts) >= 3:
            if key in seen:
                pn, ptarget = seen[key]
                kind = "冲突" if ptarget != parts[2] else "重复"
                fails.append(f"第 {n} 行 {kind}：{t},{parts[1]} 已在第 {pn} 行出现（{ptarget} vs {parts[2]}）")
            else:
                seen[key] = (n, parts[2])
        if key in trading_keys and len(parts) >= 3:
            hits += 1
            for rn, _rt, _why in risky:
                affected[rn] = affected.get(rn, 0) + 1
            if t.startswith("IP-CIDR") and "no-resolve" not in [p.strip().lower() for p in parts[3:]]:
                fails.append(f"第 {n} 行 {t},{parts[1]} 缺少 no-resolve")
            continue
        why = _rule_risk(t, parts, dom_keys, nets)
        if why:
            risky.append((n, ",".join(parts[:2]), why))
    for rn, rt, why in risky:
        if rn not in affected:
            continue
        msg = f"第 {rn} 行 {rt} 排在 {affected[rn]} 条交易规则之前：{why}"
        (fails if rt.upper().startswith("MATCH") else warns).append(msg)
    if hits == 0:
        fails.append("没有找到任何交易规则行（Rithmic/dxFeed/ATAS）")
    return fails, warns


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_plan(a) -> Plan:
    sets = load_sets(a.manifest, a.replace_builtin, a.no_ip)
    pol = {
        "rithmic": parse_policy(a.rithmic_policy, "rithmic", a.mode),
        "dxfeed": parse_policy(a.dxfeed_policy, "dxfeed", a.mode),
        "atas": parse_policy(a.atas_policy, "atas", a.mode),
    }
    if a.allow_direct_fallback and a.mode != "named-proxy":
        raise UsageError("--allow-direct-fallback 只在 --mode named-proxy 下有意义")
    if sets["rithmic"].empty():
        raise UsageError("Rithmic 清单为空：至少要有域名")
    return Plan(a.mode, pol, sets, validate_label(a.singbox_direct_tag, "--singbox-direct-tag", True),
                validate_label(a.v2rayn_proxy_tag, "--v2rayn-proxy-tag", True), a.allow_direct_fallback)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="交易行情分流规则生成 / 只读检查（不改任何真实配置）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--manifest", help="可选 JSON 清单（见 examples/manifest.example.json），可只含域名")
        p.add_argument("--replace-builtin", action="store_true", help="manifest 里写了的通道整体替换内置清单（默认追加）")
        p.add_argument("--no-ip", action="store_true", help="只生成域名规则")

    g = sub.add_parser("generate", help="生成规则文件到新目录")
    common(g)
    g.add_argument("--mode", choices=["direct", "named-proxy"], default="direct",
                   help="Rithmic 模式：direct（默认，未选定 VPS）或 named-proxy（已选定 VPS 且明确要求）")
    g.add_argument("--rithmic-policy", help="direct 模式只能 DIRECT；named-proxy 模式为已有代理组名（默认 RITHMIC-SELECTED）")
    g.add_argument("--dxfeed-policy", default="skip", help="skip（默认，交给订阅）| DIRECT | 已有代理组名；与 Rithmic 独立")
    g.add_argument("--atas-policy", default="skip", help="ATAS 平台自身（登录/更新）：skip（默认）| DIRECT | 组名；不是行情")
    g.add_argument("--formats", default="mihomo,mihomo-js,v2rayn,sing-box",
                   help="逗号分隔：mihomo,mihomo-js,v2rayn,sing-box")
    g.add_argument("--allow-direct-fallback", action="store_true",
                   help="仅 named-proxy：JS 覆写里代理组缺失时 Rithmic 改为 DIRECT（默认不改写并 WARN）")
    g.add_argument("--singbox-direct-tag", default="direct", help="sing-box 直连出站 tag")
    g.add_argument("--v2rayn-proxy-tag", default="proxy", help="v2rayN 代理通道 outboundTag（默认 proxy=当前活动节点）")
    g.add_argument("--out-dir", help="输出目录（必须不存在，空目录也拒绝；默认 ./trading-rules-<时间戳>）")
    g.add_argument("--stdout", choices=list(FILENAMES), help="只把某一种格式打印到终端，不写文件")

    l = sub.add_parser("lint-rules", help="只读检查 mihomo 规则文本")
    common(l)
    l.add_argument("file", help="包含 '- TYPE,VALUE,TARGET' 规则行的文本（可以是导出的 YAML，只看规则行）")

    s = sub.add_parser("show", help="打印生效清单（JSON）")
    common(s)

    a = ap.parse_args(argv)
    try:
        if a.cmd == "show":
            sets = load_sets(a.manifest, a.replace_builtin, a.no_ip)
            print(json.dumps({k: v.__dict__ for k, v in sets.items()}, ensure_ascii=False, indent=2))
            return 0
        if a.cmd == "lint-rules":
            sets = load_sets(a.manifest, a.replace_builtin, a.no_ip)
            with open(a.file, encoding="utf-8") as fh:
                fails, warns = lint_rules(fh.read(), sets)
            for p in fails:
                print("FAIL", p)
            for p in warns:
                print("WARN", p)
            if fails:
                print(f"{len(fails)} 个确定问题，{len(warns)} 个无法证明安全的位置")
                return 1
            if warns:
                print(f"无确定问题；{len(warns)} 个规则位置无法离线证明安全，请用连接日志确认命中")
                return 3
            print("OK：未发现排在交易规则之前且可能抢先命中的规则（仅文本检查，不代表已在客户端验证）")
            return 0
        plan = build_plan(a)
        formats = [x.strip() for x in a.formats.split(",") if x.strip()]
        bad = [x for x in formats if x not in FILENAMES]
        if bad or not formats:
            raise UsageError(f"未知格式 {bad}；可选 {list(FILENAMES)}")
        labels = plan.proxy_labels()
        if labels:
            print(f"[预览] 引用代理组 {', '.join(labels)}：客户端里没有这个组/节点时只能预览，不得导入。", file=sys.stderr)
        for f in formats if not a.stdout else [a.stdout]:
            RENDER[f](plan)  # 先全部渲染一遍，格式不支持时在写文件前报错
        if a.stdout:
            sys.stdout.write(RENDER[a.stdout](plan))
            return 0
        out_dir = a.out_dir or f"./trading-rules-{_dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
        for p in write_outputs(plan, out_dir, formats):
            print(p)
        print("已生成（仅文件，未导入任何客户端）。", file=sys.stderr)
        return 0
    except UsageError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
