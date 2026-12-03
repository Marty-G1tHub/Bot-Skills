---
name: windows-software-leftover-audit
description: >-
  在 Windows 上卸载杀毒软件、安全客户端、驱动套件或大型商业软件后，只读核查是否残留服务、内核过滤驱动、计划任务、开机自启、注册表项与本地文件，并在不误伤其他在用软件的前提下输出分级处置清单时使用。
---
# Windows 软件卸载后只读残留审计

## 前置条件
- 目标机为 Windows 10/11，具备 PowerShell 读取权限；检查内核过滤驱动（`fltmc`）与系统级服务/注册表时建议具备管理员读取权限（无管理员权限须在报告中注明盲区）。
- 先明确目标软件的厂商名、产品名与常见组件关键词（避免过短关键词导致误匹配）。

## 原则
- **默认只读**：盘点阶段不删文件、不改注册表、不删服务、不卸载驱动。
- **严禁查询 `Win32_Product`**：不要调用 `Get-WmiObject Win32_Product` / `Get-CimInstance Win32_Product`，该类会触发 MSI 一致性校验与静默修复。已安装软件改查注册表卸载项（ARP）。
- **防止误伤在用软件**：特别是卸载某款安全软件后，系统里可能仍有另一款在用杀毒/EDR 的服务、驱动和过滤微驱动（minifilter），必须核对驱动签名者与描述，不得把其他安全软件组件误判为残留。
- **事实与推断分离**：每条命中都附精确路径/键名、大小或键值、修改时间与归属依据。
- **授权与备份**：清理前须用户逐类或逐项明确授权；清理注册表前先 `reg export` 备份到 `<日志目录>`，清理非空目录前视情况先备份或记录清单。

## 只读盘点步骤

1. **进程与服务**
   - 查正在运行的进程：`Get-CimInstance Win32_Process | Select-Object ProcessId, Name, ExecutablePath, CommandLine`，按厂商/产品关键词过滤。
   - 查服务：`Get-CimInstance Win32_Service | Select-Object Name, DisplayName, State, StartMode, PathName`。
   - 若仍有运行中的进程或服务，说明卸载未完成或需要重启，先标注阻断项，不直接硬删文件。

2. **驱动与文件系统过滤微驱动（安全软件必查）**
   - 查内核驱动服务：`Get-CimInstance Win32_SystemDriver | Select-Object Name, DisplayName, State, StartMode, PathName`。
   - 查过滤微驱动（需管理员）：`fltmc filters`、`fltmc instances`。
   - 查驱动文件（`C:\Windows\System32\drivers\`）的数字签名与厂商：`Get-AuthenticodeSignature` 与 `(Get-Item <sys>).VersionInfo`，逐一确认归属，排除 Windows 系统驱动与其他在用安全软件驱动。

3. **计划任务与开机自启**
   - 计划任务：`Get-ScheduledTask | Where-Object { $_.TaskName -match '<kw>' -or $_.TaskPath -match '<kw>' }`，并检查 `Actions.Execute`。
   - 注册表自启：`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run`、`RunOnce`、`WOW6432Node\...\Run`，以及 `HKCU` 对应项。
   - 启动文件夹：`%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup` 与 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`。

4. **注册表卸载项与配置残键**
   - 卸载项（ARP）：
     - `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
     - `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall`
     - `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
   - 厂商/产品根键：`HKLM\SOFTWARE\<Vendor>`、`HKLM\SOFTWARE\WOW6432Node\<Vendor>`、`HKCU\SOFTWARE\<Vendor>`（注意 Windows 注册表键名大小写不敏感，合并去重计数）。
   - 检查残键里是否仅剩空子键、界面偏好/最近打开路径（MRU），还是仍含许可证/凭据/安装器错误记录；切勿在报告中明文回显许可证密钥或凭据。

5. **文件系统目录**
   - 逐一检查以下常见位置是否存在对应厂商/产品目录，并统计文件数、总字节数与最后修改时间：
     - `C:\Program Files\`、`C:\Program Files (x86)\`
     - `C:\ProgramData\`
     - `C:\Users\<user>\AppData\Local\`、`Roaming\`、`LocalLow\`
     - `C:\Windows\Temp\`、`%TEMP%`
     - 桌面/开始菜单快捷方式（注意本地化目录名，优先用 `[Environment]::GetFolderPath('Desktop')` 等 API，不硬编码 `Desktop`）

6. **分级汇总与交付**
   将命中项分为四类输出给用户决定：
   - **活跃残留（高优先）**：仍在运行的服务、驱动、计划任务或自启项；优先建议用官方卸载专杀工具或先重启后再核查。
   - **安全可清（低风险）**：空临时目录、空注册表子键、纯界面偏好键（可留可清，不清理也无功能影响）。
   - **需谨慎确认**：含配置/日志/历史数据的非空目录，或第三方软件的卸载项记录。
   - **已排除项**：明确列出检查过且属于其他在用软件或系统本身的组件（如其他杀毒的 minifilter），避免重复怀疑。

## 清理与验收（仅在用户明确授权后执行）
1. 注册表删除前先 `reg export <键路径> <日志目录>\<日期>-<名称>.reg /y`。
2. 仅删除用户明确批准的最小路径或最小键，不连带删父目录。
3. 清理后复查目标路径/键均为不存在，并确认无误删相邻项；把备份路径与核验结果写入日志。
