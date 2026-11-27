# core/alert_dedup.py
# -*- coding: utf-8 -*-
"""告警去重与聚合

问题:
    进程扫描每 30s 一次，若同一异常持续存在，会在告警表里刷屏。

方案:
    以 (type + 指纹) 为 key，30 秒窗口内:
    - 首次: 正常发出
    - 后续: 累计计数，窗口结束时输出 "[汇总] N 次同类事件"

指纹构造:
    - process_chain_anomaly: (ppid, pid)
    - suspicious_process: pid
    - file_created: 文件路径
    - net_new_listen: ip:port
    - privacy_violation: device+app
"""

import time
import threading


WINDOW_SECONDS = 30.0


def _fingerprint(alert: dict) -> str:
    t = alert.get("type", "")
    items = alert.get("items") or []

    if t == "process_chain_anomaly" and items:
        i = items[0]
        return f"proc:{i.get('ppid')}:{i.get('pid')}"
    if t == "suspicious_process" and items:
        return f"proc:{items[0].get('pid')}"
    if t == "file_created":
        return f"file:{alert.get('path', '')}"
    if t in ("net_new_listen", "net_new_connection") and items:
        i = items[0]
        return f"net:{i.get('ip', i.get('rip'))}:{i.get('port', i.get('rport'))}"
    if t == "privacy_violation":
        return f"priv:{alert.get('device')}:{alert.get('app')}"
    return f"{t}:{alert.get('reason', '')[:32]}"


class AlertDeduper:
    def __init__(self, window: float = WINDOW_SECONDS):
        self.window = window
        self._lock = threading.Lock()
        self._seen = {}     # key -> {"ts": first_ts, "count": n, "last": alert}
        self._emit_cb = None

    def bind(self, emit_cb):
        """emit_cb(deduped_alert, is_summary=False/True)"""
        self._emit_cb = emit_cb
        threading.Thread(target=self._sweeper, daemon=True).start()

    def feed(self, alert: dict):
        if alert.get("severity") == "critical":
            # critical 不去重，立刻发出
            if self._emit_cb is not None:
                self._emit_cb(alert, False)
            return

        key = _fingerprint(alert)
        now = time.time()
        with self._lock:
            entry = self._seen.get(key)
            if entry is None:
                self._seen[key] = {
                    "ts": now, "count": 1, "last": alert, "fp": key,
                }
                if self._emit_cb is not None:
                    self._emit_cb(alert, False)
            else:
                entry["count"] += 1
                entry["last"] = alert

    def _sweeper(self):
        while True:
            time.sleep(1.0)
            now = time.time()
            ready = []
            with self._lock:
                for k, e in list(self._seen.items()):
                    if now - e["ts"] >= self.window:
                        ready.append((k, e))
                        del self._seen[k]
            for k, e in ready:
                if e["count"] > 1 and self._emit_cb is not None:
                    summary = dict(e["last"])
                    summary["reason"] = (
                        f"[汇总] {e['count']} 次同类事件 / {self.window:.0f}s"
                    )
                    summary["count"] = e["count"]
                    summary["type"] = e["last"].get("type", "?") + "_summary"
                    self._emit_cb(summary, True)

    def flush(self):
        with self._lock:
            ready = list(self._seen.values())
            self._seen.clear()
        for e in ready:
            if e["count"] > 1 and self._emit_cb is not None:
                summary = dict(e["last"])
                summary["reason"] = f"[汇总] {e['count']} 次同类事件"
                summary["count"] = e["count"]
                summary["type"] = e["last"].get("type", "?") + "_summary"
                self._emit_cb(summary, True)


deduper = AlertDeduper()