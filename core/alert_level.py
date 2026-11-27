# core/alert_level.py
# -*- coding: utf-8 -*-
"""告警分级：颜色 + 声音"""

import sys
import time

# 三级定义
LEVELS = {
    "info":     {"color": "#00D4FF", "sound": False},
    "warning":  {"color": "#FFB300", "sound": False},
    "critical": {"color": "#FF5252", "sound": True },
}


def level_of(alert: dict) -> str:
    return alert.get("severity", "info")


def color_of(alert: dict) -> str:
    return LEVELS.get(level_of(alert), LEVELS["info"])["color"]


_last_beep = 0.0


def beep_if_critical(alert: dict):
    """critical 时响一声（3 秒内不重复响，避免刷屏）"""
    global _last_beep
    if not LEVELS.get(level_of(alert), {}).get("sound"):
        return
    now = time.time()
    if now - _last_beep < 3.0:
        return
    _last_beep = now
    try:
        if sys.platform.startswith("win"):
            import winsound
            winsound.Beep(1200, 220)
            winsound.Beep(900, 180)
    except Exception:
        pass