#!/usr/bin/env python3
"""Local CPU ASR using sherpa-onnx SenseVoice-Small (int8) + silero VAD with RMS coverage check."""
import os
import sys
import time
from collections import Counter

import numpy as np
import sherpa_onnx
import soundfile as sf


def fmt_ts(sec: float) -> str:
    sec_i = int(sec)
    return "%02d:%02d:%02d" % (sec_i // 3600, (sec_i % 3600) // 60, sec_i % 60)


def main() -> None:
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <wav_path> <out_txt> [start_sec] [duration_sec]", file=sys.stderr)
        sys.exit(1)

    base = os.environ.get("WORK_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    models_dir = os.environ.get("MODEL_DIR") or os.path.join(base, "models")
    sv_dir = os.path.join(models_dir, "sensevoice")
    vad_model = os.path.join(models_dir, "silero_vad.onnx")
    num_threads = int(os.environ.get("ASR_THREADS", str(min(8, os.cpu_count() or 4))))

    wav, out = sys.argv[1], sys.argv[2]
    start = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    dur = float(sys.argv[4]) if len(sys.argv) > 4 else None

    rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=os.path.join(sv_dir, "model.int8.onnx"),
        tokens=os.path.join(sv_dir, "tokens.txt"),
        num_threads=num_threads,
        use_itn=True,
        language="auto",
    )

    audio, sr = sf.read(wav, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    audio = audio[int(start * sr) : int((start + dur) * sr) if dur else None]

    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = vad_model
    cfg.silero_vad.threshold = 0.3
    cfg.silero_vad.min_silence_duration = 0.4
    cfg.silero_vad.min_speech_duration = 0.15
    cfg.silero_vad.max_speech_duration = 25
    cfg.sample_rate = sr

    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=120)
    segs = []
    win = 512
    t0 = time.time()
    for i in range(0, len(audio), win):
        vad.accept_waveform(audio[i : i + win])
        while not vad.empty():
            segs.append((vad.front.start, np.array(vad.front.samples)))
            vad.pop()
    vad.flush()
    while not vad.empty():
        segs.append((vad.front.start, np.array(vad.front.samples)))
        vad.pop()

    pad = int(0.2 * sr)
    res = []
    speech = 0.0
    for s, smp in segs:
        b = max(0, s - pad)
        e = min(len(audio), s + len(smp) + pad)
        st = rec.create_stream()
        st.accept_waveform(sr, audio[b:e])
        rec.decode_stream(st)
        speech += len(smp) / sr
        res.append((start + b / sr, start + e / sr, st.result.lang, st.result.text))

    # Energy-based coverage check: frames with RMS above noise floor not inside any VAD segment
    fr = int(0.05 * sr)
    n = len(audio) // fr
    rms = np.sqrt((audio[: n * fr].reshape(n, fr) ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(rms)
    thr = np.percentile(db, 20) + 15
    cov = np.zeros(n, dtype=bool)
    for b, e, _, _ in res:
        cov[int((b - start) / 0.05) : int((e - start) / 0.05) + 1] = True
    miss = (db > thr) & ~cov

    gaps = []
    i = 0
    while i < n:
        if miss[i]:
            j = i
            while j < n and miss[j]:
                j += 1
            if (j - i) * 0.05 >= 1.0:
                gaps.append((start + i * 0.05, start + j * 0.05))
            i = j
        else:
            i += 1

    with open(out, "w", encoding="utf-8") as f:
        for b, e, _, text in res:
            f.write(f"[{fmt_ts(b)} - {fmt_ts(e)}] {text}\n")

    print(
        f"audio {len(audio)/sr:.0f}s, speech {speech:.0f}s, segs {len(res)}, "
        f"langs {Counter(r[2] for r in res)}, time {time.time()-t0:.0f}s, "
        f"loud-uncovered {miss.sum()*0.05:.1f}s, gaps>=1s {[(fmt_ts(x), fmt_ts(y)) for x, y in gaps]}"
    )


if __name__ == "__main__":
    main()
