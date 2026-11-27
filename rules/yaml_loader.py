# rules/yaml_loader.py
# -*- coding: utf-8 -*-
"""YAML 规则加载器（无外部依赖 + mtime 检查缓存）

关键优化:
    - 每 2 秒才检查一次 mtime，避免每次 get() 都调 os.path.getmtime
    - 文件变化后下一次检查时自动重载，不用重启程序

支持的语法:
    - 注释 (#)
    - 缩进嵌套
    - 键值对: key: value
    - 字符串 / 整数 / 浮点 / 布尔
    - 块列表: key:\\n  - item1\\n  - item2
    - 内联列表: key: [a, b, c]
    - 空值: key:
"""

import os
import time
from threading import Lock


_RULES_PATH = os.path.join(os.path.dirname(__file__), "rules.yaml")
_CHECK_INTERVAL = 2.0     # mtime 检查间隔（秒）


# ==================== 极简 YAML 解析器 ====================
def _parse_scalar(s: str):
    s = s.strip()
    if s == "":
        return None
    if s.startswith("#"):
        return None
    low = s.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "none", "~"):
        return None
    # 内联列表 [a, b, c]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in inner.split(",")]
    # 去掉引号
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    # 数字
    try:
        if "." in s or "e" in s.lower():
            return float(s)
        return int(s)
    except ValueError:
        pass
    return s


def _strip_comment(line: str) -> str:
    """去掉行内注释（忽略引号内的 #）"""
    in_single = False
    in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if i == 0 or line[i - 1] in " \t":
                return line[:i]
    return line


def _parse_lines(text: str) -> dict:
    """逐行解析，构造嵌套 dict / list"""
    raw = []
    for line in text.splitlines():
        s = _strip_comment(line).rstrip()
        if not s.strip():
            continue
        indent = len(s) - len(s.lstrip())
        raw.append((indent, s.strip()))

    if not raw:
        return {}

    pos = [0]

    def parse_block(min_indent):
        if pos[0] >= len(raw):
            return None
        indent, content = raw[pos[0]]
        if content.startswith("- ") or content == "-":
            return parse_list(indent)
        return parse_dict(indent)

    def parse_dict(indent):
        result = {}
        while pos[0] < len(raw):
            ci, content = raw[pos[0]]
            if ci < indent:
                break
            if ci > indent:
                pos[0] += 1
                continue
            if content.startswith("- "):
                break
            if ":" not in content:
                pos[0] += 1
                continue

            k, _, v = content.partition(":")
            k = k.strip()
            v = v.strip()
            pos[0] += 1

            if v == "":
                if pos[0] < len(raw):
                    ni, nc = raw[pos[0]]
                    if ni > indent:
                        if nc.startswith("- ") or nc == "-":
                            result[k] = parse_list(ni)
                        else:
                            result[k] = parse_dict(ni)
                        continue
                result[k] = None
            else:
                result[k] = _parse_scalar(v)
        return result

    def parse_list(indent):
        result = []
        while pos[0] < len(raw):
            ci, content = raw[pos[0]]
            if ci < indent:
                break
            if ci > indent:
                pos[0] += 1
                continue
            if not (content.startswith("- ") or content == "-"):
                break

            if content == "-":
                pos[0] += 1
                if pos[0] < len(raw):
                    ni, nc = raw[pos[0]]
                    if ni > indent:
                        if nc.startswith("- ") or nc == "-":
                            result.append(parse_list(ni))
                        else:
                            result.append(parse_dict(ni))
                        continue
                result.append(None)
                continue

            item = content[2:].strip()
            pos[0] += 1

            if ":" in item and not (item.startswith("[") and item.endswith("]")):
                k, _, v = item.partition(":")
                d = {k.strip(): _parse_scalar(v.strip()) if v.strip() else None}
                while pos[0] < len(raw):
                    ni, nc = raw[pos[0]]
                    if ni != indent + 2 or nc.startswith("- ") or ":" not in nc:
                        break
                    k2, _, v2 = nc.partition(":")
                    d[k2.strip()] = _parse_scalar(v2.strip())
                    pos[0] += 1
                result.append(d)
            else:
                result.append(_parse_scalar(item))
        return result

    return parse_block(0) or {}


def _expand_env(obj):
    if isinstance(obj, str):
        return os.path.expandvars(obj)
    if isinstance(obj, list):
        return [_expand_env(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _expand_env(v) for k, v in obj.items()}
    return obj


# ==================== RuleStore ====================
class RuleStore:
    def __init__(self, path: str = _RULES_PATH):
        self.path = path
        self._data = {}
        self._mtime = 0.0
        self._last_check = 0.0
        self._lock = Lock()
        self._load(force=True)

    def _load(self, force=False):
        try:
            now = time.time()
            # ★ 每 2 秒才检查一次 mtime，避免频繁系统调用
            if not force and now - self._last_check < _CHECK_INTERVAL:
                return
            self._last_check = now

            if not os.path.exists(self.path):
                print(f"[rules] YAML 不存在: {self.path}")
                if not self._data:
                    self._data = {}
                return

            mtime = os.path.getmtime(self.path)
            if mtime <= self._mtime and not force:
                return

            with open(self.path, "r", encoding="utf-8") as f:
                text = f.read()
            raw = _parse_lines(text)
            self._data = _expand_env(raw)
            self._mtime = mtime
            print(f"[rules] 已加载 {self.path}")
        except Exception as e:
            print(f"[rules] 加载失败: {e}")
            if not self._data:
                self._data = {}

    def get(self, key, default=None):
        with self._lock:
            self._load()
            cur = self._data
            for part in key.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    return default
            return cur

    def section(self, key: str) -> dict:
        v = self.get(key, {})
        return v if isinstance(v, dict) else {}

    def reload(self):
        self._mtime = 0.0
        self._last_check = 0.0
        self._load(force=True)


# 全局单例
rules = RuleStore()