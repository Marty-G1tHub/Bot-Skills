# spotify-car-lsposed helpers

Spotify × OPPO Car+ LSPosed 模块的**可移植**辅助工具与运行时源码快照。

## 重要边界

- 结构识别基于稳定字符串 / 方法签名，**不**写死混淆类名。
- 0 或 >1 个匹配 → **不挂钩**（fail-closed）。
- 识别成功 ≠ 真机 Car+ 媒体连接已通；真机仍以日志为准。
- `runtime-src/` 是便于下次阅读的 Java 快照，**不是**可直接刷入的 APK；本工具包不附带用户 Spotify APK，也不附带已签名模块产物。

## 脚本

| 脚本 | 用途 |
|------|------|
| `resolve_spotify_hooks.py` | 纯 Python DEX 结构扫描 |
| `validate_apk.py` / `validate_apk.sh` | badging + 结构扫描；支持 `base.apk` / 唯一匹配 split |
| `extract_log.sh` | adb 采集版本与模块日志（简单 token 脱敏，不保证无隐私残留） |

```bash
./validate_apk.sh ./spotify.apk --expected-version 9.1.98.621
python3 resolve_spotify_hooks.py ./base.apk
./extract_log.sh --serial <adb-serial> --out bridge.log
```

## runtime-src /

与当前候选模块同源的 Java：`DexStructureScanner`、`SpotifyStructureResolver`、`CertifiedListInjector`、`SpotifyCarBridgeModule` 等。下次改版时先读这里，再回工程构建。

单元测试 Java 在 `tests/`（需完整 Gradle 工程才能跑；Python 侧 fail-closed 测试在仓库根 `tests/test_toolkit.py`）。
