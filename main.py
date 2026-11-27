# main.py
# -*- coding: utf-8 -*-
"""POC 主机安全监控 —— 启动入口

启动顺序:
    1. QApplication 创建 + 全局图标
    2. 单实例检测
    3. 首启动引导页
    4. 规则接线
    5. 流式线程启动
    6. 统一调度器启动
    7. 主窗口 + 托盘
    8. --minimized 启动 → 1.5s 后隐藏到托盘
"""

import sys
import threading

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QTimer

# ---------- 核心 ----------
from core.event_bus import bus
from core.logger import logger
from core.scheduler import scheduler
from core.single_instance import SingleInstance
from core.icon import load_app_icon

# ---------- 规则 ----------
from rules.rules_engine import check_privacy, check_activity, check_registry
from rules import registry_watch, persistence

# ---------- 采集器 ----------
from collectors import (
    resources, camera_mic, input_activity,
    audio_meter,
    network, gpu, thermal,
    file_watch, clipboard_watch, usb_watch,
    self_monitor,
    proc_scan,
)
from collectors.history import history

# ---------- UI ----------
from ui.dashboard import Dashboard
from ui.widgets.tray import TrayIcon
from ui.widgets.onboarding import OnboardingDialog, needs_onboarding


# ==================== 规则接线 ====================
def _on_privacy(payload):
    for a in check_privacy(payload):
        bus.alert.emit(a)


def _on_activity(idle_seconds):
    for a in check_activity(idle_seconds):
        bus.alert.emit(a)


def _on_alert(alert):
    if alert.get("type") == "registry_change":
        for extra in check_registry(alert):
            bus.alert.emit(extra)
    logger.log(alert)


def _wire_rules():
    bus.privacy.connect(_on_privacy)
    bus.activity.connect(_on_activity)
    bus.alert.connect(_on_alert)
    bus.metrics.connect(history.push)


# ==================== 流式线程 ====================
STREAM_THREADS = [
    ("audio_meter",     audio_meter.loop),
    ("file_watch",      file_watch.loop),
    ("registry_watch",  registry_watch.loop),
]


def start_streams():
    for name, fn in STREAM_THREADS:
        threading.Thread(target=fn, name=name, daemon=True).start()
        print(f"[main] 流式线程启动: {name}")


# ==================== 调度器注册 ====================
def register_periodic():
    scheduler.register("resources",    resources.scan_once,       1.0,  essential=True)
    scheduler.register("input",        input_activity.scan_once,  1.0,  essential=True)
    scheduler.register("proc_scan",    proc_scan.scan_once,       30.0)
    scheduler.register("network",      network.scan_once,         10.0)
    scheduler.register("camera_mic",   camera_mic.scan_once,      5.0)
    scheduler.register("gpu",          gpu.scan_once,             5.0)
    scheduler.register("thermal",      thermal.scan_once,         15.0)
    scheduler.register("usb",          usb_watch.scan_once,       10.0)
    scheduler.register("clipboard",    clipboard_watch.scan_once, 2.0)
    scheduler.register("persistence",  persistence.scan_once,     300.0)
    scheduler.register("self",         self_monitor.scan_once,    15.0)


# ==================== 首启动引导 ====================
def run_onboarding_if_needed() -> bool:
    if not needs_onboarding():
        return True

    print("[main] 显示首启动引导页")
    dlg = OnboardingDialog()
    result = dlg.exec()

    if result == OnboardingDialog.Accepted:
        print("[main] 用户已同意隐私声明")
        return True

    print("[main] 用户拒绝隐私声明")
    return False


# ==================== 主流程 ====================
def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # ★ 全局图标（所有窗口默认使用）
    app.setWindowIcon(load_app_icon())

    # ---------- 1. 单实例 ----------
    single = SingleInstance()
    if not single.try_lock():
        print("[main] 已有实例在运行，已唤起旧窗口")
        return

    # ---------- 2. 首启动引导 ----------
    if not run_onboarding_if_needed():
        print("[main] 未同意隐私声明，退出")
        return

    # ---------- 3. 规则 + 采集 ----------
    _wire_rules()
    start_streams()
    register_periodic()
    scheduler.start()
    print("[main] 启动完成")

    # ---------- 4. 主窗口 ----------
    w = Dashboard()
    single.activated.connect(lambda: (
        w.showNormal(), w.raise_(), w.activateWindow()
    ))
    w.show()

    # ---------- 5. 托盘 ----------
    tray = TrayIcon(w)
    w._tray = tray

    # ---------- 6. --minimized 启动进托盘 ----------
    if "--minimized" in sys.argv:
        QTimer.singleShot(1500, w.hide)
        print("[main] --minimized 启动，1.5s 后隐藏到托盘")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()