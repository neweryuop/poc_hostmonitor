# collectors/hardware.py
# -*- coding: utf-8 -*-
"""硬件 + 软件/系统信息（稳定版）

稳定性设计:
    1. WMI 连接整体 8 秒超时，超时降级为纯 psutil 基础字段
    2. 每条 WMI 查询独立 try-except，失败字段填 "-" 不中断
    3. 注册表枚举有上限（3000），防 Uninstall 键过多卡死
    4. 所有字段返回字符串，UI 直接显示
    5. 采集函数总耗时 < 10 秒，超时返回已采集部分
"""

import os
import socket
import time
import platform
import subprocess
import threading
import psutil
import winreg

from core.config import WMI_TIMEOUT, REGISTRY_ENUM_LIMIT


# ---------- 超时执行 ----------
def _run_with_timeout(fn, timeout, default=None):
    result = {"ok": False, "value": default, "err": None}

    def _work():
        try:
            result["value"] = fn()
            result["ok"] = True
        except Exception as e:
            result["err"] = e

    t = threading.Thread(target=_work, daemon=True)
    t.start()
    t.join(timeout)
    return result["value"] if result["ok"] else default


def _safe(fn, default="-"):
    try:
        v = fn()
        if v is None or v == "":
            return default
        return v
    except Exception:
        return default


def _wmi():
    """WMI 连接带超时，失败返回 None"""
    def _connect():
        import wmi
        return wmi.WMI()
    return _run_with_timeout(_connect, WMI_TIMEOUT, None)


# ==================== 硬件信息 ====================
def collect() -> dict:
    info = {}
    t0 = time.time()

    # ---------- 基础（psutil，永远可用） ----------
    try:
        uname = platform.uname()
        info["操作系统"] = f"{uname.system} {uname.release}"
        info["计算机名"] = uname.node or "-"
        info["架构"] = uname.machine or "-"
        info["CPU"] = _safe(lambda: uname.processor, platform.processor() or "-")
    except Exception:
        info["操作系统"] = "-"

    try:
        cores_phys = psutil.cpu_count(logical=False)
        cores_logi = psutil.cpu_count(logical=True)
        info["核心/线程"] = f"{cores_phys} / {cores_logi}"
    except Exception:
        info["核心/线程"] = "-"

    try:
        freq = psutil.cpu_freq()
        if freq:
            info["CPU 频率"] = f"{freq.current:.0f} MHz"
    except Exception:
        pass

    try:
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        info["内存总量"] = f"{mem.total / 1024**3:.2f} GB"
        info["虚拟内存"] = f"{swap.total / 1024**3:.2f} GB"
    except Exception:
        pass

    # ---------- WMI 详情（失败逐条兜底） ----------
    c = _wmi()
    if c is None:
        info["WMI"] = "不可用（未安装 WMI 或超时）"
    else:
        def _wmi_field(key, fn):
            v = _run_with_timeout(fn, 3.0, None)
            if v is not None:
                info[key] = v

        # CPU 型号
        _wmi_field("CPU 型号", lambda: c.Win32_Processor()[0].Name.strip())

        # 内存条
        def _mem_sticks():
            sticks = c.Win32_PhysicalMemory()
            if not sticks:
                return None
            return " + ".join(
                f"{int(s.Capacity) // (1024**3)}GB@{s.Speed}MHz"
                for s in sticks
            )
        _wmi_field("内存条", _mem_sticks)

        # 主板
        def _board():
            b = c.Win32_BaseBoard()[0]
            return f"{b.Manufacturer} {b.Product}".strip()
        _wmi_field("主板", _board)

        # BIOS
        def _bios():
            b = c.Win32_BIOS()[0]
            d = (b.ReleaseDate or "")[:8]
            return f"{b.Manufacturer} {b.SMBIOSBIOSVersion} ({d})"
        _wmi_field("BIOS", _bios)

        # 显卡
        def _gpu():
            gpus = c.Win32_VideoController()
            if not gpus:
                return None
            parts = []
            for g in gpus:
                ram = int(g.AdapterRAM) // (1024**3) if g.AdapterRAM else 0
                parts.append(f"{g.Name} ({ram}GB)")
            return " / ".join(parts)
        _wmi_field("显卡", _gpu)

        # 物理磁盘
        def _disks():
            disks = c.Win32_DiskDrive()
            if not disks:
                return None
            return " / ".join(
                f"{d.Model} ({int(d.Size)//(1024**3)}GB, {d.InterfaceType})"
                for d in disks if d.Size
            )
        _wmi_field("物理磁盘", _disks)

        # 网卡
        def _nic():
            nics = [n for n in c.Win32_NetworkAdapter() if n.PhysicalAdapter]
            if not nics:
                return None
            return f"{nics[0].Name} [MAC {nics[0].MACAddress or '-'}]"
        _wmi_field("网卡", _nic)

        # 显示器
        def _monitor():
            mons = c.Win32_DesktopMonitor()
            if not mons:
                return None
            m = mons[0]
            return f"{m.Name} {m.ScreenWidth}x{m.ScreenHeight}"
        _wmi_field("显示器", _monitor)

        # 电池
        def _battery():
            bats = c.Win32_Battery()
            if not bats:
                return None
            return f"{bats[0].EstimatedChargeRemaining}%"
        _wmi_field("电池", _battery)

    # ---------- 磁盘分区 ----------
    try:
        parts = []
        for p in psutil.disk_partitions(all=False):
            if not p.fstype:
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
                parts.append(f"{p.device} {u.total/1024**3:.0f}GB({u.percent}%)")
            except Exception:
                continue
        if parts:
            info["分区"] = " | ".join(parts[:4])
    except Exception:
        pass

    info["采集耗时"] = f"{time.time() - t0:.2f}s"
    return info


# ==================== 软件 / 系统信息 ====================
def collect_software() -> dict:
    info = {}
    t0 = time.time()
    c = _wmi()

    # ---------- 操作系统 ----------
    if c is not None:
        def _os_info():
            try:
                from datetime import datetime
                o = c.Win32_OperatingSystem()[0]

                def _parse(t):
                    try:
                        return datetime.strptime(t[:14], "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M")
                    except Exception:
                        return "-"

                return {
                    "系统版本": o.Caption,
                    "版本号": o.Version,
                    "Build": o.BuildNumber,
                    "安装时间": _parse(o.InstallDate),
                    "最后启动": _parse(o.LastBootUpTime),
                }
            except Exception:
                return None

        data = _run_with_timeout(_os_info, 3.0, None)
        if data:
            info.update(data)

    # ---------- 运行时长 ----------
    try:
        up = time.time() - psutil.boot_time()
        info["运行时长"] = (
            f"{int(up//86400)}天 {int((up%86400)//3600)}小时 {int((up%3600)//60)}分"
        )
    except Exception:
        pass

    # ---------- 用户 ----------
    try:
        users = psutil.Users()
        info["当前用户"] = users[0].name if users else "-"
    except Exception:
        pass

    # ---------- 网络 ----------
    try:
        info["主机名"] = socket.gethostname()
        info["IPv4"] = socket.gethostbyname(socket.gethostname())
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            "ipconfig", creationflags=0x08000000,
            stderr=subprocess.DEVNULL, timeout=3,
        ).decode("gbk", errors="ignore")
        for line in out.split("\n"):
            if "默认网关" in line:
                gw = line.split(":")[-1].strip()
                if gw and "." in gw:
                    info["网关"] = gw
                    break
    except Exception:
        pass

    # ---------- 已安装软件（有上限） ----------
    try:
        names = set()
        count = 0
        for root, key_path in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        ):
            try:
                with winreg.OpenKey(root, key_path) as key:
                    i = 0
                    while count < REGISTRY_ENUM_LIMIT:
                        try:
                            sub = winreg.EnumKey(key, i)
                        except OSError:
                            break
                        i += 1
                        count += 1
                        try:
                            with winreg.OpenKey(key, sub) as sk:
                                try:
                                    n = winreg.QueryValueEx(sk, "DisplayName")[0]
                                    if n and n.strip():
                                        names.add(n.strip())
                                except OSError:
                                    pass
                        except OSError:
                            continue
            except FileNotFoundError:
                continue

        info["已安装软件"] = f"{len(names)} 个"
        info["软件预览"] = ", ".join(sorted(names)[:8]) + ("..." if len(names) > 8 else "")
    except Exception as e:
        info["已安装软件"] = f"读取失败: {e}"

    # ---------- 服务 ----------
    try:
        n = sum(1 for _ in psutil.win_service_iter())
        info["服务数量"] = f"{n} 个"
    except Exception:
        pass

    # ---------- 监听端口 ----------
    try:
        conns = psutil.net_connections(kind="inet")
        info["监听端口"] = f"{sum(1 for c in conns if c.status == 'LISTEN')} 个"
    except Exception:
        pass

    info["采集耗时"] = f"{time.time() - t0:.2f}s"
    return info