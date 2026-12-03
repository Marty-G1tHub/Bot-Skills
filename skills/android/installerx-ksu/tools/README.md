# system-installer-ksu helpers

把「系统包名安装器」安全替换成 KSU 模块时用的检查与打包工具。

**硬规则：** online 用户包名（如 `com.rosan.installer.x.revived`）**不能**当作 `com.android.packageinstaller` 去覆盖系统安装器。

## 脚本

| 脚本 | 用途 |
|------|------|
| `aosp_installer_check.py` | aapt badging：包名必须等于 `--intended-package`；可对比 official / online；告警 sharedUserId |
| `build_module_zip.py` | 按模板逐字节复制未改条目，只替换 `module.prop` 版本与指定 APK 路径 |
| `inspect_template.sh` | 安全检查并解压模板副本（不改输入 zip） |

## 快检

```bash
export ANDROID_HOME=/path/to/sdk
python3 aosp_installer_check.py \
  --new-apk ./InstallerX-AOSP.apk \
  --official-apk ./template-PackageInstaller.apk \
  --online-apk ./InstallerX-online.apk \
  --intended-package com.android.packageinstaller

python3 build_module_zip.py \
  --template ./AOSP-template.zip \
  --apk ./InstallerX-AOSP.apk \
  --version 26.09 --version-code 260900 \
  --out ./AOSP-26.09.zip

./inspect_template.sh ./AOSP-template.zip ./inspect_out
```

本工具包**不**执行 Gradle、**不**签名、**不**携带私钥。构建 APK 仍在上游工程里用 `-PAPP_ID=com.android.packageinstaller` 完成。
