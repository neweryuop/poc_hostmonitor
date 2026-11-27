# collectors/thermal.py
# -*- coding: utf-8 -*-
"""主板温度 → scan_once()

WMI 连接缓存复用。多数主板不支持，返回空是正常情况。
"""

import time
from core.event_bus import bus


_wmi_cached = None
_warned = False


def scan_once():
    global _wmi_cached, _warned

    items = []
    try:
        if _wmi_cached is None:
            import wmi
            _wmi_cached = wmi.WMI(namespace="root\\wmi")
        for z in _wmi_cached.MSAcpi_ThermalZoneTemperature():
            kelvin10 = z.CurrentTemperature
            celsius = kelvin10 / 10.0 - 273.15
            if -40 < celsius < 150:
                items.append({
                    "zone": z.InstanceName.split("\\")[-1] or "Zone",
                    "celsius": round(celsius, 1),
                })
        if items:
            bus.temp_stats.emit(items)
    except Exception as e:
        if not _warned:
            print(f"[thermal] 不可用（正常）: {e}")
            _warned = True