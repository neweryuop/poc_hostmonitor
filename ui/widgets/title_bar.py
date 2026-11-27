# ui/widgets/title_bar.py
# -*- coding: utf-8 -*-
"""自定义标题栏：最小化 / 最大化 / 还原 / 关闭 + 主题切换

- IconButton 全部用 QPainter 自绘，无外部图标资源
- "theme" 类型绘制三个彩色圆点，代表三套主题
- 标题文字颜色可随主题切换（通过 set_accent）
- 拖动标题栏使用 Qt 6 的 QWindow.startSystemMove()，自动处理吸附/多屏
"""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt, Signal, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen


class IconButton(QPushButton):
    """圆角小图标按钮，kind 决定绘制什么"""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind                       # 'close' | 'min' | 'max' | 'restore' | 'theme'
        self._accent = QColor(0, 212, 255)     # 可随主题变
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.setFocusPolicy(Qt.NoFocus)
        self._hover = False

    # ---------- 主题 ----------
    def set_accent(self, color: str):
        self._accent = QColor(color)
        self.update()

    # ---------- 悬浮效果 ----------
    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # 悬浮圆角背景
        if self._hover:
            if self.kind == "close":
                bg = QColor(232, 17, 35, 235)
            else:
                bg = QColor(self._accent)
                bg.setAlpha(60)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(self.rect(), 10, 10)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        d = 5.5

        # 线条图标
        if self.kind in ("close", "min", "max", "restore"):
            p.setPen(QPen(self._accent, 1.8, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)

            if self.kind == "close":
                p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
                p.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))
            elif self.kind == "min":
                p.drawLine(QPointF(cx - d, cy), QPointF(cx + d, cy))
            elif self.kind == "max":
                p.drawRect(QRectF(cx - d, cy - d, d * 2, d * 2))
            elif self.kind == "restore":
                p.drawRect(QRectF(cx - d + 2, cy - d - 2, d * 2 - 2, d * 2 - 2))
                p.drawRect(QRectF(cx - d - 2, cy - d + 2, d * 2 - 2, d * 2 - 2))

        # 三彩圆点（主题切换）
        elif self.kind == "theme":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 212, 255, 230))
            p.drawEllipse(QPointF(cx - 3.5, cy - 2.0), 3.2, 3.2)
            p.setBrush(QColor(57, 255, 20, 230))
            p.drawEllipse(QPointF(cx + 3.5, cy - 2.0), 3.2, 3.2)
            p.setBrush(QColor(199, 125, 255, 230))
            p.drawEllipse(QPointF(cx, cy + 3.5), 3.2, 3.2)


class TitleBar(QWidget):
    minimize_clicked = Signal()
    maximize_clicked = Signal()
    close_clicked    = Signal()
    theme_clicked    = Signal()

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(50)
        self.setAttribute(Qt.WA_TranslucentBackground)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 12, 0)
        layout.setSpacing(2)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("""
            QLabel {
                color: #00D4FF;
                font-family: "SimSun", "宋体";
                font-size: 15px;
                font-weight: bold;
                background: transparent;
            }
        """)
        layout.addWidget(self.title_label)
        layout.addStretch(1)

        self.btn_theme = IconButton("theme")
        self.btn_theme.setToolTip("切换主题")
        self.btn_min   = IconButton("min")
        self.btn_min.setToolTip("最小化")
        self.btn_max   = IconButton("max")
        self.btn_max.setToolTip("最大化")
        self.btn_close = IconButton("close")
        self.btn_close.setToolTip("关闭")

        for b in (self.btn_theme, self.btn_min, self.btn_max, self.btn_close):
            layout.addWidget(b)

        self.btn_theme.clicked.connect(self.theme_clicked)
        self.btn_min.clicked.connect(self.minimize_clicked)
        self.btn_max.clicked.connect(self.maximize_clicked)
        self.btn_close.clicked.connect(self.close_clicked)

    # ---------- 外部接口 ----------
    def set_title(self, text: str):
        self.title_label.setText(text)

    def set_maximized(self, is_max: bool):
        self.btn_max.kind = "restore" if is_max else "max"
        self.btn_max.update()

    def set_accent(self, color: str):
        """主题切换时更新所有图标 + 标题文字颜色"""
        self.title_label.setStyleSheet(f"""
            QLabel {{
                color: {color};
                font-family: "SimSun", "宋体";
                font-size: 15px;
                font-weight: bold;
                background: transparent;
            }}
        """)
        for b in (self.btn_min, self.btn_max, self.btn_close):
            b.set_accent(color)

    # ---------- 拖动 ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            wh = self.window().windowHandle()
            if wh is not None:
                wh.startSystemMove()