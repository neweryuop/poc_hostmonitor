# rules/rules_engine.py
# -*- coding: utf-8 -*-
"""规则判定层：把原始采集 → 告警

分成:
    - check_privacy: 摄像头/麦克风正在被非白名单程序使用
    - check_activity: 空闲超阈值提示
    - check_registry: 注册表新增自启动 + 指向临时目录（高危组合）
"""

import os
import time
from core.config import (
    PRIVACY_WHITELIST,
    SUSPICIOUS_DIRS,
    ACTIVITY_IDLE_ALERT_SECONDS,
)


def check_privacy(payload: dict) -> list:
    alerts = []
    for kind, label in (("webcam", "摄像头"), ("microphone", "麦克风")):
        for item in payload.get(kind, []):
            if not item.get("using"):
                continue
            base = os.path.basename(item["app"].lower())
            if base in PRIVACY_WHITELIST:
                continue
            alerts.append({
                "type": "privacy_violation",
                "device": label,
                "app": item["app"],
                "ts": time.time(),
            })
    return alerts


def check_activity(idle_seconds: int) -> list:
    if idle_seconds >= ACTIVITY_IDLE_ALERT_SECONDS:
        return [{
            "type": "long_idle",
            "idle_seconds": idle_seconds,
            "ts": time.time(),
        }]
    return []


def check_registry(event: dict) -> list:
    """在基础 registry_change 上做“危险组合”加码"""
    alerts = []
    for name in event.get("added", []):
        # 新增项通常是 "Run键名字"，值本身需要重新读；这里做启发式：
        # 若值名或路径本身包含可疑目录，直接提级
        low = name.lower()
        if any(s in low for s in SUSPICIOUS_DIRS) or low.endswith((".tmp", ".bat", ".vbs", ".ps1")):
            alerts.append({
                "type": "registry_high_risk",
                "path": event["path"],
                "value": name,
                "ts": time.time(),
            })
    return alerts