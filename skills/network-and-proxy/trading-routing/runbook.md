# 交易行情分流详细手册

# 交易行情分流规则

适用：本地电脑跑看盘软件（如 ATAS），行情来自 Rithmic 和/或 dxFeed；客户端用 mihomo（Clash Verge / FlClash / OpenClash）、v2rayN 或 sing-box。VPS（如果有）只是本地软件的**上游网络转发**，VPS 上不跑看盘软件。

脚本：`scripts/trading_rules.py`（Python 3.10+，只用标准库）。用法和输出格式见 `README.md`。

## 0. 先弄清楚这几件事（缺哪项问哪项）

1. **Rithmic 走哪条路**：
   - 默认 `--mode direct`：还没选定合适的行情 VPS，Rithmic 强制 DIRECT。
   - `--mode named-proxy`：只有用户**已选定** VPS，并且**明确要求**让 Rithmic 走这个代理时才用。规则指向一个中性组名（默认 `RITHMIC-SELECTED`，也可以用用户给的组名），这个组必须由用户自己在客户端建好。
   - 只切 Rithmic 那一路，订阅里其他分流不动。
2. **dxFeed 单独定**：`--dxfeed-policy skip|DIRECT|<组名>`，默认 `skip`（不加规则，交给订阅原有分流）。Rithmic 切换时 dxFeed 不跟着变，反之亦然。
3. **ATAS 平台自身**（登录、授权、更新、配置）不是行情；`--atas-policy` 默认 `skip`。不要拿“ATAS 能登录、能更新”当作行情链路正常。
4. 用户用哪个客户端、哪个内核；订阅 DNS 是不是 Fake-IP；有没有开 TUN。
5. 有没有券商 / prop 专用的 dxFeed 或 Rithmic 入口域名。有就写进 manifest（JSON，可以只写域名），**不要**写进 skill 或脚本。

不要往任何文件、skill、回复里写真实 VPS IP、节点名、uuid、密码、订阅链接或私人域名。组名只用中性标签；脚本会拒绝像 IP、域名、uuid、URL 的组名。

## 1. 生成（只写新目录，不碰真实配置）

```bash
python3 scripts/trading_rules.py generate --mode direct --out-dir ./trading-rules-preview
python3 scripts/trading_rules.py generate --mode named-proxy --rithmic-policy RITHMIC-SELECTED \
    --dxfeed-policy skip --out-dir ./trading-rules-proxy-preview
```

- `--out-dir` 必须是不存在的路径（空目录也拒绝）。脚本先写到同级的隐藏 staging 目录，写完再改名；如果中途被打断，可能留下 `.trading-rules-staging-*`，告诉用户可以忽略，或者确认后手动删除。
- 生成：`mihomo-rules.txt`、`mihomo-override.js`、`v2rayn-rules.json`、`sing-box-route-rules.json`、`USAGE.md`。
- named-proxy 模式下脚本会提示“预览”：客户端里还没有这个组 / 节点时，这些文件**只能预览，不得导入**。
- mihomo JS 覆写遇到组缺失时，默认**不改写**该通道（不插入、不清理旧规则，订阅原分流不变），并打印 `REQUIRED GROUP MISSING` WARN，不会悄悄改成直连。只有用户明确接受“缺组时 Rithmic 直连”，才加 `--allow-direct-fallback`。dxFeed / ATAS 缺组时始终跳过。
- JS 只清理类型+值完全相同的旧规则。KEYWORD、RULE-SET、GEOSITE/GEOIP、更宽的后缀或网段等会保留，不能说“已彻底清理”。
- v2rayN 只有一个“代理”出口（当前活动节点），不是独立分组。只有确认活动节点就是选定的行情 VPS 时，才导入代理方向的 v2rayN 规则；两路要用不同代理组时，脚本会拒绝生成 v2rayN 格式。

## 2. 只读检查

- 跑 `python3 -m unittest discover -s tests -v`，确认生成器正常。
- 用户导出当前 mihomo 规则后，可以跑 `python3 scripts/trading_rules.py lint-rules <文件>`，只看规则行，不合并 YAML，也不改文件。
  - FAIL（退出码 1）是确定问题：交易规则前面有 MATCH、重复或冲突、IP 规则缺 `no-resolve`。
  - WARN（退出码 3）是排在交易规则前面、无法证明不会抢先命中的规则，例如任意 GEOIP、GEOSITE、RULE-SET、KEYWORD、更宽的后缀或网段、逻辑规则、端口或进程规则。
  - 对 WARN 只能说“可能被抢先命中，需要看连接日志”，不能说“一定命中”或“永远不会命中”。
- 本机有 `mihomo` / `sing-box` / `node` 时，测试会顺带检查语法。这只是**文件格式检查**，不等于已经在真实客户端里导入验证，不能对用户这么说。

## 3. 改真实设备（必须单独获批）

导出文件、粘贴覆写、改路由器、改 PC 客户端、改 VPS 服务端：每一项都要用户明确同意具体改动之后才能做。默认只把文件和导入步骤交给用户。

- 改之前先备份当前配置或订阅覆写，并写好回滚方法：取消勾选覆写，或删掉粘贴进去的规则块后重载。
- 同一台设备只启用一份交易覆写。旧的 Rithmic 硬编码直连脚本要先停用，不要和新覆写叠在一起。
- 切换到代理模式时，VPS 侧也要让行情目标**从本机直出**，不能被 WARP 或其他上游的规则抢走（服务端“直连钉死”属于另一项工作，同样需要批准）。
- 切换之后，已建立的长连接不会自动改道。要在非交易时段重连看盘软件，或者重启它。

## 4. Fake-IP 与 DNS（DNS 与分流影响）

- 不改订阅里的 `dns`、`hosts`、`nameserver-policy`、`fake-ip-filter`、`tun`、`sniffer`；生成物里也没有这些键。
- Fake-IP 下，域名规则靠 fake-ip 映射命中，**不要**把交易域名加进 `fake-ip-filter`。加进去以后客户端拿到的是真实 IP，域名规则可能失效，只能靠 IP 规则兜底（AWS 等会变的地址会漏）。
- Rithmic 登录后会下发裸 IP，所以 IP-CIDR 规则（带 `no-resolve`）和域名规则两样都要保留；只有在用户要求、确实不需要网段时才用 `--no-ip`。
- 走代理时，域名由代理端解析，解析出的网关可能因 VPS 所在地不同而变化。网关要在看盘软件里明确选定（例如账号分配且已核实的网关），不要依赖“就近”。
- 订阅刷新后，确认规则块仍在最前面，并且订阅新增的规则没有排到它前面。

## 5. 验收（用户只看盘：看完整美盘的长连接）

先拿到用户同意，再让用户在真实环境里做下面这些；不能声称自己已经测过：

1. 客户端连接日志：Rithmic（和 dxFeed，如果配置了）连接命中预期规则和出口，不是 MATCH / GEOIP 兜底。
2. 至少完整跑一个美盘交易时段：看盘软件不断线，没有 “Heartbeat has been quiet” 一类假在线，行情时间戳差稳定，没有一阵一阵的跳变。
3. 晚高峰与开盘、收盘前后都要记录。只有 ping 低不算通过。
4. dxFeed 和 Rithmic 分开判断：一路正常不能代表另一路正常；ATAS 登录、更新正常也不代表行情正常。
5. 不通过就回到 direct 模式（重新生成，替换规则块），并保留日志对比。

## 6. 汇报

告诉用户：生成文件的路径、用的模式和两路各自的策略、哪些只是预览、哪些已经通过离线检查、哪些还**没有**在真实客户端验证、导入和回滚步骤。不要在汇报里出现任何真实 IP、节点名或凭据。
