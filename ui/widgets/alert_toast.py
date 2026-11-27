# ui/widgets/alert_toast.py
# -*- coding: utf-8 -*-
"""顶部滑动式告警提示条（不依赖系统托盘气泡）"""

from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout
from PySide6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect,
)
from PySide6.QtGui import QColor
from core.alert_level import color_of


class AlertToast(QWidget):
    """在父窗口顶部出现的横条，2.5 秒后自动淡出"""

    SHOW_MS = 2500

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(44)
        self.hide()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        self.lbl = QLabel()
        self.lbl.setStyleSheet(
            "QLabel { background: transparent; font-size: 13px; font-weight: bold; }"
        )
        layout.addWidget(self.lbl)

        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def show_alert(self, alert: dict, message: str):
        color = color_of(alert)
        self.lbl.setText(f"⚠ {alert.get('type', 'alert')}：{message}")
        self.lbl.setStyleSheet(
            f"QLabel {{ background: transparent; color: {color}; "
            f"font-size: 13px; font-weight: bold; }}"
        )
        self.setStyleSheet(
            f"AlertToast {{ background-color: rgba(0, 0, 0, 200); "
            f"border: 1px solid {color}; border-radius: 8px; }}"
        )

        p = self.parent()
        w = p.width() - 40
        x = 20
        y_top = 60
        y_from = QRect(x, -44, w, 44)
        y_to   = QRect(x, y_top, w, 44)

        self.setGeometry(y_from)
        self.show()
        self.raise_()

        self._anim.stop()
        self._anim.setStartValue(y_from)
        self._anim.setEndValue(y_to)
        self._anim.start()

        QTimer.singleShot(self.SHOW_MS, self._fade_out)

    def _fade_out(self):
        p = self.parent()
        w = p.width() - 40
        x = 20
        self._anim.stop()
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(QRect(x, -44, w, 44))
        self._anim.finished.connect(self._after_hide)
        self._anim.start()

    def _after_hide(self):
        try:
            self._anim.finished.disconnect(self._after_hide)
        except Exception:
            pass
        self.hide()