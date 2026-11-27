# core/config.py
# -*- coding: utf-8 -*-
"""全局配置：常量、路径、阈值、间隔

所有采集器 / 规则 / UI 需要从 config 拿的常量都集中在这里。
改这里只需重启程序，不影响数据库。
"""

import os
import winreg


# ==================== 程序信息 ====================
APP_NAME = "POC 主机安全监控"
APP_VERSION = "1.0.0"


# ==================== 采集间隔 ====================
# 注意: 实际调度由 core/scheduler.py 管理，这里的值作为默认参考
RESOURCE_INTERVAL = 1.0
PRIVACY_INTERVAL = 5.0
ACTIVITY_INTERVAL = 1.0
PROCESS_INTERVAL = 30.0
PROCESS_CHAIN_INTERVAL = 30.0
PERSISTENCE_SCAN_INTERVAL = 300.0


# ==================== 音频 ====================
AUDIO_SAMPLE_RATE = 22050
AUDIO_FFT_SIZE = 1024
AUDIO_BANDS = 32

AUDIO_DEBUG = True
AUDIO_RETRY_DELAY = 3.0
AUDIO_EMPTY_LIMIT = 100


# ==================== 隐私设备 ====================
# 兼容老 rules_engine.py，实际白名单以 rules.yaml + config_store 为准
PRIVACY_WHITELIST = {
    "zoom.exe", "teams.exe", "ms-teams.exe",
    "chrome.exe", "firefox.exe", "msedge.exe",
    "obs64.exe", "discord.exe", "skype.exe",
}


# ==================== 键鼠活跃度 ====================
ACTIVITY_IDLE_ALERT_SECONDS = 300


# ==================== 可疑进程 ====================
SUSPICIOUS_DIRS = (
    "\\temp\\",
    "\\appdata\\local\\temp\\",
    "\\downloads\\",
    "\\$recycle.bin\\",
)


# ==================== 注册表监控 ====================
REGISTRY_WATCH_KEYS = [
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\Run"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\RunOnce"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"Software\Microsoft\Windows\CurrentVersion\Run"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"Software\Microsoft\Windows NT\CurrentVersion\Winlogon"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"SYSTEM\CurrentControlSet\Services"),
]

# NAME_CHANGE | LAST_SET
REG_NOTIFY_FILTER = 0x00000001 | 0x00000004


# ==================== 剪贴板 ====================
CLIPBOARD_INTERVAL = 2.0

# 单次复制的文本字符数阈值
CLIPBOARD_TEXT_THRESHOLD = 5000

# 频率检测: 10 秒内复制 N 次算"频繁"
CLIPBOARD_RAPID_WINDOW = 10.0
CLIPBOARD_RAPID_COUNT = 8


# ==================== USB ====================
USB_POLL_INTERVAL = 10.0


# ==================== 文件监控（兼容旧版）====================
# 现在实际规则从 rules.yaml 读取，这里保留给可能的旧代码引用
FILE_WATCH_DIRS = [
    os.path.join(os.environ.get("TEMP", r"C:\Windows\Temp")),
    os.path.join(os.path.expanduser("~"), "Downloads"),
    os.path.join(os.environ.get("APPDATA", ""),
                 "Microsoft", "Windows", "Start Menu", "Programs", "Startup"),
    os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"),
]

FILE_WATCH_EXTS = {
    ".exe", ".dll", ".ps1", ".vbs", ".bat", ".cmd",
    ".hta", ".scr", ".js", ".jse", ".wsf", ".lnk",
}


# ==================== WMI / 注册表枚举限制 ====================
WMI_TIMEOUT = 8.0
WMI_QUERY_TIMEOUT = 4.0
REGISTRY_ENUM_LIMIT = 3000


# ==================== 软件 / 硬件刷新 ====================
SOFTWARE_REFRESH_SEC = 600
HARDWARE_REFRESH_SEC = 1800


# ==================== 路径 ====================
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".poc_hostmonitor")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

LOG_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "poc_events.db",
)

# ==================== 图标 ====================
import sys

def resource_path(relative_path: str) -> str:
    """获取资源文件的绝对路径，兼容 PyInstaller 打包"""
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative_path)


ICON_PATH = resource_path(os.path.join("assets", "icon.ico"))