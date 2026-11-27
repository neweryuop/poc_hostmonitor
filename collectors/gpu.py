# collectors/gpu.py
# -*- coding: utf-8 -*-
"""GPU 利用率 + 显存 + 温度 → scan_once()

pynvml 在模块导入时初始化一次，避免每次 scan 都建连。
"""

import time
from core.event_bus import bus


# ---------- 模块级初始化 ----------
_nvml = None
try:
    import pynvml as _nvml_mod
    _nvml_mod.nvmlInit()
    _nvml = _nvml_mod
    print("[gpu] pynvml 初始化成功")
except Exception:
    _nvml = None
    print("[gpu] pynvml 不可用，降级为 WMI")


def _read_nvidia():
    items = []
    if _nvml is None:
        return items
    try:
        count = _nvml.nvmlDeviceGetCount()
    except Exception:
        return items

    for i in range(count):
        try:
            h = _nvml.nvmlDeviceGetHandleByIndex(i)
            name = _nvml.nvmlDeviceGetName(h)
            if isinstance(name, bytes):
                name = name.decode(errors="ignore")

            try:
                util = _nvml.nvmlDeviceGetUtilizationRates(h)
                util_pct = util.gpu
            except Exception:
                util_pct = 0

            try:
                mem = _nvml.nvmlDeviceGetMemoryInfo(h)
                mem_used = mem.used / 1024**2
                mem_total = mem.total / 1024**2
            except Exception:
                mem_used = mem_total = 0

            try:
                temp = _nvml.nvmlDeviceGetTemperature(h, _nvml.NVML_TEMPERATURE_GPU)
            except Exception:
                temp = -1

            items.append({
                "name": name,
                "util": util_pct,
                "mem_used": mem_used,
                "mem_total": mem_total,
                "temp": temp,
            })
        except Exception:
            continue
    return items


_wmi_cached = None


def _read_wmi_only():
    global _wmi_cached
    items = []
    try:
        if _wmi_cached is None:
            import wmi
            _wmi_cached = wmi.WMI()
        for g in _wmi_cached.Win32_VideoController():
            ram = int(g.AdapterRAM) / 1024**2 if g.AdapterRAM else 0
            items.append({
                "name": g.Name,
                "util": -1,
                "mem_used": 0,
                "mem_total": ram,
                "temp": -1,
            })
    except Exception:
        pass
    return items


def scan_once():
    try:
        if _nvml is not None:
            stats = _read_nvidia()
            if not stats:
                stats = _read_wmi_only()
        else:
            stats = _read_wmi_only()

        if stats:
            bus.gpu_stats.emit(stats)
    except Exception as e:
        print(f"[gpu] error: {e}")