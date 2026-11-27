# collectors/file_watch.py
# -*- coding: utf-8 -*-
"""敏感目录文件监控（ReadDirectoryChangesW 事件驱动）

- 每个目录一个守护线程，ReadDirectoryChangesW 内核阻塞等待
- 新增文件时立即返回，零轮询、零 CPU
- 规则来自 rules.yaml 的 file_watch 段
"""

import os
import time
import threading
import ctypes
from ctypes import wintypes

from core.event_bus import bus


# ---------- Win32 常量 ----------
FILE_LIST_DIRECTORY           = 0x0001
FILE_SHARE_READ               = 0x00000001
FILE_SHARE_WRITE              = 0x00000002
FILE_SHARE_DELETE             = 0x00000004
OPEN_EXISTING                 = 3
FILE_FLAG_BACKUP_SEMANTICS    = 0x02000000

FILE_NOTIFY_CHANGE_FILE_NAME  = 0x00000001
FILE_NOTIFY_CHANGE_DIR_NAME   = 0x00000002
FILE_NOTIFY_CHANGE_LAST_WRITE = 0x00000010

FILE_ACTION_ADDED             = 1
FILE_ACTION_RENAMED_NEW_NAME  = 5

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.ReadDirectoryChangesW.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL,
    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p, ctypes.c_void_p,
]
kernel32.ReadDirectoryChangesW.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


# ---------- 单目录监控线程 ----------
def _watch_one(directory: str, stop_evt: threading.Event):
    if not os.path.isdir(directory):
        print(f"[file_watch] 目录不存在: {directory}")
        return

    handle = kernel32.CreateFileW(
        directory,
        FILE_LIST_DIRECTORY,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS, None,
    )
    if handle == INVALID_HANDLE_VALUE:
        print(f"[file_watch] 打开失败: {directory} (code={ctypes.get_last_error()})")
        return

    print(f"[file_watch] 监控: {directory}")

    buf = ctypes.create_string_buffer(64 * 1024)
    bytes_returned = wintypes.DWORD()

    try:
        while not stop_evt.is_set():
            ok = kernel32.ReadDirectoryChangesW(
                handle, buf, len(buf), False,
                FILE_NOTIFY_CHANGE_FILE_NAME
                | FILE_NOTIFY_CHANGE_DIR_NAME
                | FILE_NOTIFY_CHANGE_LAST_WRITE,
                ctypes.byref(bytes_returned),
                None, None,
            )
            if not ok:
                time.sleep(0.5)
                continue

            offset = 0
            data = bytes(buf.raw)
            while offset < bytes_returned.value:
                next_off = int.from_bytes(data[offset:offset + 4], "little")
                action = int.from_bytes(data[offset + 4:offset + 8], "little")
                name_len = int.from_bytes(data[offset + 8:offset + 12], "little")

                if name_len:
                    name = data[offset + 12:offset + 12 + name_len].decode(
                        "utf-16-le", errors="ignore").rstrip("\x00")
                    if action in (FILE_ACTION_ADDED, FILE_ACTION_RENAMED_NEW_NAME):
                        _on_new_file(directory, name)

                if next_off == 0:
                    break
                offset += next_off
    finally:
        kernel32.CloseHandle(handle)


def _on_new_file(directory: str, name: str):
    from rules.yaml_loader import rules
    cfg = rules.section("file_watch")
    if not cfg.get("enabled", True):
        return

    ext_map = cfg.get("extensions", {})
    ext = os.path.splitext(name)[1].lower()
    severity = ext_map.get(ext)
    if not severity:
        return

    full = os.path.join(directory, name)
    try:
        size = os.path.getsize(full)
    except OSError:
        size = 0

    bus.alert.emit({
        "type": "file_created",
        "severity": severity,
        "path": full,
        "size": size,
        "reason": f"敏感目录新增 {ext} 文件",
        "ts": time.time(),
    })


# ---------- 对外入口 ----------
def loop():
    from rules.yaml_loader import rules
    cfg = rules.section("file_watch")
    if not cfg.get("enabled", True):
        print("[file_watch] 已被 YAML 禁用")
        return

    dirs = cfg.get("dirs", [])
    stop_evt = threading.Event()
    dirs = [d for d in dirs if d and os.path.isdir(d)]
    if not dirs:
        print("[file_watch] 没有可监控的目录")
        return

    for d in dirs:
        threading.Thread(
            target=_watch_one, args=(d, stop_evt), daemon=True
        ).start()

    stop_evt.wait()