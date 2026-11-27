# core/scheduler.py
# -*- coding: utf-8 -*-
"""统一轮询调度器（单线程串行）

设计目的:
    原来 14 个 while True 线程同时抢 GIL，psutil 遍历进程时会互相拖慢。
    改为: 1 个调度线程串行执行所有周期性任务，任何时刻只有一个任务在跑。

降频策略:
    mode = "active"  -> 间隔 ×1.0     （窗口可见，用户在看）
    mode = "idle"    -> 间隔 ×2.0     （用户空闲 60s+）
    mode = "hidden"  -> 间隔 ×4.0     （窗口最小化/托盘）
    essential=True   -> 降频下限 ×1.5 （资源采集这种基础任务不能停）
"""

import time
import random
import threading


class Task:
    __slots__ = ("name", "fn", "interval", "essential",
                 "next_run", "last_dur")

    def __init__(self, name, fn, interval, essential):
        self.name = name
        self.fn = fn
        self.interval = float(interval)
        self.essential = essential
        self.next_run = 0.0
        self.last_dur = 0.0


class Scheduler:
    def __init__(self):
        self.tasks = []
        self._mode = "active"
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def register(self, name, fn, interval, essential=False):
        t = Task(name, fn, interval, essential)
        with self._lock:
            self.tasks.append(t)
        return t

    def set_mode(self, mode):
        if mode not in ("active", "idle", "hidden"):
            return
        if self._mode != mode:
            print(f"[sched] mode -> {mode}")
            self._mode = mode

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name="scheduler", daemon=True)
        self._thread.start()
        print(f"[sched] 启动，任务数 {len(self.tasks)}")

    def stop(self):
        self._stop.set()

    # ---------- 内部 ----------
    def _scale(self, task):
        if self._mode == "hidden":
            return 1.5 if task.essential else 4.0
        if self._mode == "idle":
            return 1.0 if task.essential else 2.0
        return 1.0

    def _run(self):
        # 启动时随机错开，避免所有任务同时开跑
        with self._lock:
            for t in self.tasks:
                t.next_run = time.time() + random.uniform(0, 1.5)

        while not self._stop.is_set():
            now = time.time()
            due = []
            with self._lock:
                for t in self.tasks:
                    if t.next_run <= now:
                        due.append(t)

            due.sort(key=lambda t: t.next_run)

            for t in due:
                if self._stop.is_set():
                    break
                t0 = time.time()
                try:
                    t.fn()
                except Exception as e:
                    print(f"[sched] {t.name} error: {e}")
                t.last_dur = time.time() - t0

                interval = t.interval * self._scale(t)
                # 本次耗时超长时，自动顺延一个周期避免堆积
                if t.last_dur > interval:
                    interval = t.last_dur + 0.5
                t.next_run = time.time() + interval

                if t.last_dur > 2.0:
                    print(f"[sched] 慢任务 {t.name} 耗时 {t.last_dur:.2f}s")

            self._stop.wait(0.25)


scheduler = Scheduler()