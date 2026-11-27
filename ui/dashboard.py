# ui/dashboard.py
# -*- coding: utf-8 -*-
import time
import os
import threading
from core.icon import load_app_icon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QScrollArea, QFrame, QLineEdit, QPushButton, QComboBox,
    QFileDialog, QApplication, QTabWidget,
)
from PySide6.QtCore import Qt, QTimer, QRectF, Signal, QEvent
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPixmap

from core.event_bus import bus
from core.config import APP_NAME
from core.config_store import store
from core import theme as theme_mod
from core.alert_level import beep_if_critical, color_of
from core.alert_dedup import deduper
from core.logger import logger
from core.scheduler import scheduler

from collectors.hardware import collect as collect_hardware, collect_software
from reports.exporter import save_report

from ui.widgets.title_bar import TitleBar
from ui.widgets.pie_chart import RingChart
from ui.widgets.card import Card
from ui.widgets.audio_info import AudioInfoPanel
from ui.widgets.waveform import Waveform
from ui.widgets.typing_info import TypingInfo
from ui.widgets.alert_toast import AlertToast
from ui.widgets.theme_sweep import ThemeSweep
from ui.widgets.trend_chart import TrendChart
from ui.widgets.settings_card import SettingsCard
from ui.widgets.acrylic import enable_acrylic, disable_acrylic


class Dashboard(QWidget):
    CORNER_RADIUS = 18
    RESIZE_MARGIN = 6

    # 尺寸
    BASE_W = 1220
    BASE_H = 740
    MIN_W  = 1000
    MIN_H  = 620

    # 窗口化全屏边距
    MAXIMIZE_MARGIN = 16

    # ---------- Signals（必须类属性） ----------
    info_ready  = Signal(object, object)
    export_done = Signal(str, bool, str)   # path, ok, err

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(load_app_icon())
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        # ---------- 状态 ----------
        self._normal_geom = None
        self._maximized = False
        self._bg_pixmap = None
        self._allow_close = False
        self._tray = None
        self._toast = None
        self._sweep = None
        self._exporting = False

        # 缓存（供导出使用）
        self._cached_hw = None
        self._cached_sw = None

        # 最近一次采集数据
        self._last_metrics = {"cpu": 0, "mem": 0, "disk": 0,
                              "net_sent_kb": 0, "net_recv_kb": 0}
        self._last_privacy = {"webcam": [], "microphone": []}
        self._last_net = {"listening": [], "established": [], "topn": []}
        self._last_gpu = []
        self._last_temp = []

        # ---------- 主题 ----------
        self._theme_name = store.get("theme", "blue")
        theme_mod.set_current(self._theme_name)
        self.setStyleSheet(theme_mod.build_qss(self._theme_name))

        # ---------- 窗口几何 ----------
        self._restore_geometry()

        # ---------- 背景重建 debounce ----------
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._rebuild_bg)

        # ---------- 信号连接 ----------
        self.info_ready.connect(self._on_info_ready)
        self.export_done.connect(self._on_export_done)

        # ---------- UI ----------
        self._build()
        self._wire()

        self._toast = AlertToast(self)
        self._sweep = ThemeSweep(self)

        QTimer.singleShot(120, self._enable_glass)
        QTimer.singleShot(300, self._load_info_async)

    # ==================== 窗口几何 ====================
    def _restore_geometry(self):
        win = store.window()
        saved_w = win.get("w")
        saved_h = win.get("h")

        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            self.resize(self.BASE_W, self.BASE_H)
            return
        avail = screen.availableGeometry()

        if not saved_w or not saved_h:
            target_w = max(self.MIN_W, min(self.BASE_W, int(avail.width() * 0.85)))
            target_h = max(self.MIN_H, min(self.BASE_H, int(avail.height() * 0.85)))
            x = avail.x() + (avail.width() - target_w) // 2
            y = avail.y() + (avail.height() - target_h) // 2
            self.setGeometry(x, y, target_w, target_h)
        else:
            w = max(self.MIN_W, min(saved_w, avail.width() - 40))
            h = max(self.MIN_H, min(saved_h, avail.height() - 40))
            x = max(avail.x(), min(win.get("x", 100),
                                     avail.x() + avail.width() - w))
            y = max(avail.y(), min(win.get("y", 100),
                                     avail.y() + avail.height() - h))
            self.setGeometry(x, y, w, h)

            if win.get("maximized"):
                QTimer.singleShot(150, self._toggle_max)

    def _fit_to_screen(self):
        if self._maximized:
            return
        screen = QApplication.screenAt(self.frameGeometry().center()) \
                 or QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        g = self.geometry()
        w = max(self.MIN_W, min(g.width(), avail.width() - 20))
        h = max(self.MIN_H, min(g.height(), avail.height() - 20))
        x = max(avail.x(), min(g.x(), avail.x() + avail.width() - w))
        y = max(avail.y(), min(g.y(), avail.y() + avail.height() - h))
        if (x, y, w, h) != (g.x(), g.y(), g.width(), g.height()):
            self.setGeometry(x, y, w, h)

    # ==================== 毛玻璃 ====================
    def _enable_glass(self):
        if not store.get("acrylic_enabled", True):
            print("[dashboard] 毛玻璃已禁用（配置开关）")
            return
        tint = theme_mod.current().get("tint_argb", 0x80220808)
        enable_acrylic(self, tint_argb=tint)

    def _apply_acrylic_setting(self, enabled: bool):
        """设置卡片里切换毛玻璃时调用"""
        if enabled:
            tint = theme_mod.current().get("tint_argb", 0x80220808)
            enable_acrylic(self, tint_argb=tint)
        else:
            disable_acrylic(self)

    # ==================== 构建 ====================
    def _build(self):
        t = theme_mod.current()
        pc = QColor(t["primary"])
        r, g, b = pc.red(), pc.green(), pc.blue()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 标题栏
        self.title_bar = TitleBar(APP_NAME)
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.maximize_clicked.connect(self._toggle_max)
        self.title_bar.close_clicked.connect(self.close)
        self.title_bar.theme_clicked.connect(self._switch_theme)
        self.title_bar.set_accent(t["primary"])
        root.addWidget(self.title_bar)

        main = QWidget()
        mv = QVBoxLayout(main)
        mv.setContentsMargins(14, 6, 14, 12)
        mv.setSpacing(10)

        cols = QHBoxLayout()
        cols.setSpacing(12)

        # ============ 左列 ============
        left = QVBoxLayout()
        left.setSpacing(10)

        # 系统资源
        res_card = Card("◆ 系统资源")
        rh = QHBoxLayout()
        rh.setSpacing(10)
        self.ring_cpu = RingChart("CPU", t["primary"])
        self.ring_mem = RingChart("MEM", t["primary2"])
        self.ring_disk = RingChart("DISK", t["primary3"])
        for rch in (self.ring_cpu, self.ring_mem, self.ring_disk):
            rh.addWidget(rch)

        ind = QVBoxLayout()
        ind.setSpacing(4)
        self.lbl_cpu = QLabel("CPU : --")
        self.lbl_mem = QLabel("MEM : --")
        self.lbl_disk = QLabel("DISK: --")
        self.lbl_net = QLabel("NET : --")
        self.lbl_idle = QLabel("IDLE: --")
        self.lbl_self = QLabel("SELF: --")
        self.lbl_self.setStyleSheet(
            f"QLabel {{ color: {t['primary3']}; font-size: 10px; }}")
        for w in (self.lbl_cpu, self.lbl_mem, self.lbl_disk,
                  self.lbl_net, self.lbl_idle, self.lbl_self):
            f = w.font()
            f.setPointSize(10)
            w.setFont(f)
            ind.addWidget(w)
        ind.addStretch(1)
        rh.addLayout(ind, 1)
        res_card.addLayout(rh)
        left.addWidget(res_card, 2)

        # 趋势图
        trend_card = Card("◆ 资源趋势（10 分钟）")
        self.trend = TrendChart()
        trend_card.addWidget(self.trend)
        left.addWidget(trend_card, 2)

        # 音频
        audio_card = Card("◆ 音频监控")
        self.audio_status = QLabel("状态: 初始化中...")
        self.audio_status.setStyleSheet(
            f"QLabel {{ color: {t['primary']}; font-size: 12px; padding: 2px; }}")
        audio_card.addWidget(self.audio_status)

        self.audio_info = AudioInfoPanel()
        audio_card.addWidget(self.audio_info)

        self.waveform = Waveform()
        if hasattr(self.waveform, "set_accent"):
            self.waveform.set_accent(t["wave"])
        audio_card.addWidget(self.waveform, 3)
        left.addWidget(audio_card, 3)

        # 设备隐私
        privacy_card = Card("◆ 设备隐私")
        self.privacy_table = QTableWidget(0, 4)
        self.privacy_table.setHorizontalHeaderLabels(["设备", "应用", "状态", "开始"])
        self.privacy_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.privacy_table.verticalHeader().setVisible(False)
        self.privacy_table.setShowGrid(False)
        self.privacy_table.setAlternatingRowColors(True)
        privacy_card.addWidget(self.privacy_table)
        left.addWidget(privacy_card, 2)

        cols.addLayout(left, 55)

        # ============ 右列 ============
        right = QVBoxLayout()
        right.setSpacing(10)

        # 扩展信息
        ext_card = Card("◆ GPU · 温度 · 网络")
        ext_box = QVBoxLayout()
        ext_box.setSpacing(3)
        self.gpu_lbl = QLabel("GPU: --")
        self.temp_lbl = QLabel("温度: --")
        self.net_lbl = QLabel("监听: --  外联: --")
        self.topn_lbl = QLabel("Top: --")
        for w in (self.gpu_lbl, self.temp_lbl, self.net_lbl, self.topn_lbl):
            w.setStyleSheet(
                f"QLabel {{ color: {t['primary']}; font-size: 12px; }}")
            ext_box.addWidget(w)
        ext_card.addLayout(ext_box)
        right.addWidget(ext_card, 0)

        # 硬件 & 软件合并卡片（tab）
        self.hw_typing = TypingInfo()
        self.sw_typing = TypingInfo()

        hw_sw_card = Card("◆ 硬件 & 软件信息")
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{
                border: none;
                background: transparent;
            }}
            QTabBar::tab {{
                background: rgba({r},{g},{b},30);
                color: {t['primary']};
                padding: 4px 16px;
                border-radius: 6px;
                margin-right: 4px;
                font-size: 12px;
                font-family: "SimSun";
            }}
            QTabBar::tab:selected {{
                background: rgba({r},{g},{b},95);
                color: {t['primary2']};
                font-weight: bold;
            }}
            QTabBar::tab:hover:!selected {{
                background: rgba({r},{g},{b},55);
            }}
        """)
        tabs.addTab(self._make_scroll_page(self.hw_typing), "硬件信息")
        tabs.addTab(self._make_scroll_page(self.sw_typing), "软件 / 系统")
        hw_sw_card.addWidget(tabs)
        right.addWidget(hw_sw_card, 2)

        # 安全告警
        alert_card = Card("◆ 安全告警")
        alert_card.setMaximumHeight(280)

        qh = QHBoxLayout()
        qh.setSpacing(6)
        self.q_keyword = QLineEdit()
        self.q_keyword.setPlaceholderText("关键字…")
        self.q_keyword.returnPressed.connect(self._do_query)
        self.q_type = QComboBox()
        self.q_type.addItems([
            "全部",
            "process_chain_anomaly", "registry_high_risk",
            "suspicious_process", "privacy_violation",
            "net_new_listen", "net_new_connection",
            "persistence_ifeo", "persistence_startup", "persistence_schtask",
        ])
        self.q_btn = QPushButton("查询")
        self.q_btn.clicked.connect(self._do_query)
        self.q_export = QPushButton("导出")
        self.q_export.clicked.connect(self._export_report)
        qh.addWidget(self.q_keyword, 2)
        qh.addWidget(self.q_type, 1)
        qh.addWidget(self.q_btn)
        qh.addWidget(self.q_export)
        alert_card.addLayout(qh)

        self.alert_table = QTableWidget(0, 3)
        self.alert_table.setHorizontalHeaderLabels(["时间", "类型", "详情"])
        self.alert_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.alert_table.verticalHeader().setVisible(False)
        self.alert_table.setShowGrid(False)
        self.alert_table.setAlternatingRowColors(True)
        alert_card.addWidget(self.alert_table)
        right.addWidget(alert_card, 1)

        cols.addLayout(right, 45)
        mv.addLayout(cols, 3)

        # 设置卡片
        try:
            self.settings_card = SettingsCard()
            mv.addWidget(self.settings_card)
        except Exception as e:
            print(f"[dashboard] settings_card 创建失败: {e}")

        root.addWidget(main, 1)

    def _make_scroll_page(self, widget):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.setWidget(widget)
        return scroll

    # ==================== 信号 ====================
    def _wire(self):
        bus.metrics.connect(self.on_metrics)
        bus.metrics_self.connect(self.on_self_metrics)
        bus.privacy.connect(self.on_privacy)
        bus.activity.connect(self.on_activity)
        bus.audio_waveform.connect(self.waveform.set_waveform)
        bus.audio_stats.connect(self.audio_info.update_stats)
        bus.audio_status.connect(self.on_audio_status)
        bus.gpu_stats.connect(self.on_gpu)
        bus.temp_stats.connect(self.on_temp)
        bus.net_snapshot.connect(self.on_net)

        deduper.bind(lambda a, is_summary=False:
                     QTimer.singleShot(0, lambda: self.on_alert(a)))
        bus.alert.connect(deduper.feed)

    # ==================== 信息采集 ====================
    def _load_info_async(self):
        def _work():
            hw, sw = {}, {}
            try:
                hw = collect_hardware()
            except Exception:
                import traceback
                print("[info] 硬件采集失败:")
                traceback.print_exc()
            try:
                sw = collect_software()
            except Exception:
                import traceback
                print("[info] 软件采集失败:")
                traceback.print_exc()
            print(f"[info] 硬件 {len(hw)} 项, 软件 {len(sw)} 项")
            self.info_ready.emit(hw, sw)
        threading.Thread(target=_work, daemon=True).start()

    def _on_info_ready(self, hw, sw):
        # 缓存供导出使用
        self._cached_hw = hw
        self._cached_sw = sw
        # 两个 tab 同时开始打字
        self.hw_typing.set_items(list(hw.items()))
        self.sw_typing.set_items(list(sw.items()))

    # ==================== 槽 ====================
    def on_metrics(self, m):
        self._last_metrics = dict(m)
        self.ring_cpu.animate_to(m["cpu"])
        self.ring_mem.animate_to(m["mem"])
        self.ring_disk.animate_to(m["disk"])
        self.lbl_cpu.setText(f"CPU : {m['cpu']:5.1f}%")
        self.lbl_mem.setText(f"MEM : {m['mem']:5.1f}%")
        self.lbl_disk.setText(f"DISK: {m['disk']:5.1f}%")
        self.lbl_net.setText(
            f"NET : ↓{m['net_recv_kb']:.0f} ↑{m['net_sent_kb']:.0f}K/s")

    def on_self_metrics(self, m):
        self.lbl_self.setText(
            f"SELF: CPU {m['cpu']:.1f}%  "
            f"MEM {m['mem_mb']:.0f}MB  "
            f"线程 {m['threads']}  "
            f"DB {m['db_mb']:.1f}MB")

    def on_privacy(self, payload):
        self._last_privacy = payload
        rows = []
        for label, key in (("摄像头", "webcam"), ("麦克风", "microphone")):
            for item in payload.get(key, []):
                if not item.get("using"):
                    continue
                ts = item.get("last_start", 0)
                started = time.strftime("%H:%M:%S",
                                        time.localtime(ts)) if ts else "-"
                rows.append((label, item["app"], "使用中", started))
        self.privacy_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                it = QTableWidgetItem(str(val))
                if c == 2:
                    it.setForeground(QColor(theme_mod.current()["primary2"]))
                self.privacy_table.setItem(r, c, it)

    def on_activity(self, idle):
        self.lbl_idle.setText(f"IDLE: {idle}s" if idle >= 0 else "IDLE: N/A")

    def on_audio_status(self, msg):
        self.audio_status.setText(f"状态: {msg}")

    def on_gpu(self, stats):
        self._last_gpu = list(stats) if stats else []
        if not stats:
            self.gpu_lbl.setText("GPU: N/A")
            return
        g = stats[0]
        if g["util"] < 0:
            mem = f"{g['mem_total']:.0f}MB" if g["mem_total"] else "?"
            self.gpu_lbl.setText(f"GPU: {g['name'][:30]} ({mem})")
        else:
            temp = f"  {g['temp']}°C" if g["temp"] > 0 else ""
            self.gpu_lbl.setText(
                f"GPU: {g['util']}%  "
                f"显存 {g['mem_used']:.0f}/{g['mem_total']:.0f}MB{temp}")

    def on_temp(self, items):
        self._last_temp = list(items) if items else []
        if not items:
            self.temp_lbl.setText("温度: 主板不支持")
            return
        self.temp_lbl.setText(
            "温度: " + "  ".join(f"{t['zone']} {t['celsius']}°C"
                                for t in items[:3]))

    def on_net(self, snap):
        self._last_net = dict(snap)
        listen = snap.get("listening", [])
        estab = snap.get("established", [])
        self.net_lbl.setText(f"监听: {len(listen)}  外联: {len(estab)}")
        topn = snap.get("topn", [])
        if topn:
            self.topn_lbl.setText(
                "Top: " + "  ".join(f"{t['name']}({t['count']})"
                                    for t in topn[:3]))

    def on_alert(self, a):
        ts = time.strftime("%H:%M:%S",
                           time.localtime(a.get("ts", time.time())))
        kind = a.get("type", "?")
        detail = self._fmt_alert(a)

        row = self.alert_table.rowCount()
        self.alert_table.insertRow(row)
        self.alert_table.setItem(row, 0, QTableWidgetItem(ts))
        self.alert_table.setItem(row, 1, QTableWidgetItem(kind))
        self.alert_table.setItem(row, 2, QTableWidgetItem(detail))

        if a.get("severity") in ("warning", "critical"):
            col = QColor(color_of(a))
            for c in range(3):
                item = self.alert_table.item(row, c)
                if item:
                    item.setForeground(col)

        self.alert_table.scrollToBottom()
        while self.alert_table.rowCount() > 200:
            self.alert_table.removeRow(0)

        if a.get("severity") == "critical":
            beep_if_critical(a)
            if self._toast is not None:
                self._toast.show_alert(a, detail)
            bus.alert_high.emit(a)

    @staticmethod
    def _fmt_alert(a):
        t = a.get("type")
        if t == "privacy_violation":
            return f"{a['device']} 被 {a['app']} 使用"
        if t == "registry_change":
            parts = []
            if a.get("added"):   parts.append(f"+{len(a['added'])}")
            if a.get("removed"): parts.append(f"-{len(a['removed'])}")
            if a.get("changed"): parts.append(f"~{len(a['changed'])}")
            return f"{a['path']}  [{', '.join(parts)}]"
        if t == "registry_high_risk":
            return f"高危: {a['path']} :: {a['value']}"
        if t == "suspicious_process":
            return "; ".join(f"{i['name']}({i['pid']})"
                             for i in a.get("items", []))
        if t == "process_chain_anomaly":
            return a.get("reason", "")
        if t == "persistence_ifeo":
            items = a.get("items", [])
            return "; ".join(f"{i['target']} → {i['debugger']}"
                             for i in items[:3])
        if t == "persistence_startup":
            return f"启动项 {len(a.get('items', []))} 个"
        if t == "persistence_schtask":
            return f"非微软计划任务 {len(a.get('items', []))} 个"
        if t == "net_new_listen":
            items = a.get("items", [])
            return "; ".join(f"{i['ip']}:{i['port']}" for i in items[:5])
        if t == "net_new_connection":
            return f"新增外联 {len(a.get('items', []))} 条"
        if t == "file_created":
            return a.get("path", "")
        if t == "clipboard_large":
            return f"剪贴板 {a.get('format','')} {a.get('length',0)}"
        if t == "usb_storage_inserted":
            return f"USB 插入: {a.get('name','')}"
        if t == "long_idle":
            return f"空闲 {a['idle_seconds']} 秒"
        return str(a.get("reason", ""))

    # ==================== 查询 / 导出 ====================
    def _do_query(self):
        kw = self.q_keyword.text().strip()
        t = self.q_type.currentText()
        tf = "" if t == "全部" else t
        rows = logger.query(keyword=kw, type_filter=tf, limit=200)
        self.alert_table.setRowCount(0)
        for ts, kind, payload in rows:
            r = self.alert_table.rowCount()
            self.alert_table.insertRow(r)
            self.alert_table.setItem(r, 0, QTableWidgetItem(
                time.strftime("%m-%d %H:%M:%S", time.localtime(ts))))
            self.alert_table.setItem(r, 1, QTableWidgetItem(kind))
            self.alert_table.setItem(r, 2, QTableWidgetItem(payload[:200]))

    def _export_report(self):
        # 防重入
        if self._exporting:
            if self._toast:
                self._toast.show_alert(
                    {"type": "导出报告", "severity": "info"},
                    "正在生成报告，请稍候...")
            return

        # 用非原生对话框，避免无边框窗口上的显示异常
        from PySide6.QtWidgets import QFileDialog
        default_path = os.path.abspath(
            f"poc_report_{time.strftime('%Y%m%d_%H%M%S')}.html")
        dlg = QFileDialog(self, "保存报告", default_path, "HTML (*.html)")
        dlg.setOption(QFileDialog.DontUseNativeDialog, True)
        dlg.setAcceptMode(QFileDialog.AcceptSave)
        dlg.setDefaultSuffix("html")
        if dlg.exec() != QFileDialog.Accepted:
            return
        files = dlg.selectedFiles()
        if not files:
            return
        path = files[0]
        if not path:
            return

        # 立即返回，整个导出流程（含 logger.query / WMI）都在子线程
        self._exporting = True
        if self._toast:
            self._toast.show_alert(
                {"type": "导出报告", "severity": "info"},
                "正在生成报告，请稍候...")

        threading.Thread(
            target=self._export_worker,
            args=(path,),
            daemon=True,
        ).start()

    def _export_worker(self, path: str):
        """子线程：所有阻塞操作都在这里

        包括:
            - logger.query（SQLite，可能等锁）
            - collect_hardware / collect_software（WMI，可能慢）
            - save_report（文件 IO）
        """
        try:
            # 组装快照 —— 全部在子线程
            snap = {
                "metrics":  dict(self._last_metrics),
                "privacy":  dict(self._last_privacy),
                "net":      dict(self._last_net),
                "gpu":      list(self._last_gpu),
                "temp":     list(self._last_temp),
                "alerts":   logger.query(limit=200),
                "hardware": self._cached_hw if self._cached_hw else collect_hardware(),
                "software": self._cached_sw if self._cached_sw else collect_software(),
            }
            save_report(snap, path)
            self.export_done.emit(path, True, "")
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.export_done.emit(path, False, str(e))

    def _on_export_done(self, path: str, ok: bool, err: str):
        """子线程 → 主线程回调（Qt Signal 自动切线程）"""
        self._exporting = False
        if self._toast:
            if ok:
                self._toast.show_alert(
                    {"type": "导出报告", "severity": "info"},
                    f"已保存到 {path}")
            else:
                self._toast.show_alert(
                    {"type": "导出报告", "severity": "critical"},
                    f"导出失败: {err}")

    # ==================== 主题切换 ====================
    def _switch_theme(self):
        old_pixmap = self.grab()

        order = ["blue", "green", "purple"]
        idx = order.index(self._theme_name) if self._theme_name in order else 0
        self._theme_name = order[(idx + 1) % len(order)]
        theme_mod.set_current(self._theme_name)
        t = theme_mod.current()

        self.setStyleSheet(theme_mod.build_qss(self._theme_name))
        self.title_bar.set_accent(t["primary"])

        self.ring_cpu.color = QColor(t["primary"])
        self.ring_mem.color = QColor(t["primary2"])
        self.ring_disk.color = QColor(t["primary3"])
        for rch in (self.ring_cpu, self.ring_mem, self.ring_disk):
            rch.update()

        if hasattr(self.waveform, "set_accent"):
            self.waveform.set_accent(t["wave"])

        for w in (self.gpu_lbl, self.temp_lbl, self.net_lbl, self.topn_lbl):
            w.setStyleSheet(f"QLabel {{ color: {t['primary']}; font-size: 12px; }}")
        self.audio_status.setStyleSheet(
            f"QLabel {{ color: {t['primary']}; font-size: 12px; padding: 2px; }}")

        if store.get("acrylic_enabled", True):
            enable_acrylic(self, tint_argb=t.get("tint_argb", 0x80220808))

        self._rebuild_bg()

        if self._sweep is not None:
            self._sweep.start(old_pixmap, duration_ms=900)

        store.set("theme", self._theme_name)
        store.save()

    # ==================== 关闭 / 托盘 ====================
    def closeEvent(self, e):
        if self._allow_close or self._tray is None:
            self._allow_close = True
            self._save_geometry()
            e.accept()
            return
        e.ignore()
        self.hide()
        try:
            self._tray.showMessage(
                APP_NAME,
                "程序已最小化到系统托盘，双击图标恢复。",
                1, 2000)
        except Exception:
            pass

    def _quit_app(self):
        self._allow_close = True
        self._save_geometry()
        self.close()

    def _save_geometry(self):
        if self._maximized and self._normal_geom:
            g = self._normal_geom
            store.set_window(g.x(), g.y(), g.width(), g.height(), True)
        else:
            store.set_window(self.x(), self.y(),
                             self.width(), self.height(), False)
        store.set("theme", self._theme_name)
        store.save()

    # ==================== 可见性 ====================
    def showEvent(self, e):
        super().showEvent(e)
        scheduler.set_mode("active")
        if hasattr(self, "waveform"):
            self.waveform.resume()
        if hasattr(self, "trend"):
            self.trend.resume()
        QTimer.singleShot(80, self._fit_to_screen)

    def hideEvent(self, e):
        super().hideEvent(e)
        scheduler.set_mode("hidden")
        if hasattr(self, "waveform"):
            self.waveform.pause()
        if hasattr(self, "trend"):
            self.trend.pause()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            if self.isMinimized():
                scheduler.set_mode("hidden")
                if hasattr(self, "waveform"):
                    self.waveform.pause()
                if hasattr(self, "trend"):
                    self.trend.pause()
            else:
                scheduler.set_mode("active")
                if hasattr(self, "waveform"):
                    self.waveform.resume()
                if hasattr(self, "trend"):
                    self.trend.resume()

    # ==================== 窗口化全屏 ====================
    def _toggle_max(self):
        if self._maximized:
            if self._normal_geom:
                self.setGeometry(self._normal_geom)
            self._maximized = False
            self.title_bar.set_maximized(False)
        else:
            self._normal_geom = self.geometry()

            center = self.frameGeometry().center()
            screen = QApplication.screenAt(center) or QApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                m = self.MAXIMIZE_MARGIN
                self.setGeometry(
                    avail.x() + m,
                    avail.y() + m,
                    avail.width() - 2 * m,
                    avail.height() - 2 * m,
                )

            self._maximized = True
            self.title_bar.set_maximized(True)

        self._rebuild_bg()

    # ==================== 圆角背景 ====================
    def resizeEvent(self, e):
        # debounce 400ms，避免拖动/拉伸频繁重建
        self._resize_timer.start(400)
        super().resizeEvent(e)

    def _rebuild_bg(self):
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)

        r = QRectF(0, 0, w, h)
        path = QPainterPath()
        path.addRoundedRect(r, self.CORNER_RADIUS, self.CORNER_RADIUS)

        primary = QColor(theme_mod.current()["primary"])
        primary.setAlpha(80)
        p.fillPath(path, QColor(2, 6, 12, 80))
        p.setPen(primary)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()

        self._bg_pixmap = pm
        self.update()

    def paintEvent(self, e):
        if self._bg_pixmap is None:
            return
        painter = QPainter(self)
        if (self._bg_pixmap.width() != self.width() or
                self._bg_pixmap.height() != self.height()):
            painter.drawPixmap(self.rect(), self._bg_pixmap)
        else:
            painter.drawPixmap(0, 0, self._bg_pixmap)

    # ==================== 边缘缩放 ====================
    def _edge_at(self, pos):
        m = self.RESIZE_MARGIN
        w, h = self.width(), self.height()
        e = Qt.Edges()
        if pos.x() <= m:      e |= Qt.LeftEdge
        if pos.x() >= w - m:  e |= Qt.RightEdge
        if pos.y() <= m:      e |= Qt.TopEdge
        if pos.y() >= h - m:  e |= Qt.BottomEdge
        return e

    def _cursor_for(self, e):
        if (e & Qt.LeftEdge and e & Qt.TopEdge) or \
           (e & Qt.RightEdge and e & Qt.BottomEdge):
            return Qt.SizeFDiagCursor
        if (e & Qt.RightEdge and e & Qt.TopEdge) or \
           (e & Qt.LeftEdge and e & Qt.BottomEdge):
            return Qt.SizeBDiagCursor
        if e & (Qt.LeftEdge | Qt.RightEdge):
            return Qt.SizeHorCursor
        if e & (Qt.TopEdge | Qt.BottomEdge):
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def mouseMoveEvent(self, e):
        if self._maximized:
            return
        edges = self._edge_at(e.position().toPoint())
        cur = self._cursor_for(edges) if edges else Qt.ArrowCursor
        if self.cursor().shape() != cur:
            self.setCursor(cur)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self._maximized:
            edges = self._edge_at(e.position().toPoint())
            if edges:
                wh = self.windowHandle()
                if wh:
                    wh.startSystemResize(edges)