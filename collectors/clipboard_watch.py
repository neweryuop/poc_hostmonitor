# collectors/clipboard_watch.py
# -*- coding: utf-8 -*-
"""剪贴板监控 → scan_once()

只检测格式/长度/频率，绝不读取内容。
全局状态保留在模块级，scan_once 被调度器反复调用。
"""

import time
from core.event_bus import bus
from core.config import (
    CLIPBOARD_TEXT_THRESHOLD,
    CLIPBOARD_RAPID_WINDOW,
    CLIPBOARD_RAPID_COUNT,
)


_last_meta = (None, 0)
_history = []


def _read_meta():
    """返回 (格式, 长度)，不返回内容"""
    import win32clipboard
    try:
        win32clipboard.OpenClipboard()
    except Exception:
        return None

    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            return ("text", len(data) if data else 0)
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_DIB):
            data = win32clipboard.GetClipboardData(win32clipboard.CF_DIB)
            return ("image", len(data) if data else 0)
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_HDROP):
            data = win32clipboard.GetClipboardData(win32clipboard.CF_HDROP)
            return ("files", len(data) if data else 0)
        return (None, 0)
    except Exception:
        return None
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:
            pass


def scan_once():
    global _last_meta, _history

    try:
        meta = _read_meta()
        if meta is None or meta == _last_meta or meta[1] == 0:
            return

        fmt, length = meta

        if fmt == "text" and length >= CLIPBOARD_TEXT_THRESHOLD:
            bus.alert.emit({
                "type": "clipboard_large",
                "severity": "warning",
                "format": fmt,
                "length": length,
                "reason": f"复制的文本异常大（{length} 字符）",
                "ts": time.time(),
            })
        elif fmt == "image" and length > 500 * 1024:
            bus.alert.emit({
                "type": "clipboard_large",
                "severity": "info",
                "format": fmt,
                "length": length,
                "reason": f"复制了图片（约 {length // 1024} KB）",
                "ts": time.time(),
            })

        now = time.time()
        _history.append(now)
        _history = [t for t in _history if now - t <= CLIPBOARD_RAPID_WINDOW]

        if len(_history) >= CLIPBOARD_RAPID_COUNT:
            bus.alert.emit({
                "type": "clipboard_rapid",
                "severity": "warning",
                "count": len(_history),
                "window": CLIPBOARD_RAPID_WINDOW,
                "reason": f"{CLIPBOARD_RAPID_WINDOW}秒内复制 {len(_history)} 次",
                "ts": time.time(),
            })
            _history.clear()

        _last_meta = meta
    except Exception:
        pass