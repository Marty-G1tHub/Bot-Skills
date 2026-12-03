---
name: local-cpu-audio-transcription
description: 在无 GPU（纯 CPU）Linux 环境下，使用免费本地模型（SenseVoice-Small int8 + sherpa-onnx + silero VAD）将视频或音频批量转写为带标点与时间轴的文本，并完成漏句覆盖度检测、字幕对照与术语精准校对时使用。
---

# 纯 CPU 本地免费音视频转写与精准校对

适用于希望节省付费 ASR API 额度、在纯 CPU Linux 机器上快速完成音视频转写的场景。采用 `sherpa-onnx` 加载 `SenseVoice-Small (int8)` 搭配 `silero_vad.onnx` 做语音活动检测，8 核 CPU 约 1.5 分钟可处理 1 小时音频，自带标点输出。

## 局限说明
- `SenseVoice-Small (int8)` 对中文普通话速度快、流畅度好，但对中英混杂、专业术语、冷门人名与专有名词识别偏弱，要求“精准”时必须走校对步骤。
- 若源视频本身带有内嵌软字幕流，优先直接用 `ffmpeg` 提取字幕，无需跑语音识别。

## 目录约定
在独立工作目录 `<WORKDIR>` 下维护以下结构（不要在共享上层目录散落临时文件或 `.venv`）：
- `<WORKDIR>/scripts/`：`transcribe.sh`、`asr.py`
- `<WORKDIR>/models/sensevoice/`：`model.int8.onnx`、`tokens.txt`
- `<WORKDIR>/models/silero_vad.onnx`
- `<WORKDIR>/venv/`：Python 虚拟环境（依赖 `sherpa-onnx`、`soundfile`、`numpy`）
- `<WORKDIR>/outputs/timestamps/`：带时间轴的原始识别稿
- `<WORKDIR>/outputs/final/`：清洗/校对后的成品稿
- `<WORKDIR>/logs/`：转写与覆盖度检测日志
- `<WORKDIR>/tmp/`：临时 16kHz WAV，转写完成后自动删除

## 执行步骤

### 1. 媒体预检
用 `ffprobe` 检查音轨、时长和字幕流：
```bash
ffprobe -v error -show_entries format=duration -show_entries stream=index,codec_type,codec_name,channels,sample_rate -of default=noprint_wrappers=1 "<INPUT_MEDIA>"
```
- 若存在 `codec_type=subtitle` 软字幕流，可直接 `ffmpeg -i "<INPUT_MEDIA>" -map 0:s:0 out.srt` 提取后校对。
- 若画面含烧录硬字幕且任务要求高精准度，可在第 4 步抽帧对照专名与同音词。

### 2. 检查环境与模型
确认 `ffmpeg`、`<WORKDIR>/venv` 以及模型文件就位：
- Python 依赖：`pip install sherpa-onnx soundfile numpy`
- 模型来源：从 `sherpa-onnx` 官方 release 下载 `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17`（保留 `model.int8.onnx` 与 `tokens.txt`）及 `silero_vad.onnx`。

### 3. 提取音频并运行本地转写
使用同目录下的 `scripts/transcribe.sh` 统一入口：
```bash
bash scripts/transcribe.sh "<INPUT_MEDIA>" "<OUTPUT_NAME>"
```
脚本会自动完成：
1. 调用 `ffmpeg` 将输入媒体转为 16kHz 单声道 WAV 写入 `tmp/`；
2. 调用 `scripts/asr.py` 运行 `silero VAD` 切段（前后各补 0.2s padding 防止切字）并调用 `SenseVoice-Small int8` 解码；
3. 自动执行基于 RMS 能量的漏句覆盖度检查，在日志输出 `loud-uncovered` 时长与 `gaps>=1s` 区间；
4. 写入 `outputs/timestamps/<OUTPUT_NAME>_raw.txt` 与副本，最后删除临时 WAV。

### 4. 覆盖度核查与精准校对
1. **检查漏句**：查看 `logs/<OUTPUT_NAME>.log` 中的 `loud-uncovered` 与 `gaps>=1s`。若出现较长未覆盖高能量区间（非纯背景音乐/掌声），可用 `asr.py` 的 `start`、`dur` 参数对该时间段单独复核，或调低 VAD 阈值复跑该段。
2. **通读校对**：对照上下文修正同音错字、中英混杂错误、专有名词、人名/机构名与标点，并合理分段。
   - 若视频有烧录硬字幕，对关键专名或听不清处按时间戳抽帧核对。
   - 忠实保留原话与观点，不删减、不总结、不篡改原意。
   - 确实听不清且无法从画面/上下文确认的词句，在正文标 `[?]` 并附时间戳，禁止凭空编造。
3. **落盘交付**：将校对定稿保存为 `outputs/final/<OUTPUT_NAME>_accurate.txt`，保留 `outputs/timestamps/<OUTPUT_NAME>_raw.txt` 便于溯源。
