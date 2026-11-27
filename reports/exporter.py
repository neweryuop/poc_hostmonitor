# reports/exporter.py
# -*- coding: utf-8 -*-
"""导出 HTML 自包含报告"""

import time
import html as _html
from datetime import datetime


CSS = """
body { background:#0a0a14; color:#c0f0ff;
       font-family: Consolas, "Microsoft YaHei", monospace;
       padding: 20px; }
h1 { color:#00D4FF; border-bottom:2px solid #00D4FF; padding-bottom:6px; }
h2 { color:#00E5FF; margin-top:26px; border-left:4px solid #00D4FF;
     padding-left:8px; }
table { border-collapse: collapse; width:100%; margin-top:8px;
        background:#0a1220; }
th, td { border:1px solid #005a80; padding:6px 10px;
         text-align:left; font-size:13px; }
th { background:#002a3f; color:#00E5FF; }
tr:nth-child(even) td { background:#0f1524; }
.bar { height:16px; background:#003a55; border-radius:8px;
       overflow:hidden; display:inline-block; width:160px; vertical-align:middle; }
.bar > div { height:100%; background:linear-gradient(90deg,#00D4FF,#00E5FF); }
.ok { color:#00FF7F; }
.warn { color:#FFB300; }
.crit { color:#FF5252; }
.footer { color:#6a8a9a; margin-top:30px; font-size:12px;
          border-top:1px dashed #234; padding-top:8px; }
"""


def _esc(s):
    return _html.escape(str(s))


def _row(k, v):
    return f"<tr><td><b>{_esc(k)}</b></td><td>{_esc(v)}</td></tr>"


def _bar(pct: float) -> str:
    pct = max(0.0, min(100.0, float(pct)))
    return (
        f'<span class="bar"><div style="width:{pct:.1f}%"></div></span>'
        f' {pct:.1f}%'
    )


def build_html(snapshot: dict) -> str:
    """snapshot 结构:
    {
        "metrics": {...}, "hardware": {...}, "software": {...},
        "privacy": {"webcam":[], "microphone":[]},
        "alerts": [(ts, type, payload), ...],
        "net": {"listening": [], "topn": []},
        "gpu": [], "temp": []
    }
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    m = snapshot.get("metrics", {})
    hw = snapshot.get("hardware", {})
    sw = snapshot.get("software", {})
    pv = snapshot.get("privacy", {})
    alerts = snapshot.get("alerts", [])
    net = snapshot.get("net", {})
    gpu = snapshot.get("gpu", [])
    temp = snapshot.get("temp", [])

    parts = [f'<!DOCTYPE html><html><head><meta charset="utf-8">',
             f"<title>POC 主机安全报告 {now}</title>",
             f"<style>{CSS}</style></head><body>",
             f"<h1>POC 主机安全报告</h1>",
             f"<p>生成时间: {now}</p>"]

    # 资源
    parts.append("<h2>系统资源</h2><table>")
    parts.append(f"<tr><td>CPU</td><td>{_bar(m.get('cpu', 0))}</td></tr>")
    parts.append(f"<tr><td>内存</td><td>{_bar(m.get('mem', 0))}</td></tr>")
    parts.append(f"<tr><td>磁盘</td><td>{_bar(m.get('disk', 0))}</td></tr>")
    parts.append(
        f"<tr><td>网络</td><td>↓ {m.get('net_recv_kb',0):.0f} KB/s"
        f"  ↑ {m.get('net_sent_kb',0):.0f} KB/s</td></tr>"
    )
    parts.append("</table>")

    # 硬件
    parts.append("<h2>硬件信息</h2><table>")
    for k, v in hw.items():
        parts.append(_row(k, v))
    parts.append("</table>")

    # 软件
    parts.append("<h2>软件 / 系统信息</h2><table>")
    for k, v in sw.items():
        parts.append(_row(k, v))
    parts.append("</table>")

    # GPU
    if gpu:
        parts.append("<h2>GPU</h2><table>"
                     "<tr><th>名称</th><th>利用率</th><th>显存</th><th>温度</th></tr>")
        for g in gpu:
            util = g.get("util", -1)
            util_str = "N/A" if util < 0 else f"{util}%"
            mem_used = g.get("mem_used", 0)
            mem_total = g.get("mem_total", 0)
            mem_str = (f"{mem_used:.0f}/{mem_total:.0f} MB"
                       if mem_total else "N/A")
            temp_str = (f"{g.get('temp', -1)}°C"
                        if g.get("temp", -1) > 0 else "N/A")
            parts.append(
                f"<tr><td>{_esc(g.get('name',''))}</td>"
                f"<td>{util_str}</td><td>{mem_str}</td><td>{temp_str}</td></tr>"
            )
        parts.append("</table>")

    # 温度
    if temp:
        parts.append("<h2>温度</h2><table>")
        for t in temp:
            parts.append(_row(t.get("zone", "?"), f"{t.get('celsius', 0)} °C"))
        parts.append("</table>")

    # 网络
    parts.append("<h2>网络监听端口</h2><table>"
                 "<tr><th>IP</th><th>端口</th></tr>")
    for it in net.get("listening", [])[:30]:
        parts.append(
            f"<tr><td>{_esc(it.get('ip',''))}</td>"
            f"<td>{it.get('port','')}</td></tr>"
        )
    parts.append("</table>")

    parts.append("<h2>进程连接 Top10</h2><table>"
                 "<tr><th>进程</th><th>连接数</th></tr>")
    for it in net.get("topn", []):
        parts.append(
            f"<tr><td>{_esc(it.get('name',''))}</td>"
            f"<td>{it.get('count','')}</td></tr>"
        )
    parts.append("</table>")

    # 隐私
    parts.append("<h2>设备隐私</h2><table>"
                 "<tr><th>设备</th><th>应用</th><th>状态</th></tr>")
    for kind, label in (("webcam", "摄像头"), ("microphone", "麦克风")):
        for it in pv.get(kind, []):
            if not it.get("using"):
                continue
            parts.append(
                f"<tr><td>{label}</td><td>{_esc(it.get('app',''))}</td>"
                f"<td class='warn'>使用中</td></tr>"
            )
    parts.append("</table>")

    # 告警
    parts.append(f"<h2>安全告警（最近 {len(alerts)} 条）</h2>")
    parts.append("<table><tr><th>时间</th><th>类型</th><th>内容</th></tr>")
    for ts, kind, payload in alerts:
        try:
            tstr = time.strftime("%m-%d %H:%M:%S", time.localtime(ts))
        except Exception:
            tstr = "-"
        cls = "crit" if "critical" in payload else (
            "warn" if "warning" in payload else "")
        parts.append(
            f"<tr><td>{tstr}</td><td class='{cls}'>{_esc(kind)}</td>"
            f"<td>{_esc(payload[:200])}</td></tr>"
        )
    parts.append("</table>")

    parts.append('<div class="footer">'
                 'POC 主机安全监控 · 自包含 HTML 报告'
                 '</div></body></html>')
    return "".join(parts)


def save_report(snapshot: dict, path: str):
    html = build_html(snapshot)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)