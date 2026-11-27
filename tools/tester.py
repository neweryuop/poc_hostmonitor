# tools/tester.py
# -*- coding: utf-8 -*-
"""POC 主机安全监控 —— 防护与交互功能检验工具

用法:
    python tools/tester.py

前提:
    - 主程序 main.py 已在运行
    - 全部依赖已安装

工作方式:
    1. 触发一个无害的模拟场景（空 .ps1 / 临时端口 / 大段剪贴板 / 无害注册表项）
    2. 等待主程序检测并写入 poc_events.db
    3. 读取数据库验证是否产生预期告警
    4. 自动清理触发的痕迹

所有操作完全无害，不包含任何真实恶意行为。
"""

import os
import sys
import time
import socket
import sqlite3
import tempfile
import subprocess
import traceback

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QFrame, QGroupBox, QSplitter, QMessageBox, QProgressBar,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QColor
from PySide6.QtNetwork import QLocalSocket


# ==================== 路径 ====================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, "poc_events.db")
RULES_PATH = os.path.join(PROJECT_ROOT, "rules", "rules.yaml")


# ==================== 数据库辅助 ====================
def get_latest_db_ts() -> float:
    try:
        if not os.path.exists(DB_PATH):
            return 0.0
        with sqlite3.connect(DB_PATH, timeout=5) as conn:
            row = conn.execute(
                "SELECT ts FROM events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return row[0] if row else 0.0
    except Exception:
        return 0.0


def query_since(baseline_ts: float, type_filter: str = "") -> list:
    try:
        with sqlite3.connect(DB_PATH, timeout=5) as conn:
            sql = "SELECT ts, type, payload FROM events WHERE ts > ?"
            args = [baseline_ts]
            if type_filter:
                sql += " AND type = ?"
                args.append(type_filter)
            sql += " ORDER BY id DESC"
            return conn.execute(sql, args).fetchall()
    except Exception as e:
        print(f"[tester] query error: {e}")
        return []


def db_event_count() -> int:
    try:
        with sqlite3.connect(DB_PATH, timeout=5) as conn:
            return conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    except Exception:
        return 0


def is_main_running() -> bool:
    sock = QLocalSocket()
    sock.connectToServer("poc_hostmonitor_v1")
    ok = sock.waitForConnected(200)
    sock.disconnectFromServer()
    return ok


# ==================== 测试用例 ====================
class TestCase:
    """一个测试用例"""
    def __init__(self, tid, name, category, description,
                 trigger=None, cleanup=None,
                 expected_type=None, expect_match=True,
                 wait_sec=4.0, manual_steps=None):
        self.id = tid
        self.name = name
        self.category = category          # "自动" | "手动"
        self.description = description
        self.trigger = trigger            # callable，触发场景
        self.cleanup = cleanup            # callable，清理痕迹
        self.expected_type = expected_type
        self.expect_match = expect_match  # False = 负测试（不应匹配）
        self.wait_sec = wait_sec
        self.manual_steps = manual_steps  # 手动测试的操作说明列表

        # 结果
        self.passed = None
        self.message = ""


# ---------- 各测试的触发 / 清理函数 ----------
_tmp_files = []         # 待清理的临时文件
_listen_sock = None     # 待关闭的监听 socket
_rules_backup = None    # rules.yaml 备份
_clip_backup = None     # 剪贴板备份


def trigger_file_ps1():
    tmp = tempfile.gettempdir()
    path = os.path.join(tmp, f"poc_test_{int(time.time())}.ps1")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# POC test file\n")
    _tmp_files.append(path)
    print(f"[tester] 创建测试文件: {path}")


def trigger_file_benign():
    tmp = tempfile.gettempdir()
    path = os.path.join(tmp, f"poc_test_{int(time.time())}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("POC benign test file\n")
    _tmp_files.append(path)
    print(f"[tester] 创建无害文件: {path}")


def trigger_net_listen():
    global _listen_sock
    _listen_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    _listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    _listen_sock.bind(("127.0.0.1", 0))
    port = _listen_sock.getsockname()[1]
    _listen_sock.listen(1)
    print(f"[tester] 临时监听端口: 127.0.0.1:{port}")


def trigger_clipboard():
    global _clip_backup
    try:
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            try:
                _clip_backup = win32clipboard.GetClipboardData(
                    win32clipboard.CF_UNICODETEXT)
            except Exception:
                _clip_backup = ""
            big = "P" * 12000
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(big, win32clipboard.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        print(f"[tester] 已写入 12000 字符到剪贴板")
    except Exception as e:
        raise RuntimeError(f"剪贴板操作失败: {e}")


def trigger_registry():
    import winreg
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "POC_Test_Entry", 0, winreg.REG_SZ,
                              "C:\\Windows\\System32\\calc.exe")
        print("[tester] 已写入注册表 POC_Test_Entry")
    except Exception as e:
        raise RuntimeError(f"注册表操作失败: {e}")


def trigger_process_chain():
    """启动 python → cmd 链，持续 35 秒供主程序扫描到

    需要 rules.yaml 里 python.exe 在 sensitive_parents 里。
    这里临时注入，测试后恢复。
    """
    global _rules_backup
    try:
        with open(RULES_PATH, "r", encoding="utf-8") as f:
            _rules_backup = f.read()

        if "python.exe" not in _rules_backup:
            # 在 sensitive_parents 的列表末尾插入 python.exe
            lines = _rules_backup.splitlines()
            new_lines = []
            in_sp = False
            inserted = False
            for line in lines:
                new_lines.append(line)
                if "sensitive_parents:" in line:
                    in_sp = True
                    continue
                if in_sp and not inserted:
                    stripped = line.strip()
                    if stripped.startswith("- "):
                        continue
                    # 遇到非列表项 → 回退插入
                    new_lines.pop()
                    new_lines.append("    - python.exe")
                    new_lines.append("    - pythonw.exe")
                    new_lines.append(line)
                    inserted = True
                    in_sp = False
            if not inserted:
                new_lines.append("    - python.exe")
                new_lines.append("    - pythonw.exe")

            with open(RULES_PATH, "w", encoding="utf-8") as f:
                f.write("\n".join(new_lines))
            print("[tester] 临时注入 python.exe 到 sensitive_parents")

        # 启动链: python → cmd 持续 35 秒
        code = (
            "import subprocess, time\n"
            "subprocess.Popen(['cmd','/c','ping -n 35 127.0.0.1 >nul'])\n"
            "time.sleep(35)\n"
        )
        subprocess.Popen([sys.executable, "-c", code])
        print("[tester] 已启动 python → cmd 链，约 35 秒")

    except Exception as e:
        raise RuntimeError(f"进程链启动失败: {e}")


def cleanup_all():
    # 清理临时文件
    for f in _tmp_files:
        try:
            os.remove(f)
        except Exception:
            pass
    _tmp_files.clear()

    # 关闭监听 socket
    global _listen_sock
    if _listen_sock is not None:
        try:
            _listen_sock.close()
        except Exception:
            pass
        _listen_sock = None

    # 删除注册表项
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run",
                            0, winreg.KEY_SET_VALUE) as k:
            try:
                winreg.DeleteValue(k, "POC_Test_Entry")
            except FileNotFoundError:
                pass
    except Exception:
        pass

    # 恢复剪贴板
    global _clip_backup
    try:
        if _clip_backup is not None:
            import win32clipboard
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                if _clip_backup:
                    win32clipboard.SetClipboardText(
                        _clip_backup, win32clipboard.CF_UNICODETEXT)
            finally:
                win32clipboard.CloseClipboard()
            _clip_backup = None
    except Exception:
        pass

    # 恢复 rules.yaml
    global _rules_backup
    if _rules_backup is not None:
        try:
            with open(RULES_PATH, "w", encoding="utf-8") as f:
                f.write(_rules_backup)
            _rules_backup = None
            print("[tester] 已恢复 rules.yaml")
        except Exception as e:
            print(f"[tester] 恢复 rules.yaml 失败: {e}")


# ==================== 构建测试列表 ====================
def build_tests():
    return [
        # ---------- 防护检测 ----------
        TestCase(
            tid="file_ps1",
            name="敏感目录创建 .ps1",
            category="自动",
            description="在 %TEMP% 创建空 .ps1 文件，应立即触发 file_created（critical 级）",
            trigger=trigger_file_ps1,
            expected_type="file_created",
            wait_sec=4.0,
        ),
        TestCase(
            tid="file_benign",
            name="敏感目录创建 .txt（负测试）",
            category="自动",
            description="在 %TEMP% 创建 .txt 文件，不应触发任何告警（验证扩展名过滤）",
            trigger=trigger_file_benign,
            expected_type="file_created",
            expect_match=False,
            wait_sec=4.0,
        ),
        TestCase(
            tid="net_listen",
            name="新增监听端口",
            category="自动",
            description="随机端口 LISTEN，10 秒内应触发 net_new_listen",
            trigger=trigger_net_listen,
            expected_type="net_new_listen",
            wait_sec=13.0,
        ),
        TestCase(
            tid="clipboard",
            name="超大剪贴板内容",
            category="自动",
            description="写入 12000 字符到剪贴板，3 秒内应触发 clipboard_large",
            trigger=trigger_clipboard,
            expected_type="clipboard_large",
            wait_sec=5.0,
        ),
        TestCase(
            tid="registry",
            name="注册表 Run 键变更",
            category="自动",
            description="写入 HKCU\\...\\Run\\POC_Test_Entry，应触发 registry_change 或 registry_high_risk",
            trigger=trigger_registry,
            expected_type="registry_change",
            wait_sec=6.0,
        ),
        TestCase(
            tid="process_chain",
            name="进程父子链异常",
            category="自动",
            description="启动 python → cmd 链并持续 35 秒。"
                        "需要等待主程序 proc_scan（30 秒周期）扫到。",
            trigger=trigger_process_chain,
            expected_type="process_chain_anomaly",
            wait_sec=40.0,
        ),

        # ---------- 交互功能（手动） ----------
        TestCase(
            tid="tray_minimize",
            name="关闭到托盘",
            category="手动",
            description="验证关闭按钮缩到系统托盘而不是退出",
            manual_steps=[
                "1. 在主窗口点击右上角关闭按钮",
                "2. 观察：窗口消失，系统托盘出现蓝色 'P' 图标",
                "3. 观察：出现气泡提示 '已最小化到系统托盘'",
            ],
        ),
        TestCase(
            tid="tray_restore",
            name="托盘恢复窗口",
            category="手动",
            description="验证双击托盘图标能恢复主窗口",
            manual_steps=[
                "1. 主窗口已隐藏到托盘（先完成上一项）",
                "2. 双击托盘图标",
                "3. 观察：主窗口恢复并出现在前台",
            ],
        ),
        TestCase(
            tid="theme_switch",
            name="主题切换（斜向扫光）",
            category="手动",
            description="验证标题栏三彩按钮切换主题并播放过渡动画",
            manual_steps=[
                "1. 点击标题栏右侧三彩圆点按钮",
                "2. 观察：旧界面从左上角开始斜向擦除",
                "3. 观察：扫过区域变为新主题色（蓝→绿→紫）",
                "4. 观察：饼图、波形、卡片边框同步变色",
            ],
        ),
        TestCase(
            tid="log_verify",
            name="日志链完整性校验",
            category="手动",
            description="验证设置卡片的日志链校验功能",
            manual_steps=[
                "1. 在底部设置卡片点击 '校验日志链'",
                "2. 观察：状态栏显示 '✓ 日志链完整，无篡改'",
            ],
        ),
        TestCase(
            tid="alert_query",
            name="告警历史查询",
            category="手动",
            description="验证右侧告警卡片的关键字/类型查询",
            manual_steps=[
                "1. 在告警卡片顶部关键字框输入 'file_created'",
                "2. 点 '查询'",
                "3. 观察：告警表只显示文件创建相关记录",
            ],
        ),
        TestCase(
            tid="report_export",
            name="导出 HTML 报告",
            category="手动",
            description="验证告警卡片的导出报告功能",
            manual_steps=[
                "1. 点告警卡片 '导出' 按钮",
                "2. 选择保存路径",
                "3. 观察：顶部 Toast 显示 '已保存到...'",
                "4. 用浏览器打开生成的 HTML",
                "5. 观察：报告包含资源、硬件、软件、告警全部内容",
            ],
        ),
        TestCase(
            tid="onboarding",
            name="重新查看隐私声明",
            category="手动",
            description="验证设置卡片能重新打开引导页",
            manual_steps=[
                "1. 点设置卡片 '隐私声明' 按钮",
                "2. 观察：弹出引导页，可翻页查看",
                "3. 关闭引导页",
            ],
        ),
        TestCase(
            tid="autostart",
            name="开机自启开关",
            category="手动",
            description="验证开机自启写读 HKCU\\Run",
            manual_steps=[
                "1. 勾选设置卡片 '开机自启'",
                "2. 打开 regedit，查看 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run",
                "3. 观察：出现 POC_HostMonitor 项，值是 python 路径 + --minimized",
                "4. 取消勾选，再查 regedit",
                "5. 观察：键值消失",
            ],
        ),

        # ---------- 物理触发（手动） ----------
        TestCase(
            tid="usb_insert",
            name="USB 存储插入",
            category="手动",
            description="需要真实 USB 设备",
            manual_steps=[
                "1. 插入一个 U 盘",
                "2. 等 10 秒",
                "3. 观察：告警表出现 usb_storage_inserted，显示设备名和容量",
                "4. 拔出 U 盘",
                "5. 观察：告警表出现 usb_storage_removed",
            ],
        ),
        TestCase(
            tid="camera_use",
            name="摄像头占用检测",
            category="手动",
            description="需要真实摄像头",
            manual_steps=[
                "1. 打开 Windows 相机应用 / 微信视频 / Zoom",
                "2. 等 5 秒",
                "3. 观察：左侧 '设备隐私' 卡片出现摄像头图标 '使用中'",
                "4. 观察：若应用不在白名单中，会弹出 privacy_violation 告警",
            ],
        ),
        TestCase(
            tid="audio_wave",
            name="音频波形可视化",
            category="手动",
            description="需要正在播放音乐",
            manual_steps=[
                "1. 用音乐播放器播放一首歌",
                "2. 观察：左侧 '音频监控' 卡片",
                "3. 波形：缓慢上下起伏，速度约 30fps",
                "4. 信息面板：RMS / PEAK / dBFS / 帧数 实时更新",
                "5. 状态行：🎤 设备名 @ 22050Hz",
            ],
        ),
    ]


# ==================== GUI ====================
DARK_QSS = """
* {
    font-family: "SimSun", "宋体", serif;
    color: #00D4FF;
}
QWidget {
    font-size: 13px;
    background-color: #0a1018;
}
QGroupBox {
    border: 1px solid rgba(0, 212, 255, 90);
    border-radius: 10px;
    margin-top: 8px;
    padding-top: 12px;
    font-weight: bold;
}
QGroupBox::title {
    color: #00E5FF;
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
QPushButton {
    background-color: rgba(0, 100, 180, 160);
    border: 1px solid rgba(0, 212, 255, 120);
    border-radius: 6px;
    padding: 6px 16px;
    color: #00E5FF;
}
QPushButton:hover { background-color: rgba(0, 150, 220, 200); }
QPushButton:disabled {
    background-color: rgba(40, 60, 80, 100);
    color: rgba(150, 180, 200, 120);
}
QListWidget {
    background-color: rgba(0, 8, 16, 160);
    border: 1px solid rgba(0, 212, 255, 60);
    border-radius: 8px;
    padding: 4px;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: rgba(0, 212, 255, 100);
    color: #ffffff;
}
QListWidget::item:hover:!selected {
    background-color: rgba(0, 212, 255, 40);
}
QTextEdit {
    background-color: rgba(0, 8, 16, 160);
    border: 1px solid rgba(0, 212, 255, 60);
    border-radius: 8px;
    padding: 8px;
    font-family: "Consolas", "SimSun";
    font-size: 12px;
}
QProgressBar {
    background-color: rgba(0, 8, 16, 160);
    border: 1px solid rgba(0, 212, 255, 60);
    border-radius: 6px;
    text-align: center;
    height: 20px;
}
QProgressBar::chunk {
    background-color: #00D4FF;
    border-radius: 5px;
}
"""


class TesterWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("POC 主机安全监控 · 检验工具")
        self.resize(1080, 720)
        self.setStyleSheet(DARK_QSS)

        self.tests = build_tests()
        self.current_test = None
        self._queue = []
        self._pending_baseline = 0.0
        self._pending_next = None
        self._wait_timer = None

        # 每次启动先跑一次清理，防止上次异常残留
        cleanup_all()

        self._build()
        self._refresh_status()
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start(3000)

    # ---------- 构建 ----------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # 顶部状态栏
        top = QFrame()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)

        self.lbl_main = QLabel("主程序: 检测中...")
        self.lbl_main.setStyleSheet(
            "QLabel { color: #FFB300; font-size: 13px; font-weight: bold; }")
        tl.addWidget(self.lbl_main)

        tl.addStretch(1)

        self.lbl_db = QLabel("数据库: --")
        tl.addWidget(self.lbl_db)

        tl.addSpacing(20)

        self.btn_run_all = QPushButton("▶ 运行全部自动测试")
        self.btn_run_all.clicked.connect(self._run_all)
        tl.addWidget(self.btn_run_all)

        self.btn_cleanup = QPushButton("🧹 手动清理")
        self.btn_cleanup.clicked.connect(self._manual_cleanup)
        tl.addWidget(self.btn_cleanup)

        root.addWidget(top)

        # 主分栏
        split = QSplitter(Qt.Horizontal)

        # 左侧：测试列表
        left = QGroupBox("测试用例")
        ll = QVBoxLayout(left)

        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_select)
        ll.addWidget(self.list_widget)

        # 分组显示
        auto_tests = [t for t in self.tests if t.category == "自动"]
        manual_tests = [t for t in self.tests if t.category == "手动"]

        self._add_group_header("🎯 防护检测（自动）")
        for t in auto_tests:
            self._add_test_item(t)
        self._add_group_header("🖱️ 交互功能（手动）")
        for t in manual_tests:
            self._add_test_item(t)

        split.addWidget(left)

        # 右侧：详情 + 结果
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)

        self.grp_detail = QGroupBox("测试详情")
        dl = QVBoxLayout(self.grp_detail)

        self.lbl_title = QLabel("← 请选择左侧测试用例")
        self.lbl_title.setStyleSheet(
            "QLabel { color: #00E5FF; font-size: 15px; font-weight: bold; }")
        dl.addWidget(self.lbl_title)

        self.lbl_desc = QLabel("")
        self.lbl_desc.setWordWrap(True)
        self.lbl_desc.setStyleSheet(
            "QLabel { color: #9ab8c8; font-size: 12px; }")
        dl.addWidget(self.lbl_desc)

        self.lbl_result = QLabel("")
        self.lbl_result.setWordWrap(True)
        self.lbl_result.setStyleSheet(
            "QLabel { font-size: 13px; font-weight: bold; padding: 6px; }")
        dl.addWidget(self.lbl_result)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        dl.addWidget(self.progress)

        self.btn_run = QPushButton("▶ 运行此测试")
        self.btn_run.clicked.connect(self._run_current)
        self.btn_run.setEnabled(False)
        dl.addWidget(self.btn_run)

        rl.addWidget(self.grp_detail)

        self.grp_log = QGroupBox("输出与匹配事件")
        log_l = QVBoxLayout(self.grp_log)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        log_l.addWidget(self.log)
        rl.addWidget(self.grp_log, 1)

        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 2)

        root.addWidget(split, 1)

        # 底部汇总
        self.lbl_summary = QLabel("等待开始...")
        self.lbl_summary.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 12px; "
            "padding: 6px; background: rgba(0, 8, 16, 160); "
            "border-radius: 6px; }")
        root.addWidget(self.lbl_summary)

    def _add_group_header(self, text):
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        item.setForeground(QColor("#00E5FF"))
        f = item.font()
        f.setBold(True)
        item.setFont(f)
        self.list_widget.addItem(item)

    def _add_test_item(self, test: TestCase):
        item = QListWidgetItem(f"  {test.name}")
        item.setData(Qt.UserRole, test.id)
        self.list_widget.addItem(item)

    def _refresh_status(self):
        running = is_main_running()
        if running:
            self.lbl_main.setText("主程序: ✅ 运行中")
            self.lbl_main.setStyleSheet(
                "QLabel { color: #00FF7F; font-size: 13px; font-weight: bold; }")
        else:
            self.lbl_main.setText("主程序: ❌ 未运行")
            self.lbl_main.setStyleSheet(
                "QLabel { color: #FF5252; font-size: 13px; font-weight: bold; }")

        self.lbl_db.setText(
            f"数据库: {db_event_count()} 条事件"
        )

    def _log(self, text, color=""):
        if color:
            self.log.append(f'<span style="color:{color};">{text}</span>')
        else:
            self.log.append(text)

    # ---------- 列表交互 ----------
    def _on_select(self, cur, _prev):
        if cur is None:
            return
        tid = cur.data(Qt.UserRole)
        if tid is None:
            return
        test = next((t for t in self.tests if t.id == tid), None)
        if test is None:
            return
        self.current_test = test
        self.lbl_title.setText(test.name)
        self.lbl_desc.setText(test.description)

        if test.category == "自动":
            self.btn_run.setEnabled(True)
            self.btn_run.setVisible(True)
            if test.passed is None:
                self.lbl_result.setText("尚未运行")
                self.lbl_result.setStyleSheet(
                    "QLabel { color: #9ab8c8; font-size: 13px; font-weight: bold; }")
            else:
                self._show_result(test)
        else:
            self.btn_run.setVisible(False)
            steps = "\n".join(test.manual_steps or [])
            self.lbl_desc.setText(test.description + "\n\n" + steps)
            self.lbl_result.setText("手动测试 — 请按说明在主程序中操作")
            self.lbl_result.setStyleSheet(
                "QLabel { color: #FFB300; font-size: 13px; font-weight: bold; }")

    def _show_result(self, test: TestCase):
        if test.passed is None:
            return
        if test.passed:
            self.lbl_result.setText(f"✅ 通过 — {test.message}")
            self.lbl_result.setStyleSheet(
                "QLabel { color: #00FF7F; font-size: 13px; "
                "font-weight: bold; padding: 6px; }")
        else:
            self.lbl_result.setText(f"❌ 失败 — {test.message}")
            self.lbl_result.setStyleSheet(
                "QLabel { color: #FF5252; font-size: 13px; "
                "font-weight: bold; padding: 6px; }")

    # ---------- 运行单个 ----------
    def _run_current(self):
        if self.current_test is None:
            return
        self._start_test(self.current_test, next_callback=None)

    def _run_all(self):
        self._queue = [t for t in self.tests if t.category == "自动"]
        self.btn_run_all.setEnabled(False)
        self._log("=" * 50, "#00E5FF")
        self._log(f"开始运行全部自动测试（共 {len(self._queue)} 项）", "#00E5FF")
        self._log("=" * 50, "#00E5FF")
        self._next_from_queue()

    def _next_from_queue(self):
        if not self._queue:
            self.btn_run_all.setEnabled(True)
            self._show_summary()
            return
        test = self._queue.pop(0)
        self._start_test(test, next_callback=self._next_from_queue)

    # ---------- 核心: 启动测试 ----------
    def _start_test(self, test: TestCase, next_callback=None):
        if not is_main_running():
            QMessageBox.warning(self, "主程序未运行",
                                "请先启动主程序 main.py，再运行测试。")
            if next_callback:
                next_callback()
            return

        self._log(f"\n▶ [{test.id}] {test.name}", "#00E5FF")

        # 保存基准
        self._pending_baseline = get_latest_db_ts()
        self._pending_next = next_callback
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.btn_run.setEnabled(False)
        self.btn_run_all.setEnabled(False)

        # 触发
        try:
            if test.trigger:
                test.trigger()
                self._log(f"  触发成功", "#9ab8c8")
        except Exception as e:
            test.passed = False
            test.message = f"触发失败: {e}"
            self._log(f"  ✗ {test.message}", "#FF5252")
            self._finish_test(test, schedule_next=True)
            return

        # 等待
        self._log(f"  等待 {test.wait_sec:.0f} 秒...", "#9ab8c8")
        duration_ms = int(test.wait_sec * 1000)
        self._progress_start = time.time()
        self._progress_duration = test.wait_sec

        self._progress_timer = QTimer(self)
        self._progress_timer.timeout.connect(self._update_progress)
        self._progress_timer.start(100)

        self._wait_timer = QTimer(self)
        self._wait_timer.setSingleShot(True)
        self._wait_timer.timeout.connect(lambda: self._verify_test(test))
        self._wait_timer.start(duration_ms)

    def _update_progress(self):
        elapsed = time.time() - self._progress_start
        pct = min(100, int(elapsed / self._progress_duration * 100))
        self.progress.setValue(pct)

    def _verify_test(self, test: TestCase):
        if hasattr(self, "_progress_timer"):
            self._progress_timer.stop()
        self.progress.setValue(100)

        matches = query_since(self._pending_baseline, test.expected_type)

        if test.expect_match:
            ok = len(matches) > 0
            if ok:
                test.passed = True
                test.message = f"检测到 {len(matches)} 条匹配事件"
                self._log(f"  ✅ {test.message}", "#00FF7F")
            else:
                test.passed = False
                test.message = "未检测到预期事件"
                self._log(f"  ❌ {test.message}", "#FF5252")
        else:
            ok = len(matches) == 0
            if ok:
                test.passed = True
                test.message = "未触发（符合负测试预期）"
                self._log(f"  ✅ {test.message}", "#00FF7F")
            else:
                test.passed = False
                test.message = f"意外触发 {len(matches)} 条事件"
                self._log(f"  ❌ {test.message}", "#FF5252")

        # 打印匹配详情
        for ts, t, payload in matches[:5]:
            ts_str = time.strftime("%H:%M:%S", time.localtime(ts))
            brief = payload[:120]
            self._log(f"    [{ts_str}] {t}  {brief}", "#6a8a9a")
        if len(matches) > 5:
            self._log(f"    ... 还有 {len(matches) - 5} 条", "#6a8a9a")

        # 刷新 UI
        if self.current_test is test:
            self._show_result(test)

        self._finish_test(test, schedule_next=True)

    def _finish_test(self, test: TestCase, schedule_next=False):
        self.progress.setVisible(False)
        self.btn_run.setEnabled(True)
        self.btn_run_all.setEnabled(True)

        # 清理这个测试的痕迹
        try:
            if test.cleanup:
                test.cleanup()
            cleanup_all()
        except Exception as e:
            print(f"[tester] cleanup error: {e}")

        # 刷新列表显示结果
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item and item.data(Qt.UserRole) == test.id:
                if test.passed is True:
                    item.setText(f"✅ {test.name}")
                    item.setForeground(QColor("#00FF7F"))
                elif test.passed is False:
                    item.setText(f"❌ {test.name}")
                    item.setForeground(QColor("#FF5252"))
                break

        if schedule_next and self._pending_next:
            cb = self._pending_next
            self._pending_next = None
            QTimer.singleShot(500, cb)

    def _show_summary(self):
        auto = [t for t in self.tests if t.category == "自动" and t.passed is not None]
        passed = sum(1 for t in auto if t.passed is True)
        failed = sum(1 for t in auto if t.passed is False)
        total = len(auto)
        self.lbl_summary.setText(
            f"自动测试汇总: {passed}/{total} 通过, {failed} 失败")
        self.lbl_summary.setStyleSheet(
            "QLabel { color: #00FF7F; font-size: 13px; "
            "font-weight: bold; padding: 6px; "
            "background: rgba(0, 8, 16, 160); border-radius: 6px; }")
        self._log("\n" + "=" * 50, "#00E5FF")
        self._log(f"自动测试完成: {passed} 通过 / {failed} 失败 / {total} 总数",
                  "#00FF7F" if failed == 0 else "#FFB300")
        self._log("=" * 50, "#00E5FF")

    def _manual_cleanup(self):
        cleanup_all()
        self._log("已执行手动清理", "#FFB300")

    def closeEvent(self, e):
        # 关闭时确保清理
        cleanup_all()
        e.accept()


def main():
    app = QApplication(sys.argv)
    w = TesterWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()