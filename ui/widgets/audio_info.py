# ui/widgets/audio_info.py
# -*- coding: utf-8 -*-
"""音频信息面板：RMS / PEAK / dBFS / 帧数 / 有声状态

替代原来的横条音量图，纯数字反馈，不占空间。
"""

import math
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel
from PySide6.QtCore import Qt


class AudioInfoPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(72)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            AudioInfoPanel {
                background-color: rgba(0, 8, 16, 150);
                border: 1px solid rgba(0, 212, 255, 80);
                border-radius: 8px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(14)

        self._cells = {}
        for key in ("RMS", "PEAK", "dBFS", "帧数"):
            cell, val_lbl = self._make_cell(key)
            layout.addWidget(cell, 1)
            self._cells[key] = val_lbl

        self.state = QLabel("● 等待信号")
        self.state.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 15px; font-weight: bold; "
            "background: transparent; }"
        )
        self.state.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.state, 1)

    def _make_cell(self, key):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        k = QLabel(key)
        k.setStyleSheet(
            "QLabel { color: #00E5FF; font-size: 11px; "
            "background: transparent; }"
        )
        k.setAlignment(Qt.AlignCenter)

        val = QLabel("--")
        val.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 18px; font-weight: bold; "
            "background: transparent; }"
        )
        val.setAlignment(Qt.AlignCenter)

        v.addWidget(k)
        v.addWidget(val)
        return w, val

    # ---------- 更新 ----------
    def update_stats(self, s: dict):
        rms = float(s.get("rms", 0.0))
        peak = float(s.get("peak", 0.0))
        frames = int(s.get("frames", 0))

        db = 20 * math.log10(rms + 1e-9)
        db_str = "-∞" if db < -90 else f"{db:.1f}"

        self._cells["RMS"].setText(f"{rms:.3f}")
        self._cells["PEAK"].setText(f"{peak:.3f}")
        self._cells["dBFS"].setText(db_str)
        self._cells["帧数"].setText(str(frames))

        if rms > 0.01:
            self.state.setText("● 有声")
            self.state.setStyleSheet(
                "QLabel { color: #00FF7F; font-size: 15px; font-weight: bold; "
                "background: transparent; }"
            )
        else:
            self.state.setText("○ 静音")
            self.state.setStyleSheet(
                "QLabel { color: #00D4FF; font-size: 15px; font-weight: bold; "
                "background: transparent; }"
            )