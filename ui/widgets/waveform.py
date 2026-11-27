# ui/widgets/waveform.py
# -*- coding: utf-8 -*-
"""原地起伏波形（不滚动）

关键设计:
    - 横向固定 N 点，不左右滚动，整条曲线"活"在原地
    - 每次收到新音频 → 计算 target 曲线
    - 30fps 定时器让 curve 缓慢 lerp 追赶 target
    - 视觉效果: 一条连续的波在缓慢地上下变形，像水波/心电
    - 增益慢速 EMA，防止振幅突然满屏或塌陷
"""

import time
import numpy as np
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QPainterPath
from PySide6.QtCore import Qt, QTimer


class Waveform(QWidget):
    N = 240                    # 横向点数（固定）
    TICK_MS = 33              # 30fps 重绘
    LERP = 0.10                # 平滑追踪系数（越小越慢）
    TARGET_MIN_INTERVAL = 0.12 # target 更新最小间隔（约 8Hz）
    GAIN_MAX = 20.0
    GAIN_SMOOTH = 0.90

    def pause(self):
        self._timer.stop()

    def resume(self):
        if not self._timer.isActive():
            self._timer.start(self.TICK_MS)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.curve = np.zeros(self.N, dtype=np.float32)
        self.target = np.zeros(self.N, dtype=np.float32)
        self.has_signal = False
        self.gain = 1.0
        self._last_target_ts = 0.0
        self.setMinimumHeight(180)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(self.TICK_MS)

    # ---------- 接收音频 ----------
    def set_waveform(self, data):
        now = time.time()
        if now - self._last_target_ts < self.TARGET_MIN_INTERVAL:
            return
        self._last_target_ts = now

        n = len(data)
        if n < 8:
            return

        arr = np.asarray(data, dtype=np.float32)

        # 去 DC
        arr = arr - arr.mean()

        # 3 点移动平均平滑
        if n > 5:
            kernel = np.ones(3, dtype=np.float32) / 3.0
            arr = np.convolve(arr, kernel, mode="same")

        # 重采样到 N
        target = np.interp(
            np.linspace(0, n - 1, self.N),
            np.arange(n),
            arr,
        ).astype(np.float32)

        # 慢速增益
        peak = float(np.max(np.abs(target))) or 1e-6
        want_gain = 0.85 / peak
        if want_gain > self.GAIN_MAX:
            want_gain = self.GAIN_MAX
        self.gain = self.gain * self.GAIN_SMOOTH + want_gain * (1 - self.GAIN_SMOOTH)

        self.target = np.clip(target * self.gain, -1.0, 1.0)

        if np.any(np.abs(self.target) > 0.05):
            self.has_signal = True

    # ---------- 每帧平滑追踪 ----------
    def _tick(self):
        delta = self.target - self.curve
        if np.any(np.abs(delta) > 1e-4):
            self.curve += delta * self.LERP
            self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        p.fillRect(0, 0, w, h, QColor(0, 8, 16, 160))

        # 网格
        p.setPen(QPen(QColor(0, 212, 255, 22), 1))
        for i in (1, 2, 3):
            p.drawLine(0, int(h * i / 4), w, int(h * i / 4))

        mid_y = h / 2.0
        p.setPen(QPen(QColor(0, 212, 255, 70), 1, Qt.DashLine))
        p.drawLine(0, int(mid_y), w, int(mid_y))

        if not self.has_signal:
            p.setPen(QColor(0, 212, 255, 180))
            p.setFont(QFont("SimSun", 14))
            p.drawText(self.rect(), Qt.AlignCenter, "无音频波形")
            return

        pad = 10
        usable_h = h - pad * 2
        step_x = w / (self.N - 1)

        path = QPainterPath()
        for i in range(self.N):
            x = i * step_x
            y = mid_y - float(self.curve[i]) * usable_h / 2
            y = max(pad, min(h - pad, y))
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        # 发光层（宽且淡）
        p.setPen(QPen(QColor(0, 212, 255, 50), 5,
                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        # 主体
        p.setPen(QPen(QColor(0, 212, 255), 1.6,
                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

        # 角标
        p.setPen(QColor(0, 212, 255, 200))
        p.setFont(QFont("SimSun", 10))
        p.drawText(8, 16, f"增益 x{self.gain:.1f}")