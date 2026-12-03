# Linux VPS 只读体检手册

本手册与技能入口里明确的隐私、授权边界相同。

# VPS 只读审计与对照

适用：用户反馈代理慢、断流、CPU 高、出站隧道内存涨、OOM、异常重启；需要**证据**再谈调优。

不适用：已授权的配置变更 / 调参实施（另开变更流程）；中国真实用户路径的完整证明（本机脚本测不到）。

## 原则

1. **先替代原因，后单一结论。** 常见并列：跨洋抖动、运营商 QoS、主机超售（steal）、内存压力 / OOM、出站隧道进程膨胀、本机 fq/UDP 丢包、应用层心跳超时、计划内关机、证书续期短暂停服务。
2. **单次快照证明力不足。** 结论需要跨时间对照（基线 vs 晚高峰 vs 故障窗），或明确写「证据不足，不能认定」。
3. **CPU steal**：`boot_steal_share` 是**开机以来累计**占比，**不能**单独证明「此刻超售争用」。要用 `--sample-seconds N` 得到窗口内的 `interval_steal_share`，或与历史采样对照。
4. **「被限速」**：没有采样（吞吐、丢包、多路径对照）时只能标「未验证」，不能写成已证实，也不能假装已排除。
5. **禁止默认动作**：不默认调大 UDP 缓冲 / fq `flow_limit`；不自动重启代理或隧道；不改 sysctl/tc/iptables。
6. **ICMP / 回环能说明什么**：本机到字面量 IP 的 RTT、本机回环是否通；**不能**代表中国真实用户到 VPS 的路径质量。`--target` 只接受字面量 IP，拒绝域名。
7. **隐私**：脚本默认脱敏（目标 IP 哈希、不列监听端口、不打 MAC/用户名/cmdline）；**不是**全局万无一失。外发前人工再审。本技能不代用户对外发送。

## 流程

### 1. 现象与时间窗

向用户确认：症状、时间窗（用户时区）、是否晚高峰、客户端类型、近期变更。

### 2. 采集（用户在目标 Linux 上跑）

```bash
./scripts/linux-readonly-triage.sh
./scripts/linux-readonly-triage.sh --services 'skyline-box,warp-svc' --mask-ifaces
# 示例服务名按主机实际 systemd 单元调整，勿写入个人标识或主机名。
./scripts/linux-readonly-triage.sh --sample-seconds 5   # 窗口 steal + 网卡计数增量
# 仅当用户明确要求落盘：
./scripts/linux-readonly-triage.sh --output-dir ./triage-out
# ping 默认关闭；仅字面量 IP：
./scripts/linux-readonly-triage.sh --target 127.0.0.1 --count 5
```

代理把输出当证据；**不 SSH 自取、不读用户凭据文件。**

### 3. 解读检查表

| 信号 | 可能指向 | 不足时怎么写 |
|---|---|---|
| 仅有 `boot_steal_share` | 长期累计参考 | 「累计值，不能认定即时争用」 |
| `interval_steal_share` 偏高 | 采样窗内争用候选 | 单窗仍弱，需对照 |
| MemAvailable 低 + swap + OOM 痕迹 | 内存压力 | 无 kill 痕迹 → 不写「发生过 OOM」 |
| 服务 `VmRSS_kB` 持续爬升 | 进程膨胀候选 | 单点 → 建议连续采样 |
| fq / UDP 错误计数增长 | 本机排队丢包候选 | 无 qdisc → 「本机无 fq 证据」 |
| 网卡 `d_rx_dropped` 等增量 | 采样窗内丢包 | 无 `--sample-seconds` → 无增量 |
| `last` 的 shutdown/reboot 时间行 | 计划关机 vs 重启 | 不含登录用户；journal 未读时标明 |

### 4. 报告模板

```
结论：<一句话，可证>
支持证据：<条列，带来源字段>
替代原因未排除：<条列>
证据不足不能认定：<条列>
明确未测：中国真实用户路径 / …
建议的下一步（需另授权）：<不做即写「无」>
```

禁止：「重启一下就好了」作为唯一结论；禁止把 boot 累计 steal 写成即时争用已证实。

## 辅助脚本

见 `scripts/linux-readonly-triage.sh --help`。
