# 音视频与媒体处理

本分类收录本地音视频处理技能，当前以纯 CPU 环境下的免费离线转写与校对为主。模型和临时文件应放在独立工作目录，不把真实媒体路径或个人信息写入技能。

## 技能一览

### [local-cpu-audio-transcription](./local-cpu-audio-transcription/SKILL.md)

在无 GPU 的 Linux 环境下，用 SenseVoice-Small int8、sherpa-onnx 与 silero VAD 将音视频转写为带标点与时间轴的文本，并做漏句覆盖度检测和术语校对。全新环境可用冷启动脚本从零搭建虚拟环境与模型。

- 配套文件：`SKILL.md`、`requirements.txt`、`scripts/setup.sh`、`scripts/transcribe.sh`、`scripts/asr.py`、`references/research-and-decisions.md`
