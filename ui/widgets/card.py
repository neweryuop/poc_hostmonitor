# ui/widgets/card.py
# -*- coding: utf-8 -*-
"""圆角卡片（QFrame + QSS）

关键: 使用 QFrame + WA_StyledBackground + QSS 绘制背景，
     圆角由 Qt 样式引擎统一裁剪，子控件不会溢出到圆角外，
     彻底解决"手绘圆角 + 子控件白角"问题。
"""

from PySide6.QtWidgets import QFrame, QVBoxLayout, QLabel
from PySide6.QtCore import Qt


class Card(QFrame):
    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFrameShape(QFrame.NoFrame)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(6)

        if title:
            lbl = QLabel(title)
            lbl.setObjectName("CardTitle")
            outer.addWidget(lbl)

        self._content = QVBoxLayout()
        self._content.setContentsMargins(0, 0, 0, 0)
        self._content.setSpacing(6)
        outer.addLayout(self._content, 1)

    def addWidget(self, w, stretch=0):
        self._content.addWidget(w, stretch)

    def addLayout(self, l, stretch=0):
        self._content.addLayout(l, stretch)