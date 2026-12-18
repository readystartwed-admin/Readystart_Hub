"""라이트/다크 모드 색상과 공통 스타일.

Adobe Spectrum 2 디자인 시스템의 회색 단계·간격·모서리 규칙을 따른다.
(회색 25~900, 강조색 파랑, 알약 모양 버튼, 8px 입력칸, 얇은 스크롤바)
Nexus 고유색(하늘색 #5fd4ff)은 로고·앱 타일·브랜드 표시에만 쓴다.
"""
from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# 디자인 토큰 ---------------------------------------------------------------
# bg: 화면 바탕 / base: 가장 어두운 바탕(머리글·레일) / panel: 카드 / raised: 버튼·입력칸
# line: 구분선 / line2: 진한 테두리 / ink: 글자 / mut: 보조 글자 / sub: 흐린 글자
TOKENS_DARK = {
    "base": "#111111", "bg": "#1b1b1b", "panel": "#222222", "raised": "#2c2c2c", "hover": "#323232",
    "line": "#2f2f2f", "line2": "#4a4a4a", "ink": "#f2f2f2", "mut": "#c8c8c8", "sub": "#8f8f8f",
    "soft": "#2c2c2c", "tagbg": "#393939", "acc": "#4b75ff", "acc_hover": "#5c84ff", "onacc": "#ffffff",
    "brand": "#5fd4ff", "neg": "#ff6a5a", "ok": "#3fbf7f", "warn": "#f0a23b", "input": "#1e1e1e",
    "outline": "#dbdbdb", "sel": "#26314f", "chrome": "#262626", "canvas": "#161616",
}
TOKENS_LIGHT = {
    "base": "#f8f8f8", "bg": "#ffffff", "panel": "#ffffff", "raised": "#f3f3f3", "hover": "#e9e9e9",
    "line": "#e6e6e6", "line2": "#c6c6c6", "ink": "#131313", "mut": "#505050", "sub": "#717171",
    "soft": "#f3f3f3", "tagbg": "#e9e9e9", "acc": "#3b63fb", "acc_hover": "#274dea", "onacc": "#ffffff",
    "brand": "#0679b5", "neg": "#d7373f", "ok": "#12805c", "warn": "#cb6f10", "input": "#ffffff",
    "outline": "#292929", "sel": "#e5ecff", "chrome": "#f5f5f5", "canvas": "#e2e2e2",
}

# BOM 표 등에서 쓰는 색 -------------------------------------------------------
LIGHT = {
    "header_bg": "#F3F3F3", "header_line": "#DADADA", "header_text": "#131313",
    "assy_bg": "#EEF2FF", "calc_bg": "#F4F8FB", "select_bg": "#D6E0FF", "select_text": "#000000",
    "placeholder": "#9A9A9A", "grid": "#E6E6E6", "totals_bg": "#F8F8F8", "totals_line": "#E6E6E6",
}
DARK = {
    "header_bg": "#222222", "header_line": "#3A3A3A", "header_text": "#F2F2F2",
    "assy_bg": "#1F2538", "calc_bg": "#1A1F22", "select_bg": "#2E3F7A", "select_text": "#FFFFFF",
    "placeholder": "#6D6D6D", "grid": "#2F2F2F", "totals_bg": "#1E1E1E", "totals_line": "#2F2F2F",
}
_current = DARK
tokens = TOKENS_DARK
dark_mode = True

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
UI_FONT = "맑은 고딕" if IS_WIN else ("Apple SD Gothic Neo" if IS_MAC else "Noto Sans CJK KR")
LATIN_FONT = "Segoe UI" if IS_WIN else ("Helvetica Neue" if IS_MAC else "DejaVu Sans")
# Adobe 앱 글꼴(Adobe Clean)과 가장 닮은 무료 글꼴 Source Sans 3 (SIL OFL, assets/fonts)
BRAND_FONT = LATIN_FONT
_fonts_loaded = False


def load_fonts():
    """assets/fonts 의 Source Sans 3 를 등록하고, 성공하면 영문 글꼴로 쓴다."""
    global _fonts_loaded, BRAND_FONT, LATIN_FONT
    if _fonts_loaded:
        return
    _fonts_loaded = True
    import os
    from PySide6.QtGui import QFontDatabase
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    d = os.path.join(base, "assets", "fonts")
    fams = set()
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.lower().endswith((".ttf", ".otf")):
                fid = QFontDatabase.addApplicationFont(os.path.join(d, f))
                fams.update(QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else [])
    if "Source Sans 3" in fams:
        BRAND_FONT = LATIN_FONT = "Source Sans 3"


def c(name: str) -> QColor:
    return QColor(_current[name])


def t(name: str) -> str:
    return tokens[name]


def brand_font(px: int, bold=True) -> QFont:
    """제목/숫자용 글꼴 (Adobe Clean 대신 Segoe UI 계열)."""
    f = QFont(LATIN_FONT)
    f.setFamilies([LATIN_FONT, UI_FONT])
    f.setPixelSize(px)
    f.setWeight(QFont.Bold if bold else QFont.Normal)
    return f


def ui_font(px: int, weight=QFont.Normal) -> QFont:
    f = QFont(UI_FONT)
    f.setFamilies([LATIN_FONT, UI_FONT])
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def stylesheet() -> str:
    k = tokens
    return f"""
    QToolTip {{ background:{k['raised']}; color:{k['ink']}; border:1px solid {k['line2']}; padding:5px 8px;
                border-radius:6px; }}
    QPushButton {{ background:transparent; color:{k['ink']}; border:2px solid {k['line2']};
                   border-radius:15px; padding:4px 14px; min-height:18px; font-weight:600; }}
    QPushButton:hover {{ background:{k['hover']}; border-color:{k['outline']}; }}
    QPushButton:pressed {{ background:{k['tagbg']}; }}
    QPushButton:checked {{ background:{k['tagbg']}; border-color:{k['outline']}; }}
    QPushButton:disabled {{ color:{k['sub']}; border-color:{k['line']}; }}
    QPushButton[primary="true"] {{ background:{k['acc']}; color:{k['onacc']}; border:2px solid {k['acc']}; }}
    QPushButton[primary="true"]:hover {{ background:{k['acc_hover']}; border-color:{k['acc_hover']}; }}
    QPushButton[primary="true"]:disabled {{ background:{k['tagbg']}; border-color:{k['tagbg']}; color:{k['sub']}; }}
    QPushButton[danger="true"] {{ color:{k['neg']}; }}
    QPushButton[danger="true"]:hover {{ border-color:{k['neg']}; }}
    QLineEdit, QPlainTextEdit, QTextEdit {{ background:{k['input']}; color:{k['ink']}; border:1px solid {k['line2']};
                 border-radius:8px; padding:5px 8px; selection-background-color:{k['acc']}; }}
    QLineEdit:hover {{ border-color:{k['sub']}; }}
    QLineEdit:focus, QPlainTextEdit:focus {{ border:2px solid {k['acc']}; padding:4px 7px; }}
    QMenu {{ background:{k['panel']}; color:{k['ink']}; border:1px solid {k['line2']}; padding:6px;
             border-radius:8px; }}
    QMenu::item {{ padding:7px 26px 7px 14px; border-radius:6px; }}
    QMenu::item:selected {{ background:{k['hover']}; }}
    QMenu::separator {{ height:1px; background:{k['line']}; margin:5px 8px; }}
    QStatusBar {{ background:{k['base']}; color:{k['sub']}; border-top:1px solid {k['line']}; }}
    QStatusBar::item {{ border:none; }}
    QTableWidget {{ gridline-color:{k['line']}; }}
    QHeaderView::section {{ background:{k['raised']}; color:{k['ink']}; border:none;
                            border-bottom:1px solid {k['line']}; border-right:1px solid {k['line']}; padding:6px;
                            font-weight:600; }}
    QScrollBar:vertical {{ background:transparent; width:12px; margin:2px; }}
    QScrollBar::handle:vertical {{ background:{k['line2']}; border-radius:4px; min-height:30px; margin:0 2px; }}
    QScrollBar::handle:vertical:hover {{ background:{k['sub']}; }}
    QScrollBar:horizontal {{ background:transparent; height:12px; margin:2px; }}
    QScrollBar::handle:horizontal {{ background:{k['line2']}; border-radius:4px; min-width:30px; margin:2px 0; }}
    QScrollBar::handle:horizontal:hover {{ background:{k['sub']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
    QCheckBox::indicator {{ width:14px; height:14px; border:2px solid {k['line2']}; border-radius:3px;
                            background:transparent; }}
    QCheckBox::indicator:checked {{ background:{k['acc']}; border-color:{k['acc']}; }}
    QTextBrowser {{ background:{k['panel']}; border:1px solid {k['line']}; border-radius:8px; }}
    QDialog {{ background:{k['bg']}; }}
    """


def apply(app: QApplication, dark: bool):
    global _current, dark_mode, tokens
    load_fonts()
    dark_mode = dark
    _current = DARK if dark else LIGHT
    tokens = TOKENS_DARK if dark else TOKENS_LIGHT
    if getattr(app, "_rs_fusion", False) is not True:   # 한 번만: 다시 고르면 모든 위젯을 처음부터 다시 꾸며 수 초 걸림
        app.setStyle("Fusion")                           # (스타일시트를 쓰면 style().name() 이 비어 있어 이름으로는 못 가림)
        app._rs_fusion = True
    k = tokens
    p = QPalette()
    rows = [
        (QPalette.Window, k["bg"]), (QPalette.WindowText, k["ink"]), (QPalette.Base, k["input"]),
        (QPalette.AlternateBase, k["raised"]), (QPalette.ToolTipBase, k["raised"]), (QPalette.ToolTipText, k["ink"]),
        (QPalette.Text, k["ink"]), (QPalette.Button, k["raised"]), (QPalette.ButtonText, k["ink"]),
        (QPalette.BrightText, k["neg"]), (QPalette.Link, k["acc"]),
        (QPalette.Highlight, _current["select_bg"]), (QPalette.HighlightedText, _current["select_text"]),
        (QPalette.PlaceholderText, _current["placeholder"]), (QPalette.Mid, k["line2"]),
        (QPalette.Dark, "#0b0b0b" if dark else "#b1b1b1"), (QPalette.Light, k["hover"]),
        (QPalette.Midlight, k["line"]), (QPalette.Shadow, "#000000" if dark else "#8a8a8a"),
    ]
    for role, col in rows:
        p.setColor(role, QColor(col))
    dis = "#6d6d6d" if dark else "#a0a0a0"
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        p.setColor(QPalette.Disabled, role, QColor(dis))
    app.setPalette(p)
    app.setStyleSheet(stylesheet())
