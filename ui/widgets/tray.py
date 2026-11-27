# ui/widgets/tray.py
# -*- coding: utf-8 -*-
"""系统托盘 + 高危气泡告警

图标来源: core.icon.load_app_icon()（优先自定义 ico）
"""

from PySide6.QtWidgets import (
    QSystemTrayIcon, QMenu,
)
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt

from core.event_bus import bus
from core.icon import load_app_icon


class TrayIcon(QSystemTrayIcon):
    def __init__(self, dashboard):
        super().__init__(load_app_icon(), dashboard)
        self.dashboard = dashboard
        self.setToolTip("POC 主机安全监控")

        menu = QMenu()
        act_show = QAction("显示主窗口", menu)
        act_show.triggered.connect(self._show)
        menu.addAction(act_show)

        menu.addSeparator()

        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

        bus.alert_high.connect(self._on_high_alert)
        self.show()

    # ---------- 托盘交互 ----------
    def _show(self):
        self.dashboard.showNormal()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def _quit(self):
        self.hide()
        self.dashboard._quit_app()

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self._show()

    # ---------- 高危气泡 ----------
    def _on_high_alert(self, a: dict):
        msg = self.dashboard._fmt_alert(a) if hasattr(self.dashboard, "_fmt_alert") else ""
        self.showMessage(
            "⚠ 高危告警",
            f"{a.get('type', '')}\n{msg}",
            QSystemTrayIcon.Warning,
            5000,
        )