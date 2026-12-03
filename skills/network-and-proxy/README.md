# 网络与代理

本分类收录代理部署与维护、多协议共存、客户端连通性诊断、Linux VPS 只读取证，以及本地行情软件分流规则相关技能。重点是可回滚、可验证，不把真实节点、订阅或服务器地址写入技能。

## 技能一览

### [skyline-relay](./skyline-relay/SKILL.md)

部署与维护纯 sing-box 单进程中继订阅（HY2 主力，TLS/WS VLESS 备用），并约定分层出口与备份验收。

- 配套文件：`SKILL.md`

### [proxy-coexistence](./proxy-coexistence/SKILL.md)

在已有代理服务器上增量增加协议或 sidecar，保证旧订阅与凭据共存、旧用户无感，回滚不影响 SSH。

- 配套文件：`runbook.md`、`scripts/port-precheck.sh`、`fixtures/ss-listen.sample`

### [trading-routing](./trading-routing/SKILL.md)

为本地 Rithmic / dxFeed 看盘软件生成并检查 mihomo、sing-box、v2rayN 分流规则；脚本只生成文件、不改客户端或 VPS。

- 配套文件：`runbook.md`、`README.md`、`SOURCES.md`、`scripts/trading_rules.py`、`examples/manifest.example.json`、`tests/test_trading_rules.py`

### [proxy-client-connectivity](./proxy-client-connectivity/SKILL.md)

诊断 FlClash / mihomo、OpenClash、sing-box、v2rayN 的 DNS 泄露、TUN 失败、地区异常或规则走错出口，先定位再做最小修复。

- 配套文件：`runbook.md`、`scripts/check-fixture.sh`、`fixtures/dns-snippet.fake.yaml`

### [vps-readonly-audit](./vps-readonly-audit/SKILL.md)

排查 Linux VPS 的变慢、断流、CPU steal、内存上涨或异常重启时，先做只读取证和多时段对照，不自动重启或改防火墙。

- 配套文件：`runbook.md`、`scripts/linux-readonly-triage.sh`
