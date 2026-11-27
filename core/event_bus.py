# core/event_bus.py
# -*- coding: utf-8 -*-
"""跨线程事件总线

所有采集器 → bus.xxx.emit(...)
所有 UI 组件 → bus.xxx.connect(...)
Qt Signal 自动跨线程投递，不需要手动加锁。

信号清单:
    --- 资源 ---
    metrics         {cpu, mem, disk, net_sent_kb, net_recv_kb, ts}
    metrics_self    {cpu, mem_mb, threads, db_mb}        自监控

    --- 隐私 / 活跃度 ---
    privacy         {webcam: [...], microphone: [...], ts}
    activity        int 空闲秒数

    --- 音频 ---
    audio_level     float 0~1 音量
    audio_spectrum  list[float] FFT 频谱
    audio_waveform  list[float] 时域波形
    audio_stats     {rms, peak, frames, samplerate, elapsed}
    audio_status    str 状态文字

    --- GPU / 温度 / 网络 ---
    gpu_stats       [{name, util, mem_used, mem_total, temp}]
    temp_stats      [{zone, celsius}]
    net_snapshot    {listening: [...], established: [...], topn: [...]}

    --- 告警 ---
    alert           全部告警
    alert_high      仅 critical 级（用于气泡 / 声音）
"""

from PySide6.QtCore import QObject, Signal


class EventBus(QObject):
    # ---------- 资源 ----------
    metrics        = Signal(dict)
    metrics_self   = Signal(dict)

    # ---------- 隐私 / 活跃度 ----------
    privacy        = Signal(dict)
    activity       = Signal(int)

    # ---------- 音频 ----------
    audio_level    = Signal(float)
    audio_spectrum = Signal(list)
    audio_waveform = Signal(list)
    audio_stats    = Signal(dict)
    audio_status   = Signal(str)

    # ---------- GPU / 温度 / 网络 ----------
    gpu_stats      = Signal(list)
    temp_stats     = Signal(list)
    net_snapshot   = Signal(dict)

    # ---------- 告警 ----------
    alert          = Signal(dict)
    alert_high     = Signal(dict)


# 全局单例
bus = EventBus()