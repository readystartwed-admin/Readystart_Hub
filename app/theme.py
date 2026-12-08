"""라이트/다크 모드 색상 (CareerHub 디자인 기준) 과 공통 스타일."""
from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# 디자인 토큰 ---------------------------------------------------------------
TOKENS_DARK = {
    "bg": "#120d0b", "ink": "#f3eeeb", "mut": "#cdc4bf", "line": "#2c2522", "soft": "#1c1613",
    "tagbg": "#2a221d", "acc": "#f37021", "onacc": "#1f1208", "brand": "#5fd4ff", "neg": "#ff6a45",
    "ok": "#5cc893", "input": "#17110e",
}
TOKENS_LIGHT = {
    "bg": "#ffffff", "ink": "#141414", "mut": "#474747", "line": "#e4e1df", "soft": "#f6f4f2",
    "tagbg": "#efebe8", "acc": "#c2410c", "onacc": "#ffffff", "brand": "#0679b5", "neg": "#d4380d",
    "ok": "#1e8e57", "input": "#ffffff",
}

# BOM 표 등에서 쓰는 색 -------------------------------------------------------
LIGHT = {
    "header_bg": "#F6F4F2", "header_line": "#D9D4D0", "header_text": "#141414",
    "assy_bg": "#FFF1E3", "calc_bg": "#EEF6FA", "select_bg": "#FFD9BD", "select_text": "#000000",
    "placeholder": "#A39C97", "grid": "#E4E1DF", "totals_bg": "#F6F4F2", "totals_line": "#E4E1DF",
}
DARK = {
    "header_bg": "#1C1613", "header_line": "#3A302B", "header_text": "#F3EEEB",
    "assy_bg": "#33200F", "calc_bg": "#14191C", "select_bg": "#6B3415", "select_text": "#FFFFFF",
    "placeholder": "#7A706A", "grid": "#2C2522", "totals_bg": "#1C1613", "totals_line": "#2C2522",
}
_current = DARK
tokens = TOKENS_DARK
dark_mode = True

UI_FONT = "맑은 고딕" if sys.platform.startswith("win") else "Noto Sans CJK KR"


def c(name: str) -> QColor:
    return QColor(_current[name])


def t(name: str) -> str:
    return tokens[name]


def brand_font(px: int, bold=True) -> QFont:
    """브랜드/숫자용 좁은 글꼴 (Windows: Bahnschrift Condensed)."""
    f = QFont("Bahnschrift" if sys.platform.startswith("win") else "DejaVu Sans")
    f.setPixelSize(px)
    f.setStretch(QFont.Condensed if sys.platform.startswith("win") else QFont.SemiCondensed)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def stylesheet() -> str:
    k = tokens
    return f"""
    QToolTip {{ background:{k['soft']}; color:{k['ink']}; border:1px solid {k['line']}; padding:4px 6px; }}
    QPushButton {{ background:{k['soft']}; color:{k['ink']}; border:1px solid {k['line']};
                   border-radius:8px; padding:5px 14px; }}
    QPushButton:hover {{ border-color:{k['acc']}; }}
    QPushButton:pressed {{ background:{k['tagbg']}; }}
    QPushButton:disabled {{ color:{k['mut']}; border-color:{k['line']}; }}
    QPushButton[primary="true"] {{ background:{k['acc']}; color:{k['onacc']}; border:1px solid {k['acc']};
                                   font-weight:bold; }}
    QPushButton[primary="true"]:hover {{ background:{QColor(k['acc']).lighter(112).name()}; }}
    QPushButton[danger="true"] {{ color:{k['neg']}; }}
    QLineEdit {{ background:{k['input']}; color:{k['ink']}; border:1px solid {k['line']};
                 border-radius:6px; padding:4px 6px; selection-background-color:{k['acc']}; }}
    QLineEdit:focus {{ border-color:{k['acc']}; }}
    QMenu {{ background:{k['soft']}; color:{k['ink']}; border:1px solid {k['line']}; padding:4px; }}
    QMenu::item {{ padding:5px 22px 5px 14px; border-radius:4px; }}
    QMenu::item:selected {{ background:{k['tagbg']}; color:{k['acc']}; }}
    QMenu::separator {{ height:1px; background:{k['line']}; margin:4px 6px; }}
    QStatusBar {{ color:{k['mut']}; border-top:1px solid {k['line']}; }}
    QTableWidget {{ gridline-color:{k['line']}; }}
    QHeaderView::section {{ background:{k['soft']}; color:{k['ink']}; border:none;
                            border-bottom:1px solid {k['line']}; border-right:1px solid {k['line']}; padding:5px; }}
    """


def apply(app: QApplication, dark: bool):
    global _current, dark_mode, tokens
    dark_mode = dark
    _current = DARK if dark else LIGHT
    tokens = TOKENS_DARK if dark else TOKENS_LIGHT
    app.setStyle("Fusion")
    k = tokens
    p = QPalette()
    if dark:
        rows = [
            (QPalette.Window, "#120d0b"), (QPalette.WindowText, k["ink"]), (QPalette.Base, "#17110e"),
            (QPalette.AlternateBase, "#1c1613"), (QPalette.ToolTipBase, "#1c1613"), (QPalette.ToolTipText, k["ink"]),
            (QPalette.Text, k["ink"]), (QPalette.Button, "#1c1613"), (QPalette.ButtonText, k["ink"]),
            (QPalette.BrightText, k["neg"]), (QPalette.Link, k["brand"]),
            (QPalette.Highlight, "#6B3415"), (QPalette.HighlightedText, "#FFFFFF"),
            (QPalette.PlaceholderText, "#7A706A"), (QPalette.Mid, "#2c2522"), (QPalette.Dark, "#0b0807"),
            (QPalette.Light, "#3a302b"), (QPalette.Midlight, "#2c2522"), (QPalette.Shadow, "#000000"),
        ]
        dis = "#6b625d"
    else:
        rows = [
            (QPalette.Window, "#ffffff"), (QPalette.WindowText, k["ink"]), (QPalette.Base, "#ffffff"),
            (QPalette.AlternateBase, "#f6f4f2"), (QPalette.ToolTipBase, "#f6f4f2"), (QPalette.ToolTipText, k["ink"]),
            (QPalette.Text, k["ink"]), (QPalette.Button, "#f6f4f2"), (QPalette.ButtonText, k["ink"]),
            (QPalette.BrightText, k["neg"]), (QPalette.Link, k["brand"]),
            (QPalette.Highlight, "#FFD9BD"), (QPalette.HighlightedText, "#000000"),
            (QPalette.PlaceholderText, "#A39C97"), (QPalette.Mid, "#d9d4d0"), (QPalette.Dark, "#b5aea9"),
            (QPalette.Light, "#ffffff"), (QPalette.Midlight, "#eeeae7"), (QPalette.Shadow, "#8a837e"),
        ]
        dis = "#a39c97"
    for role, col in rows:
        p.setColor(role, QColor(col))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        p.setColor(QPalette.Disabled, role, QColor(dis))
    app.setPalette(p)
    app.setStyleSheet(stylesheet())
