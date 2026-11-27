# rules/persistence.py
# -*- coding: utf-8 -*-
"""持久化点扫描 → scan_once()

启动文件夹 / 计划任务 / IFEO 劫持。
全局状态用于记录首次基线（避免启动时把已有的都报一遍）。
"""

import os
import time
import subprocess
import winreg
from core.event_bus import bus
from rules.yaml_loader import rules


_first_run = True
_seen_startup = set()
_seen_schtask = set()
_seen_ifeo = set()


def _startup_dirs():
    dirs = []
    try:
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            dirs.append(os.path.join(
                appdata, "Microsoft", "Windows", "Start Menu",
                "Programs", "Startup"))
        pd = os.environ.get("ProgramData", "")
        if pd:
            dirs.append(os.path.join(
                pd, "Microsoft", "Windows", "Start Menu",
                "Programs", "Startup"))
    except Exception:
        pass
    return [d for d in dirs if os.path.isdir(d)]


def _scan_startup() -> list:
    hits = []
    for d in _startup_dirs():
        try:
            for name in os.listdir(d):
                hits.append({"source": "startup",
                             "path": os.path.join(d, name)})
        except Exception:
            continue
    return hits


def _scan_schtasks() -> list:
    hits = []
    try:
        out = subprocess.check_output(
            ["schtasks", "/query", "/fo", "csv", "/v"],
            creationflags=0x08000000,
            stderr=subprocess.DEVNULL,
            timeout=15,
        ).decode("gbk", errors="ignore")
        lines = out.splitlines()
        for line in lines[1:]:
            cols = line.split('","')
            if len(cols) < 3:
                continue
            task_path = cols[0].strip('"')
            if not task_path.startswith("\\Microsoft\\") and task_path != "\\Microsoft":
                hits.append({"source": "schtask", "name": task_path})
    except Exception:
        pass
    return hits


def _scan_ifeo() -> list:
    hits = []
    try:
        key_path = (r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
                    r"\Image File Execution Options")
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(key, sub) as sk:
                        try:
                            dbg = winreg.QueryValueEx(sk, "Debugger")[0]
                            hits.append({
                                "source": "ifeo",
                                "target": sub,
                                "debugger": dbg,
                            })
                        except OSError:
                            pass
                except OSError:
                    continue
    except Exception:
        pass
    return hits


def scan_once():
    global _first_run, _seen_startup, _seen_schtask, _seen_ifeo

    cfg = rules.section("persistence")
    if not cfg.get("enabled", True):
        return

    startup_sev = cfg.get("startup_severity", "warning")
    schtask_sev = cfg.get("schtask_severity", "info")
    ifeo_sev = cfg.get("ifeo_severity", "critical")

    # 启动文件夹
    try:
        cur = {(h["source"], h["path"]) for h in _scan_startup()}
        if _first_run:
            _seen_startup = cur
        else:
            new = cur - _seen_startup
            if new:
                bus.alert.emit({
                    "type": "persistence_startup",
                    "severity": startup_sev,
                    "items": [{"path": p} for _, p in new],
                    "reason": f"启动文件夹新增 {len(new)} 项",
                    "ts": time.time(),
                })
            _seen_startup = cur
    except Exception as e:
        print(f"[persistence] startup error: {e}")

    # 计划任务
    try:
        cur = {(h["source"], h["name"]) for h in _scan_schtasks()}
        if _first_run:
            _seen_schtask = cur
        else:
            new = cur - _seen_schtask
            if new:
                bus.alert.emit({
                    "type": "persistence_schtask",
                    "severity": schtask_sev,
                    "items": [{"name": n} for _, n in new],
                    "reason": f"非微软计划任务新增 {len(new)} 个",
                    "ts": time.time(),
                })
            _seen_schtask = cur
    except Exception as e:
        print(f"[persistence] schtask error: {e}")

    # IFEO
    try:
        items = _scan_ifeo()
        cur = {(h["source"], h["target"], h["debugger"]) for h in items}
        if _first_run:
            _seen_ifeo = cur
            # 首次启动就存在的 IFEO 也值得告警
            if items:
                bus.alert.emit({
                    "type": "persistence_ifeo",
                    "severity": ifeo_sev,
                    "items": items,
                    "reason": f"检测到 {len(items)} 个 IFEO Debugger",
                    "ts": time.time(),
                })
        else:
            new_keys = cur - _seen_ifeo
            if new_keys:
                new_items = [
                    h for h in items
                    if (h["source"], h["target"], h["debugger"]) in new_keys
                ]
                bus.alert.emit({
                    "type": "persistence_ifeo",
                    "severity": ifeo_sev,
                    "items": new_items,
                    "reason": f"新增 IFEO Debugger {len(new_items)} 个",
                    "ts": time.time(),
                })
            _seen_ifeo = cur
    except Exception as e:
        print(f"[persistence] ifeo error: {e}")

    _first_run = False