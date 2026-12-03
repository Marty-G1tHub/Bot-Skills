# 安卓开发与系统模块

本分类收录基于官方源码或用户提供模板的安卓系统模块与测试模块技能，覆盖 KSU 系统安装器、hosts / 去广告模块，以及车机媒体兼容性实验。制作产物须可校验、可回滚，不把真实设备序列号写入技能。

## 技能一览

### [installerx-ksu](./installerx-ksu/SKILL.md)

从 InstallerX Revived 官方源码按 AOSP packageinstaller 身份构建 APK，并依照用户提供的 KSU 模板制作可回滚的系统安装器模块，核验包名、权限与签名差异。

- 配套文件：`tools/README.md`、`tools/aosp_installer_check.py`、`tools/build_module_zip.py`、`tools/inspect_template.sh`

### [noir-ksu](./noir-ksu/SKILL.md)

把 NOIR 静态审计报告中的可疑域名整理为证据清单、排除误封项，并在用户提供的 KSU 模板上生成、校验新版 hosts / 去广告模块。

- 配套文件：`tools/README.md`、`tools/audit_to_domains.py`、`tools/make_module_zip.py`、`tools/verify_module_scripts.py`

### [spotify-car-lsposed](./spotify-car-lsposed/SKILL.md)

分析 OPPO Car+ 与 Spotify 的 MediaBrowserService 车机媒体布局兼容性，制作不固定混淆类名的 LSPosed 测试模块，或依据真机日志继续定位问题。

- 配套文件：`tools/README.md`、`tools/resolve_spotify_hooks.py`、`tools/validate_apk.py`、`tools/validate_apk.sh`、`tools/extract_log.sh`、`tools/runtime-src/`、`tools/tests/`
