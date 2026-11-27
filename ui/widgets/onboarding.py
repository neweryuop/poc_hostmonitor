# ui/widgets/onboarding.py
# -*- coding: utf-8 -*-
"""首启动引导页：功能介绍 + 隐私声明 + 用户同意

设计原则:
    1. 用户必须先同意才能使用，不同意就退出
    2. 隐私声明明确"采什么/不采什么/存哪里/是否联网"
    3. 同意结果持久化，版本号变化时重新询问
"""
from core.icon import load_app_icon
from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QCheckBox, QStackedWidget,
    QSpacerItem, QSizePolicy, QScrollArea, QFrame,
)
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPixmap, QPen

from core.config_store import store
from ui.widgets.acrylic import enable_acrylic


ONBOARDING_VERSION = "1.0.0"


DARK_QSS = """
* {
    font-family: "SimSun", "宋体", serif;
    color: #00D4FF;
}
QWidget {
    font-size: 13px;
    background: transparent;
}
QLabel { background: transparent; }
QCheckBox {
    font-size: 14px;
    color: #00E5FF;
    spacing: 8px;
    background: transparent;
}
QCheckBox::indicator {
    width: 18px; height: 18px;
    border: 1px solid rgba(0, 212, 255, 150);
    border-radius: 4px;
    background: rgba(0, 8, 16, 160);
}
QCheckBox::indicator:checked {
    background: rgba(0, 212, 255, 180);
    border: 1px solid #00D4FF;
}
QPushButton {
    background-color: rgba(0, 100, 180, 160);
    border: 1px solid rgba(0, 212, 255, 120);
    border-radius: 8px;
    padding: 8px 20px;
    color: #00E5FF;
    font-size: 13px;
    min-width: 90px;
}
QPushButton:hover { background-color: rgba(0, 150, 220, 200); }
QPushButton:disabled {
    background-color: rgba(40, 60, 80, 100);
    color: rgba(150, 180, 200, 120);
}
QScrollBar:vertical {
    background: transparent; width: 8px; margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(0, 212, 255, 110);
    border-radius: 4px; min-height: 26px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollArea { background: transparent; border: none; }
"""


# ==================== 页面内容 ====================
WELCOME_HTML = """
<h1 style='color:#00E5FF; font-size:26px; margin-bottom:12px;'>
    POC 主机安全监控
</h1>
<p style='color:#00D4FF; font-size:14px; line-height:170%;'>
    这是一个<b>个人主机安全监控工具</b>，用于观察本机的<br>
    资源使用、隐私设备占用、异常进程和持久化变化。
</p>
<p style='color:#6a8a9a; font-size:12px; margin-top:30px;'>
    本向导共 4 步，请依次阅读。<br>
    完成后需要勾选同意才能使用。
</p>
"""

FEATURES_HTML = """
<h2 style='color:#00E5FF; font-size:20px;'>◆ 你能看到什么</h2>

<h3 style='color:#00D4FF; font-size:14px; margin-top:18px;'>📊 资源监控</h3>
<p style='line-height:170%;'>
    CPU / 内存 / 磁盘 / 网络速率实时图表<br>
    10 分钟历史趋势曲线
</p>

<h3 style='color:#00D4FF; font-size:14px; margin-top:14px;'>🛡️ 隐私设备</h3>
<p style='line-height:170%;'>
    谁正在使用摄像头和麦克风（来自 Windows 隐私记录）<br>
    扬声器音频电平波形可视化
</p>

<h3 style='color:#00D4FF; font-size:14px; margin-top:14px;'>🔍 安全检测</h3>
<p style='line-height:170%;'>
    进程父子链异常（如 Word → PowerShell）<br>
    敏感目录新增可执行文件<br>
    自启动项 / 计划任务 / IFEO 劫持<br>
    新增监听端口和外联连接<br>
    USB 存储插入 / 拔出
</p>

<h3 style='color:#00D4FF; font-size:14px; margin-top:14px;'>💻 硬件软件信息</h3>
<p style='line-height:170%;'>
    CPU / 主板 / BIOS / 显卡 / 内存条 / 物理磁盘<br>
    系统版本 / 安装时间 / 运行时长 / 已装软件数
</p>
"""

PRIVACY_HTML = """
<h2 style='color:#00E5FF; font-size:20px;'>◆ 隐私声明</h2>
<p style='color:#FFB300; font-size:13px; margin-top:8px;'>
    请仔细阅读以下内容，这关系到你的数据安全。
</p>

<h3 style='color:#4CAF50; font-size:14px; margin-top:18px;'>✅ 本工具采集（仅本地存储）</h3>
<p style='line-height:170%;'>
    · 进程名称、PID、父进程 PID、可执行文件路径<br>
    · 网络连接的 IP 和端口（不含数据内容）<br>
    · 注册表 Run/RunOnce/Winlogon/Services 的<b>键值名称</b><br>
    · 敏感目录新增文件的路径和大小（不读取内容）<br>
    · 摄像头/麦克风的占用状态（哪个应用在用）<br>
    · 扬声器音频的<b>电平数值</b>（不采集音频内容）<br>
    · 键鼠活跃度（只统计空闲秒数，不记录按键）<br>
    · 剪贴板的格式和长度（不读取内容）<br>
    · 硬件型号、操作系统版本、运行时长
</p>

<h3 style='color:#FF5252; font-size:14px; margin-top:18px;'>❌ 本工具绝不采集</h3>
<p style='line-height:170%;'>
    · 键盘输入内容（不装钩子、不记录按键）<br>
    · 屏幕截图、摄像头画面、麦克风音频<br>
    · 剪贴板的具体内容<br>
    · 文件内容（只记录文件路径和大小）<br>
    · 密码、Cookie、浏览记录<br>
    · 任何个人身份信息
</p>

<h3 style='color:#00D4FF; font-size:14px; margin-top:18px;'>💾 数据存储</h3>
<p style='line-height:170%;'>
    · 所有数据存储在本地 SQLite 数据库<br>
    · 配置文件存储在 <code style='color:#00E5FF;'>%USERPROFILE%\\.poc_hostmonitor\\</code><br>
    · 所有日志带链式哈希，可校验是否被篡改<br>
    · 数据库超过 100MB 自动归档
</p>

<h3 style='color:#00D4FF; font-size:14px; margin-top:18px;'>🌐 网络行为</h3>
<p style='line-height:170%;'>
    · <b style='color:#FF5252;'>本工具不上传任何数据到互联网</b><br>
    · 不连接任何远程服务器<br>
    · 不包含任何后门、远程控制、数据外传功能<br>
    · 所有功能完全离线运行
</p>

<h3 style='color:#00D4FF; font-size:14px; margin-top:18px;'>🔓 你的权利</h3>
<p style='line-height:170%;'>
    · 随时可以通过托盘图标退出<br>
    · 随时可以在设置里关闭开机自启<br>
    · 随时可以删除数据库和配置目录<br>
    · 卸载程序后所有数据不再被采集
</p>
"""


# ==================== 关闭按钮 ====================
class _CloseButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.setFocusPolicy(Qt.NoFocus)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(232, 17, 35, 235))
            p.drawRoundedRect(self.rect(), 9, 9)
        p.setPen(QPen(QColor(0, 212, 255), 1.8, Qt.SolidLine, Qt.RoundCap))
        cx, cy = self.width() / 2, self.height() / 2
        d = 5
        p.drawLine(cx - d, cy - d, cx + d, cy + d)
        p.drawLine(cx + d, cy - d, cx - d, cy + d)


# ==================== 主对话框 ====================
class OnboardingDialog(QDialog):
    CORNER_RADIUS = 20

    PAGES = [
        ("欢迎", WELCOME_HTML),
        ("功能说明", FEATURES_HTML),
        ("隐私声明", PRIVACY_HTML),
        ("确认", None),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowIcon(load_app_icon())
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(DARK_QSS)
        self.resize(760, 620)
        self._bg_pixmap = None
        self._drag_pos = None

        self._build()
        QTimer.singleShot(100, lambda: enable_acrylic(self, 0x80220808))

    # ---------- 构建 ----------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 顶部条
        header = QWidget()
        hl = QHBoxLayout(header)
        hl.setContentsMargins(24, 12, 16, 8)

        self.step_label = QLabel("")
        self.step_label.setStyleSheet(
            "QLabel { color: #00E5FF; font-size: 14px; "
            "font-weight: bold; background: transparent; }")
        hl.addWidget(self.step_label)
        hl.addStretch(1)

        btn_close = _CloseButton()
        btn_close.clicked.connect(self.reject)
        hl.addWidget(btn_close)
        root.addWidget(header)

        # 内容区
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")

        # 前三页
        for _title, html in self.PAGES[:3]:
            self.stack.addWidget(self._build_html_page(html))

        # 第 4 页
        self.stack.addWidget(self._build_agree_page())

        root.addWidget(self.stack, 1)

        # 底部按钮
        footer = QWidget()
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(24, 8, 24, 20)

        self.btn_reject = QPushButton("拒绝并退出")
        self.btn_reject.setStyleSheet(
            "QPushButton { background-color: rgba(120, 30, 30, 160); "
            "border: 1px solid rgba(255, 82, 82, 140); color: #FF8888; }"
            "QPushButton:hover { background-color: rgba(180, 40, 40, 200); }")
        self.btn_reject.clicked.connect(self.reject)
        fl.addWidget(self.btn_reject)
        fl.addStretch(1)

        self.btn_prev = QPushButton("上一步")
        self.btn_prev.clicked.connect(self._prev)
        self.btn_prev.setEnabled(False)
        fl.addWidget(self.btn_prev)

        self.btn_next = QPushButton("下一步")
        self.btn_next.clicked.connect(self._next)
        fl.addWidget(self.btn_next)

        self.btn_agree = QPushButton("同意并启动")
        self.btn_agree.setStyleSheet(
            "QPushButton { background-color: rgba(0, 160, 90, 180); "
            "border: 1px solid rgba(0, 255, 127, 140); color: #B0FFC0; }"
            "QPushButton:hover { background-color: rgba(0, 200, 110, 220); }"
            "QPushButton:disabled { background-color: rgba(40, 60, 80, 100); "
            "color: rgba(150, 180, 200, 120); }")
        self.btn_agree.clicked.connect(self.accept)
        self.btn_agree.setEnabled(False)
        self.btn_agree.setVisible(False)
        fl.addWidget(self.btn_agree)

        root.addWidget(footer)

        self._update_ui()

    def _build_html_page(self, html: str) -> QWidget:
        page = QWidget()
        pl = QVBoxLayout(page)
        pl.setContentsMargins(24, 8, 24, 8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        lbl = QLabel(html)
        lbl.setTextFormat(Qt.RichText)
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lbl.setStyleSheet(
            "QLabel { color: #00D4FF; padding: 12px; "
            "font-size: 13px; line-height: 175%; "
            "background: transparent; }")
        scroll.setWidget(lbl)
        pl.addWidget(scroll)
        return page

    def _build_agree_page(self) -> QWidget:
        page = QWidget()
        pl = QVBoxLayout(page)
        pl.setContentsMargins(24, 16, 24, 16)

        title = QLabel("确认并开始使用")
        title.setStyleSheet(
            "QLabel { color: #00E5FF; font-size: 20px; "
            "font-weight: bold; background: transparent; }")
        pl.addWidget(title)

        sub = QLabel(
            "请勾选下方复选框，确认你已阅读并同意上述功能说明和隐私声明。")
        sub.setWordWrap(True)
        sub.setStyleSheet(
            "QLabel { color: #00D4FF; font-size: 13px; "
            "background: transparent; }")
        pl.addWidget(sub)

        pl.addSpacerItem(QSpacerItem(1, 24, QSizePolicy.Fixed,
                                     QSizePolicy.Fixed))

        # ★ QCheckBox 不支持 setWordWrap，改用长文本自动在布局里换行
        self.cb_agree = QCheckBox(
            "我已阅读并同意上述说明，知道本工具只在本机运行且不上传任何数据")
        self.cb_agree.stateChanged.connect(self._on_check)
        pl.addWidget(self.cb_agree)

        pl.addSpacerItem(QSpacerItem(1, 20, QSizePolicy.Fixed,
                                     QSizePolicy.Fixed))

        note = QLabel(
            "<span style='color:#6a8a9a; font-size:12px; line-height:160%;'>"
            "提示：如果日后想重新查看这份声明，可以在主窗口的<b>设置卡片</b>"
            "中点击「隐私声明」。<br>"
            "如需卸载，关闭程序后删除目录 "
            "<code style='color:#00D4FF;'>~/.poc_hostmonitor</code> "
            "和数据库文件即可。"
            "</span>")
        note.setWordWrap(True)
        pl.addWidget(note)
        pl.addStretch(1)

        return page

    # ---------- 状态 ----------
    def _update_ui(self):
        idx = self.stack.currentIndex()
        total = self.stack.count()
        title = self.PAGES[idx][0]
        self.step_label.setText(f"步骤 {idx + 1} / {total}　·　{title}")

        self.btn_prev.setEnabled(idx > 0)
        self.btn_next.setVisible(idx < total - 1)
        self.btn_agree.setVisible(idx == total - 1)
        if idx == total - 1:
            self.btn_agree.setEnabled(self.cb_agree.isChecked())

    def _prev(self):
        if self.stack.currentIndex() > 0:
            self.stack.setCurrentIndex(self.stack.currentIndex() - 1)
            self._update_ui()

    def _next(self):
        if self.stack.currentIndex() < self.stack.count() - 1:
            self.stack.setCurrentIndex(self.stack.currentIndex() + 1)
            self._update_ui()

    def _on_check(self):
        if hasattr(self, "cb_agree"):
            self.btn_agree.setEnabled(self.cb_agree.isChecked())

    # ---------- 保存结果 ----------
    def accept(self):
        if not self.cb_agree.isChecked():
            return
        store.set("onboarding_accepted", True)
        store.set("onboarding_version", ONBOARDING_VERSION)
        store.save()
        super().accept()

    def reject(self):
        store.set("onboarding_accepted", False)
        store.save()
        super().reject()

    # ---------- 圆角 + 拖动 ----------
    def resizeEvent(self, e):
        self._rebuild_bg()
        super().resizeEvent(e)

    def _rebuild_bg(self):
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        r = QRectF(0, 0, w, h)
        path.addRoundedRect(r, self.CORNER_RADIUS, self.CORNER_RADIUS)
        p.fillPath(path, QColor(2, 8, 16, 200))
        p.setPen(QColor(0, 212, 255, 100))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()
        self._bg_pixmap = pm
        self.update()

    def paintEvent(self, e):
        if self._bg_pixmap is not None:
            QPainter(self).drawPixmap(0, 0, self._bg_pixmap)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            delta = e.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = e.globalPosition().toPoint()

    def mouseReleaseEvent(self, e):
        self._drag_pos = None


# ==================== 检查 ====================
def needs_onboarding() -> bool:
    if not store.get("onboarding_accepted", False):
        return True
    if store.get("onboarding_version", "") != ONBOARDING_VERSION:
        return True
    return False