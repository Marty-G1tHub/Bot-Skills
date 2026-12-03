---
name: windows-package-manager-repair
description: >-
  Windows 上 winget/UniGetUI 显示的版本不对（旧版残留、无法识别版本）、更新一直卡住或反复失败、下载证书吊销检查失败、修复安装返回
  1602、或 UniGetUI 提示 scoop/choco 未找到时使用；先读日志定位，再做不重复安装的最小修复。
---
# winget / UniGetUI 注册与更新故障修复

## 原则
- 先只读定位，再动手。所有排查脚本及改注册表前的 `reg export` 备份统一落到 `<根>\logs\`，标明日期与回滚路径，确保可回溯。
- 不装第二个版本；修复用同版本的官方安装包，哈希和 Authenticode 签名核对后再用。
- 不删除任何东西，除非用户明确授权。

## 日志位置
- winget：`%LOCALAPPDATA%\Packages\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\LocalState\DiagOutputDir\WinGet-*.log`，每条命令一份，看 `<E>` 行和 `0x8...` 错误码。
- UniGetUI：`%LOCALAPPDATA%\Temp\UniGetUI\session.log`（操作队列和命令行）、`last-update-attempt.log`（自更新）。
- 正在跑的进程：`Get-CimInstance Win32_Process` 查 winget、msiexec、安装程序的命令行和父进程。

## 常见故障
| 现象 | 原因 | 处理 |
|---|---|---|
| 程序已是新版，winget/UniGetUI 仍显示旧版 | 卸载项（ARP）的 `DisplayVersion` 没被升级程序更新，常见于第三方重打包 | 用文件版本（`VersionInfo.ProductVersion`）核实，备份卸载项后只改 `DisplayVersion` |
| winget 识别不到版本或一直提示可升级 | 卸载项缺少 `DisplayVersion`、`Publisher` 等字段（例如 Python 改过 TargetDir 后） | 用同版本官方安装包修复；仍缺字段就对照同类卸载项手工补齐，然后用 `winget list --id <id> -e` 复核 |
| WiX Burn 修复返回 1602 / 0x642 | 缓存的安装引导程序找不到原始安装包里的组件（例如 Python 的 test 组件） | 用完整的官方安装包执行 `/repair`，带上原来的 `TargetDir`，并关掉缺失的组件（Python 用 `Include_test=0`） |
| UniGetUI 更新 App Installer 一直卡住或失败 | winget 在给自己升级，部署时报 `0x80073D02`（需要先关闭正在运行的应用） | 在 UniGetUI 里忽略这个包的更新，交给 Microsoft Store；或者先完全退出 UniGetUI，再用 Add-AppxPackage 安装已下载并校验过的 msixbundle |
| 下载报 `0x80190193` | 软件方 CDN 返回 HTTP 403，清单里的链接失效 | 用 `Invoke-WebRequest -Method Head` 确认；让软件自己更新，或者忽略这个版本等清单修正 |
| 下载报 curl/Schannel 证书吊销检查失败（如 `CRYPT_E_REVOCATION_OFFLINE` / `0x80092013`） | 代理或网络环境阻断了 OCSP/CRL 证书吊销查询 | 先核对系统时间与代理/直连路由；不盲目全局关闭 TLS 校验；确认官方 URL 与发布页哈希后，改用受信任渠道下载并校验 SHA256 与签名后离线安装 |
| 一个包卡住，后面的全不动 | UniGetUI 默认同一时间只跑一个操作 | 先处理卡住的那个包，不要加大并行数 |
| 提示 scoop/choco 未找到 | 没装，只是提示，winget 照常可用 | 要么在 UniGetUI 设置里关掉这两个包管理器，要么按 dev-env-fixed-paths 装到固定目录 |

## 验收
- `winget upgrade --include-unknown` 里只剩用户明确保留不更新的包。
- 修过的包用 `winget list --id <id> -e` 显示正确版本。
- 改过签名的二进制（`Get-AuthenticodeSignature` 显示 HashMismatch）单独列出提醒用户，不擅自处理。
