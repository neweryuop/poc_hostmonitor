# collectors/resources.py
# -*- coding: utf-8 -*-
"""资源利用率采集 → scan_once()，由调度器调用"""

import os
import time
import psutil
from core.event_bus import bus


_root_path = os.path.abspath(os.sep)
_net_prev = None
_warmed = False


def scan_once():
    global _net_prev, _warmed

    try:
        if not _warmed:
            psutil.cpu_percent(interval=0.1)
            _warmed = True

        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()

        try:
            disk = psutil.disk_usage(_root_path)
            disk_percent = disk.percent
        except Exception:
            disk_percent = 0.0

        net_now = psutil.net_io_counters()
        if _net_prev is None:
            _net_prev = net_now
            sent_kb = recv_kb = 0.0
        else:
            sent_kb = max(0.0, (net_now.bytes_sent - _net_prev.bytes_sent) / 1024)
            recv_kb = max(0.0, (net_now.bytes_recv - _net_prev.bytes_recv) / 1024)
            _net_prev = net_now

        bus.metrics.emit({
            "cpu": float(cpu),
            "mem": float(mem.percent),
            "disk": float(disk_percent),
            "net_sent_kb": sent_kb,
            "net_recv_kb": recv_kb,
            "ts": time.time(),
        })
    except Exception as e:
        bus.alert.emit({
            "type": "resource_error",
            "severity": "warning",
            "reason": str(e),
            "ts": time.time(),
        })