---
name: windows-reinstall-migration-audit
description: >-
  Windows 重装系统前只读盘点用户目录、AppData、ProgramData、开发环境、AI
  技能与驱动，对比暂存盘判断哪些已带走、哪些该带走、哪些可删或不能迁移（含中毒后重装），以及重装后核对迁移结果、判断原文件夹能否删除时使用。
---
# Windows 重装前迁移审计（只读优先）

## 原则
- 默认只读。删除、移动、打包都需要用户逐个目录明确授权；能放回收站就不直接删。注意：回收站在 C 盘，重装后就没了。
- 事实、推断、未确认要分开写。每条结论都附路径、大小和依据。
- 中毒机器先确认哪些是恶意样本、哪些优化器会关闭 Defender（AME、AtlasOS、Revision、BoosterX、IObit 等），把它们列为“禁止迁移、禁止复用”。
- 凭据文件（auth.json、secrets.json、accounts、token、明文密码 txt、浏览器 Profile）只标注出来，不迁移。新系统一律重新登录；中毒后还要先改密码，再重新登录各处的 CLI 和机器人。
- 主机取证与审计报告存放在本 bot 自己工作目录的 `private/`（目录权限 `700`，文件权限 `600`），并配清索引，不散落在 `/workspace` 根目录，确保可迁移、可交接、可回溯。

## 重装前步骤
1. **盘点磁盘**：用 Get-Volume / Get-PSDrive 列出分区、容量、可移动盘。确认暂存盘还有多少空间，以及盘符有没有变（例如 U 盘占了原来的盘符；重装后要按卷标核对盘符）。
2. **用户目录大小**：统计 C:\Users\<user> 一级和二级目录的大小（桌面、文档、下载、AppData\Roaming、Local、LocalLow、点开头的隐藏目录），按大小排序。
3. **分类**：每个目录归入以下一类。
   - 必须带走：聊天记录（QQ 在 Documents\Tencent Files，微信在 Documents\xwechat_files 和 Roaming\Tencent\xwechat）、项目、交易软件配置（ATAS、MetaQuotes、Bookmap 等）、用户字体（Local\Microsoft\Windows\Fonts）、终端配置、AI 工具的会话和记忆。
   - 可删除：缓存、日志、webview、crash、temp、*.lock、*.old、备份副本、模型缓存。
   - 禁止迁移：凭据、二进制自更新目录、恶意样本、优化器。
   - 重装后重新生成：node_modules、.venv、包管理器缓存。
4. **对比暂存区**：逐项检查暂存盘上的重装目录（按卷标定位，不硬编码盘符）和压缩包里是否已有对应内容（压缩包要列目录核对，不只看文件名）。输出三张表：已带走、应带走但未带走、带走了但不该带（例如压缩包里含 auth.json、恶意文件）。
5. **AI 应用数据与本地技能**：区分会话列表和索引（sessions、sessions_index、projects、memory、skills、config）和可清理的部分（logs、cache、agent-proc、corrupt 索引），不要动会话本身；同时核对本地 Agent 技能是否统一归口存放（例如统一的 `skills` 根目录及其外部仓库子目录），避免散落在 `~/.agents` 或多处用户目录造成重复与漂移。
6. **开发环境盘点**：where / Get-Command -All 查 python、node、npm、git、adb、java、dotnet、cargo、pwsh 的所有副本；winget list、choco list、scoop list、pip list、npm -g ls、cargo install --list；用户和系统环境变量以及 PATH（标出指向优化器或已删除目录的异常项）；WSL 发行版（读 HKCU\Software\Microsoft\Windows\CurrentVersion\Lxss，避免 wsl 命令输出乱码）；项目里的 requirements.txt、package.json、.csproj 清单；旧的 .gitconfig 里的身份信息（只记录，填不填由用户决定）。
7. **驱动**：检查网卡驱动的 inf 版本、签名（Get-AuthenticodeSignature 或 signtool），给出离线安装命令 `pnputil /add-driver <inf> /install`。确认新系统没网时也能装上网卡。
8. **最终复核**：用户手动拷贝后再只读核对一次，确认大小和时间都对得上。

## 重装后：核对迁移、判断原件能否删
1. 对每对源目录（如桌面上的临时副本）和目标目录（如 ~\.grok、%APPDATA%\<app>），按相对路径逐个算 SHA256，分成四类：相同、内容不同、目标缺失、只有目标有。
2. 内容不同的，比较修改时间，确认是目标更新（新版本二进制、文档、配置）还是源更新。
3. 目标缺失的，按类型列出：会话和历史记录（需要补迁）、下载或 .git（核实是否已在别处，例如 skills 目录）、凭据（不迁移，原件保留到用户决定）。
4. 只要还有会话这类数据没迁过去，原件就不能删。补迁时用不覆盖的复制，并跳过凭据；全部核对通过、用户明确授权后再删原件。
5. 软件运行时和包管理器的问题，交给 [dev-env-fixed-paths](../dev-env-fixed-paths/SKILL.md) 和 [windows-package-manager-repair](../windows-package-manager-repair/SKILL.md) 处理。
6. 对重新安装的第三方或重打包软件检查签名（Get-AuthenticodeSignature）；显示 HashMismatch（签名后被改过）的，提醒用户送去查毒或换官方版，不擅自删除。

## 输出
- 一张总表，列：路径、大小、分类、是否已带走、风险或备注。
- 重装前必须完成的待办清单，按重要性排序。
- 交给新系统部署的提示词，配合 [dev-env-fixed-paths](../dev-env-fixed-paths/SKILL.md) 使用。
- 重装后：迁移核对表（相同、不同、缺失的数量和清单），以及原件能否删的结论。
