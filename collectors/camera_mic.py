# collectors/camera_mic.py
# -*- coding: utf-8 -*-
"""摄像头/麦克风占用检测 → scan_once()"""

import time
import winreg
from core.event_bus import bus


_BASE = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"


def _filetime_to_unix(ft: int) -> float:
    if not ft:
        return 0.0
    return (ft - 116444736000000000) / 10_000_000


def _scan_one(root, path: str) -> list:
    result = []
    try:
        key = winreg.OpenKey(root, path)
    except FileNotFoundError:
        return result
    with key:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(key, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(key, sub) as sk:
                    start = winreg.QueryValueEx(sk, "LastUsedTimeStart")[0]
                    stop = winreg.QueryValueEx(sk, "LastUsedTimeStop")[0]
                result.append({
                    "app": sub.replace("#", "\\"),
                    "using": (stop == 0),
                    "last_start": _filetime_to_unix(start),
                })
            except OSError:
                continue
    return result


def _scan_capability(kind: str) -> list:
    items = []
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        items.extend(_scan_one(root, f"{_BASE}\\{kind}"))
        items.extend(_scan_one(root, f"{_BASE}\\{kind}\\NonPackaged"))
    return items


def scan_once():
    try:
        bus.privacy.emit({
            "webcam": _scan_capability("webcam"),
            "microphone": _scan_capability("microphone"),
            "ts": time.time(),
        })
    except Exception as e:
        bus.alert.emit({
            "type": "privacy_scan_error",
            "severity": "warning",
            "reason": str(e),
            "ts": time.time(),
        })