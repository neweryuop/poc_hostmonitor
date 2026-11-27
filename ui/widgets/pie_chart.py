# ui/widgets/pie_chart.py
# -*- coding: utf-8 -*-
"""环形饼图（QPropertyAnimation 丝滑增长）"""

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import (
    Qt, QRectF, QPropertyAnimation, QEasingCurve, Property
)
from PySide6.QtGui import QPainter, QColor, QPen, QFont


class RingChart(QWidget):
    def __init__(self, name: str, color: str = "#00D4FF", parent=None):
        super().__init__(parent)
        self.name = name
        self.color = QColor(color)
        self._value = 0.0
        self.setFixedSize(120, 120)

        # 动画：每次 set_target 时从当前值平滑过渡到目标值
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(600)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    # ---------- Property ----------
    def _get_value(self):
        return self._value

    def _set_value(self, v):
        self._value = max(0.0, min(100.0, float(v)))
        self.update()

    value = Property(float, _get_value, _set_value)

    # ---------- 接口 ----------
    def animate_to(self, v: float):
        """从当前值平滑动画到目标值"""
        v = max(0.0, min(100.0, float(v)))
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(v)
        self._anim.start()

    def set_value(self, v: float):
        """立即设置（不带动画），兼容旧接口"""
        self._set_value(v)

    # ---------- 绘制 ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w, h = self.width(), self.height()
        side = min(w, h)
        margin = 10.0
        rect = QRectF(
            (w - side) / 2.0 + margin,
            (h - side) / 2.0 + margin,
            side - margin * 2,
            side - margin * 2,
        )
        thickness = max(7.0, rect.width() * 0.10)

        # 背景环
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 212, 255, 28), thickness, Qt.SolidLine, Qt.FlatCap))
        p.drawEllipse(rect)

        # 进度弧
        span = int(360 * 16 * self._value / 100.0)
        if span > 0:
            p.setPen(QPen(self.color, thickness, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, -span)

        # 中心数值
        p.setPen(QColor("#00D4FF"))
        p.setFont(QFont("SimSun", 16, QFont.Bold))
        p.drawText(rect, Qt.AlignCenter, f"{self._value:.0f}")

        # 名称
        p.setPen(QColor(0, 212, 255, 200))
        p.setFont(QFont("SimSun", 10))
        p.drawText(rect.adjusted(0, 26, 0, 0), Qt.AlignCenter, self.name)