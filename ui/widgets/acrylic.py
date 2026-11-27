# ui/widgets/acrylic.py
# -*- coding: utf-8 -*-
"""Windows 亚克力毛玻璃效果（幂等版）

修复要点:
    - _state 字典记录每个窗口的当前状态，相同调用直接跳过
    - 防止 UI 层意外反复开关导致 DWM 崩溃

关键 API:
    SetWindowCompositionAttribute(WCA_ACCENT_POLICY, ACRYLICBLURBEHIND)
    Windows 10 1803+ / Windows 11 通用

使用前提:
    窗口必须设置 Qt.WA_TranslucentBackground(True)
    并且必须在 show() 之后调用（winId 才有效）

用法:
    from ui.widgets.acrylic import enable_acrylic, disable_acrylic
    enable_acrylic(self, tint_argb=0x80220808)

tint 参数格式:
    0xAABBGGRR   (注意: RGB 是反的)
    例: 0x80100A10 = alpha 50% + B=0x10 G=0x0A R=0x10  (深墨绿黑)
        0x80220808 = alpha 50% + B=0x08 G=0x08 R=0x22  (深蓝黑)
        0x60101010 = alpha 37% + 深灰，更透
"""

import ctypes
import sys


# ---------- 常量 ----------
ACCENT_DISABLED                 = 0
ACCENT_ENABLE_BLURBEHIND        = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4

WCA_ACCENT_POLICY = 19

# Win11 DWM 原生圆角
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DEFAULT    = 0
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND      = 2
DWMWCP_ROUNDSMALL = 3


# ---------- 结构体 ----------
class ACCENTPOLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState",   ctypes.c_int),
        ("AccentFlags",   ctypes.c_int),
        ("GradientColor", ctypes.c_uint),    # AABBGGRR
        ("AnimationId",   ctypes.c_int),
    ]


class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute",  ctypes.c_int),
        ("Data",       ctypes.POINTER(ACCENTPOLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


# ---------- 幂等状态（每个 hwnd 一个） ----------
_state = {}           # hwnd -> {"state": int, "tint": int}


# ---------- 内部工具 ----------
def _hwnd(widget) -> int:
    """安全获取原生窗口句柄"""
    try:
        return int(widget.winId())
    except Exception:
        return 0


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def _set_accent(hwnd: int, state: int, tint_argb: int, flags: int = 2) -> bool:
    """直接调 SetWindowCompositionAttribute 设置 accent 状态"""
    try:
        accent = ACCENTPOLICY()
        accent.AccentState = state
        accent.AccentFlags = flags
        accent.GradientColor = tint_argb
        accent.AnimationId = 0

        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(accent)
        data.SizeOfData = ctypes.sizeof(accent)

        ret = ctypes.windll.user32.SetWindowCompositionAttribute(
            hwnd, ctypes.byref(data))
        return bool(ret)
    except Exception as e:
        print(f"[acrylic] SetWindowCompositionAttribute 失败: {e}")
        return False


# ---------- 对外接口 ----------
def enable_acrylic(widget, tint_argb: int = 0x80100A10) -> bool:
    """开启亚克力毛玻璃。

    参数:
        widget    : 任意 QWidget（顶层窗口）
        tint_argb : 0xAABBGGRR 格式的着色参数

    返回:
        True  : 成功开启了亚克力
        False : 当前系统不支持，或调用失败（调用方应用半透明兜底）
    """
    if not _is_windows():
        return False

    hwnd = _hwnd(widget)
    if not hwnd:
        return False

    # ★ 幂等: 如果已经是同样状态，直接跳过（关键，避免反复系统调用）
    st = _state.get(hwnd)
    if st and st["state"] == ACCENT_ENABLE_ACRYLICBLURBEHIND \
            and st["tint"] == tint_argb:
        return True

    # 优先亚克力
    if _set_accent(hwnd, ACCENT_ENABLE_ACRYLICBLURBEHIND, tint_argb):
        _state[hwnd] = {"state": ACCENT_ENABLE_ACRYLICBLURBEHIND,
                        "tint": tint_argb}
        print(f"[acrylic] 亚克力已启用 tint=0x{tint_argb:08X}")
        return True

    # 降级为普通模糊
    if _set_accent(hwnd, ACCENT_ENABLE_BLURBEHIND, tint_argb):
        _state[hwnd] = {"state": ACCENT_ENABLE_BLURBEHIND, "tint": tint_argb}
        print("[acrylic] 亚克力不支持，已降级为 BlurBehind")
        return True

    print("[acrylic] 系统不支持毛玻璃")
    return False


def disable_acrylic(widget):
    """关闭毛玻璃效果"""
    if not _is_windows():
        return
    hwnd = _hwnd(widget)
    if not hwnd:
        return

    # ★ 幂等
    st = _state.get(hwnd)
    if st and st["state"] == ACCENT_DISABLED:
        return

    _set_accent(hwnd, ACCENT_DISABLED, 0, flags=0)
    _state[hwnd] = {"state": ACCENT_DISABLED, "tint": 0}
    print("[acrylic] 已关闭毛玻璃")


# ---------- 可选: Win11 原生圆角 ----------
def set_dwm_round_corners(widget, mode: int = DWMWCP_ROUND) -> bool:
    """Win11 原生圆角（不透明窗口效果好；透明自绘窗口一般用不到）

    参数 mode: DWMWCP_DEFAULT / DONOTROUND / ROUND / ROUNDSMALL
    """
    if not _is_windows():
        return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    try:
        value = ctypes.c_int(mode)
        ret = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        return ret == 0
    except Exception as e:
        print(f"[acrylic] DwmSetWindowAttribute 失败: {e}")
        return False


# ---------- 可选的深色标题栏 ----------
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19


def set_dark_title_bar(widget, dark: bool = True) -> bool:
    """Win10 1809+ 让系统标题栏变深色（仅对非无边框窗口有意义）"""
    if not _is_windows():
        return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    value = ctypes.c_int(1 if dark else 0)
    for attr in (DWMWA_USE_IMMERSIVE_DARK_MODE,
                 DWMWA_USE_IMMERSIVE_DARK_MODE_OLD):
        try:
            ret = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
            if ret == 0:
                return True
        except Exception:
            continue
    return False