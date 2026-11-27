# core/icon.py
# -*- coding: utf-8 -*-
"""统一图标加载器

优先级:
    1. assets/icon.ico（用户自定义）
    2. 程序化绘制的蓝色盾牌（兜底，保证功能）

用法:
    from core.icon import load_app_icon
    app.setWindowIcon(load_app_icon())
    self.setWindowIcon(load_app_icon())
    tray = QSystemTrayIcon(load_app_icon(), self)
"""

import os
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PySide6.QtCore import Qt, QSize

from core.config import ICON_PATH


# 缓存，避免重复加载
_cached_icon = None
_cached_path = None


def _make_fallback_icon() -> QIcon:
    """程序化绘制兜底图标（蓝底 P）"""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 212, 255))
        radius = max(2, size // 6)
        margin = max(1, size // 16)
        p.drawRoundedRect(
            margin, margin,
            size - 2 * margin, size - 2 * margin,
            radius, radius,
        )
        f = QFont("SimSun", max(6, size // 2), QFont.Bold)
        p.setFont(f)
        p.setPen(QColor(0, 0, 0))
        p.drawText(pm.rect(), Qt.AlignCenter, "P")
        p.end()
        icon.addPixmap(pm)
    return icon


def load_app_icon(force_reload: bool = False) -> QIcon:
    """加载应用图标

    - 优先从 ICON_PATH 加载 .ico
    - 找不到或加载失败 → 返回程序化绘制的兜底图标
    - 结果缓存，后续调用直接返回同一对象
    """
    global _cached_icon, _cached_path

    if _cached_icon is not None and not force_reload and _cached_path == ICON_PATH:
        return _cached_icon

    # 尝试加载自定义 ico
    if ICON_PATH and os.path.exists(ICON_PATH):
        try:
            icon = QIcon(ICON_PATH)
            if not icon.isNull() and not icon.availableSizes() == []:
                print(f"[icon] 已加载自定义图标: {ICON_PATH}")
                _cached_icon = icon
                _cached_path = ICON_PATH
                return icon
            else:
                print(f"[icon] ico 加载失败或为空: {ICON_PATH}")
        except Exception as e:
            print(f"[icon] 加载 ico 异常: {e}")
    else:
        print(f"[icon] 未找到 ico 文件: {ICON_PATH}，使用兜底图标")

    # 兜底
    icon = _make_fallback_icon()
    _cached_icon = icon
    _cached_path = ICON_PATH
    return icon


def load_pixmap(size: int) -> QPixmap:
    """获取指定尺寸的 QPixmap（用于需要 QPixmap 的场景）"""
    icon = load_app_icon()
    pm = icon.pixmap(QSize(size, size))
    if pm.isNull():
        pm = _make_fallback_icon().pixmap(QSize(size, size))
    return pm