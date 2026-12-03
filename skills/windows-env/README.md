# Windows 重装与环境治理

本分类收录 Windows 重装前后的迁移审计、新系统开发环境的固定路径部署，以及 winget / UniGetUI 等包管理器故障的最小修复。目标是过程可回溯、不重复安装、不迁移凭据。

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
