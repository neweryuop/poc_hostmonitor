# core/single_instance.py
# -*- coding: utf-8 -*-
"""单实例锁 + 已运行时的窗口唤起

原理:
    QLocalServer 创建命名管道（Windows 下为 \\\\.\\pipe\\poc_hostmonitor_v1）。
    第二次启动时:
        - 先 connect 已有实例
        - 成功 → 发送 "show" 给第一个实例 → 第一个实例激活窗口 → 自己退出
        - 失败 → 说明没有实例在跑 → 清理残留 → 创建服务端 → 成为第一个实例

依赖:
    PySide6.QtNetwork（PySide6 自带，无需额外安装）
"""

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtCore import QObject, Signal


SERVER_NAME = "poc_hostmonitor_v1"


class SingleInstance(QObject):
    # 第二个实例请求唤醒时发出，主程序连这个信号去 showNormal()
    activated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = None

    def try_lock(self) -> bool:
        """返回 True:  首次启动，拿到锁
           返回 False: 已有实例在跑，已通知它显示窗口，应退出
        """
        # ---------- 尝试连接已有实例 ----------
        sock = QLocalSocket()
        sock.connectToServer(SERVER_NAME)
        if sock.waitForConnected(300):
            # 连接成功 → 已有实例在跑
            sock.write(b"show")
            sock.flush()
            sock.waitForBytesWritten(300)
            sock.disconnectFromServer()
            print("[single_instance] 已通知旧实例显示窗口")
            return False

        # ---------- 连接失败 → 清理残留后成为首个实例 ----------
        # 程序异常退出时管道文件可能残留，先 remove 掉
        QLocalServer.removeServer(SERVER_NAME)

        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)

        if not self._server.listen(SERVER_NAME):
            print(f"[single_instance] listen 失败: {self._server.errorString()}")
            return False

        print(f"[single_instance] 服务端已启动: {SERVER_NAME}")
        return True

    # ---------- 内部 ----------
    def _on_new_connection(self):
        conn = self._server.nextPendingConnection()
        if conn is None:
            return
        conn.readyRead.connect(lambda: self._read(conn))
        conn.disconnected.connect(conn.deleteLater)

    def _read(self, conn):
        data = bytes(conn.readAll())
        if b"show" in data:
            self.activated.emit()

    def release(self):
        """主动释放（程序退出时调用，非必须）"""
        if self._server is not None:
            self._server.close()
            QLocalServer.removeServer(SERVER_NAME)
            self._server = None