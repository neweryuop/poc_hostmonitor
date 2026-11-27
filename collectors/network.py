# collectors/network.py
# -*- coding: utf-8 -*-
"""网络监控 → scan_once()，复用 proc_scan 连接缓存"""

import time
import psutil
from collections import Counter
from core.event_bus import bus
from collectors.proc_scan import get_connections


_last_listen = set()
_last_estab = set()
_initialized = False


def scan_once():
    global _last_listen, _last_estab, _initialized

    conns = get_connections()
    listening, estab, topn = [], [], []
    counter = Counter()

    for c in conns:
        try:
            if c.status == "LISTEN":
                listening.append({
                    "ip": c.laddr.ip, "port": c.laddr.port, "pid": c.pid,
                })
            elif c.status == "ESTABLISHED" and c.raddr:
                estab.append({
                    "pid": c.pid,
                    "lip": c.laddr.ip, "lport": c.laddr.port,
                    "rip": c.raddr.ip, "rport": c.raddr.port,
                })
            else:
                continue
            if c.pid:
                try:
                    pname = psutil.Process(c.pid).name()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pname = f"pid-{c.pid}"
                counter[pname] += 1
        except Exception:
            continue

    for name, cnt in counter.most_common(10):
        topn.append({"name": name, "count": cnt})

    snap = {"listening": listening, "established": estab, "topn": topn}
    cur_listen = {(x["ip"], x["port"]) for x in listening}
    cur_estab = {(x["pid"], x["rip"], x["rport"]) for x in estab}

    if _initialized:
        new_listen = cur_listen - _last_listen
        new_estab = cur_estab - _last_estab

        if new_listen:
            bus.alert.emit({
                "type": "net_new_listen",
                "severity": "warning",
                "items": [{"ip": ip, "port": pt} for ip, pt in new_listen],
                "reason": f"新增监听端口 {len(new_listen)} 个",
                "ts": time.time(),
            })
        if new_estab:
            bus.alert.emit({
                "type": "net_new_connection",
                "severity": "info",
                "items": [{"pid": p, "rip": r, "rport": rp}
                          for p, r, rp in new_estab],
                "reason": f"新增外联 {len(new_estab)} 条",
                "ts": time.time(),
            })

    _last_listen = cur_listen
    _last_estab = cur_estab
    _initialized = True
    bus.net_snapshot.emit(snap)