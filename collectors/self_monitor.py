# collectors/self_monitor.py
# -*- coding: utf-8 -*-
"""工具自身性能监控 → scan_once()

进程对象在模块级初始化一次，cpu_percent 预热也做一次。
"""

import os
import time
import psutil
from core.event_bus import bus
from core.config import LOG_DB_PATH


CPU_WARN = 30.0
MEM_WARN_MB = 300.0


_me = None
if _me is None:
    try:
        _me = psutil.Process(os.getpid())
        _me.cpu_percent(None)   # 预热
    except Exception:
        _me = None


def scan_once():
    if _me is None:
        return
    try:
        cpu = _me.cpu_percent(None)
        mem_mb = _me.memory_info().rss / 1024**2
        threads = _me.num_threads()

        db_size_mb = 0.0
        if os.path.exists(LOG_DB_PATH):
            db_size_mb = os.path.getsize(LOG_DB_PATH) / 1024**2

        bus.metrics_self.emit({
            "cpu": cpu,
            "mem_mb": mem_mb,
            "threads": threads,
            "db_mb": db_size_mb,
        })

        if cpu > CPU_WARN:
            bus.alert.emit({
                "type": "self_high_cpu",
                "severity": "warning",
                "reason": f"本程序 CPU 占用 {cpu:.1f}%（> {CPU_WARN}%）",
                "ts": time.time(),
            })
        if mem_mb > MEM_WARN_MB:
            bus.alert.emit({
                "type": "self_high_mem",
                "severity": "warning",
                "reason": f"本程序内存 {mem_mb:.0f}MB（> {MEM_WARN_MB:.0f}MB）",
                "ts": time.time(),
            })
    except Exception as e:
        print(f"[self_monitor] error: {e}")