# core/logger.py
# -*- coding: utf-8 -*-
"""SQLite 事件日志 + 链式哈希防篡改 + WAL 模式 + 批量写入 + 自动迁移

本次修复:
    - 所有连接加 timeout=10，避免锁冲突时无限等待
    - 启用 WAL 模式，读写不互相阻塞（关键）
    - query 可以从任意线程调用（每次新建连接）
"""

import os
import json
import hashlib
import sqlite3
import threading
import time
from core.config import LOG_DB_PATH


_ZERO_HASH = "0" * 64
MAX_DB_BYTES = 100 * 1024 * 1024
BATCH_SIZE = 50
FLUSH_INTERVAL = 2.0
CONN_TIMEOUT = 10.0


def _connect(path):
    """统一连接工厂：带 timeout + WAL"""
    conn = sqlite3.connect(path, timeout=CONN_TIMEOUT)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=10000")
    except Exception:
        pass
    return conn


class EventLogger:
    def __init__(self, path: str = LOG_DB_PATH):
        self.path = path
        self._lock = threading.Lock()
        self._last_hash = _ZERO_HASH
        self._queue = []
        self._q_lock = threading.Lock()
        self._n_since_check = 0
        self._init_db()

        threading.Thread(
            target=self._flusher, daemon=True, name="logger_flush"
        ).start()

    # ==================== 建库 / 迁移 ====================
    def _init_db(self):
        conn = _connect(self.path)
        try:
            cur = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='events'"
            )
            exists = cur.fetchone() is not None

            if exists:
                cols = {row[1] for row in conn.execute("PRAGMA table_info(events)")}
                required = {"id", "ts", "type", "payload", "prev_hash", "hash"}
                missing = required - cols
                if missing:
                    print(f"[logger] 检测到旧表结构，缺少列: {sorted(missing)}")
                    self._migrate_legacy(conn)
                    exists = True

            if not exists:
                self._create_table(conn)

            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)")

            row = conn.execute(
                "SELECT hash FROM events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self._last_hash = row[0] if row else _ZERO_HASH

            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _create_table(conn):
        conn.execute("""
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                type TEXT NOT NULL,
                payload TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                hash TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)")

    def _migrate_legacy(self, conn):
        stamp = time.strftime("%Y%m%d_%H%M%S")
        legacy = f"events_legacy_{stamp}"

        conn.execute(f"ALTER TABLE events RENAME TO {legacy}")
        print(f"[logger] 旧表已归档为 {legacy}")

        self._create_table(conn)

        try:
            old_cols = {row[1] for row in conn.execute(
                f"PRAGMA table_info({legacy})")}
        except Exception as e:
            print(f"[logger] 读取旧表结构失败: {e}")
            return

        if not {"ts", "type", "payload"}.issubset(old_cols):
            print("[logger] 旧表字段不完整，跳过数据迁移")
            return

        rows = conn.execute(
            f"SELECT ts, type, payload FROM {legacy} ORDER BY id ASC"
        ).fetchall()
        if not rows:
            print("[logger] 旧表为空，无需迁移")
            return

        prev = _ZERO_HASH
        migrated = 0
        failed = 0
        for ts, type_, payload in rows:
            try:
                ts = float(ts)
                type_ = str(type_ or "unknown")
                payload = str(payload or "")
                h = self._compute(prev, ts, type_, payload)
                conn.execute(
                    "INSERT INTO events(ts, type, payload, prev_hash, hash)"
                    " VALUES(?,?,?,?,?)",
                    (ts, type_, payload, prev, h),
                )
                prev = h
                migrated += 1
            except Exception:
                failed += 1
                continue

        conn.commit()
        print(f"[logger] 迁移完成：成功 {migrated} 条，失败 {failed} 条")

    @staticmethod
    def _compute(prev, ts, type_, payload):
        raw = f"{prev}|{ts:.6f}|{type_}|{payload}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    # ==================== 写入 ====================
    def log(self, event: dict):
        with self._q_lock:
            self._queue.append(event)
            if len(self._queue) >= BATCH_SIZE:
                self._flush_locked()

    def _flusher(self):
        while True:
            time.sleep(FLUSH_INTERVAL)
            with self._q_lock:
                self._flush_locked()

    def _flush_locked(self):
        if not self._queue:
            return
        batch = self._queue
        self._queue = []
        try:
            conn = _connect(self.path)
            try:
                for ev in batch:
                    ts = float(ev.get("ts", time.time()))
                    type_ = ev.get("type", "unknown")
                    payload = json.dumps(ev, ensure_ascii=False, default=str)
                    prev = self._last_hash
                    h = self._compute(prev, ts, type_, payload)
                    conn.execute(
                        "INSERT INTO events(ts, type, payload, prev_hash, hash)"
                        " VALUES(?,?,?,?,?)",
                        (ts, type_, payload, prev, h),
                    )
                    self._last_hash = h
                conn.commit()
            finally:
                conn.close()
        except Exception as e:
            print(f"[logger] flush 失败: {e}")

        self._n_since_check += len(batch)
        if self._n_since_check >= 500:
            self._n_since_check = 0
            self._rotate_if_needed()

    # ==================== 轮转 ====================
    def _rotate_if_needed(self):
        try:
            if not os.path.exists(self.path):
                return
            if os.path.getsize(self.path) < MAX_DB_BYTES:
                return
            stamp = time.strftime("%Y%m%d_%H%M%S")
            archive = f"events_{stamp}"
            conn = _connect(self.path)
            try:
                conn.execute(f"ALTER TABLE events RENAME TO {archive}")
                self._create_table(conn)
                conn.commit()
            finally:
                conn.close()
            self._last_hash = _ZERO_HASH
            print(f"[logger] 已轮转: {archive}")
        except Exception as e:
            print(f"[logger] 轮转失败: {e}")

    # ==================== 查询 / 校验（线程安全） ====================
    def query(self, keyword="", type_filter="", limit=500):
        conn = _connect(self.path)
        try:
            sql = "SELECT ts, type, payload FROM events WHERE 1=1"
            args = []
            if type_filter:
                sql += " AND type = ?"
                args.append(type_filter)
            if keyword:
                sql += " AND payload LIKE ?"
                args.append(f"%{keyword}%")
            sql += " ORDER BY id DESC LIMIT ?"
            args.append(limit)
            return conn.execute(sql, args).fetchall()
        except Exception as e:
            print(f"[logger] query 失败: {e}")
            return []
        finally:
            conn.close()

    def verify_chain(self):
        conn = _connect(self.path)
        try:
            cur = conn.execute(
                "SELECT id, ts, type, payload, prev_hash, hash "
                "FROM events ORDER BY id ASC"
            )
            prev = _ZERO_HASH
            for row in cur:
                id_, ts, type_, payload, stored_prev, stored_hash = row
                if stored_prev != prev:
                    return False, id_
                if self._compute(stored_prev, ts, type_, payload) != stored_hash:
                    return False, id_
                prev = stored_hash
        finally:
            conn.close()
        return True, None


logger = EventLogger()