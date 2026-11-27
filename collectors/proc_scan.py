# collectors/proc_scan.py
# -*- coding: utf-8 -*-
"""进程扫描（合并 process_scanner + process_chain）

优化:
    - 一次遍历同时判"可疑进程"和"父子链异常"
    - 连接列表缓存给 network.py 复用
    - 与之前 2 个 while True 线程比，进程遍历次数降到 1/4
"""

import time
import psutil
from core.event_bus import bus
from core.config_store import store
from rules.yaml_loader import rules


_cached_conns = None
_cached_conns_ts = 0.0


def get_connections(cache_sec=8.0):
    """返回连接列表，8 秒内复用缓存"""
    global _cached_conns, _cached_conns_ts
    now = time.time()
    if _cached_conns is not None and now - _cached_conns_ts < cache_sec:
        return _cached_conns
    try:
        _cached_conns = psutil.net_connections(kind="inet")
    except Exception:
        _cached_conns = []
    _cached_conns_ts = now
    return _cached_conns


def scan_once():
    conns = get_connections()
    conns_by_pid = {}
    for c in conns:
        if c.pid and c.status == "ESTABLISHED":
            conns_by_pid.setdefault(c.pid, []).append(c)

    chain_cfg = rules.section("process_chain")
    scan_cfg = rules.section("process_scanner")
    chain_on = chain_cfg.get("enabled", True)
    scan_on = scan_cfg.get("enabled", True)

    sensitive = {s.lower() for s in chain_cfg.get("sensitive_parents", [])}
    dangerous = {s.lower() for s in chain_cfg.get("dangerous_children", [])}
    suspicious_dirs = [d.lower() for d in scan_cfg.get("suspicious_dirs", [])]

    user_proc_wl = {x.lower() for x in (store.get("process_whitelist", []) or [])}

    for p in psutil.process_iter(["pid", "name", "ppid", "exe"]):
        try:
            pid = p.info["pid"]
            name = (p.info.get("name") or "").lower()
            ppid = p.info.get("ppid")
            exe = (p.info.get("exe") or "").lower()

            if name in user_proc_wl:
                continue

            # 规则 A: 父子链异常
            if chain_on and name in dangerous and ppid:
                try:
                    pname = (psutil.Process(ppid).name() or "").lower()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pname = ""
                if pname in sensitive:
                    bus.alert.emit({
                        "type": "process_chain_anomaly",
                        "severity": chain_cfg.get("severity", "critical"),
                        "items": [{
                            "pid": pid, "name": name,
                            "ppid": ppid, "parent": pname,
                        }],
                        "reason": f"{pname} → {name}",
                        "ts": time.time(),
                    })

            # 规则 B: 可疑目录 + 外联
            if scan_on and exe and any(d in exe for d in suspicious_dirs):
                if pid in conns_by_pid:
                    bus.alert.emit({
                        "type": "suspicious_process",
                        "severity": scan_cfg.get("severity", "warning"),
                        "items": [{
                            "pid": pid, "name": name,
                            "exe": exe,
                            "reason": "临时/下载目录 + 外联",
                        }],
                        "ts": time.time(),
                    })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        except Exception:
            continue