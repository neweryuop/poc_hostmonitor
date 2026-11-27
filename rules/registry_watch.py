# rules/registry_watch.py
# -*- coding: utf-8 -*-
"""事件驱动注册表监控

原理:
    RegNotifyChangeKeyValue(hKey, bWatchSubtree, filter, hEvent, fAsynchronous=True)
      -> 注册变化通知后立即返回，值变化时 hEvent 被置位
    WaitForSingleObject(hEvent, 超时)
      -> 有变化返回 0，超时返回 258
"""

import ctypes
import threading
import time
import winreg
from ctypes import wintypes

from core.event_bus import bus
from core.config import REGISTRY_WATCH_KEYS, REG_NOTIFY_FILTER

# ---------- ctypes 签名 ----------
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

KEY_READ        = 0x20019     # 含 KEY_NOTIFY
WAIT_OBJECT_0   = 0
WAIT_TIMEOUT    = 258

# RegOpenKeyExW(HKEY, LPCWSTR, DWORD ulOptions, REGSAM samDesired, PHKEY)
# REGSAM 本质是 ACCESS_MASK，即 DWORD
advapi32.RegOpenKeyExW.argtypes = [
    wintypes.HKEY,
    wintypes.LPCWSTR,
    wintypes.DWORD,          # ulOptions
    wintypes.DWORD,          # samDesired (原 wintypes.REGLONG 改成 DWORD)
    ctypes.POINTER(wintypes.HKEY),
]
advapi32.RegOpenKeyExW.restype = wintypes.LONG

advapi32.RegCloseKey.argtypes = [wintypes.HKEY]
advapi32.RegCloseKey.restype  = wintypes.LONG

advapi32.RegNotifyChangeKeyValue.argtypes = [
    wintypes.HKEY,           # hKey
    wintypes.BOOL,           # bWatchSubtree
    wintypes.DWORD,          # dwNotifyFilter
    wintypes.HANDLE,         # hEvent
    wintypes.BOOL,           # fAsynchronous
]
advapi32.RegNotifyChangeKeyValue.restype = wintypes.LONG

kernel32.CreateEventW.argtypes = [
    ctypes.c_void_p,         # LPSECURITY_ATTRIBUTES
    wintypes.BOOL,           # bManualReset
    wintypes.BOOL,           # bInitialState
    wintypes.LPCWSTR,        # lpName
]
kernel32.CreateEventW.restype = wintypes.HANDLE

kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype  = wintypes.DWORD

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype  = wintypes.BOOL


# ---------- 快照 ----------
def _snapshot(root, path: str) -> dict:
    snap = {}
    try:
        with winreg.OpenKey(root, path) as key:
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(key, i)
                except OSError:
                    break
                i += 1
                snap[name] = str(val)
    except FileNotFoundError:
        pass
    return snap


# ---------- 单键监控线程 ----------
def _watch_one(root, path: str, stop_evt: threading.Event):
    hkey = wintypes.HKEY()
    rc = advapi32.RegOpenKeyExW(root, path, 0, KEY_READ, ctypes.byref(hkey))
    if rc != 0:
        bus.alert.emit({
            "type": "registry_open_failed",
            "path": path,
            "code": rc,
            "ts": time.time(),
        })
        return

    event = kernel32.CreateEventW(None, False, False, None)
    if not event:
        advapi32.RegCloseKey(hkey)
        return

    try:
        prev = _snapshot(root, path)
        while not stop_evt.is_set():
            rc = advapi32.RegNotifyChangeKeyValue(
                hkey,
                False,               # 只监控当前层（Services 太大会爆炸）
                REG_NOTIFY_FILTER,
                event,
                True,                # 异步
            )
            if rc != 0:
                break

            r = kernel32.WaitForSingleObject(event, 1000)
            if r == WAIT_TIMEOUT:
                continue
            if r != WAIT_OBJECT_0:
                break

            cur = _snapshot(root, path)
            added   = sorted(set(cur) - set(prev))
            removed = sorted(set(prev) - set(cur))
            changed = sorted(k for k in set(cur) & set(prev) if cur[k] != prev[k])

            if added or removed or changed:
                bus.alert.emit({
                    "type": "registry_change",
                    "path": path,
                    "added": added,
                    "removed": removed,
                    "changed": changed,
                    "ts": time.time(),
                })
            prev = cur
    finally:
        kernel32.CloseHandle(event)
        advapi32.RegCloseKey(hkey)


# ---------- 对外入口 ----------
def loop():
    """每个监控键一个守护线程，主线程阻塞等 stop_evt"""
    stop_evt = threading.Event()
    for root, path in REGISTRY_WATCH_KEYS:
        threading.Thread(
            target=_watch_one, args=(root, path, stop_evt), daemon=True
        ).start()
    stop_evt.wait()