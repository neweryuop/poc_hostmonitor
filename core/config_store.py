# core/config_store.py
# -*- coding: utf-8 -*-
"""JSON 配置持久化

默认配置包含:
    - 窗口几何
    - 隐私白名单用户扩展
    - 文件路径白名单
    - 进程名白名单
    - 空闲阈值
    - 主题
    - 托盘通知开关
    - 引导页同意状态
    - 毛玻璃开关（新增）
"""

import os
import json
import threading
from core.config import CONFIG_DIR, CONFIG_PATH


DEFAULTS = {
    "window": {"x": 200, "y": 100, "w": 1220, "h": 740, "maximized": False},
    "privacy_whitelist_extra": [],
    "file_whitelist": [],
    "process_whitelist": [],
    "idle_alert_seconds": 300,
    "theme": "blue",
    "tray_notify_high_risk": True,
    "onboarding_accepted": False,
    "onboarding_version": "",
    "acrylic_enabled": True,          # ★ 毛玻璃总开关
}


class ConfigStore:
    def __init__(self, path: str = CONFIG_PATH):
        self.path = path
        self._lock = threading.Lock()
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    user = json.load(f)
                # 浅合并 + window 深合并
                for k, v in user.items():
                    if k == "window" and isinstance(v, dict):
                        self.data["window"].update(v)
                    else:
                        self.data[k] = v
        except Exception as e:
            print(f"[config] 加载失败: {e}")

    def save(self):
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2, ensure_ascii=False)
            except Exception as e:
                print(f"[config] 保存失败: {e}")

    # ---------- 便捷访问 ----------
    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value

    def set_window(self, x, y, w, h, maximized=False):
        self.data["window"] = {
            "x": x, "y": y, "w": w, "h": h, "maximized": maximized,
        }

    def window(self):
        return self.data.get("window", DEFAULTS["window"])


# 全局单例
store = ConfigStore()