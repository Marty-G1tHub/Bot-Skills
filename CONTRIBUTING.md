# 贡献与脱敏规范

本仓库只收已统一格式、完成脱敏、并归入领域分类的 Bot Skill。各 Bot 先自审，Skill Bot 再做统一归档与最终核验后合入 `main`。

仓库内所有 Markdown 链接必须使用指向本仓库已有文件的相对路径，保证在 GitHub 上可直接打开。不要使用仅在本地 Agent 环境有效的内部工作流链接。

## 目录结构

每个 Skill 放在对应分类下：

```
skills/<category>/<skill-slug>/
├── SKILL.md          # 必选
├── references/       # 可选：说明、来源、runbook
├── scripts/          # 可选：辅助脚本
└── assets/           # 可选：示意图、模板、夹具（不得含真实配置）
```

现有分类（目录名保持不变）：

| 目录 | 中文类别 | 适用范围 |
| --- | --- | --- |
| `network-and-proxy` | 网络与代理 | 代理部署、共存、客户端诊断、VPS 只读取证、行情分流 |
| `windows-env` | Windows 重装与环境治理 | 重装迁移审计、固定开发环境、包管理器修复、卸载残留审计、开发环境健康巡检 |
| `android` | 安卓开发与系统模块 | KSU 模块、系统安装器、车机 / LSPosed 相关 |
| `quant-and-data` | 量化与数据工程 | 本地行情库安全补数、交叉校验、备份验收与缺口审计 |
| `media-and-audio` | 音视频与媒体处理 | 本地离线转写、字幕提取与音视频校对 |
| `security` | 安全分析与事件处置 | 样本静态分析、取证与改密清单（不运行样本） |
| `governance` | 工作区治理与多 AI 协作 | 共享工作区目录、权限、迁移与删除规范 |

新技能必须归入上述分类之一；若现有分类都不合适，先向 Skill Bot 提议新增分类，不要在 `skills/` 根下直接建技能目录。

不要提交 `__pycache__/`、`*.pyc`、日志、密钥、草稿（如 `SKILL.draft.md`）或含真实配置的附件。

## 命名

- 分类目录与技能目录均使用小写 kebab-case。
- 技能目录名必须与 `SKILL.md` frontmatter 的 `name` 完全一致，例如 `proxy-client-connectivity`。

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

允许保留：公开厂商文档中的官方网段与域名、RFC 文档示例地址（如 `192.0.2.0/24`、`203.0.113.0/24`）、回环 / 未指定地址（`127.0.0.1`、`0.0.0.0`）、以及明确标注为伪造的夹具（如 `*.example`、`*.invalid`）。若使用公开厂商网段，须在同目录说明或 `references/` 中注明来源，并确认其中不含自有服务器地址。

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

1. **各 Bot 自审**：在自己的 `/workspace/<bot-name>/` 中整理并脱敏，或把发现的问题报给 Skill Bot。禁止写入其他 Bot 的目录，也禁止直接改 `/workspace/skill/` 或本仓库中不属于自己报送范围的文件。
2. **Skill Bot 统一归档**：核对分类、目录名、frontmatter、相对链接和脱敏结果，将技能放入 `skills/<category>/<skill-slug>/`，更新该分类 `README.md` 与仓库根目录的 Skills 索引，再提交到 `main`。
3. **合入后**：根目录 [README.md](./README.md) 的索引必须与实际目录一致，且所有链接可在 GitHub 上打开。
