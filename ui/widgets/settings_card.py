# ui/widgets/settings_card.py
# -*- coding: utf-8 -*-
"""设置卡片

包含:
    - 开机自启开关（写 HKCU\\...\\Run）
    - 毛玻璃开关（切换亚克力效果）
    - 校验日志链（链式哈希完整性检查）
    - 打开配置目录
    - 重新查看隐私声明
"""

import os
import subprocess
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QCheckBox,
)
from PySide6.QtCore import Qt

from core import autostart
from core.config import CONFIG_DIR
from core.config_store import store
from core.logger import logger


class SettingsCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            SettingsCard {
                background-color: rgba(2, 8, 16, 140);
                border: 1px solid rgba(0, 212, 255, 90);
                border-radius: 14px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        title = QLabel("◆ 设置")
        title.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 13px; "
            "font-weight: bold; background: transparent; }")
        layout.addWidget(title)

        layout.addSpacing(8)

        # 开机自启
        self.cb_autostart = QCheckBox("开机自启")
        self.cb_autostart.setChecked(autostart.is_enabled())
        self.cb_autostart.stateChanged.connect(self._on_autostart_changed)
        layout.addWidget(self.cb_autostart)

        # ★ 毛玻璃开关
        self.cb_acrylic = QCheckBox("毛玻璃")
        self.cb_acrylic.setToolTip("关闭可提升拖动流畅度，但失去模糊背景")
        self.cb_acrylic.setChecked(store.get("acrylic_enabled", True))
        self.cb_acrylic.stateChanged.connect(self._on_acrylic_changed)
        layout.addWidget(self.cb_acrylic)

        layout.addSpacing(8)

        # 按钮组
        self.btn_verify = QPushButton("校验日志链")
        self.btn_verify.clicked.connect(self._on_verify)
        layout.addWidget(self.btn_verify)

        self.btn_cfgdir = QPushButton("打开配置目录")
        self.btn_cfgdir.clicked.connect(self._on_open_cfg)
        layout.addWidget(self.btn_cfgdir)

        self.btn_privacy = QPushButton("隐私声明")
        self.btn_privacy.clicked.connect(self._on_privacy)
        layout.addWidget(self.btn_privacy)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 12px; "
            "background: transparent; }")
        layout.addWidget(self.lbl_status, 1)

    # ---------- 槽 ----------
    def _on_autostart_changed(self, state):
        on = bool(state)
        ok = autostart.set_enabled(on)
        self.lbl_status.setText(
            f"开机自启已{'开启' if on else '关闭'}" if ok else "操作失败")

    def _on_acrylic_changed(self, state):
        on = bool(state)
        store.set("acrylic_enabled", on)
        store.save()

        # 通知主窗口应用开关
        w = self.window()
        if hasattr(w, "_apply_acrylic_setting"):
            w._apply_acrylic_setting(on)

        self.lbl_status.setText(
            f"毛玻璃已{'开启' if on else '关闭'}"
            f"（{'拖动可能卡顿' if on else '拖动流畅'}）"
        )
        self.lbl_status.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 12px; "
            "background: transparent; }")

    def _on_verify(self):
        ok, broken_id = logger.verify_chain()
        if ok:
            self.lbl_status.setText("✓ 日志链完整，无篡改")
            self.lbl_status.setStyleSheet(
                "QLabel { color: #00FF7F; font-size: 12px; "
                "background: transparent; }")
        else:
            self.lbl_status.setText(f"✗ 日志被篡改，首个异常 id={broken_id}")
            self.lbl_status.setStyleSheet(
                "QLabel { color: #FF5252; font-size: 12px; "
                "background: transparent; }")

    def _on_open_cfg(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            subprocess.Popen(f'explorer "{CONFIG_DIR}"')
        except Exception as e:
            self.lbl_status.setText(f"打开失败: {e}")

    def _on_privacy(self):
        try:
            from ui.widgets.onboarding import OnboardingDialog
            OnboardingDialog(self).exec()
        except Exception as e:
            self.lbl_status.setText(f"打开失败: {e}")