---
name: windows-dev-env-health-audit
description: >-
  对已投入使用的 Windows 开发机做只读环境健康巡检：核查工具多版本并存、PATH 与环境变量漂移、WindowsApps 应用执行别名抢占、默认缓存目录回流、最小化运行库状态及本地 AI 技能目录漂移时使用。
---
# Windows 开发环境只读健康审计

## 前置条件
- 适用于已部署固定根目录（如 `<根>`）或需要长期保持干净的 Windows 10/11 开发机。
- 全程只读执行，用于日常体检、大版本更新后复核或排查“明明装了新版却跑了旧版/路径不对”的问题。

## 原则
- **只读优先**：本流程默认只采集与诊断，不自动卸载软件、不改 PATH、不删缓存、不改注册表。
- **区分作用域**：明确区分系统级环境变量（Machine）、用户级环境变量（User）与当前进程临时前置的 PATH（例如某些 IDE/CLI 会话临时把自带 `git` 或工具前置到进程 PATH，不代表系统配置漂移）。
- **逐项给出证据**：所有 `WARN` / `FAIL` 必须附实际命中的完整路径、版本与来源，不凭猜测归因。
- **最小修复边界**：发现问题后先输出分级清单与最小改动方案，待用户明确授权后再进入修改或交给包管理器修复流程（如 [windows-package-manager-repair](../windows-package-manager-repair/SKILL.md)）。

## 巡检步骤

1. **命令解析与多版本冲突检查**
   - 对核心工具逐一运行 `Get-Command <cmd> -All`（如 `python`、`python3`、`py`、`pip`、`uv`、`node`、`npm`、`git`、`gh`、`java`、`javac`、`dotnet`、`cargo`、`rustc`、`pwsh`、`adb` 等）。
   - 核对三件事：
     - 首位命中的可执行文件是否位于预期根目录或官方默认安装位置；
     - 是否存在同一工具的多份安装（例如 winget、scoop、choco 或手动解压并存）；
     - 是否被 `%LOCALAPPDATA%\Microsoft\WindowsApps\` 的应用执行别名抢占（特别是 `python.exe` / `python3.exe`）。
   - 注意：部分新版 Windows 上直接改注册表关闭应用执行别名可能无效，需提示用户在「系统设置 → 应用 → 高级应用设置 → 应用执行别名」中手动关闭后再复核。

2. **环境变量与 PATH 体检**
   - 分别读取 `[Environment]::GetEnvironmentVariable('Path', 'Machine')`、`User` 与当前进程 `$env:Path`，检查：
     - 指向不存在目录的悬空项；
     - 重复条目；
     - 关键根目录与缓存变量（如 `CARGO_HOME`、`RUSTUP_HOME`、`npm_config_prefix`、`npm_config_cache`、`PIP_CACHE_DIR`、`UV_CACHE_DIR`、`UV_TOOL_DIR`、`UV_PYTHON_INSTALL_DIR`、`NUGET_PACKAGES`、`PLAYWRIGHT_BROWSERS_PATH`、`JAVA_HOME`、`SCOOP`、`ChocolateyInstall`）是否已设置且指向预期目录；
     - 同名变量是否在 User 与 Machine 层同时存在空值或冲突值（如用户级空 `JAVA_HOME` 覆盖系统级有效值）。

3. **默认缓存目录回流检查**
   - 检查常见默认位置是否重新长出缓存或工具目录：
     - `%LOCALAPPDATA%\npm-cache`、`%LOCALAPPDATA%\pip`、`%LOCALAPPDATA%\ms-playwright`
     - `%USERPROFILE%\.cargo`、`%USERPROFILE%\.rustup`、`%USERPROFILE%\.nuget`、`%USERPROFILE%\scoop`、`%USERPROFILE%\.bun`
     - `C:\ProgramData\chocolatey`（若已改到自定义根目录）
   - 有回流标 `WARN`，记录目录大小与最近修改时间，便于追溯是哪个更新或会话触发的。

4. **运行库与全局包状态**
   - 运行库：`dotnet --list-runtimes`、`dotnet --list-sdks`，以及通过注册表卸载项或 `winget list Microsoft.VCRedist` 核对 VC++ 与 .NET 运行库是否符合最小化清单；注意 UWP/商店应用依赖的 `.NET Native` 框架属于系统/应用依赖，只登记不建议强行卸载。
   - 全局包边界：核对系统 Python 的 `pip list` 是否保持精简（仅保留 `pip` 等基础包，全局 CLI 应走 `uv tool list`）；按需记录 `npm -g ls --depth=0`、`cargo install --list` 与 `winget upgrade --include-unknown`。

5. **本地 AI 技能与配置文件入口核对（若本机使用 AI CLI/IDE）**
   - 检查约定的统一技能根目录（`<skills_root>`）与各工具用户目录（如 `%USERPROFILE%\.agents` 或各 CLI 配置目录）下是否存在散落副本、悬空 junction/符号链接或重复发现路径。
   - 核对链接目标：`Get-Item <path> | Select-Object FullName, LinkType, Target`，只记录不擅自解绑或删除。

6. **汇总报告与验收**
   - 输出三段式汇总：`OK`（符合预期）、`WARN`（缓存回流、多余但无害项、进程级临时差异）、`FAIL`（命令路径漂移、多版本冲突、悬空环境变量、别名抢占）。
   - 若将检查固化为脚本，统一存放在 `<根>\logs\` 或 `<根>\tools\` 并记录脚本路径与校验和；修复后必须重跑只读巡检，确认原 `FAIL` 项转为 `OK` 且未引入新回归。
