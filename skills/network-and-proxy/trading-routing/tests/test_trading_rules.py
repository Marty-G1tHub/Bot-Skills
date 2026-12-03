"""离线测试：python3 -m unittest discover -s tests -v（在 trading-routing/ 目录下运行）。
不联网、不读取任何真实配置；mihomo / sing-box / node 可执行文件存在时额外做格式检查，否则 SKIP。"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import trading_rules as tr  # noqa: E402

UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = tr.main(argv)
    return code, out.getvalue(), err.getvalue()


def gen(tmp, *args, name="out"):
    d = os.path.join(tmp, name)
    code, out, err = run(["generate", "--out-dir", d, *args])
    return code, d, out, err


def read(d, f):
    with open(os.path.join(d, f), encoding="utf-8") as fh:
        return fh.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="trtest-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class PolicyTests(Base):
    def test_direct_default(self):
        code, d, _, err = gen(self.tmp)
        self.assertEqual(code, 0, err)
        txt = read(d, "mihomo-rules.txt")
        self.assertIn("DOMAIN-SUFFIX,rithmic.com,DIRECT", txt)
        self.assertNotIn("dxfeed", txt.split("\n", 3)[-1])  # dxFeed 默认 skip
        self.assertNotIn("atas.net", txt)
        self.assertNotIn("预览", err)

    def test_named_proxy_default_label(self):
        code, d, _, err = gen(self.tmp, "--mode", "named-proxy")
        self.assertEqual(code, 0, err)
        txt = read(d, "mihomo-rules.txt")
        self.assertIn("DOMAIN-SUFFIX,rithmic.com,RITHMIC-SELECTED", txt)
        self.assertNotIn(",DIRECT", txt.replace("# ", ""))
        self.assertIn("只能预览", err)
        self.assertIn("不得导入", read(d, "USAGE.md"))

    def test_direct_mode_rejects_proxy_policy(self):
        code, _, _, err = gen(self.tmp, "--mode", "direct", "--rithmic-policy", "HK")
        self.assertEqual(code, 2)
        self.assertIn("named-proxy", err)

    def test_named_proxy_rejects_direct(self):
        code, _, _, _ = gen(self.tmp, "--mode", "named-proxy", "--rithmic-policy", "DIRECT")
        self.assertEqual(code, 2)

    def test_two_feeds_independent(self):
        code, d, _, err = gen(self.tmp, "--mode", "named-proxy", "--rithmic-policy", "RITHMIC-SELECTED",
                              "--dxfeed-policy", "DIRECT", "--formats", "mihomo,sing-box")
        self.assertEqual(code, 0, err)
        txt = read(d, "mihomo-rules.txt")
        self.assertIn("DOMAIN-SUFFIX,rithmic.com,RITHMIC-SELECTED", txt)
        self.assertIn("DOMAIN-SUFFIX,dxfeed.com,DIRECT", txt)
        self.assertNotIn("dxfeed.com,RITHMIC-SELECTED", txt)
        sb = json.loads(read(d, "sing-box-route-rules.json"))
        outs = {(tuple(r.get("domain_suffix", [])) or ("ip",))[0]: r["outbound"] for r in sb}
        self.assertEqual(outs["rithmic.com"], "RITHMIC-SELECTED")
        self.assertEqual(outs["dxfeed.com"], "direct")

    def test_rithmic_direct_dxfeed_proxy(self):
        code, d, _, _ = gen(self.tmp, "--dxfeed-policy", "PROXY", "--formats", "mihomo")
        self.assertEqual(code, 0)
        txt = read(d, "mihomo-rules.txt")
        self.assertIn("rithmic.com,DIRECT", txt)
        self.assertIn("dxfeed.com,PROXY", txt)

    def test_v2rayn_refuses_two_distinct_groups(self):
        code, _, _, err = gen(self.tmp, "--mode", "named-proxy", "--dxfeed-policy", "OTHER")
        self.assertEqual(code, 2)
        self.assertIn("v2rayN", err)

    def test_sensitive_labels_rejected(self):
        for bad in ["1.2.3.4", "hk-node.example.com", "12345678-1234-1234-1234-1234567890ab",
                    "a,b", "vless://x", "HK 01", "deadbeefdeadbeefdeadbeefdeadbeef"]:
            code, _, _, _ = gen(self.tmp, "--mode", "named-proxy", "--rithmic-policy", bad, name="x")
            self.assertEqual(code, 2, bad)


class OutputSafetyTests(Base):
    def all_outputs(self, *args):
        code, d, _, err = gen(self.tmp, *args)
        self.assertEqual(code, 0, err)
        return d, {f: read(d, f) for f in os.listdir(d)}

    def test_no_dns_hosts_keys_and_no_secrets(self):
        for mode in (["--mode", "direct"], ["--mode", "named-proxy"]):
            shutil.rmtree(os.path.join(self.tmp, "out"), ignore_errors=True)
            _, files = self.all_outputs(*mode, "--formats", "mihomo,mihomo-js,sing-box")
            for name, content in files.items():
                self.assertIsNone(UUID_RE.search(content), name)
                if name == "USAGE.md":
                    continue
                # 只看代码/数据行，注释里的说明文字允许提到这些词
                content = "\n".join(l for l in content.splitlines()
                                    if not l.lstrip().startswith(("#", "//")))
                for word in ("nameserver", "fake-ip-filter", "hosts:", "\"hosts\"", "config.dns", "config.hosts",
                             "proxy-groups\"] =", "password", "vless://", "trojan://"):
                    self.assertNotIn(word, content, f"{name}: {word}")

    def test_no_overwrite(self):
        code, d, _, _ = gen(self.tmp)
        self.assertEqual(code, 0)
        before = read(d, "mihomo-rules.txt")
        code2, _, _, err = gen(self.tmp, "--mode", "named-proxy")
        self.assertEqual(code2, 2)
        self.assertIn("不覆盖", err)
        self.assertEqual(before, read(d, "mihomo-rules.txt"))

    def test_empty_existing_dir_rejected(self):
        d = os.path.join(self.tmp, "empty")
        os.makedirs(d)
        code, _, err = run(["generate", "--out-dir", d])
        self.assertEqual(code, 2)
        self.assertIn("已存在", err)
        self.assertEqual(os.listdir(d), [])

    def test_no_staging_left_after_success(self):
        code, d, _, _ = gen(self.tmp)
        self.assertEqual(code, 0)
        self.assertEqual([x for x in os.listdir(self.tmp) if x.startswith(".trading-rules-staging-")], [])
        self.assertIn("USAGE.md", os.listdir(d))

    def test_allow_direct_fallback_requires_named_proxy(self):
        code, _, _, err = gen(self.tmp, "--allow-direct-fallback")
        self.assertEqual(code, 2)

    def test_rules_no_duplicates(self):
        plan_rules = tr.mihomo_rules(tr.Plan("direct", {"rithmic": "DIRECT", "dxfeed": "DIRECT", "atas": "DIRECT"},
                                             tr.load_sets(None, False, False)))
        keys = [",".join(r.split(",")[:2]) for r in plan_rules]
        self.assertEqual(len(keys), len(set(keys)))


class ManifestTests(Base):
    def write_manifest(self, obj):
        p = os.path.join(self.tmp, "m.json")
        with open(p, "w") as f:
            json.dump(obj, f)
        return p

    def test_domain_only_manifest_replace(self):
        m = self.write_manifest({"rithmic": {"domain_suffix": ["rithmic.com"]}, "dxfeed": {"domain": ["feed.example.org"]}})
        code, d, _, err = gen(self.tmp, "--manifest", m, "--replace-builtin", "--dxfeed-policy", "DIRECT")
        self.assertEqual(code, 0, err)
        txt = read(d, "mihomo-rules.txt")
        self.assertNotIn("IP-CIDR", txt)
        self.assertIn("DOMAIN,feed.example.org,DIRECT", txt)

    def test_overlap_between_feeds_rejected(self):
        m = self.write_manifest({"dxfeed": {"domain": ["x.rithmic.com"]}})
        code, _, _, err = gen(self.tmp, "--manifest", m)
        self.assertEqual(code, 2)
        self.assertIn("冲突", err)

    def test_private_and_fakeip_rejected(self):
        for c in ["192.168.1.0/24", "198.18.0.1/16", "10.0.0.1/32", "8.0.0.0/8"]:
            m = self.write_manifest({"rithmic": {"ip_cidr": [c]}})
            code, _, _, _ = gen(self.tmp, "--manifest", m, name="o" + c.replace("/", "_"))
            self.assertEqual(code, 2, c)

    def test_no_ip_flag(self):
        code, d, _, _ = gen(self.tmp, "--no-ip", "--formats", "mihomo")
        self.assertEqual(code, 0)
        self.assertNotIn("IP-CIDR", read(d, "mihomo-rules.txt"))


class LintTests(Base):
    def lint(self, text):
        p = os.path.join(self.tmp, "r.txt")
        with open(p, "w") as f:
            f.write(text)
        return run(["lint-rules", p])

    def block(self):
        code, d, _, _ = gen(self.tmp, "--formats", "mihomo", name="blk")
        return read(d, "mihomo-rules.txt")

    def test_generated_then_subscription_passes(self):
        text = "rules:\n" + self.block() + "  - GEOIP,CN,DIRECT\n  - MATCH,PROXY\n"
        code, out, _ = self.lint(text)
        self.assertEqual(code, 0, out)

    def test_provably_disjoint_rules_before_are_ok(self):
        text = ("  - DOMAIN-SUFFIX,example.org,PROXY\n  - IP-CIDR,192.168.0.0/16,DIRECT\n"
                "  - IP-CIDR,203.0.113.0/24,PROXY,no-resolve\n" + self.block() + "  - MATCH,PROXY\n")
        code, out, _ = self.lint(text)
        self.assertEqual(code, 0, out)

    def test_after_match_fails(self):
        code, out, _ = self.lint("rules:\n  - MATCH,PROXY\n  - DOMAIN-SUFFIX,rithmic.com,DIRECT\n")
        self.assertEqual(code, 1)
        self.assertIn("MATCH", out)

    def test_unprovable_rules_before_warn_not_fail(self):
        for pre in ["GEOIP,US,PROXY", "GEOSITE,geolocation-!cn,PROXY", "RULE-SET,anything,PROXY",
                    "DOMAIN-KEYWORD,rith,PROXY", "DOMAIN-SUFFIX,com,PROXY", "DOMAIN,x.rithmic.com,PROXY",
                    "IP-CIDR,38.0.0.0/8,PROXY,no-resolve", "IP-CIDR,8.8.8.0/24,PROXY",
                    "AND,((NETWORK,TCP),(DST-PORT,443)),PROXY", "DST-PORT,64100,PROXY", "PROCESS-NAME,OFT.Platform.exe,PROXY"]:
            code, out, _ = self.lint(f"  - {pre}\n" + self.block())
            self.assertEqual(code, 3, pre + "\n" + out)
            self.assertIn("WARN", out)
            self.assertNotIn("永远", out)

    def test_conflict_detected(self):
        code, out, _ = self.lint("  - DOMAIN-SUFFIX,rithmic.com,DIRECT\n  - DOMAIN-SUFFIX,rithmic.com,PROXY\n")
        self.assertEqual(code, 1)
        self.assertIn("冲突", out)


def _which(name):
    return shutil.which(name)


class CoreFormatTests(Base):
    """可选：用本机 mihomo / sing-box / node 做语法与行为检查（不是客户端 GUI 导入验证）。"""

    def _gen(self, *args):
        code, d, _, err = gen(self.tmp, *args)
        self.assertEqual(code, 0, err)
        return d

    @unittest.skipUnless(_which("mihomo"), "mihomo 不在 PATH")
    def test_mihomo_parses_rules(self):
        for mode in ("direct", "named-proxy"):
            d = self._gen("--mode", mode, "--dxfeed-policy", "DIRECT", "--formats", "mihomo")
            rules = [l for l in read(d, "mihomo-rules.txt").splitlines() if l.startswith("  - ")]
            cfg = ("mixed-port: 0\nproxies: []\nproxy-groups:\n  - name: RITHMIC-SELECTED\n    type: select\n"
                   "    proxies: [DIRECT]\nrules:\n" + "\n".join(rules) + "\n  - MATCH,DIRECT\n")
            wd = os.path.join(self.tmp, "mh-" + mode)
            os.makedirs(wd)
            with open(os.path.join(wd, "config.yaml"), "w") as f:
                f.write(cfg)
            r = subprocess.run(["mihomo", "-t", "-d", wd, "-f", os.path.join(wd, "config.yaml")],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            shutil.rmtree(d)

    @unittest.skipUnless(_which("sing-box"), "sing-box 不在 PATH")
    def test_singbox_check(self):
        d = self._gen("--mode", "named-proxy", "--dxfeed-policy", "DIRECT", "--formats", "sing-box")
        rules = json.loads(read(d, "sing-box-route-rules.json"))
        cfg = {"outbounds": [{"type": "direct", "tag": "direct"},
                             {"type": "selector", "tag": "RITHMIC-SELECTED", "outbounds": ["direct"]}],
               "route": {"rules": rules, "final": "direct"}}
        p = os.path.join(self.tmp, "sb.json")
        with open(p, "w") as f:
            json.dump(cfg, f)
        r = subprocess.run(["sing-box", "check", "-c", p], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def _run_js(self, js, harness_body):
        p = os.path.join(self.tmp, "h%d.js" % len(os.listdir(self.tmp)))
        with open(p, "w") as f:
            f.write(js + "\nconst LOG = []; console.log = (m) => LOG.push(String(m));\n" + harness_body)
        r = subprocess.run(["node", p], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    HARNESS = r"""
const sub = (withGroup) => {
  const c = {dns: {enable: true, "enhanced-mode": "fake-ip", nameserver: ["https://doh.example/dns-query"]},
    hosts: {"a.example": "203.0.113.9"},
    "proxy-groups": [{name: "PROXY", type: "select", proxies: ["DIRECT"]}],
    rules: ["DOMAIN-SUFFIX,rithmic.com,PROXY", "DOMAIN-KEYWORD,rithmic,PROXY", "GEOIP,CN,DIRECT", "MATCH,PROXY"]};
  if (withGroup) c["proxy-groups"].push({name: "RITHMIC-SELECTED", type: "select", proxies: ["DIRECT"]});
  return c;
};
const a = sub(false); const snapDns = JSON.stringify(a.dns), snapHosts = JSON.stringify(a.hosts);
main(a);
const b = sub(true); main(b);
process.stdout.write(JSON.stringify({
  missing: {rules: a.rules, dnsSame: JSON.stringify(a.dns) === snapDns, hostsSame: JSON.stringify(a.hosts) === snapHosts,
            groups: a["proxy-groups"].length, log: LOG.slice()},
  present: {first: b.rules[0], rules: b.rules}}));
"""

    @unittest.skipUnless(_which("node"), "node 不在 PATH")
    def test_mihomo_js_missing_group_default_no_rewrite(self):
        d = self._gen("--mode", "named-proxy", "--dxfeed-policy", "PROXY", "--formats", "mihomo-js")
        o = self._run_js(read(d, "mihomo-override.js"), self.HARNESS)
        m = o["missing"]
        # Rithmic 未改写：订阅原有 rithmic 规则保留，没有插入任何 Rithmic DIRECT / 代理规则
        self.assertIn("DOMAIN-SUFFIX,rithmic.com,PROXY", m["rules"])
        self.assertFalse(any(r.startswith("DOMAIN-SUFFIX,rithmic.com,DIRECT") for r in m["rules"]))
        self.assertFalse(any("RITHMIC-SELECTED" in r for r in m["rules"]))
        self.assertFalse(any(r.startswith("IP-CIDR,38.") for r in m["rules"]))
        # dxFeed 照常（组存在）
        self.assertEqual(m["rules"][0], "DOMAIN-SUFFIX,dxfeed.com,PROXY")
        self.assertTrue(any("REQUIRED GROUP MISSING" in l and "rithmic" in l for l in m["log"]))
        self.assertTrue(m["dnsSame"] and m["hostsSame"])
        self.assertEqual(m["groups"], 1)
        self.assertEqual(m["rules"][-2:], ["GEOIP,CN,DIRECT", "MATCH,PROXY"])
        # 组存在：Rithmic → 所选组，排在最前；同键旧规则被删，KEYWORD 残留保留（不声称彻底清理）
        p = o["present"]
        self.assertEqual(p["first"], "DOMAIN-SUFFIX,rithmic.com,RITHMIC-SELECTED")
        self.assertNotIn("DOMAIN-SUFFIX,rithmic.com,PROXY", p["rules"])
        self.assertIn("DOMAIN-KEYWORD,rithmic,PROXY", p["rules"])
        last = max(i for i, r in enumerate(p["rules"]) if "RITHMIC-SELECTED" in r or "dxfeed" in r)
        self.assertLess(last, p["rules"].index("DOMAIN-KEYWORD,rithmic,PROXY"))

    @unittest.skipUnless(_which("node"), "node 不在 PATH")
    def test_mihomo_js_explicit_direct_fallback(self):
        d = self._gen("--mode", "named-proxy", "--allow-direct-fallback", "--formats", "mihomo-js")
        o = self._run_js(read(d, "mihomo-override.js"), self.HARNESS)
        m = o["missing"]
        self.assertEqual(m["rules"][0], "DOMAIN-SUFFIX,rithmic.com,DIRECT")
        self.assertNotIn("DOMAIN-SUFFIX,rithmic.com,PROXY", m["rules"])
        self.assertTrue(any("REQUIRED GROUP MISSING" in l and "DIRECT" in l for l in m["log"]))

    @unittest.skipUnless(_which("node"), "node 不在 PATH")
    def test_mihomo_js_direct_mode(self):
        d = self._gen("--mode", "direct", "--formats", "mihomo-js")
        o = self._run_js(read(d, "mihomo-override.js"), self.HARNESS)
        self.assertEqual(o["missing"]["rules"][0], "DOMAIN-SUFFIX,rithmic.com,DIRECT")
        self.assertEqual(o["missing"]["log"], [])


if __name__ == "__main__":
    unittest.main()
