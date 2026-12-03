# trading-routing：交易行情分流规则生成器

给本地看盘软件（ATAS 等）的 Rithmic / dxFeed 行情生成客户端分流规则。**只生成文件、只读检查**：不联网，不改任何客户端、路由器、VPS，也不改 DNS 或 hosts。

## 文件

| 路径 | 说明 |
|---|---|
| `SKILL.md` | 技能说明与触发条件 |
| `runbook.md` | 通用流程与导入回滚步骤（中文） |
| `SOURCES.md` | 公开行情端点来源与时效 |
| `scripts/trading_rules.py` | 生成 / 检查脚本，Python 3.10+，只用标准库 |
| `examples/manifest.example.json` | 可选清单示例，可以只写域名 |
| `tests/test_trading_rules.py` | 离线测试 |

## 策略模型

| 通道 | 参数 | 可选值 | 默认 |
|---|---|---|---|
| Rithmic | `--mode` + `--rithmic-policy` | `direct` → 只能 `DIRECT`；`named-proxy` → 一个已有的代理组名 | `direct`；named-proxy 时组名默认 `RITHMIC-SELECTED` |
| dxFeed | `--dxfeed-policy` | `skip` / `DIRECT` / 组名 | `skip`（交给订阅） |
| ATAS 平台自身 | `--atas-policy` | `skip` / `DIRECT` / 组名 | `skip` |

三个通道的清单不允许重叠，否则报错；这样每一路都能单独切换。组名只允许中英文、数字、`-`、`_`，长度不超过 48，并且会拒绝像 IP、域名、uuid、URL 的名字，防止把真实节点名写进输出。

## 命令

```bash
cd trading-routing
# 默认：Rithmic 直连，dxFeed/ATAS 不加规则
python3 scripts/trading_rules.py generate --out-dir ./out-direct
# 已选定 VPS 且用户明确要求：Rithmic → RITHMIC-SELECTED，dxFeed 单独走 PROXY 组
python3 scripts/trading_rules.py generate --mode named-proxy --rithmic-policy RITHMIC-SELECTED \
    --dxfeed-policy PROXY --formats mihomo,mihomo-js,sing-box --out-dir ./out-proxy
# 只预览一种格式到终端
python3 scripts/trading_rules.py generate --mode named-proxy --stdout mihomo
# 用 manifest 追加/替换域名（可无 IP）
python3 scripts/trading_rules.py generate --manifest examples/manifest.example.json --out-dir ./out-m
python3 scripts/trading_rules.py show --manifest my.json --replace-builtin
# 已选定 VPS、且用户明确接受“组缺失时 Rithmic 改直连”：
python3 scripts/trading_rules.py generate --mode named-proxy --allow-direct-fallback --formats mihomo-js --out-dir ./out-fb
# 只读检查导出的 mihomo 规则
python3 scripts/trading_rules.py lint-rules exported-config.yaml
# 测试
python3 -m unittest discover -s tests -v
```

退出码：`0` 成功；`1` lint 有 FAIL；`3` lint 只有 WARN；`2` 参数错误或拒绝执行（例如输出路径已存在、组名可疑、通道冲突）。

### 输出目录

`--out-dir` 必须是**不存在**的路径，空目录也拒绝。脚本先把文件写到同级的隐藏临时目录 `.trading-rules-staging-*`，全部写完再一次性改名成目标目录，所以目标目录不会出现半成品。如果运行中途被打断（Ctrl-C、断电），可能留下这个 staging 目录：它不会被导入，确认无用后可以手动删除，脚本自己不删。

### lint-rules：FAIL 与 WARN

只看规则行，按 mihomo “自上而下、命中第一条即停”的语义判断，不解析整个 YAML。
- **FAIL**（确定问题）：交易规则前面有 `MATCH`；同类型同值的规则重复或冲突；交易 IP 规则缺 `no-resolve`；找不到任何交易规则。
- **WARN**（无法证明安全）：排在交易规则前面、又不能离线证明与交易流量不相交的规则，例如任意 `GEOIP`（不只 CN）、`GEOSITE`、`RULE-SET`（内容未知）、`DOMAIN-KEYWORD` / `DOMAIN-REGEX` / `DOMAIN-WILDCARD`、覆盖交易域名的更宽后缀、与交易网段重叠或不带 `no-resolve` 的公网 `IP-CIDR`、`AND` / `OR` / `NOT` / `SUB-RULE`、端口、进程、网络类型等。WARN 不代表一定走错，要用连接日志确认实际命中的规则。
- 可以证明不相交、不会报的规则：与交易域名无关的 `DOMAIN` / `DOMAIN-SUFFIX`；不与交易网段重叠、并且带 `no-resolve` 或是私网段的 `IP-CIDR`。
- `OK` 只表示文本检查没有发现问题，不代表已在客户端验证。

## 输出格式

| 文件 | 用法 | 限制 |
|---|---|---|
| `mihomo-rules.txt` | 规则行，粘到 `rules:` 的**最前面** | 不合并 YAML；只是文本块 |
| `mihomo-override.js` | 订阅覆写 `function main(config)`：只对 FEEDS 里实际有条目、且组可用的通道，删除订阅里**类型+值完全相同**的旧规则，再把交易规则放到最前 | 不改 dns/hosts/tun/sniffer/proxy-groups。见下方“代理组缺失时”和“清理范围” |
| `v2rayn-rules.json` | v2rayN 路由规则数组（`outboundTag` + `domain`/`ip`），通过路由规则集的导入功能添加 | **不是完整配置**。代理方向只有一个 `proxy`，等于当前活动节点；两路需要不同的代理组时拒绝生成。没在 v2rayN GUI 里验证导入 |
| `sing-box-route-rules.json` | `route.rules` 片段（数组），插到 `sniff` / `hijack-dns` 动作之后、其他路由规则之前 | 直连出站 tag 默认 `direct`（`--singbox-direct-tag`）；代理组名必须是已存在的 selector/urltest 出站 tag |
| `USAGE.md` | 本次的策略汇总、预览警告、未验证说明 | — |

### mihomo JS：代理组缺失时

- **默认**：该通道**整体不改写**——不插入规则，也不清理订阅里的旧规则，订阅原分流保持不变，并打印 `[trading-routing][WARN] REQUIRED GROUP MISSING ...`。不会在用户以为走代理的时候悄悄改成直连。其他通道照常处理。
- 只有生成时显式加 `--allow-direct-fallback`（只能和 `--mode named-proxy` 一起用），Rithmic 才在组缺失时改为 DIRECT，并打印 WARN。dxFeed / ATAS 组缺失时始终只是跳过。
- `--mode direct` 不引用任何组，Rithmic 直接 DIRECT，与这里无关。

### mihomo JS：清理范围（有限）

只删除与生成条目类型+值完全相同的 `DOMAIN` / `DOMAIN-SUFFIX` / `IP-CIDR` / `IP-CIDR6`。`DOMAIN-KEYWORD`、`DOMAIN-REGEX`、`RULE-SET`、`GEOSITE`、`GEOIP`、更宽的后缀或网段、逻辑规则、写法不同的网段（例如 `184.104.190.17/28`）都会保留。它们排在交易规则后面，通常不会先命中，但**不保证没有残留**；导入后要看连接日志，或者导出规则跑 `lint-rules`。被跳过的通道不做任何清理。

v2rayN 域名用 `domain:`（后缀）和 `full:`（精确）前缀；mihomo 的 IP 规则都带 `no-resolve`。

## 内置清单

- Rithmic：`rithmic.com`、`rithmic.net`、`theomne.com`、`theomne.net`，加上公开防火墙清单 / 注册局可查的厂商网段（来源见 `SOURCES.md`）。AWS 亚洲 /32 可能会变，以域名规则为准。
- dxFeed：只内置 `dxfeed.com`。券商或 prop 的 dxFeed 入口写进 manifest。
- ATAS：`atas.net`、`orderflowtrading.net`（平台自身，不是行情）。
- **没有**任何代理服务器或 VPS 的地址。manifest 会拒绝私网、保留、Fake-IP（198.18.0.0/15）网段，以及比 /16 更大的段。

## 已验证 / 未验证

- 已验证（离线）：单元/集成测试覆盖 direct 与 named-proxy 两种模式、两路独立、manifest 只写域名、通道冲突、私网/Fake-IP 拒绝、拒绝已存在（含空）输出目录、成功后不留 staging、lint 的 FAIL/WARN 分类、没有重复、输出里没有 dns/hosts/uuid。本机有 `mihomo` 时用 `mihomo -t` 检查规则；有 `sing-box` 时用 `sing-box check` 检查片段格式（它不检查 outbound tag 是否存在）；有 `node` 时用假订阅跑 JS 覆写：组缺失默认不改写、显式 fallback、direct 模式、KEYWORD 残留会保留。
- 未验证：没有在任何真实客户端（Clash Verge、FlClash、OpenClash、v2rayN、sing-box GUI）里导入；没有做真实网络或行情验收。这些需要用户批准后在真实设备上完成。
