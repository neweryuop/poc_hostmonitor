# collectors/history.py
# -*- coding: utf-8 -*-
"""资源历史数据（纯 Signal 驱动，无线程）

改动: 原来的 loop() 空转线程直接删掉。
      main.py 里 bus.metrics.connect(history.push) 即可。
"""

import time
from collections import deque
from core.event_bus import bus


MAX_POINTS = 600


class History:
    def __init__(self):
        self.ts = deque(maxlen=MAX_POINTS)
        self.cpu = deque(maxlen=MAX_POINTS)
        self.mem = deque(maxlen=MAX_POINTS)
        self.disk = deque(maxlen=MAX_POINTS)

    def push(self, m: dict):
        self.ts.append(m.get("ts", time.time()))
        self.cpu.append(m.get("cpu", 0))
        self.mem.append(m.get("mem", 0))
        self.disk.append(m.get("disk", 0))


history = History()