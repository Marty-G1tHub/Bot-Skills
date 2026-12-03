---
name: trading-routing
description: >-
  为 Rithmic、dxFeed 等本地看盘软件生成或检查 mihomo/Clash、sing-box、v2rayN 分流规则时使用；支持未选定行情 VPS
  时直连、选定后走独立代理组、规则冲突检查、DNS/Fake-IP 边界和完整美盘长连接验收。
---
# 交易行情分流规则

用于本地 ATAS 等看盘软件的 Rithmic / dxFeed 行情分流。VPS 若使用，只是上游轻量网络入口，不在 VPS 上跑 Windows／ATAS。目标通道与平台自身登录授权流量分开，不互相混淆。

开始任务先 Read 同目录 `runbook.md`（完整输入、清单时效、导入与回滚步骤）；程序手册见 `README.md`，端点清单见 `SOURCES.md`。运行脚本 `scripts/trading_rules.py`，仅 Python 3.10+ 标准库，不联网、不合并或替换整份 YAML。

## 当前策略怎样确定

1. **未选定合适行情 VPS**：Rithmic `direct`，保持 DIRECT。这是当前用户的默认，不是泛化给所有用户的永久规则。
2. **已选定 VPS，且用户明确要求换路**：Rithmic `named-proxy`，指向一个中性组名，如 `RITHMIC-SELECTED`；仅此通道切换，其余订阅、节点、其它流量分组不换。
3. dxFeed 与 ATAS 分别独立设策略，默认 `skip` 交给订阅；不同通道的路由规则不要互相覆盖。
4. 需要明确：客户端及内核、在用的当前覆写、目标入口域名／网段、DNS Fake-IP 与 TUN 情况。能从客户端现有设置确认的信息不重复问，也不靠猜改分流。

## 使用路径

### 只生成与校验（默认）

在技能目录执行：
```bash
python3 scripts/trading_rules.py generate --mode direct --out-dir /tmp/trading-direct-preview
python3 scripts/trading_rules.py generate --mode named-proxy --rithmic-policy RITHMIC-SELECTED --dxfeed-policy skip --out-dir /tmp/trading-proxy-preview
python3 scripts/trading_rules.py lint-rules <用户导出的规则文本>
```

- `--out-dir` 必须是**不存在的路径**；即使空目录也拒绝，绝不覆盖。生成 mihomo 规则文本、JS 覆写、sing-box `route.rules` 片段、v2rayN 路由规则数组与使用说明。按本次需要裁减 `--formats`。
- 指定代理组不存在时，文本／JSON 只可预览，不得导入；JS 默认**不更换、不删除该通道原规则**并告警。只有用户明确选择才 `--allow-direct-fallback`。
- 脚本不改 DNS、hosts、fake-ip-filter、TUN、sniffer、proxy-groups，也不自动创建行情 VPS 节点。
- 对导出的文本 lint：明确问题退出 `1`，无法证明安全的次序退出 `3`；GEOIP/GEOSITE/RULE-SET/宽 KEYWORD 等不等于一定冲突，一定要用连接日志确定真实命中。

### 经批准才真实改配置

用户明确指定“哪台客户端／哪个覆写／哪条服务端规则”且允许改后才执行。先备份原订阅与覆写，确认旧脚本停用不重叠、节点组名存在、服务端行情目标直出而非误入 WARP，随后在非交易时段重连长连接。

回滚是恢复所改覆写或移除规则块；若是新 VPS 服务端规则，只撤回本次新增设置，不动旧 SSH、服务或其他协议。已用过永久直连的旧 JS 不与新覆写叠加。

## 验收与诚实表述

- mihomo `-t` / sing-box check / Node 假订阅测试只证明格式和行为代码，不等于真实 GUI 导入与真实网络成功。
- Fake-IP 不把交易域名加入 fake-ip-filter；Rithmic 裸 IP 与域名规则均要保留，IP-CIDR 带 `no-resolve`，但要定期核实清单与服务商实际网关。
- 至少完整美盘：检查重连、Heartbeat quiet、行情时间戳差与本机→VPS 抖动，不能仅靠 ping。dxFeed 正常不能替代 Rithmic 正常，ATAS 能登录也不能证明行情正常。
- 验收失败则回到用户批准的当前安全模式，保留差异日志；不能把直连或代理任意一方当成永远更优。
- 报告每通道实际策略、预览／已验证范围、未测真实环境以及导入／回滚方式。README 不替代具体版本的内核说明。

自检：在技能目录 `python3 -m unittest discover -s tests -v`；本机有 mihomo/sing-box/node 才运行相应测试，未安装算 SKIP，不提权、不为测试安装公共服务。
