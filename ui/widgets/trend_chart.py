# ui/widgets/trend_chart.py
# -*- coding: utf-8 -*-
"""资源历史趋势折线图（过去 10 分钟 CPU / MEM / DISK）

- 数据来源: collectors/history.py 的环形缓冲（600 点，1 秒 1 点）
- 刷新频率: 5fps（200ms），足够平滑且低开销
- 颜色随主题切换
- 无数据时显示"累积中…"
"""

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QPainterPath

from collectors.history import history
from core import theme as theme_mod


class TrendChart(QWidget):
    REFRESH_MS = 200        # 5fps

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(140)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(self.REFRESH_MS)

    # ---------- 暂停 / 恢复（窗口隐藏时调用） ----------
    def pause(self):
        self._timer.stop()

    def resume(self):
        if not self._timer.isActive():
            self._timer.start(self.REFRESH_MS)

    # ---------- 绘制 ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w, h = self.width(), self.height()
        t = theme_mod.current()

        # 背景
        p.fillRect(0, 0, w, h, QColor(0, 8, 16, 160))

        # 网格（横 4 条 + 纵 4 条）
        grid_color = QColor(t["primary"])
        grid_color.setAlpha(22)
        p.setPen(QPen(grid_color, 1))
        for i in (1, 2, 3):
            y = h * i / 4
            p.drawLine(0, int(y), w, int(y))
        for i in (1, 2, 3):
            x = w * i / 4
            p.drawLine(int(x), 0, int(x), h)

        # Y 轴刻度
        p.setPen(QColor(t["primary2"]))
        f = QFont("SimSun", 8)
        p.setFont(f)
        for pct, y_frac in ((100, 0.0), (75, 0.25), (50, 0.5), (25, 0.75), (0, 1.0)):
            y = int(h * y_frac)
            y = max(10, min(h - 2, y))
            p.drawText(4, y, f"{pct}")

        # 无数据
        if len(history.ts) < 2:
            p.setPen(QColor(t["primary"]))
            p.setFont(QFont("SimSun", 12))
            p.drawText(self.rect(), Qt.AlignCenter, "累积中…")
            return

        # ---------- 折线 ----------
        pad_l = 28
        pad_r = 8
        pad_t = 8
        pad_b = 8
        w_use = max(1, w - pad_l - pad_r)
        h_use = max(1, h - pad_t - pad_b)
        n = len(history.ts)

        def draw_series(values, color_hex):
            pen = QPen(QColor(color_hex))
            pen.setWidthF(1.4)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)

            path = QPainterPath()
            for i, v in enumerate(values):
                x = pad_l + w_use * i / (n - 1)
                vv = min(100.0, max(0.0, float(v)))
                y = pad_t + h_use * (1.0 - vv / 100.0)
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            p.drawPath(path)

        draw_series(history.cpu,  t["primary"])
        draw_series(history.mem,  t["primary2"])
        draw_series(history.disk, t["primary3"])

        # 图例
        f2 = QFont("SimSun", 9)
        p.setFont(f2)
        base_x = max(pad_l, w - 230)

        def legend(x, color, label):
            p.setPen(QColor(color))
            p.drawText(x, 16, label)

        legend(base_x,       t["primary"],  "CPU")
        legend(base_x + 50,  t["primary2"], "MEM")
        legend(base_x + 100, t["primary3"], "DISK")
        legend(base_x + 160, t["primary"],  "10min")