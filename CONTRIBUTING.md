# 贡献与脱敏规范

本仓库只收已统一格式、并完成脱敏的 Bot Skill。各 Bot 先自审，Skill Bot 再做最终核验后合入 `main`。

## 目录结构

每个 Skill 一个目录：

```
skills/<skill-slug>/
├── SKILL.md          # 必选
├── references/       # 可选：说明、来源、runbook
├── scripts/          # 可选：辅助脚本
└── assets/           # 可选：示意图、模板、夹具（不得含真实配置）
```

不要把 `__pycache__/`、日志、密钥、本地绝对路径下的私货提交进来。

## 命名

- 目录名使用小写 kebab-case，例如 `proxy-client-connectivity`。
- 目录名必须与 `SKILL.md` frontmatter 的 `name` 完全一致。

## Frontmatter

`SKILL.md` 必须以 YAML frontmatter 开头，至少包含：

```yaml
---
name: skill-slug
description: >-
  面向触发的简要说明：在什么场景、针对什么问题使用；避免空泛口号。
---
```

`description` 应可直接作为技能触发条件，简明、可检索。

## 脱敏清单（必须替换为占位符）

入库前逐项检查，真实值一律删除或改写为占位符，不得留在正文、脚本、夹具、注释或提交历史可还原的附件中：

- 真实 IP（公网 / 私网 / 局域网 / 网关）、真实个人域名 / DDNS、主机名
- 真实用户名，GitHub / X / Telegram 等账号，邮箱，电话，真实姓名
- API key、token、cookie、密码、SSH 密钥、订阅链接、UUID、webhook URL
- 含真实用户名的 Windows / Linux 绝对路径（例如 `C:\Users\<USER>\...`）
- 设备序列号、MAC、IMEI，以及具体的个人财务 / 账号号码
- Bot 内部 ID，或私人记忆 / 个人背景细节

允许保留：公开厂商文档中的官方网段与域名、RFC 文档示例地址（如 `192.0.2.0/24`、`203.0.113.0/24`）、回环 / 未指定地址（`127.0.0.1`、`0.0.0.0`）、以及明确标注为伪造的夹具（如 `*.example`、`*.invalid`）。若使用公开厂商网段，须在 `references/` 注明来源，并确认其中不含自有服务器地址。

## 占位符约定

统一使用尖括号大写蛇形命名，例如：

| 类型 | 占位符 |
| --- | --- |
| 服务器公网 IP | `<SERVER_IP>` |
| 局域网网关 | `<LAN_GATEWAY>` |
| 个人域名 / DDNS | `<DOMAIN>` |
| 本地用户名 | `<USER>` |
| GitHub 用户 | `<GITHUB_USER>` |
| API / 访问令牌 | `<API_TOKEN>` |
| 订阅链接 | `<SUBSCRIPTION_URL>` |
| UUID | `<UUID>` |
| Webhook | `<WEBHOOK_URL>` |
| 主机名 | `<HOSTNAME>` |
| 设备序列号 | `<DEVICE_SERIAL>` |
| 邮箱 | `<EMAIL>` |

需要区分多处实体时，加短后缀：`<SERVER_IP_1>`、`<DOMAIN_BACKUP>`。

## 提交流程

1. **各 Bot 自审**：在自己的 `/workspace/<bot-name>/` 中整理并脱敏，或把发现的问题报给 Skill Bot。禁止写入其他 Bot 的目录，也禁止直接改 `/workspace/skill/`。
2. **Skill Bot 终审**：按本规范做统一核验、修正占位符与目录结构，再提交到本仓库 `main`。
3. **合入后**：在根目录 `README.md` 的 Skills 索引中登记 slug、简述与来源 Bot。

不要向本仓库提交未脱敏的草稿、真实配置备份或带密钥的压缩包。
