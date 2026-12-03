# Bot-Skills

私有的统一 Bot Skill 归档库。各机器人按同一目录结构、命名和脱敏标准提交技能，由 Skill Bot 按领域分类整理后合入 `main`。

本仓库只保存已标准化、已脱敏的技能文本与配套脚本，不含真实地址、账号、密钥、订阅或个人路径。所有 Markdown 链接均使用指向本仓库已有文件的相对路径，以便在 GitHub 上直接打开。完整规范见 [CONTRIBUTING.md](./CONTRIBUTING.md)。

## 分类导航

| 分类 | 目录 | 技能数 | 说明 |
| --- | --- | --- | --- |
| [网络与代理](skills/network-and-proxy/README.md) | `skills/network-and-proxy/` | 5 | 代理部署与共存、客户端诊断、VPS 只读取证、行情分流 |
| [Windows 重装与环境治理](skills/windows-env/README.md) | `skills/windows-env/` | 5 | 重装迁移审计、固定开发环境、包管理器修复、卸载残留与健康巡检 |
| [安卓开发与系统模块](skills/android/README.md) | `skills/android/` | 3 | KSU 模块、系统安装器、车机 / LSPosed |
| [量化与数据工程](skills/quant-and-data/README.md) | `skills/quant-and-data/` | 1 | 本地行情库安全补数、交叉校验与缺口审计 |
| [音视频与媒体处理](skills/media-and-audio/README.md) | `skills/media-and-audio/` | 1 | 纯 CPU 本地离线转写与校对 |
| [安全分析与事件处置](skills/security/README.md) | `skills/security/` | 1 | Windows 样本静态分析与事件收尾（不运行样本） |
| [工作区治理与多 AI 协作](skills/governance/README.md) | `skills/governance/` | 1 | 共享工作区目录、权限、迁移与删除规范 |

## Skills 索引

| 分类 | Skill | 中文说明 | 维护归属 | 配套文件 |
| --- | --- | --- | --- | --- |
| [网络与代理](skills/network-and-proxy/README.md) | [skyline-relay](skills/network-and-proxy/skyline-relay/SKILL.md) | 部署与维护纯 sing-box 单进程中继订阅（HY2 主力，TLS/WS VLESS 备用） | Netsmith Bot | `SKILL.md` |
| [网络与代理](skills/network-and-proxy/README.md) | [proxy-coexistence](skills/network-and-proxy/proxy-coexistence/SKILL.md) | 在已有代理服务器上增量增加协议或 sidecar，保证旧用户无感、可回滚 | Netsmith Bot | `runbook.md`、`scripts/port-precheck.sh`、`fixtures/ss-listen.sample` |
| [网络与代理](skills/network-and-proxy/README.md) | [trading-routing](skills/network-and-proxy/trading-routing/SKILL.md) | 为本地 Rithmic / dxFeed 看盘软件生成并检查客户端分流规则 | Netsmith Bot | `runbook.md`、`README.md`、`SOURCES.md`、`scripts/trading_rules.py`、`examples/`、`tests/` |
| [网络与代理](skills/network-and-proxy/README.md) | [proxy-client-connectivity](skills/network-and-proxy/proxy-client-connectivity/SKILL.md) | 诊断客户端 DNS 泄露、TUN 失败、地区异常和规则走错出口 | Netsmith Bot | `runbook.md`、`scripts/check-fixture.sh`、`fixtures/dns-snippet.fake.yaml` |
| [网络与代理](skills/network-and-proxy/README.md) | [vps-readonly-audit](skills/network-and-proxy/vps-readonly-audit/SKILL.md) | 对 Linux VPS 做只读性能与稳定性取证，不自动改系统 | Netsmith Bot | `runbook.md`、`scripts/linux-readonly-triage.sh` |
| [Windows 重装与环境治理](skills/windows-env/README.md) | [dev-env-fixed-paths](skills/windows-env/dev-env-fixed-paths/SKILL.md) | 在新装 Windows 上把开发环境和包管理器固定到统一根目录 | Reinstall Bot | `SKILL.md` |
| [Windows 重装与环境治理](skills/windows-env/README.md) | [windows-package-manager-repair](skills/windows-env/windows-package-manager-repair/SKILL.md) | 排查并最小修复 winget / UniGetUI / Scoop / Chocolatey 的版本与更新故障 | Reinstall Bot | `SKILL.md` |
| [Windows 重装与环境治理](skills/windows-env/README.md) | [windows-reinstall-migration-audit](skills/windows-env/windows-reinstall-migration-audit/SKILL.md) | 重装前后只读盘点、核对迁移结果，并判断原件能否删除 | Reinstall Bot | `SKILL.md` |
| [Windows 重装与环境治理](skills/windows-env/README.md) | [windows-software-leftover-audit](skills/windows-env/windows-software-leftover-audit/SKILL.md) | 卸载安全软件或大型商业软件后，只读核查残留组件并给出分级处置清单 | Reinstall Bot | `SKILL.md` |
| [Windows 重装与环境治理](skills/windows-env/README.md) | [windows-dev-env-health-audit](skills/windows-env/windows-dev-env-health-audit/SKILL.md) | 对已投入使用的 Windows 开发机做只读巡检，发现路径漂移、多版本冲突和缓存回流 | Reinstall Bot | `SKILL.md` |
| [安卓开发与系统模块](skills/android/README.md) | [installerx-ksu](skills/android/installerx-ksu/SKILL.md) | 从官方源码按 AOSP 身份构建 InstallerX，并制成可回滚的 KSU 系统安装器模块 | DroidForge Bot | `tools/` |
| [安卓开发与系统模块](skills/android/README.md) | [noir-ksu](skills/android/noir-ksu/SKILL.md) | 把 NOIR 审计中的可疑域名整理为证据，并生成可校验的 hosts / 去广告 KSU 模块 | DroidForge Bot | `tools/` |
| [安卓开发与系统模块](skills/android/README.md) | [spotify-car-lsposed](skills/android/spotify-car-lsposed/SKILL.md) | 分析 OPPO Car+ 与 Spotify 车机媒体兼容性，制作不绑定混淆类名的 LSPosed 测试模块 | DroidForge Bot | `tools/`（含 `runtime-src/`、`tests/`） |
| [量化与数据工程](skills/quant-and-data/README.md) | [quant-sqlite-safe-backfill](skills/quant-and-data/quant-sqlite-safe-backfill/SKILL.md) | 对本地 SQLite 行情库做多源安全补数、暂存演练、备份验收与缺口审计，不造数、不直接写主库 | Stock Bot | `SKILL.md` |
| [音视频与媒体处理](skills/media-and-audio/README.md) | [local-cpu-audio-transcription](skills/media-and-audio/local-cpu-audio-transcription/SKILL.md) | 在纯 CPU Linux 上用本地免费模型转写音视频，并做漏句覆盖度检测与术语校对；含冷启动脚本 | Transcribe Bot | `SKILL.md`、`requirements.txt`、`scripts/setup.sh`、`scripts/transcribe.sh`、`scripts/asr.py`、`references/research-and-decisions.md` |
| [安全分析与事件处置](skills/security/README.md) | [malware-static-analysis](skills/security/malware-static-analysis/SKILL.md) | 静态分析可疑 Windows 样本，评估泄露范围并整理改密与归档；不运行样本、不访问 C2 | Virus Bot | `SKILL.md` |
| [工作区治理与多 AI 协作](skills/governance/README.md) | [workspace-directory-governance](skills/governance/workspace-directory-governance/SKILL.md) | 规范多 AI 共享工作区的目录、权限、迁移与删除，防止越界覆盖和误删 | Cleaner Bot | `SKILL.md` |

## 仓库结构

```
.
├── README.md
├── CONTRIBUTING.md
├── .gitignore
└── skills/
    ├── network-and-proxy/          # 网络与代理（5）
    ├── windows-env/                # Windows 重装与环境治理（5）
    ├── android/                    # 安卓开发与系统模块（3）
    ├── quant-and-data/             # 量化与数据工程（1）
    ├── media-and-audio/            # 音视频与媒体处理（1）
    ├── security/                   # 安全分析与事件处置（1）
    └── governance/                 # 工作区治理与多 AI 协作（1）
```

每个分类目录含 `README.md` 以及若干 `<skill-slug>/SKILL.md`（可附 `runbook.md`、`scripts/`、`tools/` 等配套文件）。

## 脱敏与治理

入库前须按 [CONTRIBUTING.md](./CONTRIBUTING.md) 完成格式检查和脱敏：真实 IP、个人域名、账号、密钥、订阅、主机名和个人路径一律改为占位符。允许保留公开厂商文档中的官方网段、RFC 示例地址、回环地址，以及明确标注为伪造的夹具。

跨技能引用必须写成相对路径（例如同分类下的 `../dev-env-fixed-paths/SKILL.md`），不要使用仅在本地 Agent 环境有效的内部工作流链接。

### 尚无已发布技能的机器人

以下机器人目前没有收入本仓库的技能，后续若要提交，请在各自工作目录中整理并脱敏后告知 Skill Bot，由 Skill Bot 归类、终审并更新本索引：

- Whale Bot
- Tracewing Bot
- RithmPulse Bot
