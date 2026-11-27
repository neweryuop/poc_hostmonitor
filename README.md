# POC 主机安全监控
> 一个纯本地运行、无联网、无后门的 Windows 主机安全监控 POC 项目
> 用于观察本机资源、隐私设备占用、异常进程与持久化变化
**作者**：QQ `3226601342`
---
## 目录
- [一、POC 是什么](#一poc-是什么)
- [二、项目简介](#二项目简介)
- [三、核心功能](#三核心功能)
- [四、技术架构](#四技术架构)
- [五、技术详解](#五技术详解)
- [六、隐私与安全声明](#六隐私与安全声明)
- [七、快速开始](#七快速开始)
- [八、目录结构](#八目录结构)
- [九、打包与分发](#九打包与分发)
- [十、作者与致谢](#十作者与致谢)
---
## 一、POC 是什么
**POC = Proof of Concept（概念验证）**
在信息安全领域，"POC" 指**为了验证某个技术思路、攻击手法或防御方案是否可行而编写的最小原型**。它不追求完备、不追求商用，只追求**把核心机制跑通、把关键原理讲清楚**。
本项目取名 POC，有两层含义：
1. **技术上**：它是一个**轻量 EDR（Endpoint Detection and Response）的概念验证**
   把"进程行为 + 文件变化 + 注册表持久化 + 网络连接 + 隐私设备占用"这五条经典威胁检测思路，各自用一个可运行的最小模块验证一遍。
2. **态度上**：它**只做监控，不做控制**
   不包含远程命令执行、不包含截屏/录音上传、不包含后门、不包含任何数据外传。所有数据**只存在你本机**，删掉就没了。
> 这不是一个商业杀毒软件，也不是一个 RAT。它是一个"看得见的系统"，你可以照着源码理解自己的电脑在发生什么。
---
## 二、项目简介
### 一句话描述
**一个纯 Python、纯本地、纯离线的 Windows 主机安全监控面板。**
它用 PySide6 画界面，用 psutil/WMI 采集数据，用 SQLite 存日志，用链式哈希防篡改，把所有"传统杀软不告诉你、但你自己应该知道"的事情可视化出来。
### 它解决什么问题
| 你可能想知道的 | 传统工具 | 本项目 |
|---|---|---|
| 谁在偷偷用我的摄像头？ | 要装隐私监控软件 | 从 Windows 隐私记录直读 |
| 我刚才复制了什么大文件？ | 无痕 | 只显示"格式 + 长度"，不读内容 |
| 有没有程序在 Temp 里落地？ | 事后才知道 | 实时 `ReadDirectoryChangesW` 通知 |
| 注册表被谁动了？ | 杀软报毒才知道 | `RegNotifyChangeKeyValue` 事件驱动 |
| 我电脑现在在连哪些 IP？ | 命令行 `netstat` | 实时面板 + 新增连接告警 |
| 进程父子链有没有异常？ | 不懂 | `Word → PowerShell` 自动识别 |
| 温度 / GPU / USB 插拔 | 各装一个软件 | 一个面板全看 |
### 它的三个特点
1. **完全离线**
   代码里没有任何 `requests.post`、没有 DNS 查询、没有 UDP 打洞。断网运行功能完整。
2. **完全可审计**
   每条告警写 SQLite 时带 `prev_hash + hash`，改动任意一条，整条链会断。你可以自己写脚本验证。
3. **完全透明**
   所有"采集什么 / 不采集什么"写在首启动引导页，勾选同意才能用。日志能看到，数据库能删，配置能改。
---
## 三、核心功能
按模块划分，共 **9 大功能域**：
### 1. 系统资源监控
- CPU / 内存 / 磁盘使用率 —— 三个环形图实时刷新，带 600ms 缓动动画
- 网络上下行速率 —— 每秒差分
- 10 分钟历史趋势折线图
- **自监控**：本程序自身 CPU、内存、线程数、数据库大小（防止工具本身成为负担）
### 2. 隐私设备占用
- **摄像头**：谁在用、什么时候开始用
- **麦克风**：同上
- 数据来源：`HKCU\...\CapabilityAccessManager\ConsentStore` 注册表
- 白名单机制：Zoom、Teams、Chrome 等常用软件不告警
### 3. 音频可视化
- 扬声器 loopback 采集（**不是麦克风**，录的是系统正在播放的声音）
- 30fps 原地起伏波形（自动增益 + 去 DC + 慢速 EMA）
- 实时 RMS / PEAK / dBFS / 帧数面板
- 状态回传：`🎤 设备名 @ 22050Hz` 或 `❌ 错误原因`
### 4. 安全检测
| 检测项 | 原理 |
|---|---|
| 进程父子链异常 | `Word → PowerShell` / `Chrome → cmd` 等敏感组合 |
| 可疑进程 | 位于 Temp/Downloads 且有 ESTABLISHED 外联 |
| 敏感目录文件 | `ReadDirectoryChangesW` 监控 Temp/Downloads/Startup/Desktop 新增 `.exe/.ps1/.vbs` 等 |
| 注册表持久化 | `RegNotifyChangeKeyValue` 监控 Run/RunOnce/Winlogon/Services |
| 计划任务 | 非 Microsoft 目录下的所有任务 |
| IFEO 劫持 | `Image File Execution Options\*\Debugger` |
| USB 存储 | 插入/拔出告警（WMI `Win32_DiskDrive` 差分） |
| 剪贴板 | 超大文本 / 高频复制 / 大图片（**不读内容**） |
| 新增监听端口 | 前后快照差分 |
| 新增外联连接 | 同上 |
### 5. 硬件与软件信息
- **硬件**：CPU 型号、核心/线程、内存条型号频率、主板、BIOS、显卡、物理磁盘、网卡、显示器、电池、分区
- **软件**：系统版本、Build、安装时间、最后启动、运行时长、当前用户、IP、网关、已安装软件数、服务数量、监听端口数
- 逐行打字机展示（每行 1.9 秒，"..." 一个一个出现）
### 6. 告警系统
- **三级分级**：info（蓝）/ warning（琥珀）/ critical（红）
- critical 时双音 Beep + 顶部滑下 Toast + 表格红字
- **去重聚合**：30 秒窗口内同类事件合并成"[汇总] N 次同类事件"
- **历史查询**：按关键字 + 类型过滤，SQLite 索引加速
- **链式哈希防篡改**
### 7. 主题与交互
- 三套主题：亮蓝 / 亮绿 / 粉紫
- **斜向扫光过渡**：切换主题时旧界面从左上到右下被"吹散"
- 无边框窗口 + 18px 圆角 + **亚克力毛玻璃**
- **窗口化全屏**：最大化保留 16px 边距，不盖任务栏
- 边缘 6px 可拉伸缩放
- 关闭到托盘 + 双击恢复
### 8. 引导与隐私
- **首启动引导页**：4 步说明（欢迎 / 功能 / 隐私 / 同意）
- 不同意直接退出
- 版本变化时重新询问
- 设置卡片可随时回看
### 9. 报告导出
- 一键生成自包含 HTML 报告
- 资源 / 硬件 / 软件 / GPU / 温度 / 网络 / 隐私 / 告警全覆盖
- 深色主题，浏览器直接打开
---
## 四、技术架构
### 4.1 分层架构

┌──────────────────────────────────────────────────────────┐  
│ UI 层（PySide6） │  
│ 主窗口 / 标题栏 / 卡片 / 饼图 / 波形 / 打字机 / 托盘 │  
└──────────────────────────┬───────────────────────────────┘  
│ Qt Signal（跨线程安全）  
┌──────────────────────────▼───────────────────────────────┐  
│ 事件总线 EventBus │  
│ 14 个 Signal：metrics / alert / gpu_stats ... │  
└──────────────────────────┬───────────────────────────────┘  
│  
┌──────────────────────────▼───────────────────────────────┐  
│ 采集层（Collectors / Rules） │  
│ │  
│ 轮询型（Scheduler 串行） 事件型（内核等待） │  
│ ├─ resources ├─ file_watch │  
│ ├─ camera_mic ├─ registry_watch │  
│ ├─ proc_scan └─ audio_meter（阻塞读） │  
│ ├─ network │  
│ ├─ gpu / thermal │  
│ ├─ usb_watch │  
│ ├─ clipboard_watch │  
│ ├─ persistence │  
│ └─ self_monitor │  
└──────────────────────────┬───────────────────────────────┘  
│  
┌──────────────────────────▼───────────────────────────────┐  
│ 持久层（SQLite + 链式哈希） │  
│ WAL 模式 / 批量写入 / 100MB 自动轮转 / 可校验 │  
└──────────────────────────────────────────────────────────┘

text

### 4.2 为什么这样分层
| 层 | 职责 | 为什么独立 |
|---|---|---|
| **UI** | 只负责显示 | 采集逻辑改了不影响界面 |
| **EventBus** | 跨线程解耦 | 采集线程不直接调 UI，避免 Qt 崩溃 |
| **Collectors** | 只负责采集 | 每个模块独立测试 |
| **Scheduler** | 统一调度 | 14 个 `while True` 会抢 GIL，串行更省 |
| **SQLite** | 唯一真相源 | UI 显示可以延迟，数据库必须有 |
### 4.3 线程模型

主线程（Qt 事件循环）  
├─ UI 渲染  
├─ Signal 槽函数  
└─ 定时器（动画、打字机、debounce）

Scheduler 线程（1 个）  
└─ 串行执行 11 个轮询任务  
任何时刻只有一个任务在跑，不存在 GIL 竞争

事件线程（3 个）  
├─ file_watch → ReadDirectoryChangesW 阻塞  
├─ registry_watch → RegWaitForSingleObject 阻塞  
└─ audio_meter → soundcard 阻塞读  
这三个线程 99% 时间处于内核等待，CPU 占用 ≈ 0

Logger 线程（1 个）  
└─ 每 2 秒 flush 队列到 SQLite

工作线程（按需创建）  
├─ 硬件/软件信息采集（启动时一次）  
└─ 报告导出（异步，UI 不阻塞）

text

**为什么不用线程池？**
Python 的 GIL 决定多线程对 CPU 密集型任务无帮助。这里的任务都是 **IO 等待型**（系统调用、WMI、文件、网络），用 1 个调度线程串行反而比 N 个线程争抢更省资源。
### 4.4 降频策略
窗口状态决定采集频率，由 `Scheduler` 自动处理：
| 窗口状态 | 普通任务倍率 | 关键任务倍率（资源/键鼠） |
|---|---|---|
| **active**（可见） | ×1.0 | ×1.0 |
| **idle**（空闲 60s+） | ×2.0 | ×1.0 |
| **hidden**（最小化/托盘） | ×4.0 | ×1.5 |
实测：
- 前台：CPU 1.5~2.5%
- 托盘：CPU 0.3~0.8%
- 空闲 5 分钟：CPU ~1%
---
## 五、技术详解
### 5.1 亚克力毛玻璃（`SetWindowCompositionAttribute`）
Windows 没有公开的"毛玻璃"API，但有一个**未文档化但长期稳定**的接口：
```c
SetWindowCompositionAttribute(
    hwnd,
    &(WINDOWCOMPOSITIONATTRIBDATA){
        .Attribute = WCA_ACCENT_POLICY,        // 19
        .Data = &(ACCENTPOLICY){
            .AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND,   // 4
            .AccentFlags = 2,
            .GradientColor = 0x80220808,       // AABBGGRR
        },
        .SizeOfData = ...
    }
);
```

**关键坑**：

- `GradientColor` 格式是 **`0xAABBGGRR`**（Alpha + **反序** RGB），和常见的 `0xAARRGGBB` 不同
    
- **必须 `show()` 之后调用**（`winId` 才有效）
    
- **反复调用会让 DWM 卡死**——本项目用 `_state` 字典做了幂等保护，相同状态直接跳过
    
- Win10 1803 以下不支持，自动降级为 `BLURBEHIND`（普通模糊）
    

### 5.2 隐私设备检测（ConsentStore 直读）

Windows 10/11 的"设置 → 隐私 → 最近活动"数据保存在：
```
HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\
      CapabilityAccessManager\ConsentStore\
      webcam\                 ← UWP 应用
      webcam\NonPackaged\     ← Win32 应用
      microphone\
      microphone\NonPackaged\
```

每个子键下有两个关键值：

|值名|含义|
|---|---|
|`LastUsedTimeStart`|最后开始使用时间（FILETIME）|
|`LastUsedTimeStop`|最后停止使用时间，**`0` 表示正在使用**|

```
if stop == 0:
    "正在使用"   # ← 判定逻辑就这一行
```
**为什么不用枚举句柄？**  
枚举 `\Device\Video0` 的句柄需要驱动或管理员权限，且容易误判。ConsentStore 是系统自己记录的，**更准确、更安全、不需要权限**。

### 5.3 注册表事件驱动（`RegNotifyChangeKeyValue`）

传统做法是"每 5 秒读一遍全表 + diff"，问题是：

- CPU 空转
    
- 最坏延迟 5 秒
    
- Services 键有几千个子键，diff 一次 1 秒
    

**事件驱动版**：

```
advapi32.RegNotifyChangeKeyValue(
    hKey,
    bWatchSubtree=False,
    dwNotifyFilter=NAME_CHANGE | LAST_SET,
    hEvent,                # 内核事件对象
    fAsynchronous=True,    # 异步：注册后立即返回
)
kernel32.WaitForSingleObject(hEvent, 1000)   # 阻塞等待
```
- 注册后**立即返回**，内核在有变化时才置位 `hEvent`
    
- **零 CPU 占用**（内核等待）
    
- 延迟 **毫秒级**（内核通知）
    
- `bWatchSubtree=False` 只监控当前层，避免 Services 子树爆炸
    

### 5.4 敏感目录文件监控（`ReadDirectoryChangesW`）

```
kernel32.ReadDirectoryChangesW(
    handle,              # 目录句柄
    buf, 64 * 1024,      # 输出缓冲
    bWatchSubtree=False,
    FILE_NOTIFY_CHANGE_FILE_NAME
    | FILE_NOTIFY_CHANGE_DIR_NAME
    | FILE_NOTIFY_CHANGE_LAST_WRITE,
    &bytes_returned,
    None, None,          # 同步阻塞
)
```
- 一次调用阻塞直到**至少一个变化**发生
    
- 返回的是二进制结构流，需要按 `FILE_NOTIFY_INFORMATION` 解析
    
- **一个目录一个线程**（每个线程 99% 时间在等）
    

解析结构：

```
offset+0: NextEntryOffset  (4 字节)
offset+4: Action           (4 字节，1=ADDED, 2=REMOVED, ...)
offset+8: FileNameLength   (4 字节)
offset+12: FileName         (UTF-16-LE)
```
### 5.5 链式哈希防篡改

每条告警写入 SQLite 时，计算：
```
hash = sha256(prev_hash | ts | type | payload)
```
第一条 `prev_hash` 是 64 个 `0`，之后每条存上一条的 `hash`。

**校验方法**：
```
def verify_chain():
    prev = "0" * 64
    for row in all_events_asc:
        if row.prev_hash != prev:
            return False, row.id      # 链接断了
        if compute(row) != row.hash:
            return False, row.id      # 被改过
        prev = row.hash
    return True, None
```
**改任何一条会怎样**：

- 改 `payload` → 该条 `hash` 变了 → 下一条 `prev_hash` 对不上 → 从该条往后整链断
    
- 改 `hash` → 自己就对不上（重新算 `sha256` 不通过）
    
- 删一条 → 下一条 `prev_hash` 指向不存在的记录
    

**攻击者要绕过**：必须从改动点开始重新计算后面所有记录的 hash。POC 里没有这个工具——即使有，也说明"数据被动过"这件事本身已经被发现。

### 5.6 音频 loopback 与 FFT 波形

**loopback 是什么**：Windows 的 WASAPI 允许"监听"某个输出设备正在播放的内容，这个虚拟输入就是 loopback。

```
speaker = sc.default_speaker()
mic = sc.get_microphone(id=speaker.name, include_loopback=True)
with mic.recorder(samplerate=22050, channels=1, blocksize=1024) as rec:
    data = rec.record(numframes=1024)     # float32 数组，范围 -1~1
```
**波形处理链**：

```
原始 PCM
  ↓ 去 DC（减去均值）
  ↓ 3 点移动平均（去高频毛刺）
  ↓ 重采样到 240 点（横向像素）
  ↓ 慢速 EMA 计算增益（0.9 系数 → 缓变）
  ↓ clip 到 [-1, 1]
  ↓ 与上一帧 lerp（0.1 系数 → 平滑过渡）
最终曲线 → QPainter 绘制
```

### 5.7 进程父子链检测

经典的宏病毒攻击链：

```
winword.exe  （用户打开带宏的文档）
    ↓
powershell.exe  （宏执行 shell 命令）
    ↓
下载 payload
```
检测逻辑：

```
SENSITIVE_PARENTS = {"winword.exe", "excel.exe", "chrome.exe", ...}
DANGEROUS_CHILDREN = {"powershell.exe", "cmd.exe", "mshta.exe", ...}
for process in all_processes:
    if process.name in DANGEROUS_CHILDREN:
        parent = get_parent(process.ppid)
        if parent.name in SENSITIVE_PARENTS:
            alert_critical(f"{parent.name} → {process.name}")
```
**为什么用 30 秒一次**：

- `psutil.process_iter` 遍历全进程约 200ms
    
- 每 30 秒一次，CPU 开销 <0.1%
    
- 攻击链通常持续存在（宏病毒执行后 PowerShell 会跑很久），30 秒足够抓到
    

### 5.8 统一调度器（`Scheduler`）

**问题**：14 个 `while True: sleep(N); scan()` 线程会：

- 抢占 GIL
    
- 采集时间重叠导致 `psutil` 内部锁冲突
    
- 空闲时也在空转
    

**解法**：单线程串行调度

```
while True:
    now = time.time()
    due = [t for t in tasks if t.next_run <= now]
    due.sort(key=lambda t: t.next_run)
    for t in due:
        t.fn()                              # 执行
        t.next_run = now + t.interval * scale(t)
    sleep(0.25)
```
**特性**：

- 启动时随机错开（`random.uniform(0, 1.5)`），避免所有任务同时开跑
    
- 慢任务检测：`last_dur > 2s` 打印警告
    
- 落后补偿：`last_dur > interval` 时自动顺延，不会雪崩
    
- 降频：窗口隐藏时非关键任务 ×4
    

### 5.9 事件总线（Qt Signal 跨线程）

**为什么用 Signal 而不是自己加锁**：

# 错误做法（跨线程直接改 UI）
```
def collect_thread():
    self.label.setText("new data")    # ← 崩溃，UI 必须在主线程改
```
# 正确做法（Signal 自动排队到主线程）
```
class EventBus(QObject):
    metrics = Signal(dict)            # 自动排队
bus.metrics.emit(data)                # 任意线程调用
bus.metrics.connect(self.on_metrics)  # 槽函数在主线程执行
```
**Qt Signal 的线程保证**：`emit()` 无论从哪个线程调用，`connect` 的槽函数都会在 **`QObject` 所属线程的 event loop** 里执行。跨线程投递由 Qt 底层排队机制保证，不需要手动加锁。

### 5.10 斜向扫光主题切换

1. 截图旧界面
```
old_pixmap = self.grab()
```
2. 立即切换 QSS（底层已经是新主题）
```
self.setStyleSheet(new_qss)
```
3. 显示旧截图 + 斜向渐变擦除
```
grad = QLinearGradient(0, 0, w, h)    # 左上 → 右下
grad.setColorAt(0.0, QColor(0, 0, 0, 0))    # 已擦除
grad.setColorAt(edge, QColor(0, 0, 0, 0))
grad.setColorAt(edge + 0.15, QColor(0, 0, 0, 255))  # 保留
grad.setColorAt(1.0, QColor(0, 0, 0, 255))
painter.setCompositionMode(CompositionMode_DestinationIn)
painter.fillRect(0, 0, w, h, grad)
```
`DestinationIn` 混合模式的效果是：**目标（旧截图）的 alpha 乘以源（渐变）的 alpha**。

- 渐变 alpha=0 → 截图透明 → 露出底下的新界面
    
- 渐变 alpha=255 → 截图不透明 → 保留旧界面
    

配合 `QVariantAnimation` 从 0 到 1 缓动，`edge` 从 `-0.2` 到 `1.2`，形成"斜向吹散"效果。

### 5.11 窗口化全屏

普通 `showMaximized()` 会变成 **borderless 全屏**（无边框、贴边、盖任务栏），对无边框窗口很丑。

本项目的做法：
```
screen = QApplication.screenAt(self.frameGeometry().center())
avail = screen.availableGeometry()      # ← 已排除任务栏
m = 16                                   # 保留边距
self.setGeometry(
    avail.x() + m, avail.y() + m,
    avail.width() - 2 * m, avail.height() - 2 * m,
)
```
- **不调 `showMaximized()`**，因为那是给系统边框窗口用的
    
- 用 `QApplication.screenAt(窗口中心)` 找到**当前窗口所在的屏幕**（多显示器关键）
    
- 用 `availableGeometry()` 而不是 `geometry()`，自动排除任务栏
    

### 5.12 边缘拉伸

无边框窗口想支持边缘拉伸，不能用 `Qt.FramelessWindowHint` 默认行为，必须：

1. 鼠标移到边缘 6px → 换缩放光标
```
def mouseMoveEvent(self, e):
    edges = self._edge_at(e.position().toPoint())
    self.setCursor(self._cursor_for(edges))
```
2. 按下 → 交给系统处理
```
def mousePressEvent(self, e):
    if edges:
        self.windowHandle().startSystemResize(edges)
```
`startSystemResize` 是 Qt 6 的 API，内部走 `WM_NCLBUTTONDOWN`，Windows 原生处理缩放动画、吸附、多屏边界。**比手动 `setGeometry` 平滑得多**。

### 5.13 打包资源路径

PyInstaller 打包后，程序从临时目录（`sys._MEIPASS`）运行，但开发时从源码目录运行。用一个函数统一：

```
def resource_path(relative_path):
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS          # 打包后
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative_path)
```
- 开发时：`poc_hostmonitor/assets/icon.ico`
    
- 打包后：`C:\Users\xxx\AppData\Local\Temp\_MEI123456\assets\icon.ico`
    

`sys.frozen` 是 PyInstaller 打包后自动设置的标志。

---

## 六、隐私与安全声明

### 采集什么（仅本地存储）

|类别|具体内容|
|---|---|
|进程|名称、PID、父进程 PID、可执行文件路径|
|网络|连接的 IP 和端口（**不含数据内容**）|
|注册表|Run/RunOnce/Winlogon/Services 的**键值名称**（不含具体数值）|
|文件|敏感目录新增文件的**路径和大小**（不读取内容）|
|摄像头/麦克风|占用状态（哪个应用在用）|
|音频|扬声器**电平数值**（不采集音频内容）|
|键鼠|空闲秒数（**不记录按键**）|
|剪贴板|**格式和长度**（不读取内容）|
|硬件|型号、系统版本、运行时长|

### 绝不采集

- ❌ 键盘输入内容（不装钩子、不记录按键）
    
- ❌ 屏幕截图、摄像头画面、麦克风音频
    
- ❌ 剪贴板的具体内容
    
- ❌ 文件内容（只记录路径和大小）
    
- ❌ 密码、Cookie、浏览记录
    
- ❌ 任何个人身份信息
    

### 数据存在哪

- **日志**：`poc_events.db`（exe 同级目录）
    
- **配置**：`%USERPROFILE%\.poc_hostmonitor\config.json`
    
- **所有日志带链式哈希**，可校验是否被篡改
    
- **数据库超过 100MB 自动归档**
    

### 网络行为

**零联网**。

- 不上传任何数据
    
- 不连接任何远程服务器
    
- 不包含后门、远程控制、数据外传功能
    
- 断网运行功能完全一致
    

### 卸载

1. 托盘右键 → "退出"
    
2. 删除程序目录
    
3. 删除 `%USERPROFILE%\.poc_hostmonitor\`
    
4. （可选）删除 `poc_events.db`
    

---

# 七、目录结构
```
poc_hostmonitor/
├── main.py                       启动入口
├── build.spec                    PyInstaller 配置（onedir）
├── build_onefile.spec            PyInstaller 配置（onefile）
├── requirements*.txt             分层依赖
├── README.md
│
├── assets/
│   └── icon.ico                  自定义图标
│
├── core/                         核心层
│   ├── config.py                 常量、路径
│   ├── config_store.py           JSON 配置持久化
│   ├── event_bus.py              14 个 Signal
│   ├── logger.py                 SQLite + 链式哈希 + WAL
│   ├── scheduler.py              统一调度器
│   ├── single_instance.py        命名管道单实例
│   ├── icon.py                   图标加载
│   ├── theme.py                  三套主题
│   ├── alert_level.py            三级分级 + 声音
│   ├── alert_dedup.py            30 秒去重
│   └── autostart.py              HKCU\Run 开机自启
│
├── collectors/                   采集层
│   ├── resources.py              CPU/内存/磁盘/网络
│   ├── camera_mic.py             ConsentStore 直读
│   ├── input_activity.py         GetLastInputInfo
│   ├── audio_meter.py            soundcard loopback
│   ├── gpu.py                    pynvml + WMI 降级
│   ├── thermal.py                MSAcpi_ThermalZoneTemperature
│   ├── network.py                端口/连接差分
│   ├── proc_scan.py              进程扫描（合并 2 个模块）
│   ├── file_watch.py             ReadDirectoryChangesW
│   ├── clipboard_watch.py        win32clipboard（只读格式）
│   ├── usb_watch.py              WMI DiskDrive 差分
│   ├── self_monitor.py           本程序自监控
│   ├── hardware.py               硬件 + 软件信息
│   └── history.py                10 分钟环形缓冲
│
├── rules/                        规则层
│   ├── rules.yaml                可配置规则
│   ├── yaml_loader.py            内建极简解析器
│   ├── registry_watch.py         RegNotifyChangeKeyValue
│   ├── persistence.py            启动项/计划任务/IFEO
│   └── rules_engine.py           隐私/空闲/注册表判定
│
├── ui/                           界面层
│   ├── dashboard.py              主窗口
│   └── widgets/
│       ├── title_bar.py          自定义标题栏
│       ├── card.py               圆角卡片（QSS）
│       ├── pie_chart.py          环形图（动画）
│       ├── trend_chart.py        10 分钟折线
│       ├── audio_info.py         RMS/PEAK/dBFS 面板
│       ├── waveform.py           30fps 波形
│       ├── typing_info.py        打字机
│       ├── alert_toast.py        顶部滑入 Toast
│       ├── theme_sweep.py        斜向扫光
│       ├── settings_card.py      设置卡片
│       ├── onboarding.py         首启动引导
│       ├── acrylic.py            亚克力
│       └── tray.py               系统托盘
│
├── reports/
│   └── exporter.py               HTML 报告生成
│
├── tools/
│   ├── tester.py                 功能检验工具
│   └── diagnose_export.py        导出诊断
│
└── tests/
    ├── test_camera_mic.py
    └── test_rules.py
```

### 杀软误报处理

PyInstaller 打包的程序**常被误报**（尤其是涉及摄像头、键盘、WMI 的功能）：

- 关闭 UPX（`build.spec` 里 `upx=False`）
    
- 用 onedir 模式（比 onefile 误报率低）
    
- 提交到 [virustotal.com](https://www.virustotal.com/) 检查
    
- 企业环境建议申请代码签名证书
    

---

## 十、作者与致谢

**作者**：QQ `3226601342`

### 项目定位

本项目是**学习性质的 POC**，用于理解 Windows 主机安全监控的技术原理。不构成任何商业产品，不提供任何安全承诺。

### 使用边界

- ✅ 在自己的机器上运行
    
- ✅ 学习源码、修改、二次开发
    
- ✅ 用于教学、研究、面试展示
    
- ❌ 未经授权部署到他人机器
    
- ❌ 修改成窃密/远控工具
    
- ❌ 用于任何违法场景
    
---

**License**：仅供学习交流使用。

**免责声明**：使用本工具产生的一切后果由使用者自行承担。作者不对任何滥用行为负责。

---

<div align="center">

**Made with Python & Qt**

⭐ 如果这个项目对你有帮助，欢迎 star

</div>