# collectors/audio_meter.py
# -*- coding: utf-8 -*-
"""扬声器 loopback → 波形 + 统计"""

import time
import warnings
import numpy as np
from core.event_bus import bus
from core.config import (
    AUDIO_SAMPLE_RATE, AUDIO_FFT_SIZE, AUDIO_BANDS,
    AUDIO_DEBUG, AUDIO_RETRY_DELAY, AUDIO_EMPTY_LIMIT,
)

try:
    from soundcard import SoundcardRuntimeWarning
    warnings.filterwarnings("ignore", category=SoundcardRuntimeWarning)
except Exception:
    pass


WAVEFORM_POINTS = 512
STATS_EVERY_N_FRAMES = 5

# 会话级统计
_frames = 0
_session_start = time.time()


def compute_spectrum(data, samplerate, bands):
    """保留接口，UI 已不再使用"""
    n = len(data)
    if n < 16:
        return [0.0] * bands
    spec = np.abs(np.fft.rfft(data * np.hanning(n)))
    freqs = np.fft.rfftfreq(n, d=1.0 / samplerate)
    low, high = 40.0, min(16000.0, samplerate / 2.0)
    if high <= low:
        return [0.0] * bands
    edges = np.logspace(np.log10(low), np.log10(high), bands + 1)
    out = []
    for i in range(bands):
        mask = (freqs >= edges[i]) & (freqs < edges[i + 1])
        v = float(spec[mask].mean()) if mask.any() else 0.0
        db = 20.0 * np.log10(v + 1e-9)
        out.append(max(0.0, min(1.0, (db + 80.0) / 80.0)))
    return out


def _enumerate(sc):
    try:
        speaker = sc.default_speaker()
    except Exception as e:
        raise RuntimeError(f"默认扬声器获取失败: {e}")
    try:
        mics = sc.all_microphones(include_loopback=True)
    except Exception as e:
        raise RuntimeError(f"音频设备枚举失败: {e}")
    if AUDIO_DEBUG:
        print(f"[audio] 默认扬声器: {speaker.name!r}")
        for i, m in enumerate(mics):
            print(f"  [{i}] isloopback={getattr(m,'isloopback','?')!s:5} {m.name!r}")
    return speaker, mics


def _pick_loopback(speaker, mics):
    for m in mics:
        if getattr(m, "isloopback", False):
            return m
    for m in mics:
        n = m.name.lower()
        if "loopback" in n or "monitor" in n:
            return m
    if mics:
        return mics[0]
    raise RuntimeError("没有可用音频设备")


def _try_record(mic, rate):
    global _frames, _session_start
    _frames = 0
    _session_start = time.time()
    empty = 0

    with mic.recorder(samplerate=rate, channels=1, blocksize=AUDIO_FFT_SIZE) as rec:
        while True:
            data = rec.record(numframes=AUDIO_FFT_SIZE)
            arr = np.asarray(data, dtype=np.float32).reshape(-1)
            if arr.size == 0:
                empty += 1
                if empty > AUDIO_EMPTY_LIMIT:
                    raise RuntimeError("连续空帧过多")
                continue
            empty = 0

            rms = float(np.sqrt(np.mean(arr ** 2)))
            peak = float(np.max(np.abs(arr)))
            bus.audio_level.emit(min(1.0, rms * 8.0))

            # 降采样波形
            n_pts = WAVEFORM_POINTS
            if arr.size > n_pts:
                step = max(1, arr.size // n_pts)
                wave = arr[::step][:n_pts]
            else:
                wave = arr
            bus.audio_waveform.emit(wave.tolist())

            bus.audio_spectrum.emit(compute_spectrum(arr, rate, AUDIO_BANDS))

            _frames += 1
            if _frames % STATS_EVERY_N_FRAMES == 0:
                bus.audio_stats.emit({
                    "rms": rms,
                    "peak": peak,
                    "frames": _frames,
                    "samplerate": rate,
                    "elapsed": time.time() - _session_start,
                })


def loop():
    try:
        import soundcard as sc
    except ImportError:
        bus.audio_status.emit("❌ soundcard 未安装: pip install soundcard")
        return

    rate_candidates = [22050, 16000, 11025]

    while True:
        try:
            speaker, mics = _enumerate(sc)
            mic = _pick_loopback(speaker, mics)

            last_err = None
            for rate in rate_candidates:
                try:
                    bus.audio_status.emit(f"🎤 {mic.name} @ {rate}Hz")
                    if AUDIO_DEBUG:
                        print(f"[audio] 尝试录音 @ {rate}Hz")
                    _try_record(mic, rate)
                    last_err = None
                    break
                except Exception as e:
                    last_err = e
                    continue
            if last_err:
                raise last_err

        except Exception as e:
            bus.audio_status.emit(f"❌ {type(e).__name__}: {e}")
            print(f"[audio] error: {e}")

        time.sleep(AUDIO_RETRY_DELAY)