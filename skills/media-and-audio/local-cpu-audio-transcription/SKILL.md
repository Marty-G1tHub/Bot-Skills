---
name: local-cpu-audio-transcription
description: 在无 GPU（纯 CPU）Linux 环境下，使用免费本地模型（SenseVoice-Small int8 + sherpa-onnx + silero VAD）将视频或音频批量转写为带标点与时间轴的文本，并完成漏句覆盖度检测、烧录字幕对照与术语精准校对时使用；包含全新环境的冷启动搭建脚本与模型选型结论。
---

# 纯 CPU 本地免费音视频转写与精准校对

适用于在无 GPU 的 Linux 机器上免费完成本地音视频转写、节省付费 ASR API 额度的场景。主链路采用 `sherpa-onnx` 加载 `SenseVoice-Small (int8)` 搭配 `silero_vad.onnx` 切段，8 核 CPU 约 1.5 分钟可处理 1 小时音频，自带中文标点与时间轴，并内置 RMS 能量漏句覆盖度检测。

技术选型对比、已淘汰方案、踩坑记录与待办演进方向见 `references/research-and-decisions.md`。

## 能力边界与前提
- **速度与语种**：支持中文、英文、粤语、日语、韩语自动识别（`language="auto"`）；纯 CPU 运行，零 API 费用。
- **已知短板**：`SenseVoice-Small (int8)` 对中英混杂、金融/加密/技术等垂直术语、冷门人名与同音词识别偏弱；当用户要求“精准”时，必须执行第 4 步校对流程。
- **软字幕优先**：若源视频自带内嵌软字幕流（`codec_type=subtitle`），优先直接用 `ffmpeg` 提取，不必跑 ASR。

## 目录规范
所有脚本、虚拟环境、模型、临时音频与产物均隔离在独立工作目录 `<WORKDIR>` 内（勿向共享上层目录写入 `.venv`、模型缓存或临时文件）：
```text
<WORKDIR>/
├── requirements.txt
├── scripts/
│   ├── setup.sh          # 冷启动初始化脚本（建 venv + 下载模型 + 自检）
│   ├── transcribe.sh     # 统一转写入口
│   └── asr.py            # SenseVoice + silero VAD + RMS 覆盖度检测
├── models/
│   ├── sensevoice/
│   │   ├── model.int8.onnx
│   │   └── tokens.txt
│   └── silero_vad.onnx
├── venv/                 # Python 虚拟环境（迁移目录时必须重建，勿直接 mv）
├── outputs/
│   ├── timestamps/       # 带时间轴原始识别稿 (<NAME>_raw.txt)
│   └── final/            # 清洗/校对成品稿 (<NAME>.txt / <NAME>_accurate.txt)
├── logs/                 # 运行日志与漏句检测统计
└── tmp/                  # 临时 16kHz WAV，转写后自动删除
```

## 冷启动（全新环境从零部署）
全新 Agent 仅拿到本仓库目录时，按以下步骤即可恢复完整能力：
1. 确认系统已安装 `python3`（含 `venv`）、`ffmpeg`、`ffprobe`、`curl`、`tar`、`bzip2`。
2. 将本技能目录复制或挂载到 `<WORKDIR>`，执行冷启动脚本：
   ```bash
   WORK_DIR="<WORKDIR>" bash scripts/setup.sh
   ```
   脚本会自动创建 `<WORKDIR>/venv`、安装 `requirements.txt`、从 `k2-fsa/sherpa-onnx` 官方 Release 下载 `SenseVoice-Small`（仅保留 `model.int8.onnx` 与 `tokens.txt`）及 `silero_vad.onnx`、清理约 1GB 压缩包与未使用的 FP32 模型，并执行模型加载自检。
3. 若需保留原始 FP32 `model.onnx` 做对比，可加环境变量 `KEEP_FP32=1`。

## 标准转写流程

### 1. 媒体预检
先用 `ffprobe` 检查时长、音轨和内嵌字幕流：
```bash
ffprobe -v error -show_entries format=duration -show_entries stream=index,codec_type,codec_name,channels,sample_rate -of default=noprint_wrappers=1 "<INPUT_MEDIA>"
```
- 发现 `codec_type=subtitle` 时，直接 `ffmpeg -i "<INPUT_MEDIA>" -map 0:s:0 "<WORKDIR>/outputs/timestamps/<OUTPUT_NAME>.srt"` 提取后校对。
- 无软字幕时进入第 2 步；若画面带烧录硬字幕且要求高精准度，记住该信息供第 4 步核对专名。

### 2. 提取音频并本地转写
```bash
WORK_DIR="<WORKDIR>" bash scripts/transcribe.sh "<INPUT_MEDIA>" "<OUTPUT_NAME>"
```
脚本自动完成：
1. `ffmpeg` 转为 16kHz 单声道 WAV 存入 `tmp/`（脚本退出时 `trap` 自动清理）；
2. `asr.py` 用 `silero_vad.onnx` 切段（前后各补 `0.2s` padding 防止切头去尾）并调用 `SenseVoice-Small int8` 解码；
3. 自动执行 RMS 能量覆盖度检查，在 `logs/<OUTPUT_NAME>.log` 输出 `loud-uncovered` 时长与 `gaps>=1s` 区间；
4. 输出带时间轴原始稿到 `outputs/timestamps/<OUTPUT_NAME>_raw.txt` 并复制一份到 `outputs/final/<OUTPUT_NAME>.txt`。

### 3. 漏句覆盖度核查
查看 `logs/<OUTPUT_NAME>.log` 末尾统计行：
- 若 `loud-uncovered` 明显偏高或存在非音乐/掌声的 `gaps>=1s` 区间，用 `asr.py` 的切片参数复核指定区间：
  ```bash
  "$WORK_DIR/venv/bin/python" scripts/asr.py "<WAV>" "<OUT>" <start_sec> <duration_sec>
  ```
- 必要时调低 `silero_vad.threshold`（默认 `0.3`）仅对该段重跑。

### 4. 精准校对与交付
1. **通读校正**：逐段核对同音错字、中英混杂错误、专有名词、人名/机构名、数字与标点，合理分段。
2. **硬字幕抽帧核对（如视频有烧录字幕）**：对 ASR 存疑的专名、英文工具名或同音词，按时间轴用 `ffmpeg -ss <HH:MM:SS> -i "<INPUT_MEDIA>" -frames:v 1` 抽帧查看（批量场景可搭配 `rapidocr-onnxruntime`），注意剔除画面固定水印/广告条，只保留口述内容。
3. **忠实性底线**：
   - 保留说话人原话与观点，不删减、不总结、不改写立场。
   - 确实听不清且无法从画面或上下文确认的片段，在正文标 `[?]` 并附时间戳，严禁编造。
4. **双稿交付**：精准校对稿写入 `outputs/final/<OUTPUT_NAME>_accurate.txt`，同时保留 `outputs/timestamps/<OUTPUT_NAME>_raw.txt` 便于溯源。
