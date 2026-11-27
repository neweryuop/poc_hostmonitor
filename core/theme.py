# core/theme.py
# -*- coding: utf-8 -*-
"""主题定义 + QSS 生成"""

THEMES = {
    "blue": {
        "name": "亮蓝",
        "primary": "#00D4FF",
        "primary2": "#00E5FF",
        "primary3": "#3B82F6",
        "bg": "rgba(2, 8, 16, 140)",
        "border": "rgba(0, 212, 255, 90)",
        "table_bg": "rgba(0, 4, 10, 80)",
        "table_alt": "rgba(0, 4, 10, 40)",
        "header_bg": "rgba(0, 15, 30, 220)",
        "wave": "#00D4FF",
        "tint_argb": 0x80220808,
    },
    "green": {
        "name": "亮绿",
        "primary": "#39FF14",
        "primary2": "#7CFC00",
        "primary3": "#00C853",
        "bg": "rgba(2, 14, 4, 140)",
        "border": "rgba(57, 255, 20, 90)",
        "table_bg": "rgba(0, 12, 2, 80)",
        "table_alt": "rgba(0, 12, 2, 40)",
        "header_bg": "rgba(0, 30, 6, 220)",
        "wave": "#39FF14",
        "tint_argb": 0x80081408,
    },
    "purple": {
        "name": "粉紫",
        "primary": "#C77DFF",
        "primary2": "#E0AAFF",
        "primary3": "#9D4EDD",
        "bg": "rgba(12, 4, 20, 140)",
        "border": "rgba(199, 125, 255, 90)",
        "table_bg": "rgba(16, 4, 26, 80)",
        "table_alt": "rgba(16, 4, 26, 40)",
        "header_bg": "rgba(40, 8, 60, 220)",
        "wave": "#C77DFF",
        "tint_argb": 0x80180828,
    },
}

_current = "blue"


def get(name: str) -> dict:
    return THEMES.get(name, THEMES["blue"])


def set_current(name: str):
    global _current
    if name in THEMES:
        _current = name


def current() -> dict:
    return THEMES[_current]


def build_qss(name: str) -> str:
    t = get(name)
    return f"""
    * {{ font-family: "SimSun", "宋体", serif; color: {t['primary']}; }}
    QWidget {{ font-size: 13px; background: transparent; }}
    #Card {{ background-color: {t['bg']};
             border: 1px solid {t['border']};
             border-radius: 14px; }}
    #CardTitle {{ color: {t['primary']}; font-family: "SimSun";
                  font-size: 15px; font-weight: bold; background: transparent; }}
    QTableWidget {{ background-color: {t['table_bg']};
                    alternate-background-color: {t['table_alt']};
                    border: 1px solid {t['border']};
                    border-radius: 8px; color: {t['primary']};
                    font-size: 13px;
                    gridline-color: {t['border']};
                    selection-background-color: {t['primary']}80;
                    selection-color: #000; }}
    QHeaderView::section {{ background-color: {t['header_bg']};
                            color: {t['primary2']}; border: none;
                            padding: 6px 8px; font-size: 13px;
                            font-weight: bold; }}
    QLineEdit, QComboBox {{ background-color: {t['table_bg']};
                            border: 1px solid {t['border']};
                            border-radius: 6px; padding: 4px 8px;
                            color: {t['primary']}; }}
    QPushButton {{ background-color: {t['primary3']}80;
                   border: 1px solid {t['border']};
                   border-radius: 6px; padding: 4px 12px;
                   color: {t['primary2']}; }}
    QPushButton:hover {{ background-color: {t['primary3']}CC; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {t['primary']}70;
                                   border-radius: 4px; min-height: 26px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollArea {{ background: transparent; border: none; }}
    """