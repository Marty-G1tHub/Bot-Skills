---
name: installerx-ksu
description: >-
  从 InstallerX Revived 官方源码按 AOSP packageinstaller 身份构建 APK，并依照用户提供的 KSU
  系统安装器模板制作可回滚模块、核验包名权限与签名差异时使用。
---
# InstallerX AOSP 系统安装器 KSU 构建

> 技能版本：v1.1（更新日期：2026-11-27）｜通用对应工程类型：`installerx-aosp`

适用于：用户给官方 InstallerX APK/源码、目标版本和 KSU 模板，要求按原模板制作系统安装器替换模块。目标不是把官方 online APK 改个名字塞入模板，而是验证身份后从对应版本源码构建正确变体。

## 1. 先阻止错误替换
- 检查模板 `module.prop`、挂载路径、安装/卸载脚本、模板内 APK 的包名、版本、版本号、权限、shared UID、组件与签名。
- 单独检查官方下载 APK。官方 online 是 `com.rosan.installer.x.revived`；AOSP 系统安装器目标通常是 `com.android.packageinstaller`，以本次模板和源码支持参数为准。
- **包名不匹配时禁止作为删除/覆盖系统安装器的 KSU 模块交付。** 不通过二进制改字符串、重签名或改 Manifest 来伪装成系统安装器。
- 如果只需普通用户安装，交付 online APK 而不是系统替换模块；明确说明是另一种方案。

## 2. 从官方对应源码构建
- 核对官方发布 tag/commit、源码版本和构建文档，完整下载源码，不乱替换在线发行 APK。
- 按当前环境参数或项目 `env.sh` 显式指定 `JAVA_HOME`、`ANDROID_HOME`、`ANDROID_SDK_ROOT` 和 Gradle 配置；项目未要求或没有相应 JDK/SDK 时不要自动改成旧机器的固定路径。
- 用项目支持的构建参数设置 AOSP 身份和确切实例版本，例如项目已验证具备对应参数时：`assembleStableRelease -PAPP_ID=com.android.packageinstaller -PVERSION_NAME=<版本>`。不要假定未来版本仍支持相同变体/参数。
- 不改业务源码来硬凑包名；系统 shared UID 等差异必须从上游变体或明确补丁审阅。记录所用 commit、JDK/SDK、任务和 APK 哈希。
- 若源码仓库来源于历史 partial/promisor 克隆，需核验 `git fsck` 与当前 HEAD 的 `git archive` 可导出性；缺失的历史对象如实登记，绝不伪造历史提交或缺失的旧包。

## 3. 模板最小差异打包
- 先比对新 APK 与模板 APK：目标包名、版本、独特权限、安装器组件、`minSdk/targetSdk`。缺失系统权限、意外 shared UID、组件大幅差异都需解释。
- 仅替换预期 APK 和 `module.prop` 版本等必要文本，其他项目逐项比对原始字节/压缩条目，尤其安装和挂载脚本，防止用户配置被覆盖。
- 输出完整 `build-manifest.txt`，包含输入/输出 SHA-256 及逐项变化清单，不将构建私钥、密码或缓存打入模块。

## 4. 签名、持久化归档、回滚与交付（可迁移、可复制、可交接、可回溯）
- 新源码构建使用用户指定的本地签名；私钥所在目录权限必须为 `700`，密钥与签名配置文件权限为 `600`，用环境/受保护配置提供，不在聊天或报告中显示秘密值。
- **持久化归档要求**：禁止把唯一交付 APK/ZIP 仅留在 `out/`、`build/`、`dist/`、`coverage/`、`target/` 或 dot 缓存目录（环境更新或修复可能清空这些目录）。构建后必须归档到非易失目录（如 `built/` 或 `releases/`）并复核 SHA-256。
- 检查 APK 签名方案与新 SHA-256，检查模块 ZIP 结构和 shell 语法，同步维护 Git 记录、CHANGELOG、发布清单与审计报告，再交付 ZIP、构建报告和必要说明。
- 与旧官方/他人签名的 APK 不同时，明确不能普通覆盖安装：先备份、禁/卸旧模块再启用新模块。提醒 KSU 安全模式/恢复方式以及安装器缺失的可能启动风险。
- 只宣称已构建和静态校验，不能宣称真机可用。首次真机应核对系统安装器可打开、安装/卸载页正常、系统未进入安全模式，以及回滚后恢复。

## 工具的相对路径
- 私有工具以加载技能返回的 Skill directory 为基准，位于 `<技能目录>/tools/`：`aosp_installer_check.py`、`build_module_zip.py`、`inspect_template.sh`。先查看 `--help`，再按技能路径调用，不依赖 cwd。
- 历史 `droidforge-tools/system-installer-ksu/` 是旧工具包骨架，仅用于提取唯一副本；不得再从旧位置执行。复制到本技能 `tools/` 后由自身目录定位，不改其他共享技能。
- 技能不携带模板、原应用、密钥；本次用户模板、配置与 APK 路径均参数化。没有私有助手时仍按上述规则逐字段审阅、校验和打包。

## 环境与路径输入
- 工作根从环境或项目参数读取（例如 `ANDROID_WORK_ROOT` 或项目 `env.sh`）；JDK、SDK、签名路径全部显式指定。旧交付日志中的绝对路径是记录，不是执行路径。
- 报告必须列出实际验证的构建、签名和真机适用范围；移动文件本身不改变 APK 签名。
