---
name: spotify-car-lsposed
description: >-
  分析 OPPO Car+ 与 Spotify 的 MediaBrowserService 车机媒体布局兼容性，制作不固定混淆类名的 LSPosed
  测试模块，或依据真机日志继续定位认证列表、媒体根节点和后台识别问题。
---
# Spotify Car+ LSPosed 媒体桥接

> 技能版本：v1.1（更新日期：2026-11-27）｜通用对应工程类型：`spotify-car-bridge`

适用于：Car+ 能列出 Spotify、但只能镜像投屏或媒体页不可用；保留原应用签名、日常不修改手机 UI，希望通过本机 LSPosed 调试媒体浏览互操作。不用于账号、付费、DRM、音频解密、隐私采集或伪装成另一款音乐组件。

## 1. 分清两种路径
- 先记录 Car+ `com.oplus.ocar` 和 Spotify `com.spotify.music` 的精确版本、Car+ 认证列表和对应音乐条目的字段；从用户原版 APK 建立可追溯的工作副本，不在原包上修改。
- `launchType=1` / `MEDIA_BROWSER_SERVICE` 与 `VIRTUAL_DISPLAY` 是不同路径。目标是利用 Spotify 自己的媒体服务与 Android Auto 浏览树，不冒充 QQ 音乐等组件，不把其 appid/secret/className 塞给 Spotify。
- 静态找到候选路径不等于车机 UI 已成功。认证列表、服务入口解析、MediaBrowser root、加载子项、播放控制 token、Car+ 视图与歌词消费须逐层验证。

## 2. 跨版本设计，不固定混淆名
- 不把 `p.y34` / `p.j4a1` 等混淆类名写死。利用稳定的公开签名、明确 Android/媒体标识字符串、引用类型和调用关系识别必要入口；匹配规则随新 APK 结构和证据修订。
- 每个必要入口都必须唯一，零匹配或多匹配就不安装相关 hooks，保持原行为。整个识别器与 APK 扫描结果必须保留诊断原因，避免“静默无效”。
- 后台读取安装 APK 的 `classes*.dex`，禁止主线程阻塞；限制只读根目录 dex、合理大小和格式。基础包才可含目标入口，分包不默认提供 Java 类。
- 先一次性绑定全部所需 Method，再作为一组安装，失败撤销已装 hooks；不同时留下“半个配置器/半个媒体入口”。识别/APK 更新时重新验证，不缓存过期的混淆名。
- **服务选择兼容**：当新版 Spotify 禁用旧 `MediaBrowserService` 而仅启用新导出服务（如 `MediaLibraryService` 同声明 `android.media.browse.MediaBrowserService` action）时，若 Car+ 解析使用含禁用组件的 flags（如 `512`），应在 Car+ 精确 Spotify 媒体 Intent 解析边界动态选取当前用户唯一已启用且导出的合法服务；严禁写死新旧类名、全局 hook `PackageManager` 或强制 `pm enable`。
- **被动歌词桥接边界**：只观察 Spotify 正常已加载/缓存的歌词结果并按 `trackURI` 严格绑定转发，不主动订阅、不抓包、不调用私有 HTTP、不伪造歌词或支持位；正常歌词 observer 的安装不得被可选 UI 扫描阻塞，避免冷启动漏掉早期结果。
- 使用现代 libxposed 时核对实际接口支持与 `onPackageLoaded`、作用域、`chain.proceed`、`META-INF/xposed/module.prop`。运行日志可为目标进程/system logcat 与框架 log 双写，但无日志不必等同于未加载；Oppo/Car+ 日志可能关闭 DEBUG 或限流，需对照框架日志和有界诊断记录。

## 3. 最小权限改动与功能冻结
- Car+ 只 hook 已确认消费认证列表的精确 collector，并验证列表元素类型；幂等添加 Spotify，非空/类型不符就放行原参数，保留不可变列表复制语义。媒体字段与已有音乐条目一致。
- 若在静态补 StateFlow 等缓存入口，确认消费者确实使用相应列表后才增加；只对非空且真实 `CertifiedAppInfo` 类型列表注入，不能假设实现真正消费了该 StateFlow。
- Spotify 仅对原逻辑已拒绝、包名为 Car+ 且 `PackageManager.getPackagesForUid` 证实 UID 确实属于 Car+ 的媒体连接作局部兼容；原逻辑允许时无改动。远不意味着信任同证书的所有包、全局关闭验证或对任意 packageName 返回成功。
- 已真机验证正常的原生通道、UID 校验、主界面服务选择、四菜单、收藏、胶囊位置与循环切换应保持冻结，后续迭代不得无故破坏。
- 正常手机 Spotify 不导入车机 Activity、不修改 DPI、不清数据。启用模块/新作用域或升级版本后，建议完整重启 Car+ 与 Spotify 长驻进程（必要时重启手机）清掉旧进程与连接缓存。
- 不修改原 APK 或 OPPO 系统应用签名；回滚是禁用模块/取消作用域后强停相关应用；不承诺高 `versionCode` 直接覆盖降级。

## 4. 真机反馈与离线验证优先
- 交付测试版时列明已在哪些 APK/Golden 上做静态识别与离线回归、LSPosed 同时选择 Car+ 和 Spotify、明确尚未真机验证的边界。
- 失败分类：Car+ 无加载/状态记录 → 查进程重启、作用域和框架日志；服务绑定 `not found` → 查启用/禁用服务差异；有注入仍无入口 → 查列表消费者；已识别但 root null → 查认证配置器和媒体 rootId；root 非空但列表空 → 查 MediaBrowser children/extras；歌词提示不支持 → 区分“未捕获/缓存空”“发送未完成”与“Car+ 接收/解析”，不要靠隐藏默认提示文案伪装成功。
- 避免让用户反复抓日志或连续安装纯诊断包：优先基于已有源码、Golden APK 和历史日志构造离线重放/A-B 回归测试，先定位确定缺陷再交付实际修复版。

## 5. 持续证据与归档规范（可迁移、可复制、可交接、可回溯）
- 不把静态识别通过、单测或离线 A/B 通过等同于真机 UI/歌词已生效。记录每次原应用确切版本、模块版本/code、验证方式（静态/离线/真机）与实际边界。
- 截至 0.3.13 基线经验：主界面原生服务选择、四菜单、收藏、胶囊与循环均有真机验证或日志闭环；歌词已修掉 observer 等待可选 UI 扫描的漏结果窗口（离线重放通过），但车机歌词实际显示仍需真机正常使用反馈确认。
- **持久化归档要求**：禁止把唯一交付 APK 仅留在 `build/`、`out/`、`dist/`、`coverage/`、`target/` 或 dot 缓存目录；每次发布同步维护真实 Git 提交与发布标签、逐版 `CHANGELOG`、源码与 APK SHA-256 对应的发布清单及审计报告。

## 工具的相对路径
- 私有助手位于加载技能时返回的 Skill directory 下 `tools/`：`validate_apk.sh`、`resolve_spotify_hooks.py`、`extract_log.sh` 和 Java/runtime 参考。按 `<技能目录>/tools/...` 生成调用，不依赖 cwd 或旧工程目录。
- shell wrapper 用自身 `dirname` 定位同目录脚本；`resolve_spotify_hooks.py` 的输入/输出完全参数化。用 `--help` 确认接口和可选 ADB 路径，不下载原版应用；未知新版本匹配失败必须关闭相关 hook。
- tests 中 golden APK 只接受 `SPOTIFY_GOLDEN_APK`、`-Dspotify.goldenApk=<用户路径>` 或项目相对资源，禁止恢复历史上的 `/workspace` 或 `/tmp` 固定路径。没有样本时 golden 测试跳过，如实写 skipped，不写成全通过。
- 旧文档 `droidforge-tools/spotify-car-lsposed/` 仅是历史副本位置，不是运行时路径。未提供工具时从真实工程提取或按上述规则手工分析；不借用其他技能的工具。

## 迁移后的环境与引用
- 工程根由当前环境或项目参数指定（例如 `ANDROID_WORK_ROOT` 或项目 `env.sh`）。JDK 用 `JAVA_HOME`，Android SDK 用 `ANDROID_HOME` 与 `ANDROID_SDK_ROOT`；不自动猜测旧根。
- 旧工程日志和测试私钥位置是历史证据，不是自动访问授权；私钥目录 `700`、文件 `600`，不进技能或发布包。来源 APK 只使用当前用户给过的工作副本。
- 移动或重建工程前先列实际读写的配置并逐项参数化；迁移后须脱离原 cwd 再验证。
