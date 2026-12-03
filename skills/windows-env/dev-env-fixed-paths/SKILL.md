---
name: dev-env-fixed-paths
description: >-
  在新装的 Windows 上用 winget 部署开发环境和最小化官方运行库（VC++、.NET），把运行时、缓存、全局包以及 scoop/choco
  固定到统一根目录（如 C:\Dev），坚持官方源与签名/SHA256 校验，并用守护脚本检查 CLI 或 UniGetUI 更新后路径是否偏离时使用。
---
# Windows 开发环境：固定安装位置

## 原则
- 以 winget 官方源为主。软件与运行库仅从官网、winget、Scoop 官方 bucket 或 GitHub 官方 Release 获取，拒绝绿色版、去广告版及第三方重打包；离线安装包须核验 Authenticode 数字签名或 SHA256。
- scoop 和 choco 只在用户要求时才装，装到根目录下；同一个工具只保留一份，不能在 winget、scoop、choco 里重复安装。关闭商店版 Python 的应用执行别名（WindowsApps\python.exe）。
- 安装官方最新稳定版，不照搬旧系统的版本。
- 所有安装、排查与守护脚本及备份统一存放在 `<根>\logs\`，不散落在用户目录，保证配置与变更可复制、可交接、可回溯。
- 可以锁死的：用环境变量控制的缓存和全局包；winget 便携包（portablePackageUserRoot）；scoop（SCOOP）；choco（ChocolateyInstall）。
- 基本能锁住的：MSI 运行时首次安装时用 `--location` 指定目录，升级时一般沿用原目录。装完要用 where 逐个确认。
- 不能保证的：exe 安装程序（.NET、VS Build Tools、gh、Git）。这类就留在 Program Files 默认位置，不要硬改。
- 必须如实告诉用户哪些锁不住；靠守护脚本发现偏离，不假装能全部锁死。
- 系统 Python 只保留 pip；工具用 uv tool 装；项目依赖放项目自己的 .venv 或 node_modules。

## 步骤
1. 建根目录：runtime、cargo、rustup、npm-global、npm-cache、pip-cache、uv、bun、nuget、playwright、scoop、vcpkg、winget-portable、venvs、tools、logs。
2. 设置用户环境变量：CARGO_HOME、RUSTUP_HOME（需要的话再加镜像 RUSTUP_DIST_SERVER 和 RUSTUP_UPDATE_ROOT）、npm_config_prefix、npm_config_cache、PIP_CACHE_DIR、UV_CACHE_DIR、UV_TOOL_DIR、UV_TOOL_BIN_DIR、UV_PYTHON_INSTALL_DIR、BUN_INSTALL、NUGET_PACKAGES、PLAYWRIGHT_BROWSERS_PATH、SCOOP、VCPKG_ROOT，以及各类遥测关闭开关。把各工具的 bin 目录加进 PATH。重开终端确认生效。
3. 修改 winget settings：设置 installBehavior.portablePackageUserRoot 指向根目录下的 winget-portable。UniGetUI 也读取这份设置。
4. 安装 MSI 运行时，加 `--location <根>\runtime\<名称>`；Python 另用 `--override` 指定 TargetDir。每装一个就核对实际路径；如果安装程序忽略了 --location，先卸载，再改用默认位置重新装，并记录下来。Python 改过 TargetDir 后，要用 `winget list --id Python.Python.3.x -e` 确认版本能识别；识别不了就按 windows-package-manager-repair 处理。
5. 安装 exe 类运行时和便携包。rustup 要在 CARGO_HOME 和 RUSTUP_HOME 生效后才装。vcpkg 用 git clone 到 VCPKG_ROOT。
6. 用户要求时才装 scoop 和 choco，都用官方脚本，先把脚本下载到 `<根>\logs` 再运行：
   - scoop：`irm https://get.scoop.sh -OutFile <根>\logs\scoop-install.ps1`，然后运行 `& <脚本> -ScoopDir <根>\scoop`；终端是管理员身份时要加 `-RunAsAdmin`。
   - choco：先设系统环境变量 `ChocolateyInstall=<根>\chocolatey`，再运行 `https://community.chocolatey.org/install.ps1`（要管理员权限）。装在非默认目录时 choco 不会收紧权限，必须先 `icacls /save` 备份，再执行 `icacls <根>\chocolatey /inheritance:r /grant:r "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX"`，然后 `/reset /t` 让子项继承。否则所有登录用户都能改管理员会运行的程序，存在提权风险。
   - 装完重开 UniGetUI（托盘里的也要退出），确认两者都能识别。
7. 项目依赖按清单逐个装进项目目录：requirements 用 uv venv，package.json 用 npm install，.csproj 用 dotnet restore。
8. 写两个脚本（存放在 `<根>\logs\` 或 `<根>\tools\` 并记录路径）：
   - check-dev-paths.ps1：对每个命令执行 Get-Command -All，路径不符合预期或出现多份就报 FAIL；检查默认缓存目录（AppData\Local\npm-cache、pip、~\.cargo、~\.rustup、ms-playwright、~\.nuget、~\scoop、~\.bun、C:\ProgramData\chocolatey）有没有重新出现，出现就报 WARN；对比环境变量和 PATH；结果写日志并输出 OK、WARN、FAIL 汇总。只检查，不改任何东西。运行库不做路径检查。
   - update-all.ps1：依次运行 winget upgrade --all（顺带更新运行库）、rustup update、cargo install-update -a（装了 cargo-update 才跑），最后调用 check-dev-paths.ps1。
9. 验收：检查脚本结果全部 OK；输出一张表，列出版本、实际路径、是否已锁定；系统 Python 的 pip list 里只有 pip；单独列出留在默认位置或固定路径失败的工具。

## 运行库（最小化，只用微软官方包）
- 只装微软官方包，用 winget 安装，不用第三方 AIO 重打包。运行库是系统级组件，装默认位置，不加 --location，也不算路径偏离。
- 必装：
```powershell
$a='-e','--source','winget','--accept-package-agreements','--accept-source-agreements'
winget install --id Microsoft.VCRedist.2015+.x64 @a
winget install --id Microsoft.VCRedist.2015+.x86 @a
winget install --id Microsoft.DotNet.DesktopRuntime.8 @a
winget install --id Microsoft.DotNet.DesktopRuntime.10 @a
```
- 不预装，遇到提示再按需补装，并记入 `<根>\runtime-extra.txt`：
  - 老 VC++ 2005–2013：提示 msvcr80/90/100/110/120.dll 缺失时，装对应的 Microsoft.VCRedist.20xx.x64/x86。
  - .NET 6（已停止支持）、.NET 8 x86、ASP.NET Core Runtime：程序明确要求时再装。
  - .NET SDK、MAUI/Android/iOS 工作负载、Targeting Pack：开发用，由 VS 生成工具或 dotnet workload 按项目安装。
  - VSTO 2010：只有用 Office 插件时才装。
- 验收：`dotnet --list-runtimes` 里应有 Microsoft.WindowsDesktop.App 8.x 和 10.x；`winget list Microsoft.VCRedist` 里应有 2015+ 的 x64 和 x86。

## 注意
- git 的 user.name 和 user.email 要问用户，不要自己填；gh、AI CLI 的登录由用户自己完成，不要从备份恢复凭据。gh 用 `gh auth login --web`（设备码登录），用户在浏览器里授权。
- 用 UniGetUI 更新后，手动运行一次 check-dev-paths.ps1。更新卡住或版本显示不对时，用 windows-package-manager-repair。
- 根目录本身默认是“已登录用户可修改”的权限。管理员运行或开机自启的程序放在根目录下时，要像 choco 那样收紧权限。
