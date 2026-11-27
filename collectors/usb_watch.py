# collectors/usb_watch.py
# -*- coding: utf-8 -*-
"""USB 设备监控 → scan_once()，WMI 单例复用"""

import time
import threading
from core.event_bus import bus


_wmi = None
_wmi_lock = threading.Lock()
_prev = None


def _get_wmi():
    global _wmi
    with _wmi_lock:
        if _wmi is not None:
            return _wmi
        try:
            import wmi
            _wmi = wmi.WMI()
        except Exception:
            _wmi = None
    return _wmi


def _snapshot():
    c = _get_wmi()
    if c is None:
        return {}
    items = {}
    try:
        for d in c.Win32_DiskDrive():
            if d.InterfaceType and "USB" in d.InterfaceType:
                did = d.PNPDeviceID or d.DeviceID or d.Model
                if did:
                    items[did] = {
                        "name": d.Model or "USB 存储",
                        "type": "storage",
                        "size": int(d.Size) if d.Size else 0,
                    }
    except Exception:
        pass
    try:
        for u in c.Win32_USBHub():
            did = u.PNPDeviceID or u.DeviceID
            if did and did not in items:
                items[did] = {
                    "name": u.Name or "USB 设备",
                    "type": "hub", "size": 0,
                }
    except Exception:
        pass
    return items


def scan_once():
    global _prev

    cur = _snapshot()
    if _prev is None:
        _prev = cur
        return

    added = set(cur) - set(_prev)
    removed = set(_prev) - set(cur)

    for did in added:
        info = cur[did]
        if info["type"] == "storage":
            bus.alert.emit({
                "type": "usb_storage_inserted",
                "severity": "warning",
                "name": info["name"],
                "size_gb": round(info["size"] / 1024**3, 1) if info["size"] else 0,
                "reason": f"USB 存储插入: {info['name']}",
                "ts": time.time(),
            })

    for did in removed:
        info = _prev[did]
        if info["type"] == "storage":
            bus.alert.emit({
                "type": "usb_storage_removed",
                "severity": "info",
                "name": info["name"],
                "reason": f"USB 存储拔出: {info['name']}",
                "ts": time.time(),
            })

    _prev = cur