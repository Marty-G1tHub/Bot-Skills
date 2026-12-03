# Windows 重装与环境治理

本分类收录 Windows 重装前后的迁移审计、新系统开发环境的固定路径部署、包管理器故障的最小修复，以及已投入使用机器上的卸载残留核查与开发环境健康巡检。目标是过程可回溯、只读优先、不重复安装、不迁移凭据。

## 技能一览

### [dev-env-fixed-paths](./dev-env-fixed-paths/SKILL.md)

在新装 Windows 上用官方源部署开发环境和最小化运行库，把可锁定的缓存、全局包和 scoop / choco 固定到统一根目录，并用守护脚本检查路径是否偏离。

- 配套文件：`SKILL.md`

### [windows-package-manager-repair](./windows-package-manager-repair/SKILL.md)

排查 winget / UniGetUI 版本识别错误、更新卡住、证书吊销检查失败、修复安装返回 1602，或提示找不到 scoop / choco 的问题，做不重复安装的最小修复。

- 配套文件：`SKILL.md`

### [windows-reinstall-migration-audit](./windows-reinstall-migration-audit/SKILL.md)

重装前只读盘点用户目录与开发环境，对比暂存区判断该带走什么；重装后核对迁移结果，并判断原件能否删除。

- 配套文件：`SKILL.md`
- 相关技能：[dev-env-fixed-paths](./dev-env-fixed-paths/SKILL.md)、[windows-package-manager-repair](./windows-package-manager-repair/SKILL.md)

### [windows-software-leftover-audit](./windows-software-leftover-audit/SKILL.md)

卸载杀毒软件、安全客户端、驱动套件或大型商业软件后，只读核查残留的服务、内核过滤驱动、计划任务、自启项、注册表与本地文件，并在不误伤其他在用软件的前提下给出分级处置清单。

- 配套文件：`SKILL.md`

### [windows-dev-env-health-audit](./windows-dev-env-health-audit/SKILL.md)

对已投入使用的 Windows 开发机做只读健康巡检：核查多版本并存、PATH 与环境变量漂移、应用执行别名抢占、默认缓存回流、运行库状态和本地 AI 技能目录漂移。

- 配套文件：`SKILL.md`
- 相关技能：[windows-package-manager-repair](./windows-package-manager-repair/SKILL.md)
