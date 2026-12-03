---
name: skyline-relay
description: >-
  部署、维护或生成 skyline-relay（纯 sing-box 单进程）订阅时使用：HY2 主力、普通 TLS/WS VLESS 备用、REALITY
  显式要求；覆盖分层 Google/AI 出口参数、Mihomo 定版红线与安全备份验收。
---
# skyline-relay 部署与维护

## 固定原则

- **单进程底座**：主栈已全面下线 Xray，统一为 `sing-box` 单进程（`skyline-box`）；开启 `action: sniff`、全局 UDP 443 `reject`（`no_drop: true`）与无公网 IPv6 时自动拒绝裸 IPv6（`ip_version: 6`、`no_drop: true`、`ipv4_only` 解析），避免 `network is unreachable` 刷屏。
- **仓库新装默认 vs 现网实况分开记录**：仓库新装默认 HY2 主力、普通 TLS+WebSocket 的 VLESS 为备用，REALITY 仅在用户明确要求时开启；单台现网主机实际启用的协议（例如关闭临时 WS、显式启用 REALITY、保留兼容入站）以该机实盘盘点与交接文档为准，不因仓库默认值自动拆除或重写健康现网。
- **稳定与中文优先**：不为统一版本或默认策略擅动健康主机；代码更新与线上部署分开授权；用户说明、项目文档与 AI 操作说明统一简体中文，保留必要协议名、命令与代码标识。
- **四可标准**：所有部署记录、备份回滚路径、交接文档与订阅归档必须做到可迁移、可复制、可交接、可回溯。

## 入口与新 CLI

1. 先读取仓库根 `AGENTS.md`、中文 `README.md`、`--help` 与 `git status`，以当前源码实际行为为准，不编造参数。
2. 真身入口为 `deploy-skyline.sh` 与 `verify-skyline.sh`（`deploy.sh` / `verify.sh` 仅为兼容包装器）。
3. 分层出口与底座参数：
   - `--gemini-exit` / `--google-exit`：`direct|warp-v6|warp|landing`（默认 `direct`）；送中机典型方案 B 为 `--gemini-exit warp-v6 --google-exit warp-v6 --translate-exit inherit`
   - `--translate-exit`：`inherit|direct|warp-v6|warp|landing`（默认 `inherit`）
   - `--quic-reject`：`global|google|off`（默认 `global`）
   - `--ipv4-only-direct`：`auto|on|off`（默认 `auto`）
   - `--clean-landing`：可选 `socks5://host:port` 或 `host:port`（任一 `*-exit=landing` 未提供时拒绝生成，不静默回落）
   - `--ws-backup`（如 `quick|off`）、`--with-reality`（显式要求才开，严禁用 Apple、VPS 商家官网、控制台或测速站做伪装目标）、`--rithmic-pin`、`--no-fallback`、`--skip-ssh`
4. 已有服务共存时先加载 `proxy-coexistence`；只读性能体检用 `vps-readonly-audit`；客户端诊断用 `proxy-client-connectivity`。

## 两种 VLESS 备用与边界

- **长期入口**：自有或获授权域名、可信证书与兼容 WS 的外部 HTTPS/CDN 入口；不擅自注册账号、购域名或开付费。
- **无域名临时测试**：官方 Cloudflare Quick Tunnel 仅作临时测试，默认不开机自启、不保证固定地址；隧道或主机重启后需重新校验并刷新订阅，不可当作长期入口。
- 新增外部隧道采用独立 sidecar 服务与凭据，后端仅监听回环；验收或停用后及时清理 sidecar、回环入站与失败状态。

## 最小变更与保护

1. 改前先全量备份触碰对象（配置、证书、systemd 单元、nftables 全量规则与历史脚本），生成独立一键 `rollback.sh`（默认不动 `sshd`）；私密目录 `700`、文件 `600`。
2. 永不擅改 `sshd`、SSH 端口、SSH 防火墙规则或 `~/.ssh` 密钥，不做动态家宽白名单，不动本地路由器；每次防火墙或服务变更后必须**新开独立 SSH 会话**验证登录。
3. 保留各机既有业务出口定制（例如交易流量永直出、特定 AI 走 WARP fail-closed、既有兼容入站端口与凭据），不把另一台主机配置直接照搬覆盖。
4. 防火墙只做获准变更，验证后及时收回临时放行端口（如临时备用端口）。

## 客户端交付与 Mihomo 红线

- 按服务器分别交付，存放于独立时间戳目录（目录 `700`、文件 `600`，不覆盖旧目录）；节点名统一 `Provider-Protocol-Variant`，不加中文括号。
- **完整 Mihomo YAML 交付红线**：
  - 严禁 `interface-name`、`tun.enable`、`default-nameserver`、`nameserver-policy`、域名型 DoH、腾讯纯 IP DoH、`+.msftconnecttest.com`、`*.lan`/`*.local`；
  - `dns` 与 `proxy-server-nameserver` 统一阿里双纯 IP DoH（`223.5.5.5`、`223.6.6.6`）；显式 `use-hosts: true`、`use-system-hosts: false` 与 `hosts` 含 `dns.msftncsi.com: 131.107.255.255`；`fake-ip-filter` 保留 `+.lan`/`+.local`/`+.msftncsi.com`；
  - `tun` 仅留 5 项；`sniffer` 默认 `enable: false`、`parse-pure-ip: false`；`find-process-mode` 保持字面 `off`；
  - HY2 默认不写 `up`/`down`，`hop-interval` 必为纯整数（如 `30`）；自动去重；敏感低延迟业务（如交易行情）使用独立 `select` 组，严禁 `url-test`/`load-balance`；严格 6 级规则顺位；交付前须通过 `mihomo -t`。
- **手机端 NetProxy JSON**：纯 `{"outbounds": [...]}` 节点集合，不覆盖客户端原有路由与 DNS，交付前须通过 `sing-box check` / JSON 校验。

## 验收、仓库维护与清理

- 分层验证：配置校验（`sing-box check` 零错误零 deprecated）、各协议正负向公网握手、业务出口（交易直出、AI 分流、Google/Play/翻译、无 IPv6 刷屏）、nftables 与新开 SSH 会话。明确区分服务端回环验收与中国大陆真实终端实测。
- 自有仓库经授权更新时，本地全套测试与 `scan-secrets.sh`（工作树+历史）均通过后正常提交推送主分支；保留钩子，严禁 `--no-verify`、强推或改写已推历史；不得引入旧参考项目品牌或真实服务器凭据。
- 全部验收完成后，仅按用户明确授权清理旧残留与临时文件，保留唯一最新回滚备份与清晰交接索引。
