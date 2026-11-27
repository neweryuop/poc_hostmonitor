# core/autostart.py
# -*- coding: utf-8 -*-
"""开机自启（写 HKCU\...\Run）

必须遵守:
    - 只写 HKCU（当前用户），不写 HKLM（要管理员，且影响全体用户）
    - 用户必须能在 UI 里一键开关
    - 命令行包含 --minimized，启动后进托盘不弹窗
"""

import os
import sys
import winreg


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "POC_HostMonitor"


def _exe_cmd() -> str:
    """打包后是 exe，开发环境是 python main.py"""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return f'"{exe}" --minimized'
    exe = sys.executable
    script = os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "main.py"))
    return f'"{exe}" "{script}" --minimized'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            try:
                winreg.QueryValueEx(k, VALUE_NAME)
                return True
            except FileNotFoundError:
                return False
    except Exception:
        return False


def enable() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as k:
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, _exe_cmd())
        print(f"[autostart] 已开启: {_exe_cmd()}")
        return True
    except Exception as e:
        print(f"[autostart] 开启失败: {e}")
        return False


def disable() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as k:
            try:
                winreg.DeleteValue(k, VALUE_NAME)
            except FileNotFoundError:
                pass
        print("[autostart] 已关闭")
        return True
    except Exception as e:
        print(f"[autostart] 关闭失败: {e}")
        return False


def set_enabled(on: bool) -> bool:
    return enable() if on else disable()