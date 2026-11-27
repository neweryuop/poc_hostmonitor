# ui/widgets/typing_info.py
# -*- coding: utf-8 -*-
"""逐行打字机信息面板（带空数据兜底）"""

from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout
from PySide6.QtCore import Qt, QTimer


class TypingInfo(QWidget):
    DOT_INTERVAL_MS = 500
    MAX_DOTS        = 3
    LINE_DELAY_MS   = 400

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lbl = QLabel()
        self.lbl.setTextFormat(Qt.RichText)
        self.lbl.setWordWrap(True)
        self.lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.lbl.setStyleSheet(
            "QLabel { color: #00D4FF; padding: 4px; "
            "font-size: 13px; line-height: 180%; background: transparent; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.lbl)
        layout.addStretch(1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_tick)

        self.items = []
        self.idx = -1
        self.dots = 0
        self.finished_html = []

    # ---------- 外部接口 ----------
    def set_items(self, items):
        print(f"[typing] set_items 收到 {len(items) if items else 0} 条")
        self.timer.stop()
        self.items = list(items) if items else []
        self.finished_html = []
        self.idx = -1
        self.dots = 0

        if not self.items:
            self.lbl.setText(
                "<span style='color:#00E5FF;'>（未采集到数据）</span>"
            )
            return

        self.lbl.setText("")
        self._next_line()

    # ---------- 状态机 ----------
    def _next_line(self):
        self.idx += 1
        if self.idx >= len(self.items):
            print(f"[typing] 全部 {len(self.items)} 行打完")
            return
        self.dots = 0
        self._refresh()
        self.timer.start(self.DOT_INTERVAL_MS)

    def _on_tick(self):
        self.dots += 1
        if self.dots > self.MAX_DOTS:
            self.timer.stop()
            k, v = self.items[self.idx]
            self.finished_html.append(self._fmt(k, v, final=True))
            QTimer.singleShot(self.LINE_DELAY_MS, self._next_line)
        else:
            self._refresh()

    def _refresh(self):
        if self.idx < 0 or self.idx >= len(self.items):
            return
        k, v = self.items[self.idx]
        current = self._fmt(k, v, dots=self.dots, final=False)
        html = "<br>".join(self.finished_html + [current])
        self.lbl.setText(html)

    @staticmethod
    def _fmt(key, val, dots=0, final=False):
        dot_str = "." * dots if not final else ""
        return (
            f"<b style='color:#00E5FF;'>{key}</b>"
            f"&nbsp;&nbsp;{val}"
            f"<span style='color:#00E5FF;'>{dot_str}</span>"
        )