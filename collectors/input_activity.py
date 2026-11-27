# collectors/input_activity.py
# -*- coding: utf-8 -*-
"""键鼠活跃度（只读空闲秒数）→ scan_once()"""

import ctypes
import time
from ctypes import wintypes
from core.event_bus import bus


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def get_idle_seconds() -> int:
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return -1
    tick = ctypes.windll.kernel32.GetTickCount()
    return max(0, (tick - info.dwTime) // 1000)


def scan_once():
    try:
        bus.activity.emit(get_idle_seconds())
    except Exception:
        pass