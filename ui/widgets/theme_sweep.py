# ui/widgets/theme_sweep.py
# -*- coding: utf-8 -*-
"""主题切换斜向擦除动画

原理:
    1. 调用方先 self.grab() 截取旧界面
    2. 立即切换 QSS 到新主题（底层已经是新界面）
    3. 本控件显示旧界面截图，用斜向渐变"擦除"
    4. 视觉: 旧界面被从左上到右下斜着吹散，露出新界面

效果可选方向:
    默认: 左上 → 右下（0,0 → w,h）
    右上 → 左下: (w,0 → 0,h)
    水平: (0,h/2 → w,h/2)
    垂直: (w/2,0 → w/2,h)
"""

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QLinearGradient, QColor, QPixmap


class ThemeSweep(QWidget):
    DEFAULT_DURATION_MS = 900

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._pixmap = None
        self._progress = 0.0

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(self.DEFAULT_DURATION_MS)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)
        self._anim.valueChanged.connect(self._on_tick)
        self._anim.finished.connect(self._on_finished)

        self.hide()

    # ---------- 外部接口 ----------
    def start(self, pixmap: QPixmap, duration_ms: int = None):
        """pixmap: 旧界面截图（self.grab() 返回）"""
        self._pixmap = pixmap
        self._progress = 0.0
        self.setGeometry(self.parent().rect())
        self.show()
        self.raise_()

        if duration_ms is not None:
            self._anim.setDuration(duration_ms)
        else:
            self._anim.setDuration(self.DEFAULT_DURATION_MS)

        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def stop(self):
        self._anim.stop()
        self._pixmap = None
        self.hide()

    # ---------- 内部 ----------
    def _on_tick(self, v):
        self._progress = float(v)
        self.update()

    def _on_finished(self):
        self._pixmap = None
        self.hide()

    # ---------- 绘制 ----------
    def paintEvent(self, e):
        if self._pixmap is None:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        w, h = self.width(), self.height()
        t = self._progress

        # 1. 绘制旧界面截图
        p.drawPixmap(0, 0, self._pixmap)

        # 2. 斜向渐变遮罩（从左上角起擦除）
        #    alpha=255: 保留截图（旧界面）
        #    alpha=0:   擦除截图（露出新界面）
        #    想换方向只要改 QLinearGradient 起止点
        grad = QLinearGradient(0, 0, w, h)   # 左上 → 右下

        edge = -0.2 + t * 1.4   # -0.2 ~ 1.2
        band = 0.15              # 过渡带宽度（越大越柔和）

        def mask_color(alpha):
            return QColor(0, 0, 0, int(alpha))

        if edge <= 0:
            # 还没开始：全保留旧界面
            grad.setColorAt(0.0, mask_color(255))
            grad.setColorAt(1.0, mask_color(255))
        elif edge >= 1:
            # 已完成：全擦除
            grad.setColorAt(0.0, mask_color(0))
            grad.setColorAt(1.0, mask_color(0))
        else:
            lo = max(0.0, min(1.0, edge - band))
            hi = max(0.0, min(1.0, edge + band))
            stops = [
                (0.0, 0),
                (lo,  0),
                (hi,  255),
                (1.0, 255),
            ]
            for pos, alpha in stops:
                if 0.0 <= pos <= 1.0:
                    grad.setColorAt(pos, mask_color(alpha))

        # 3. DestinationIn 把遮罩应用到截图上
        #    目标(截图) × 源(grad)的 alpha
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.fillRect(0, 0, w, h, grad)