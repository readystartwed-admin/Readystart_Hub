"""Readystart Hub 창 스타일시트 (Creative Cloud 데스크탑: 옅은 회색 바탕 + 흰 둥근 카드 + 알약 버튼)."""
from __future__ import annotations

from app import theme

from .widgets import pal


def sheet() -> str:
    k = pal()
    return f"""
    QMainWindow, QWidget#central {{ background:{k['stage']}; }}
    QFrame#top {{ background:{k['stage']}; border:none; }}
    QStackedWidget#stage, QWidget#inner, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget
        {{ background:{k['page']}; }}
    QWidget#homepage, QWidget#homepage QScrollArea, QWidget#homepage QWidget#inner {{ background:{k['stage']}; }}
    QLineEdit#search {{ background:{k['card']}; border:1.5px solid {k['line2']}; border-radius:19px;
                        padding:8px 16px; color:{k['ink']}; font-size:10pt; }}
    QLineEdit#search:hover {{ border-color:{k['sub']}; }}
    QLineEdit#search:focus {{ border:2px solid {k['acc']}; padding:7px 15px; }}
    QLabel {{ color:{k['ink']}; background:transparent; }}
    QLabel[role="h1"] {{ font-size:16pt; font-weight:bold; }}
    QLabel[role="h2"] {{ font-size:12.5pt; font-weight:bold; }}
    QLabel[role="h3"] {{ font-size:10.5pt; font-weight:bold; }}
    QLabel[role="p"] {{ color:{k['mut']}; font-size:9.5pt; }}
    QLabel[role="ink"] {{ color:{k['ink']}; font-size:9.5pt; }}
    QLabel[role="sub"] {{ color:{k['sub']}; font-size:8.5pt; }}
    QLabel[role="small"] {{ color:{k['mut']}; font-size:8.5pt; }}

    QPushButton[kind="outline"] {{ background:transparent; color:{k['ink']}; border:1.5px solid {k['ink']};
                                   border-radius:12px; padding:2px 13px; min-height:18px; font-weight:normal; }}
    QPushButton[kind="outline"]:hover {{ background:{k['hover']}; }}
    QPushButton[kind="outline"]:disabled {{ color:{k['sub']}; border-color:{k['line2']}; }}
    QPushButton[kind="primary"] {{ background:{k['acc']}; color:white; border:none; border-radius:13px;
                                   padding:4px 16px; min-height:18px; font-weight:bold; }}
    QPushButton[kind="primary"]:hover {{ background:{k['acc_hover']}; }}
    QPushButton[kind="primary"][small="false"] {{ border-radius:16px; padding:7px 22px; font-size:10pt; }}
    QPushButton[kind="primary"]:disabled {{ background:{k['chip']}; color:{k['sub']}; }}
    QPushButton[kind="outline"][small="false"] {{ border-radius:16px; padding:5px 20px; font-size:10pt;
                                                  border-width:2px; }}
    QPushButton[kind="dark"] {{ background:{k['ink']}; color:{k['stage']}; border:none; border-radius:16px;
                                padding:7px 20px; font-weight:bold; }}
    QPushButton[kind="white"] {{ background:white; color:#131313; border:none; border-radius:14px;
                                 padding:5px 16px; font-weight:bold; }}
    QPushButton[kind="white"]:hover {{ background:#e9e9e9; }}
    QPushButton[kind="soft"] {{ background:{'#2a3555' if theme.dark_mode else '#e1ebfd'}; color:{k['ink']};
                                border:none; border-radius:8px; padding:7px 14px; font-weight:normal; }}
    QPushButton[kind="soft"]:hover {{ background:{'#334067' if theme.dark_mode else '#d3e1fb'}; }}
    QPushButton[kind="ghost"] {{ background:transparent; color:{k['ink']}; border:none; border-radius:8px;
                                 padding:6px 10px; font-weight:normal; text-align:left; }}
    QPushButton[kind="ghost"]:hover {{ background:{k['hover']}; }}
    QPushButton[kind="chip"] {{ background:{k['chip']}; color:{k['ink']}; border:none; border-radius:8px;
                                padding:7px 13px; font-weight:normal; }}
    QPushButton[kind="chip"]:hover {{ background:{k['line2']}; }}
    QPushButton[kind="chip"]:checked {{ background:{k['chip_on']}; color:{k['chip_on_ink']}; font-weight:bold; }}
    QFrame#banner {{ background:{k['acc']}; }}
    QFrame#banner QLabel {{ color:white; font-weight:bold; }}
    QFrame#hline {{ background:{k['line']}; border:none; max-height:1px; min-height:1px; }}
    """
