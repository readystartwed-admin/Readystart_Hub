"""대시보드 화면 (왼쪽 메뉴 '앱' 과 '업데이트' 사이).

3단 구성
- 왼쪽: 할 일 · 캘린더 · 최근 파일 · 라이브러리(2D 도면 · 3D 모델 · 문서 정리)
- 가운데: 세컨드 브레인 (hub/foldermap.py — 내 PC 업무 폴더 지도 · 계층 · 목록, 검색, 미리보기)
- 오른쪽: E-Mail(메일 계정 연동) · 스킬(정식 양식으로 새 문서) · 루틴(Claude 예약 작업)

구성을 바꾸려면 아래 표만 고치면 된다.
  LAYOUT   : 칸별 구역 순서 (이름은 SECTIONS 참고, 빼면 안 보임)
  SCHEDULE : 캘린더 일정 {"YYYY-MM-DD": "내용"}
  LIBRARY  : 라이브러리 종류 (이름, 아이콘, 확장자들)
  TAGS     : 라이브러리 사용 정리 상태 (이름, 색)
  ACCENT_LIGHT / ACCENT_DARK : 구역 위 강조선 · 오늘 표시 · 체크 색 (라이트 / 다크 모드)
양식은 hub/forms.py 의 FORMS, 메일은 hub/mailbox.py 의 PROVIDERS 에서 고친다.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import os
import re
import sys
import time
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QGraphicsBlurEffect, QSizePolicy, QStyle, QStyledItemDelegate, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget, QWidgetAction)

from app import theme
from app.ui import icons

from . import folderscan as fs
from . import cadpreview, docpreview, forms, recent
from .foldermap import FolderGuide, ago, human_size, reveal, store
from .mailbox import PROVIDERS, Mailbox
from .widgets import Card, clear, pal, pill, text
from . import dashlang
from .dashlang import T
from .gcal import GCal, SETTINGS_URL, WEB_URL

# 편집하는 곳 -------------------------------------------------------------------
ACCENT_LIGHT = "#2b5ea7"     # 차분한 진한 블루 (라이트 모드)
ACCENT_DARK = "#5b8ee0"      # 어두운 바탕에서 같은 느낌으로 보이는 블루 (다크 모드)
ACCENT = ACCENT_LIGHT        # 지금 모드의 강조색 (화면을 다시 그릴 때 정함)

LAYOUT = {
    "left": ["todo", "calendar", "recent", "library"],
    "center": ["brain"],
    "right": ["mail", "skill", "routine"],
}

SCHEDULE = {
    # "2026-12-24": "연말 정산 서류 마감",
}

LIBRARY = [
    ("2D 도면", "drawing", {".dwg", ".dxf", ".slddrw", ".idw"}),
    ("3D 모델", "layers", {".step", ".stp", ".igs", ".iges", ".prt", ".sldprt", ".sldasm", ".x_t", ".stl", ".obj",
                          ".fbx", ".glb", ".3dm", ".ipt", ".iam", ".catpart", ".catproduct"}),
    ("문서", "doc", {".pdf", ".docx", ".doc", ".hwp", ".hwpx", ".xlsx", ".xls", ".pptx", ".ppt"}),
]

TAGS = [("검토 중", "#f0a23b"), ("승인", "#4b75ff")]     # + '직접 입력' 으로 적은 상태 (TAG_CUSTOM 색)
TAG_CUSTOM = "#a78bfa"
OLD_TAGS = {"사용 중": "#3fbf7f", "보관": "#8f8f8f"}       # 예전에 붙인 상태는 그 색으로 계속 보임


def tag_color(tag: str) -> str:
    return dict(TAGS).get(tag) or OLD_TAGS.get(tag) or TAG_CUSTOM

# ----------------------------------------------------------------------------
WEEK = ["일", "월", "화", "수", "목", "금", "토"]
BADGE = {".dwg": ("DWG", "#0f6cbd"), ".dxf": ("DXF", "#0f6cbd"), ".pdf": ("PDF", "#c4291c"),
         ".xlsx": ("XLS", "#1d7a45"), ".xls": ("XLS", "#1d7a45"), ".docx": ("DOC", "#2b579a"),
         ".hwp": ("HWP", "#1f8ad6"), ".hwpx": ("HWP", "#1f8ad6"), ".pptx": ("PPT", "#c43e1c")}


FILE_TYPES = {".step": "STP", ".stp": "STP", ".igs": "IGES", ".iges": "IGES", ".doc": "Word", ".docx": "Word",
              ".ppt": "PPT", ".pptx": "PPT", ".xls": "Excel", ".xlsx": "Excel", ".xlsm": "Excel", ".csv": "CSV",
              ".hwp": "HWP", ".hwpx": "HWP", ".jpeg": "JPG", ".sldprt": "SLDPRT", ".sldasm": "SLDASM", ".slddrw": "SLDDRW"}


def file_type(ext: str) -> str:
    """라이브러리 목록 '파일 형식' 칸: DWG · STP · PRT · PDF · Word · PPT · Excel … (모르는 것은 확장자 대문자)."""
    return FILE_TYPES.get(ext, ext[1:].upper() or "?")


# 이 화면에서만 쓰는 아이콘 (공용 icons.py 는 Nexus 와 같이 쓰므로 건드리지 않고 여기서 등록) ------------
def _dash_icon(p, c):
    p.drawRoundedRect(QRectF(4, 4, 9, 9.5), 1.8, 1.8)
    p.drawRoundedRect(QRectF(15, 4, 5, 5.5), 1.5, 1.5)
    p.drawRoundedRect(QRectF(15, 12, 5, 8), 1.5, 1.5)
    p.drawRoundedRect(QRectF(4, 16, 9, 4), 1.5, 1.5)


def _mail_icon(p, c):
    p.drawRoundedRect(QRectF(3.5, 6, 17, 12.5), 2, 2)
    p.drawPolyline(QPolygonF([QPointF(4.5, 7.2), QPointF(12, 12.8), QPointF(19.5, 7.2)]))


def _brain_icon(p, c):
    pts = ((12, 5), (5.5, 12), (18.5, 12), (8, 19), (16, 19))
    for x, y in pts:
        p.drawEllipse(QPointF(x, y), 2.2, 2.2)
    p.drawEllipse(QPointF(12, 12.5), 1.6, 1.6)
    for x, y in pts:
        dx, dy = x - 12, y - 12.5
        n = (dx * dx + dy * dy) ** .5
        p.drawLine(QPointF(12 + dx / n * 1.6, 12.5 + dy / n * 1.6), QPointF(x - dx / n * 2.2, y - dy / n * 2.2))


def _bolt_icon(p, c):
    p.drawPolygon(QPolygonF([QPointF(13.5, 3.5), QPointF(6, 13.5), QPointF(11.5, 13.5), QPointF(10.5, 20.5),
                             QPointF(18, 10.5), QPointF(12.5, 10.5)]))


for _n, _f in (("dashboard", _dash_icon), ("mail", _mail_icon), ("brain", _brain_icon), ("bolt", _bolt_icon)):
    icons._ICONS.setdefault(_n, _f)


def _tool(name: str, tip: str, size=26) -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(name, theme.t("mut"), 16))
    b.setToolTip(tip)
    b.setFixedSize(size, size)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(f"QToolButton{{border:none;border-radius:{size // 2}px;background:transparent;}}"
                    f"QToolButton:hover{{background:{theme.t('hover')};}}"
                    "QToolButton::menu-indicator{image:none;width:0;}")
    return b


def _badge(ext: str, w=30) -> QLabel:
    t, col = BADGE.get(ext, (ext[1:4].upper() or "?", "#6b7280"))
    if ext not in BADGE:
        if ext in LIBRARY[1][2]:
            col = "#7c3aed"
        elif ext in LIBRARY[0][2]:
            col = "#0f6cbd"
    l = QLabel(t)
    l.setFixedSize(w, 18)
    l.setAlignment(Qt.AlignCenter)
    l.setStyleSheet(f"background:{col}; color:white; border-radius:4px; font-size:6.5pt; font-weight:bold;")
    return l


def _short(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"


class ListScroll(QScrollArea):
    """구역 안 목록 스크롤: 테두리 · 바탕 없이, 가로 스크롤 없이, 안쪽 폭을 보이는 폭에 맞춘다.
    내용이 들어가면 그 높이만큼만 차지하고, 자리가 모자라면 줄어들며 스크롤바가 생긴다."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.setStyleSheet("QScrollArea { background:transparent; border:none; }"
                           " QWidget#listinner { background:transparent; }")
        self.viewport().setAutoFillBackground(False)

    def sizeHint(self):
        w = self.widget()
        h = w.sizeHint().height() if w is not None else 0
        return QSize(super().sizeHint().width(), max(h, self.minimumHeight()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = self.widget()
        if w is not None:
            w.setFixedWidth(self.viewport().width())


class Section(Card):
    """대시보드 구역: 위 강조선 + 아이콘 · 제목 · 보조 글 + 내용(body). fill() 에서 내용을 다시 그린다."""

    def __init__(self, page, icon: str, title: str, stretch=False):
        super().__init__("card", 14, True)
        self.page, self.win = page, page.win
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 15, 16, 14)
        v.setSpacing(10)
        h = QHBoxLayout()
        h.setSpacing(7)
        self.ic = QLabel()
        self.ic.setFixedSize(16, 16)
        self.icon_name = icon
        h.addWidget(self.ic)
        h.addWidget(text(title, "h3"))
        self.sub = text("", "sub")
        h.addWidget(self.sub)
        h.addStretch(1)
        self.tools = QHBoxLayout()
        self.tools.setSpacing(2)
        h.addLayout(self.tools)
        v.addLayout(h)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        v.addLayout(self.body, 1)
        if stretch:
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

    def refresh(self):
        self.ic.setPixmap(icons.pixmap(self.icon_name, ACCENT, 16))
        lv = self.level()
        side = 2 if theme.dark_mode else 16
        self.layout().setContentsMargins(side, (15, 12, 10)[lv], side, (14, 11, 9)[lv])
        self.layout().setSpacing((10, 8, 6)[lv])
        clear(self.tools)
        clear(self.body)
        self._has_list = False
        self.fill()
        self._apply_stretch()

    def level(self) -> int:
        """창 높이에 맞춘 촘촘함: 0 = 보통, 1 = 조금 촘촘, 2 = 가장 촘촘 (DashboardPage.fit 이 정한다)."""
        return getattr(self.page, "compact", 0)

    def _apply_stretch(self):
        """목록이 있는 구역만 남는 자리를 나눠 갖는다 (빈 구역이 괜히 커지지 않게)."""
        par = self.parentWidget()
        lay = par.layout() if par is not None else None
        name = next((n for n, c in SECTIONS.items() if isinstance(self, c)), "")
        if lay is not None and lay.indexOf(self) >= 0 and name != "brain":
            lay.setStretchFactor(self, STRETCH.get(name, 0) if self._has_list else 0)

    def fill(self):
        pass

    def list_area(self, min_rows=1, row_h=36) -> QVBoxLayout:
        """구역 안에서만 스크롤되는 목록 칸. 대시보드는 한 화면에 들어가고, 줄이 많으면 이 칸만 내려 본다."""
        self._has_list = True
        sc = ListScroll()
        self._list_scroll = sc
        sc.setMinimumHeight(min_rows * row_h)
        inner = QWidget(objectName="listinner")
        inner.setAttribute(Qt.WA_StyledBackground, False)
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(self.body.spacing())
        sc.setWidget(inner)
        self.body.addWidget(sc, 1)
        return v

    def paintEvent(self, e):
        """다크: 상자 없이 위쪽 가는 강조선만 (검은 바탕에 바로 놓임). 라이트: 흰 카드 + 테두리 + 강조선."""
        if theme.dark_mode:
            p = QPainter(self)
            p.fillRect(QRectF(0, 0, self.width(), 1.5), QColor(ACCENT))
            return
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        clip = QPainterPath()
        clip.addRoundedRect(r, self.radius, self.radius)
        p.setClipPath(clip)
        g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0, QColor(ACCENT))
        c2 = QColor(ACCENT)
        c2.setAlpha(40)
        g.setColorAt(1, c2)
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 3), g)


def _row_button(height=34) -> QPushButton:
    b = QPushButton()
    b.setCursor(Qt.PointingHandCursor)
    b.setFixedHeight(height)
    b.setProperty("kind", "ghost")
    return b


# 할 일 ------------------------------------------------------------------------
class ElideLabel(QLabel):
    """폭이 모자라면 끝을 '…' 로 줄여 그리는 한 줄 글자 (긴 글이 구역 폭을 밀어내지 않게)."""

    def __init__(self, txt="", parent=None):
        super().__init__(parent)
        self.full = txt
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(10)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        r = self.contentsRect()
        p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, self.fontMetrics().elidedText(self.full, Qt.ElideRight, r.width()))


def todos(settings) -> list[dict]:
    """할 일 목록. 항목: text, done, ts(만든 시각), due("YYYY-MM-DD", 없으면 오늘 할 일)."""
    try:
        return json.loads(settings.value(TodoSection.KEY, "[]") or "[]")
    except ValueError:
        return []


def _dday(due: str) -> tuple[str, str]:
    """마감까지 남은 날 → (표시 글자, 색 이름)."""
    try:
        d = (dt.date.fromisoformat(due) - dt.date.today()).days
    except ValueError:
        return "", "sub"
    if d < 0:
        return T("{n}일 지남", n=-d), "neg"
    if d == 0:
        return "D-day", "neg"
    return f"D-{d}", ("warn" if d <= 3 else "sub")


def due_menu(parent, current: str | None, pick) -> QMenu:
    """마감 기한 고르기: 오늘 · 내일 · 날짜 고르기 · 기한 없음."""
    from PySide6.QtWidgets import QCalendarWidget, QWidgetAction
    today = dt.date.today()
    m = QMenu(parent)
    for label, d in ((T("오늘"), today), (T("내일"), today + dt.timedelta(days=1))):
        m.addAction(f"{label}   ·   {d:%m/%d}", lambda d=d: pick(d.isoformat()))
    m.addSeparator()
    cal = QCalendarWidget()
    cal.setGridVisible(False)
    cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    cal.setMinimumSize(250, 190)
    if current:
        try:
            d = dt.date.fromisoformat(current)
            from PySide6.QtCore import QDate
            cal.setSelectedDate(QDate(d.year, d.month, d.day))
        except ValueError:
            pass
    wa = QWidgetAction(m)
    wa.setDefaultWidget(cal)
    m.addAction(wa)
    cal.clicked.connect(lambda qd: (m.close(), pick(qd.toString("yyyy-MM-dd"))))
    m.addSeparator()
    m.addAction(T("기한 없음 (오늘 할 일)"), lambda: pick(None))
    return m


GDONE = "dashboard/gcal_done"     # 할 일 목록에서 체크한 구글 일정 (uid|시작)
GCAL_DAYS = 14                    # 할 일의 '마감 기한' 에 보여 줄 구글 일정: 내일부터 이 날 수까지


class TodoSection(Section):
    """할 일: 위에 '오늘' (기한 없는 일 · 오늘까지인 일), 아래에 '마감 기한' (기한이 있는 일, 가까운 순 · D-n)."""
    KEY = "dashboard/todos"
    MAX = 30                      # 한 무리에 보여 줄 줄 수 (넘치면 구역 안에서 스크롤)

    def __init__(self, page):
        self.new_due = None       # 새로 적을 일의 기한
        super().__init__(page, "check_circle", T("할 일"))

    def items(self) -> list[dict]:
        return todos(self.page.settings)

    def save(self, items, focus=False):
        self.page.settings.setValue(self.KEY, json.dumps(items, ensure_ascii=False))
        self.refresh()
        self.page.refresh_section("calendar")
        if focus:
            QTimer.singleShot(0, lambda: self.input.setFocus())

    def fill(self):
        k = pal()
        items = self.items()
        today = dt.date.today().isoformat()
        left = [t for t in items if not t.get("done")]
        soon = sum(1 for t in left if t.get("due") and t["due"] <= today)
        sub = T("{n}개 남음", n=len(left)) if items else ""
        if soon:
            sub += "  ·  " + T("마감 {n}", n=soon)
        self.sub.setText(sub)
        if any(t.get("done") for t in items):
            cl = _tool("trash", T("끝낸 일 지우기"))
            cl.clicked.connect(lambda: self.save([t for t in self.items() if not t.get("done")]))
            self.tools.addWidget(cl)
        # 입력 줄: [할 일 ………][기한]
        row = QHBoxLayout()
        row.setSpacing(4)
        self.input = QLineEdit()
        self.input.setPlaceholderText(T("할 일을 입력해 주세요"))
        self.input.setMinimumWidth(10)
        self.input.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.input.setStyleSheet(f"QLineEdit {{ background:{k['card2']}; border:1px solid {k['line']}; border-radius:8px;"
                                 f" padding:6px 10px; color:{k['ink']}; font-size:9pt; }}"
                                 f"QLineEdit:focus {{ border-color:{ACCENT}; }}")
        self.input.returnPressed.connect(self._add)
        db = QToolButton()
        db.setCursor(Qt.PointingHandCursor)
        db.setToolTip(T("마감 기한 정하기 (정하지 않으면 오늘 할 일)"))
        if self.new_due:
            db.setText(dt.date.fromisoformat(self.new_due).strftime("%m/%d"))
        else:
            db.setIcon(icons.icon("calendar", k["mut"], 16))
        db.setStyleSheet(f"QToolButton {{ border:1px solid {ACCENT if self.new_due else k['line']}; border-radius:8px;"
                         f" padding:4px 7px; background:{k['card2']}; color:{ACCENT}; font-size:8.5pt; font-weight:bold; }}"
                         f"QToolButton:hover {{ border-color:{ACCENT}; }}"
                         "QToolButton::menu-indicator { image:none; width:0; }")
        db.setMenu(due_menu(db, self.new_due, self._pick_new_due))
        db.setPopupMode(QToolButton.InstantPopup)
        row.addWidget(db)               # 달력 단추가 먼저, 그다음 입력 칸
        row.addWidget(self.input, 1)
        self.body.addLayout(row)
        gc = self.page.gcal
        gdone = set(json.loads(self.page.settings.value(GDONE, "[]") or "[]"))
        horizon = (dt.date.today() + dt.timedelta(days=GCAL_DAYS)).isoformat()
        g_today = [{"gcal": e, "text": e.title, "done": e.key in gdone, "ts": 0} for e in gc.on(today)]
        g_due = [{"gcal": e, "text": e.title, "done": e.key in gdone, "ts": 0, "due": e.day}
                 for e in gc.shown() if today < e.day <= horizon]
        if not items and not g_today and not g_due:
            self.body.addWidget(text(T("마감 기한을 고르고 할 일을 적어 주세요. 기한을 고르지 않으면 오늘 할 일이 되고, "
                                       "고르면 아래 '마감 기한' 에 D-day 와 함께 보입니다."), "sub", wrap=True))
            return
        lst = self.list_area(2, 30)
        key = lambda t: (t.get("done", False), -t.get("ts", 0))
        today_items = sorted(g_today, key=lambda t: (t["done"], t["gcal"].hm)) + \
            sorted((t for t in items if not t.get("due")), key=key)
        due_items = sorted([t for t in items if t.get("due")] + g_due,
                           key=lambda t: (t.get("done", False), t["due"], -t.get("ts", 0)))
        for title, group, empty in ((T("오늘"), today_items, T("오늘 할 일이 없습니다.")),
                                    (T("마감 기한"), due_items, T("기한이 있는 일이 없습니다."))):
            h = text(title, "sub")
            h.setStyleSheet(f"color:{k['sub']}; font-size:8pt; font-weight:bold; padding-top:2px;")
            lst.addWidget(h)
            if not group:
                lst.addWidget(text(empty, "small"))
            for t in group[:self.MAX]:
                lst.addWidget(self._row(t, k))
            if len(group) > self.MAX:
                lst.addWidget(text(T("외 {n}개", n=len(group) - self.MAX), "sub"))
        lst.addStretch(1)

    def _row(self, t, k) -> QWidget:
        w = QWidget()
        w.setContextMenuPolicy(Qt.CustomContextMenu)
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        done = bool(t.get("done"))
        ts = t.get("ts")
        ev = t.get("gcal")
        cb = QCheckBox()
        cb.setChecked(done)
        cb.setCursor(Qt.PointingHandCursor)
        cb.setStyleSheet(f"QCheckBox::indicator {{ width:15px; height:15px; border-radius:4px;"
                         f" border:1.5px solid {k['line2']}; background:{k['card']}; }}"
                         f"QCheckBox::indicator:checked {{ background:{ACCENT}; border-color:{ACCENT}; }}")
        if ev is not None:
            cb.toggled.connect(lambda on, key=ev.key: self._set_gcal(key, on))
        else:
            cb.toggled.connect(lambda on, ts=ts: self._set(ts, on))
        row.addWidget(cb)
        lb = ElideLabel(((ev.hm or T("종일")) + "  " if ev is not None and not t.get("due") else "") + t["text"])
        tip = t["text"]
        if ev is not None:
            tip = T("구글 캘린더") + " · " + (ev.start.replace("T", " ")) + (f"\n{ev.where}" if ev.where else "") + "\n" + tip
        if t.get("due"):
            tip += "\n" + T("마감 {d}", d=t["due"])
        lb.setToolTip(tip + "\n" + (T("오른쪽 버튼: 구글 캘린더에서 보기") if ev is not None else T("오른쪽 버튼: 마감 기한 바꾸기")))
        f = lb.font()
        f.setPointSizeF(9)
        f.setStrikeOut(done)
        lb.setFont(f)
        lb.setStyleSheet(f"color:{k['sub'] if done else k['ink']};")
        lb.setCursor(Qt.PointingHandCursor)
        lb.mousePressEvent = lambda e, cb=cb: cb.toggle() if e.button() == Qt.LeftButton else None
        row.addWidget(lb, 1)
        if t.get("due") and not done:
            txt, col = _dday(t["due"])
            c = k[col]
            bd = QLabel(txt)
            bd.setStyleSheet(f"color:{c}; border:1px solid {c}; border-radius:7px; padding:0 5px; font-size:7.5pt;"
                             " font-weight:bold;")
            row.addWidget(bd)
        if ev is not None:                          # 구글 일정: 지우기 대신 캘린더 표시
            gi = QLabel()
            gi.setPixmap(icons.pixmap("calendar", ACCENT, 14))
            gi.setFixedSize(22, 22)
            gi.setAlignment(Qt.AlignCenter)
            gi.setToolTip(T("구글 캘린더 일정"))
            row.addWidget(gi)
            w.customContextMenuRequested.connect(lambda pos, w=w, ev=ev: self._gcal_menu(w, ev).exec(w.mapToGlobal(pos)))
            return w
        x = _tool("close", T("지우기"), 22)
        x.clicked.connect(lambda _=False, ts=ts: self.save([u for u in self.items() if u.get("ts") != ts]))
        row.addWidget(x)
        w.customContextMenuRequested.connect(
            lambda pos, w=w, t=t: due_menu(w, t.get("due"), lambda d, ts=ts: self._set_due(ts, d)).exec(w.mapToGlobal(pos)))
        return w

    def _pick_new_due(self, d):
        self.new_due = d
        typed = self.input.text()
        self.refresh()
        self.input.setText(typed)
        QTimer.singleShot(0, lambda: self.input.setFocus())

    def _add(self):
        t = self.input.text().strip()
        if t:
            item = {"text": t, "done": False, "ts": time.time()}
            if self.new_due:
                item["due"] = self.new_due
            self.new_due = None
            self.save(self.items() + [item], focus=True)

    def _set(self, ts, on):
        items = self.items()
        for t in items:
            if t.get("ts") == ts:
                t["done"] = on
        self.save(items)

    def _set_gcal(self, key, on):
        done = set(json.loads(self.page.settings.value(GDONE, "[]") or "[]"))
        (done.add if on else done.discard)(key)
        live = {e.key for e in self.page.gcal.events + self.page.gcal.local_events()}
        self.page.settings.setValue(GDONE, json.dumps(sorted(k for k in done if k in live), ensure_ascii=False))
        self.refresh()

    def _gcal_menu(self, parent, ev) -> QMenu:
        m = QMenu(parent)
        d = dt.date.fromisoformat(ev.day)
        m.addAction(T("구글 캘린더에서 보기"),
                    lambda: QDesktopServices.openUrl(QUrl(f"{WEB_URL}/day/{d.year}/{d.month}/{d.day}")))
        return m

    def _set_due(self, ts, d):
        items = self.items()
        for t in items:
            if t.get("ts") == ts:
                if d:
                    t["due"] = d
                else:
                    t.pop("due", None)
        self.save(items)


# 캘린더 ------------------------------------------------------------------------
class MonthView(QWidget):
    """이번 달 달력: 오늘은 강조색 원, 일정이 있는 날은 밑줄 (마우스를 올리면 내용)."""

    def __init__(self, settings=None, gcal=None, level=0):
        super().__init__()
        self.level = level                              # 창이 낮으면 날짜 줄을 낮게 (대시보드가 한 화면에 들어가게)
        self.settings = settings
        self.gcal = gcal
        today = dt.date.today()
        self.y, self.m = today.year, today.month
        self.sel = today                                # 아래에 일정을 보여 줄 날
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        self.build()

    def shift(self, d):
        m = self.m + d
        self.y += (m - 1) // 12
        self.m = (m - 1) % 12 + 1
        self.build()

    def build(self):
        clear(self.v)
        k = pal()
        head = QHBoxLayout()
        title = text(T("{y}년 {m}월", y=self.y, m=self.m), "ink")
        title.setStyleSheet("font-weight:bold;")
        head.addWidget(title)
        head.addStretch(1)
        for nm, d, tip in (("chevron_l", -1, T("이전 달")), ("chevron_r", 1, T("다음 달"))):
            b = _tool(nm, tip)
            b.clicked.connect(lambda _=False, d=d: self.shift(d))
            head.addWidget(b)
        self.v.addLayout(head)
        today = dt.date.today()
        events = dict(SCHEDULE)                        # 날짜 → 일정 글 (할 일 마감 포함)
        self._due = {}                                 # 날짜 → 마감 할 일 글 (날짜 창에 보임)
        for t in (todos(self.settings) if self.settings is not None else []):
            if t.get("due") and not t.get("done"):
                self._due.setdefault(t["due"], []).append(t["text"])
                line = T("마감") + " · " + t["text"]
                events[t["due"]] = events[t["due"]] + "\n" + line if t["due"] in events else line
        marks = {d: [ACCENT] for d in events}           # 날짜 → 밑줄 색 (캘린더마다 제 색, 할 일 마감 · 메모는 파랑)
        for e in (self.gcal.shown() if self.gcal is not None else []):
            line = (e.hm + " " if e.hm else "") + e.title
            for d in e.days:                           # 여러 날 일정은 걸친 날 모두 표시
                events[d] = events[d] + "\n" + line if d in events else line
                cs = marks.setdefault(d, [])
                c = e.color or ACCENT
                if c not in cs:
                    cs.append(c)
        weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(self.y, self.m)
        self.grid = HeatGrid(weeks, self.m, events, marks, self.sel, (22, 19, 17)[self.level])
        self.grid.clicked.connect(self._pick_day)
        self.v.addWidget(self.grid)
        self._agenda(events, k)
        # 날짜를 누르면 그날 일정 창 (구글 캘린더의 일정 팝업처럼). 그 창의 '＋' 로 그날 일정 추가 (EventDialog)

    def _agenda(self, events, k):
        """고른 날(처음에는 오늘)의 일정: 'n월 n일 (요일) 일정 n건' + 앞의 한두 개."""
        day = self.sel
        lines = [x for x in events.get(day.isoformat(), "").split("\n") if x]
        row = QHBoxLayout()
        row.setSpacing(6)
        a = QLabel(f"{_md(day)} ({T(WEEK[(day.weekday() + 1) % 7])})")
        a.setStyleSheet(f"color:{k['ink']}; font-size:8.5pt; font-weight:bold;")
        row.addWidget(a)
        b = QLabel(T("일정 {n}건", n=len(lines)))
        b.setStyleSheet(f"color:{k['sub']}; font-size:8pt;")
        row.addWidget(b)
        row.addStretch(1)
        row.addWidget(HeatLegend())
        self.v.addLayout(row)
        show = (2, 1, 0)[self.level]
        for i, line in enumerate(lines[:show]):
            more = len(lines) - show if i == show - 1 else 0
            lb = ElideLabel(line + (f"   +{more}" if more > 0 else ""))
            lb.setToolTip("\n".join(lines))
            lb.setStyleSheet(f"color:{k['mut']}; font-size:8.5pt;")
            self.v.addWidget(lb)

    def _pick_day(self, day, rect):
        self.sel = day
        at = QRect(self.grid.mapToGlobal(rect.topLeft()), rect.size())
        self.build()
        self.open_day(day, at)

    def open_day(self, day: dt.date, anchor):
        key = day.isoformat()
        evs = [e for e in (self.gcal.shown() if self.gcal is not None else []) if key in e.days]
        pop = DayPopup(self, day, evs, self._due.get(key, []), SCHEDULE.get(key, ""), self.gcal)
        pop.add.connect(lambda d=day: QTimer.singleShot(0, lambda: self.add_event(d)))
        pop.show_at(anchor)

    def add_event(self, day: dt.date):
        if self.gcal is None:
            return
        EventDialog(self.window(), self.gcal, day).exec()


def _swatch(color: str) -> QIcon:
    pm = QPixmap(14, 14)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(1, 1, 12, 12), 3, 3)
    p.end()
    return QIcon(pm)


def _check_pm(color: str, on: bool, size=16) -> QPixmap:
    """구글 캘린더 체크박스: 켜면 캘린더 색 네모 + 흰 체크, 끄면 캘린더 색 테두리만."""
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(1.5, 1.5, size - 3, size - 3)
    c = QColor(color)
    if on:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(r, 3, 3)
        pen = QPen(QColor("#202124") if c.lightnessF() > 0.75 else QColor("white"), 2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPolyline(QPolygonF([QPointF(size * 0.27, size * 0.52), QPointF(size * 0.43, size * 0.68),
                                  QPointF(size * 0.74, size * 0.36)]))
    else:
        p.setPen(QPen(c, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
    p.end()
    return pm


class _CalCheck(QWidget):
    """⋯ 메뉴의 캘린더 한 줄: 색 체크박스 + 이름. 눌러도 메뉴가 닫히지 않는다."""
    toggled = Signal(bool)

    def __init__(self, name: str, color: str, on: bool):
        super().__init__()
        self.color, self.on = color, on
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 6, 18, 6)
        h.setSpacing(10)
        self.box = QLabel()
        self.box.setStyleSheet("background:transparent;")
        h.addWidget(self.box)
        lb = QLabel(name)
        lb.setStyleSheet("background:transparent;")
        h.addWidget(lb, 1)
        self._paint()

    def _paint(self):
        self.box.setPixmap(_check_pm(self.color, self.on))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.on = not self.on
            self._paint()
            self.toggled.emit(self.on)

    def event(self, e):
        if e.type() in (QEvent.HoverEnter, QEvent.HoverLeave):
            self.update()
        return super().event(e)

    def paintEvent(self, e):
        if self.underMouse():
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.t("hover")))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(4, 0, -4, 0), 6, 6)
            p.end()


def _heat(n: int) -> QColor:
    """일정 수 → 칸 색 (0 = 빈 칸, 4건 이상 = 가장 진함)."""
    k = pal()
    base, top = QColor(k["chip"] if theme.dark_mode else k["card2"]), QColor(ACCENT)
    t = (0.0, 0.34, 0.55, 0.78, 1.0)[min(n, 4)]
    return QColor.fromRgbF(*(a + (b - a) * t for a, b in ((base.redF(), top.redF()), (base.greenF(), top.greenF()),
                                                           (base.blueF(), top.blueF()))))


class HeatLegend(QWidget):
    """일정 0 □■■■■ 4+"""

    def __init__(self):
        super().__init__()
        self.setFixedSize(84, 14)
        self.setToolTip(T("하루 일정 수 (많을수록 진함)"))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = p.font()
        f.setPointSizeF(7)
        p.setFont(f)
        p.setPen(QColor(pal()["sub"]))
        p.drawText(QRectF(0, 0, 10, 14), Qt.AlignCenter, "0")
        p.drawText(QRectF(68, 0, 16, 14), Qt.AlignCenter, "4+")
        p.setPen(Qt.NoPen)
        for i in range(5):
            p.setBrush(_heat(i))
            p.drawRoundedRect(QRectF(13 + i * 11, 3, 8, 8), 2, 2)


class HeatGrid(QWidget):
    """한 달 히트맵 + 주간 일정 막대. 칸 하나가 하루 (일정이 많을수록 진함, 아래 줄은 캘린더 색).
    날짜마다 글자칸(위젯)을 만들지 않고 한 번에 그린다 → 할 일 · 일정이 바뀔 때 화면이 덜 멈춘다."""
    clicked = Signal(object, QRect)
    HEAD, BAR = 16, 58

    def __init__(self, weeks, month, events, marks, sel, row_h):
        super().__init__()
        self.weeks, self.month, self.events, self.marks, self.sel, self.row_h = weeks, month, events, marks, sel, row_h
        self.count = {d: len([x for x in t.split("\n") if x]) for d, t in events.items()}
        self.total = [sum(self.count.get(d.isoformat(), 0) for d in w if d.month == month) for w in weeks]
        self.over = None
        self.setMouseTracking(True)
        self.setFixedHeight(self.HEAD + row_h * len(weeks))

    def _cell(self, r, c) -> QRectF:
        cw = (self.width() - self.BAR - 10) / 7
        return QRectF(c * cw + 1, self.HEAD + r * self.row_h + 1, cw - 2, self.row_h - 2)

    def _at(self, pos):
        r = int((pos.y() - self.HEAD) // self.row_h)
        c = int(pos.x() // ((self.width() - self.BAR - 10) / 7))
        return (r, c) if pos.y() >= self.HEAD and 0 <= r < len(self.weeks) and 0 <= c < 7 else None

    def mouseMoveEvent(self, e):
        at = self._at(e.position())
        if at != self.over:
            self.over = at
            self.setCursor(Qt.PointingHandCursor if at else Qt.ArrowCursor)
            self.setToolTip(self.events.get(self.weeks[at[0]][at[1]].isoformat(), "") if at else "")
            self.update()

    def leaveEvent(self, e):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, e):
        at = self._at(e.position())
        if at and e.button() == Qt.LeftButton:
            day, rc = self.weeks[at[0]][at[1]], self._cell(*at).toRect()
            QTimer.singleShot(0, self, lambda: self.clicked.emit(day, rc))

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        p.setFont(f)
        for c, w in enumerate(WEEK):
            p.setPen(QColor(k["neg"] if c == 0 else k["sub"]))
            r0 = self._cell(0, c)
            p.drawText(QRectF(r0.left(), 0, r0.width(), self.HEAD - 2), Qt.AlignCenter, T(w))
        bx = self.width() - self.BAR
        p.setPen(QColor(k["sub"]))
        p.drawText(QRectF(bx, 0, self.BAR, self.HEAD - 2), Qt.AlignLeft | Qt.AlignVCenter, T("주간 일정"))
        today = dt.date.today()
        top = max(self.total + [1])
        f.setPointSizeF(8.2)
        bold = QFont(f)
        bold.setBold(True)
        for r, week in enumerate(self.weeks):
            for c, day in enumerate(week):
                rc = self._cell(r, c)
                key, other = day.isoformat(), day.month != self.month
                n = 0 if other else self.count.get(key, 0)
                p.setPen(Qt.NoPen)
                if not other:
                    p.setBrush(_heat(n))
                    p.drawRoundedRect(rc, 4, 4)
                if day == today or day == self.sel or (r, c) == self.over:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(QColor(k["ink"] if day == today else (ACCENT if day == self.sel else k["line2"])), 1.5))
                    p.drawRoundedRect(rc.adjusted(.5, .5, -.5, -.5), 4, 4)
                ink = QColor(k["sub"]) if other else QColor("white") if n >= (1 if theme.dark_mode else 2) else \
                    QColor(k["neg"] if c == 0 else k["ink"])
                p.setPen(ink)
                p.setFont(bold if day == today else f)
                p.drawText(rc.adjusted(0, -1, 0, -1), Qt.AlignCenter, str(day.day))
                cs = [] if other else self.marks.get(key, [])[:4]      # 캘린더마다 제 색 줄
                if cs:
                    seg = (rc.width() - 8) / len(cs)
                    p.setPen(Qt.NoPen)
                    for i, col in enumerate(cs):
                        p.setBrush(QColor("white") if QColor(col) == QColor(ACCENT) else QColor(col))
                        p.drawRoundedRect(QRectF(rc.left() + 4 + i * seg, rc.bottom() - 3, seg - 1, 2), 1, 1)
            y = self.HEAD + r * self.row_h + self.row_h / 2
            p.setPen(Qt.NoPen)
            p.setBrush(_heat(0))
            w = self.BAR - 18
            p.drawRoundedRect(QRectF(bx, y - 2, w, 4), 2, 2)
            if self.total[r]:
                p.setBrush(QColor(ACCENT))
                p.drawRoundedRect(QRectF(bx, y - 2, max(4.0, w * self.total[r] / top), 4), 2, 2)
            p.setFont(f)
            p.setPen(QColor(k["ink"] if self.total[r] else k["sub"]))
            p.drawText(QRectF(bx + w, y - 8, 18, 16), Qt.AlignRight | Qt.AlignVCenter, str(self.total[r]))


def _plain(v: str) -> str:
    """구글 일정 설명은 HTML 일 때가 있어 글만 남긴다."""
    import html
    v = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", v or "")
    v = html.unescape(re.sub(r"<[^>]+>", "", v))
    v = re.sub(r"\n{3,}", "\n\n", v).strip()
    return v if len(v) <= 600 else v[:600].rstrip() + "…"


def _md(d: dt.date) -> str:
    return T("{m}월 {d}일", m=d.month, d=d.day)


def _span(e) -> str:
    """일정 시간 글: '오전 10:00 ~ 11:00', '종일', 여러 날이면 '12월 10일 ~ 12월 15일'."""
    days = e.days
    if len(days) > 1:
        a, b = dt.date.fromisoformat(days[0]), dt.date.fromisoformat(days[-1])
        if e.all_day:
            return f"{_md(a)} ~ {_md(b)}"
        return f"{_md(a)} {e.start[11:16]} ~ {_md(b)} {e.end[11:16]}"
    if e.all_day:
        return T("종일")
    return e.start[11:16] + (f" ~ {e.end[11:16]}" if e.end else "")


class DayPopup(QFrame):
    """달력에서 날짜를 누르면 뜨는 작은 창: 그날의 구글 일정 · 마감 할 일 (바깥을 누르면 닫힘). '＋' = 일정 추가."""
    add = Signal()

    def __init__(self, parent, day: dt.date, evs, dues: list[str], memo: str, gcal=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_TranslucentBackground)
        k = pal()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dayCard")
        card.setStyleSheet(f"#dayCard {{ background:{k['card']}; border:1px solid {k['line2']}; border-radius:14px; }}")
        outer.addWidget(card)
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 12, 14)
        v.setSpacing(10)
        head = QHBoxLayout()
        wd = T(WEEK[(day.weekday() + 1) % 7] + "요일")
        t = text(T("{m}월 {d}일 ({w})", m=day.month, d=day.day, w=wd), "ink")
        t.setStyleSheet("font-size:11pt; font-weight:bold;")
        head.addWidget(t, 1)
        self.gcal = gcal
        if gcal is not None:
            ad = _tool("plus", T("일정 추가"))
            ad.clicked.connect(self._add)
            head.addWidget(ad)
        op = _tool("external", T("구글 캘린더에서 열기"))
        op.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(f"{WEB_URL}/day/{day.year}/{day.month}/{day.day}")))
        head.addWidget(op)
        x = _tool("close", T("닫기"))
        x.clicked.connect(self.close)
        head.addWidget(x)
        v.addLayout(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 6, 0)
        bl.setSpacing(12)
        for e in evs:
            bl.addLayout(self._item(k, e.color or ACCENT, e.title, _span(e),
                                    [("building", e.where), ("doc", _plain(e.note)), ("calendar", e.cal)],
                                    e if gcal is not None and gcal.can_delete(e) else None))
        for d in dues:
            bl.addLayout(self._item(k, k["neg"], d, T("할 일 마감"), []))
        if memo:
            bl.addLayout(self._item(k, k["sub"], memo, "", []))
        if not (evs or dues or memo):
            bl.addWidget(text(T("이 날은 일정이 없습니다."), "sub"))
        if gcal is not None:
            ab = pill("＋ " + T("일정 추가"), "outline")
            ab.clicked.connect(self._add)
            bl.addWidget(ab, 0, Qt.AlignLeft)
        bl.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }")
        sc.setWidget(body)
        v.addWidget(sc, 1)
        self.setFixedWidth(380)
        body.setFixedWidth(380 - 18 - 12 - 2)
        h = body.sizeHint().height()
        sc.setFixedHeight(min(h, 420))

    def _add(self):
        self.close()
        self.add.emit()

    def _delete(self, e):
        self.close()
        g = self.gcal
        if QMessageBox.question(self.parentWidget(), T("일정 삭제"), T("'{t}' 일정을 지울까요?", t=e.title)) == QMessageBox.Yes:
            g.delete_event(e)

    def _item(self, k, color, title, when, rows, ev=None) -> QHBoxLayout:
        h = QHBoxLayout()
        h.setSpacing(12)
        dot = QLabel()
        dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background:{color}; border-radius:3px;")
        h.addWidget(dot, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        tl = text(title, "ink", wrap=True)
        tl.setStyleSheet("font-size:10.5pt; font-weight:bold;")
        tl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(tl)
        if when:
            col.addWidget(text(when, "sub"))
        for icon, val in rows:
            if not val:
                continue
            r = QHBoxLayout()
            r.setSpacing(8)
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon, k["sub"], 13))
            r.addWidget(ic, 0, Qt.AlignTop)
            lb = text(val, "small", wrap=True)
            lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
            r.addWidget(lb, 1)
            col.addLayout(r)
        h.addLayout(col, 1)
        if ev is not None:
            d = _tool("trash", T("일정 삭제"), 24)
            d.clicked.connect(lambda _=False, e=ev: self._delete(e))
            h.addWidget(d, 0, Qt.AlignTop)
        return h

    def show_at(self, at: QRect):
        """at: 누른 날짜 칸의 화면 좌표."""
        self.adjustSize()
        scr = (QGuiApplication.screenAt(at.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        x = min(max(at.center().x() - self.width() // 2, scr.left() + 8), scr.right() - self.width() - 8)
        y = at.bottom() + 5
        if y + self.height() > scr.bottom() - 8:
            y = max(scr.top() + 8, at.top() - self.height() - 4)
        self.move(x, y)
        self.show()


class EventDialog(QDialog):
    """일정 추가 창 (구글 캘린더의 '일정 만들기' 처럼): 제목 · 날짜 · 종일/시간 · 장소 · 설명 · 넣을 캘린더.

    넣을 캘린더 = 쓰기 권한이 있는 구글 캘린더 + 'Hub 내 일정 (이 PC)'. 예전(읽기 전용) 구글 로그인이면
    '구글 캘린더에도 넣기' 안내 + 다시 로그인 단추를 보여 준다. 마지막에 고른 캘린더를 기억한다.
    """

    def __init__(self, parent, gc: GCal, day: dt.date):
        super().__init__(parent)
        from PySide6.QtCore import QDate, QTime
        from PySide6.QtWidgets import QDateEdit, QPlainTextEdit, QTimeEdit
        self.gc = gc
        self.setWindowTitle(T("일정 추가"))
        self.setMinimumWidth(440)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(text(T("일정 추가"), "h2"))
        self.title = QLineEdit()
        self.title.setPlaceholderText(T("제목 추가"))
        self.title.setStyleSheet("font-size:11pt; padding:6px 8px;")
        v.addWidget(self.title)
        f = QFormLayout()
        f.setSpacing(8)
        qd = QDate(day.year, day.month, day.day)
        now = dt.datetime.now()
        h0 = now.hour + 1 if day == now.date() and now.hour < 23 else 9      # 오늘이면 다음 정각, 아니면 오전 9시
        self.d1, self.d2 = QDateEdit(qd), QDateEdit(qd)
        self.t1, self.t2 = QTimeEdit(QTime(h0, 0)), QTimeEdit(QTime(min(h0 + 1, 23), 0 if h0 < 23 else 59))
        for w in (self.d1, self.d2):
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd (ddd)")
        for w in (self.t1, self.t2):
            w.setDisplayFormat("HH:mm")
        self.d1.dateChanged.connect(self._start_moved)
        self.t1.timeChanged.connect(self._start_moved)
        self._prev = (self.d1.date(), self.t1.time())
        r1, r2 = QHBoxLayout(), QHBoxLayout()
        r1.addWidget(self.d1, 1)
        r1.addWidget(self.t1)
        r2.addWidget(self.d2, 1)
        r2.addWidget(self.t2)
        f.addRow(T("시작"), r1)
        f.addRow(T("종료"), r2)
        self.all_day = QCheckBox(T("종일"))
        self.all_day.toggled.connect(lambda on: (self.t1.setVisible(not on), self.t2.setVisible(not on)))
        f.addRow("", self.all_day)
        self.where = QLineEdit()
        self.where.setPlaceholderText(T("장소 추가"))
        f.addRow(T("장소"), self.where)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText(T("설명 추가"))
        self.note.setFixedHeight(64)
        f.addRow(T("설명"), self.note)
        self.cal = QComboBox()
        f.addRow(T("캘린더"), self.cal)
        v.addLayout(f)
        self.hint = QWidget()
        hl = QHBoxLayout(self.hint)
        hl.setContentsMargins(0, 0, 0, 0)
        self.hint_text = text("", "small", wrap=True)
        hl.addWidget(self.hint_text, 1)
        self.relog = pill(T("구글 다시 연결"), "outline")
        self.relog.clicked.connect(self._reconnect)
        hl.addWidget(self.relog, 0, Qt.AlignTop)
        v.addWidget(self.hint)
        self.msg = text("", "small", wrap=True)
        self.msg.setStyleSheet(f"color:{pal()['neg']};")
        v.addWidget(self.msg)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = pill(T("취소"), "outline")
        cancel.clicked.connect(self.reject)
        self.ok = pill(T("저장"), "primary")
        self.ok.clicked.connect(self._ok)
        self.ok.setDefault(True)
        btns.addWidget(cancel)
        btns.addWidget(self.ok)
        v.addLayout(btns)
        gc.saved.connect(self._saved)
        self._fill_cals()
        self.title.setFocus()

    def _fill_cals(self):
        from .gcal import LOCAL, LOCAL_COLOR
        from . import gcal_google as gg
        self.cal.clear()
        for c in self.gc.writable_calendars():
            self.cal.addItem(_swatch(c.get("color") or ACCENT), c.get("name") or c["id"],
                             (c["id"], c.get("name", ""), c.get("color", "")))
        self.cal.addItem(_swatch(LOCAL_COLOR), T("Hub 내 일정 (이 PC 에만)"), (LOCAL, T("Hub 내 일정"), LOCAL_COLOR))
        last = self.gc.st.value("gcal/add_cal", "") or ""
        i = next((i for i in range(self.cal.count()) if self.cal.itemData(i)[0] == last), 0)
        self.cal.setCurrentIndex(i)
        g = self.gc
        if g.google_connected() and not g.google_can_write():
            self.hint_text.setText(T("구글 캘린더에 일정을 넣으려면 구글에 한 번 더 로그인해 '일정 보기 · 수정' 권한을 허용해 주세요. "
                                     "그 전에는 Hub 내 일정으로 이 PC 에만 저장됩니다."))
            self.hint.show()
        elif not g.google_connected() and gg.available():
            self.hint_text.setText(T("구글 캘린더를 연결하면 구글 캘린더에도 바로 넣을 수 있습니다. "
                                     "지금은 Hub 내 일정으로 이 PC 에만 저장됩니다."))
            self.relog.setText(T("구글 캘린더 연결"))
            self.hint.show()
        else:
            self.hint.hide()
        self.adjustSize()

    def _start_moved(self):
        """시작을 옮기면 끝도 같은 만큼 옮긴다 (구글 캘린더처럼)."""
        from PySide6.QtCore import QDateTime
        old = QDateTime(*self._prev)
        new = QDateTime(self.d1.date(), self.t1.time())
        end = QDateTime(self.d2.date(), self.t2.time()).addSecs(old.secsTo(new))
        self.d2.setDate(end.date())
        self.t2.setTime(end.time())
        self._prev = (self.d1.date(), self.t1.time())

    def _reconnect(self):
        if GCalDialog(self, self.gc).exec():
            self.gc.fetch()
        self._fill_cals()

    def _ok(self):
        title = self.title.text().strip()
        if not title:
            self.msg.setText(T("제목을 넣어 주세요."))
            self.title.setFocus()
            return
        all_day = self.all_day.isChecked()
        d1, d2 = self.d1.date().toPython(), self.d2.date().toPython()
        if all_day:
            start, end = d1, d2
            bad = end < start
        else:
            start = dt.datetime.combine(d1, self.t1.time().toPython())
            end = dt.datetime.combine(d2, self.t2.time().toPython())
            bad = end <= start
        if bad:
            self.msg.setText(T("종료가 시작보다 뒤여야 합니다."))
            return
        cid, name, color = self.cal.currentData()
        self.gc.st.setValue("gcal/add_cal", cid)
        self.msg.setText("")
        self.ok.setEnabled(False)
        self.ok.setText(T("저장하는 중…"))
        self.gc.add_event(cid, title, start, end, all_day, self.where.text().strip(),
                          self.note.toPlainText().strip(), name, color)

    def _saved(self, err):
        if not self.isVisible():
            return
        self.ok.setEnabled(True)
        self.ok.setText(T("저장"))
        if not err:
            self.accept()
        elif err == "write":
            self.msg.setText(T("구글 캘린더에 쓸 권한이 없습니다. '구글 다시 연결' 로 다시 로그인해 주세요."))
            self._fill_cals()
        else:
            self.msg.setText(err)

    def done(self, r):
        try:
            self.gc.saved.disconnect(self._saved)
        except (RuntimeError, TypeError):
            pass
        super().done(r)


class CalendarSection(Section):
    def __init__(self, page):
        super().__init__(page, "calendar", T("캘린더"))

    def fill(self):
        gc = self.page.gcal
        k = pal()
        if not gc.connected():                          # 연결 전에도 'Hub 내 일정' 은 넣을 수 있다
            ad = _tool("plus", T("일정 추가"))
            ad.clicked.connect(lambda: EventDialog(self.window(), gc, dt.date.today()).exec())
            self.tools.addWidget(ad)
        if gc.connected():
            self.sub.setText(T("구글 캘린더"))
            r = _tool("update", T("새로 고침"))
            r.clicked.connect(gc.fetch)
            self.tools.addWidget(r)
            mm = _tool("more", T("더 보기"))
            menu = QMenu(mm)
            menu.addAction(T("구글 캘린더 열기"), lambda: QDesktopServices.openUrl(QUrl(WEB_URL)))
            cals = [dict(c) for c in gc.google_calendars()]
            if gc.local_events():
                from .gcal import LOCAL, LOCAL_COLOR
                cals.append({"id": LOCAL, "name": T("Hub 내 일정"), "color": LOCAL_COLOR})
            if cals:                                    # 구글 캘린더의 '내 캘린더' 처럼 캘린더 색 체크박스로 보이기 · 끄기
                menu.addSection(T("보일 캘린더"))
                hidden, changed = gc.hidden(), {}
                for c in cals:
                    wa = QWidgetAction(menu)
                    row = _CalCheck(c.get("name", ""), c.get("color") or ACCENT, c["id"] not in hidden)
                    row.toggled.connect(lambda on, cid=c["id"]: changed.__setitem__(cid, on))
                    wa.setDefaultWidget(row)
                    menu.addAction(wa)
                # 메뉴를 열어 둔 채 여러 개를 끄고 켤 수 있게: 닫힐 때 한 번에 반영 (칸을 다시 그리면 메뉴도 새로 만들어지므로)
                menu.aboutToHide.connect(lambda ch=changed: ch and QTimer.singleShot(
                    0, lambda: gc.set_hidden_many({cid: not on for cid, on in ch.items()})))
                menu.addSeparator()
            menu.addAction(T("연결할 캘린더 바꾸기"), self.connect_dialog)
            menu.addSeparator()
            menu.addAction(T("연결 해제"), gc.disconnect)
            mm.setMenu(menu)
            mm.setPopupMode(QToolButton.InstantPopup)
            self.tools.addWidget(mm)
        self.body.addWidget(MonthView(self.page.settings, gc, self.level()))
        if gc.error:
            e = text(gc.error, "small", wrap=True)
            e.setStyleSheet(f"color:{k['neg']}; font-size:8pt;")
            self.body.addWidget(e)
        if not gc.connected() or gc.google_expired():
            c = pill(T("다시 로그인") if gc.google_expired() else T("구글 캘린더 연결"), "outline")
            c.clicked.connect(self.connect_dialog)
            self.body.addWidget(c, 0, Qt.AlignLeft)

    def connect_dialog(self):
        if GCalDialog(self, self.page.gcal).exec():
            self.page.gcal.fetch()
            self.refresh()


class GCalDialog(QDialog):
    """구글 캘린더 연결: 'Google 로그인' (캘린더 목록에서 체크) + iCal 비공개 주소 (예비 방법)."""
    _signed = Signal(object, object, str)     # (토큰 dict 또는 None, 캘린더 목록, 오류)
    _listed = Signal(object, str)             # (캘린더 목록, 오류)

    def __init__(self, parent, gc: GCal):
        super().__init__(parent)
        import threading
        from . import gcal_google as gg
        self.gc, self.gg = gc, gg
        self._cancel = threading.Event()
        self._cals: list[dict] | None = None   # 구글에서 받은 캘린더 목록 (아직 안 받았으면 None)
        self._checks: dict[str, QCheckBox] = {}
        self._signed.connect(self._on_signed)
        self._listed.connect(self._on_listed)
        self.setWindowTitle(T("구글 캘린더 연결"))
        self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(text(T("구글 캘린더 연결"), "h2"))
        k = pal()

        # Google 로그인 ---------------------------------------------------------
        self.gbox = QWidget()
        g = QVBoxLayout(self.gbox)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        g.addWidget(text(T("구글 계정으로 로그인하고 허용만 하면 캘린더 목록이 나옵니다. 대시보드에 보일 캘린더를 체크하세요. "
                           "대시보드 달력에서 날짜를 눌러 일정을 넣을 수도 있습니다. 로그인 정보는 이 PC 의 Windows 계정으로 암호화해 이 PC 에만 저장합니다."),
                         "p", wrap=True))
        row = QHBoxLayout()
        self.who = text("", "p")
        self.login_btn = pill(T("Google 로그인"), "primary")
        self.login_btn.clicked.connect(self._login)
        self.logout_btn = pill(T("로그아웃"), "outline")
        self.logout_btn.clicked.connect(self._logout)
        row.addWidget(self.who)
        row.addWidget(self.login_btn)
        row.addStretch(1)
        row.addWidget(self.logout_btn)
        g.addLayout(row)
        self.cal_area = QScrollArea()
        self.cal_area.setWidgetResizable(True)
        self.cal_area.setFrameShape(QFrame.NoFrame)
        self.cal_area.setMaximumHeight(220)
        self.cal_area.setStyleSheet("QScrollArea { background:transparent; }")
        g.addWidget(self.cal_area)
        self.gmsg = text("", "small", wrap=True)
        g.addWidget(self.gmsg)
        v.addWidget(self.gbox)
        self.gbox.setVisible(gg.available())

        # iCal 주소 (예비) -------------------------------------------------------
        self.ical_toggle = QToolButton()
        self.ical_toggle.setCheckable(True)
        self.ical_toggle.setStyleSheet(f"QToolButton {{ border:none; background:transparent; color:{k['mut']};"
                                       f" font-size:9pt; padding:4px 0; }}")
        self.ical_toggle.toggled.connect(self._show_ical)
        v.addWidget(self.ical_toggle, 0, Qt.AlignLeft)
        self.ical = QWidget()
        iv = QVBoxLayout(self.ical)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.setSpacing(10)
        iv.addWidget(text(T("구글 캘린더의 'iCal 형식의 비공개 주소' 를 넣으면 일정이 대시보드 캘린더와 할 일(오늘 · 마감 기한)에 "
                            "나옵니다. 로그인 없이 읽기만 하며, 주소는 이 PC 의 Windows 계정으로 암호화해 이 PC 에만 저장합니다."),
                          "p", wrap=True))
        steps = QLabel(T("1. 구글 캘린더 설정을 엽니다 (아래 단추)<br>2. 왼쪽 '내 캘린더의 설정' 에서 캘린더를 고릅니다<br>"
                         "3. '캘린더 통합' 의 <b>iCal 형식의 비공개 주소</b> 를 복사합니다<br>"
                         "4. 아래 칸에 붙여 넣습니다 (캘린더가 여럿이면 한 줄에 하나씩)"))
        steps.setWordWrap(True)
        steps.setStyleSheet("font-size:9pt;")
        iv.addWidget(steps)
        op = pill(T("구글 캘린더 설정 열기"), "outline")
        op.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(SETTINGS_URL)))
        iv.addWidget(op, 0, Qt.AlignLeft)
        from PySide6.QtWidgets import QPlainTextEdit
        self.urls = QPlainTextEdit("\n".join(gc.urls()))
        self.urls.setPlaceholderText("https://calendar.google.com/calendar/ical/…/private-…/basic.ics")
        self.urls.setFixedHeight(80)
        iv.addWidget(self.urls)
        v.addWidget(self.ical)
        if not gg.available():                 # 구글 앱 등록 전: 예전처럼 주소 방식만
            self.ical_toggle.hide()
        self.ical_toggle.setChecked(bool(gc.urls()) or not gg.available())
        self._show_ical(self.ical_toggle.isChecked())

        self.msg = text("", "small", wrap=True)
        v.addWidget(self.msg)
        v.addStretch(1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = pill(T("취소"), "outline")
        cancel.clicked.connect(self.reject)
        ok = pill(T("연결"), "primary")
        ok.clicked.connect(self._ok)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)
        self._google_ui()
        if gg.available() and gc.google_connected() and not gc.google_expired():
            self._load_calendars()

    # 화면 ----------------------------------------------------------------------
    def _show_ical(self, on):
        self.ical.setVisible(on)
        self.ical_toggle.setText(("▾ " if on else "▸ ") + T("iCal 주소로 연결 (로그인 없이)"))
        self.adjustSize()

    def _google_ui(self, busy=False):
        on = self.gc.google_connected() and not self.gc.google_expired()
        email = self.gc.google_email()
        if busy:
            self.who.setText(T("브라우저에서 구글 계정을 고르고 '허용' 을 눌러 주세요…"))
        elif on:
            self.who.setText(T("연결된 계정: {e}", e=email) if email else T("구글 계정에 연결됨"))
        elif self.gc.google_expired():
            self.who.setText(T("로그인이 만료되었습니다. 다시 로그인해 주세요."))
        else:
            self.who.setText("")
        self.who.setVisible(bool(self.who.text()))
        need_write = on and not self.gc.google_can_write()      # 2.9.12 이전 로그인 = 읽기 전용
        if need_write and not busy:
            self.who.setText(self.who.text() + "  ·  " + T("일정 추가 권한 없음"))
        self.login_btn.setText(T("다시 로그인") if self.gc.google_expired() or need_write else T("Google 로그인"))
        self.login_btn.setVisible(not on or need_write)
        self.login_btn.setEnabled(not busy)
        self.logout_btn.setVisible(on and not busy)
        self.cal_area.setVisible(on and not busy)

    def _fill_calendars(self):
        k = pal()
        w = QWidget()
        w.setStyleSheet("background:transparent;")
        lv = QVBoxLayout(w)
        lv.setContentsMargins(2, 2, 2, 2)
        lv.setSpacing(4)
        saved = {c["id"] for c in self.gc.google_calendars()}
        self._checks = {}
        for c in self._cals or []:
            cb = QCheckBox(c["name"])
            col = c.get("color") or ACCENT
            cb.setStyleSheet(f"QCheckBox {{ font-size:9.5pt; spacing:8px; }}"
                             f"QCheckBox::indicator {{ width:15px; height:15px; border-radius:4px;"
                             f" border:1.5px solid {col}; background:{k['card']}; }}"
                             f"QCheckBox::indicator:checked {{ background:{col}; border-color:{col}; }}")
            cb.setChecked(c["id"] in saved if saved else (c.get("selected") or c.get("primary")))
            self._checks[c["id"]] = cb
            lv.addWidget(cb)
        if not self._cals:
            lv.addWidget(text(T("캘린더가 없습니다."), "sub"))
        lv.addStretch(1)
        self.cal_area.setWidget(w)
        self.adjustSize()

    # 구글 ----------------------------------------------------------------------
    def _login(self):
        import threading
        self._cancel.clear()
        self.gmsg.setText("")
        self._google_ui(busy=True)

        def work():
            try:
                tok = self.gg.login(self._cancel, open_url=lambda u: QDesktopServices.openUrl(QUrl(u)))
                cals = self.gg.calendars(tok["access_token"])
                self._signed.emit(tok, cals, "")
            except Exception as e:
                self._signed.emit(None, None, "" if self._cancel.is_set() else str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_signed(self, tok, cals, err):
        if tok is None:
            if err:
                self.gmsg.setText(T("구글 로그인에 실패했습니다: {e}", e=err))
            self._google_ui()
            return
        email = next((c["id"] for c in cals if c.get("primary")), "")
        if email != self.gc.google_email():
            self.gc.st.remove("gcal/gcals")     # 새 계정이면 예전 선택은 버린다
        self.gc.google_save(tok, email)
        self._cals = cals
        self._google_ui()
        self._fill_calendars()

    def _load_calendars(self):
        import threading
        self.gmsg.setText(T("캘린더 목록을 불러오는 중…"))

        def work():
            try:
                self._listed.emit(self.gg.calendars(self.gc.google_token()), "")
            except self.gg.AuthExpired:
                self._listed.emit(None, "expired")
            except Exception as e:
                self._listed.emit(None, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_listed(self, cals, err):
        if cals is None:
            if err == "expired":
                self.gmsg.setText("")
                self._google_ui()
            else:                                # 인터넷이 없으면 저장된 선택만 보여 준다
                self.gmsg.setText(T("캘린더 목록을 불러오지 못했습니다: {e}", e=err))
                self._cals = [dict(c, selected=True) for c in self.gc.google_calendars()]
                self._fill_calendars()
            return
        self.gmsg.setText("")
        self._cals = cals
        self._fill_calendars()

    def _logout(self):
        self.gc.google_disconnect()
        self._cals, self._checks = None, {}
        self.cal_area.takeWidget()
        self._google_ui()

    def reject(self):
        self._cancel.set()
        super().reject()

    # 저장 ----------------------------------------------------------------------
    def _ok(self):
        google_on = self.gc.google_connected() and not self.gc.google_expired()
        picked = [c for c in (self._cals or []) if c["id"] in self._checks and self._checks[c["id"]].isChecked()]
        urls = [u.strip() for u in self.urls.toPlainText().splitlines() if u.strip()]
        if google_on and self._cals is not None and not picked and not urls:
            self.msg.setText(T("대시보드에 보일 캘린더를 하나 이상 체크해 주세요."))
            return
        if not google_on and not urls:
            self.msg.setText(T("Google 로그인을 하거나 캘린더 주소를 넣어 주세요.") if self.gg.available()
                             else T("캘린더 주소를 넣어 주세요."))
            return
        if urls:
            self.msg.setText(T("연결을 확인하는 중…"))
            QGuiApplication.processEvents()
            err = self.gc.test(urls)
            if err:
                self.msg.setText(err)
                return
        self.gc.save(urls)
        if google_on and self._cals is not None:
            self.gc.google_set_calendars(picked)
        self.accept()


# 최근 파일 ---------------------------------------------------------------------
class RecentSection(Section):
    def __init__(self, page):
        super().__init__(page, "history", T("최근 파일"))

    def fill(self):
        files = recent.recent_files(12)[:10]
        self.sub.setText(T("{n}개", n=len(files)) if files else "")
        if not files:
            self.body.addWidget(text(T("최근에 연 엑셀 · PDF · 도면 파일이 여기에 표시됩니다."), "sub", wrap=True))
        lst = self.list_area(1) if files else None
        for f in files:
            b = _row_button()
            b.setToolTip(f.name)
            h = QHBoxLayout(b)
            h.setContentsMargins(6, 0, 6, 0)
            h.setSpacing(8)
            h.addWidget(_badge(os.path.splitext(f.name)[1].lower()))
            nm = QLabel(_short(f.name, 22))
            nm.setStyleSheet("font-size:8.8pt;")
            h.addWidget(nm, 1)
            h.addWidget(text(f.when(), "sub"))
            b.clicked.connect(lambda _=False, p=f.path: self.win.open_path(p))
            lst.addWidget(b)
        if files:
            lst.addStretch(1)


# 라이브러리 ---------------------------------------------------------------------
def _tags(settings) -> dict:
    try:
        return json.loads(settings.value("library/tags", "{}") or "{}")
    except ValueError:
        return {}


def _set_tag(settings, path, tag, after):
    tags = _tags(settings)
    if tag:
        tags[path] = tag
    else:
        tags.pop(path, None)
    settings.setValue("library/tags", json.dumps(tags, ensure_ascii=False))
    after()


@dataclass
class LibItem:
    path: str
    name: str
    ext: str
    mtime: float
    size: int
    cat: str = ""              # 세컨드 브레인 분류 이름 (직접 추가한 것은 '추가한 파일 · 폴더')
    added: bool = False        # 라이브러리에 직접 추가한 것


LIB_EXTRA = "library/extra"    # 직접 추가한 파일 경로 목록
LIB_DIRS = "library/folders"   # 직접 추가한 폴더 (그 안의 도면 · 문서를 모두 넣음)
LIB_HIDDEN = "library/hidden"  # 라이브러리에서 뺀 파일 (파일은 그대로 둠)
LIB_BRAIN = "library/use_brain"  # 세컨드 브레인이 읽은 업무 폴더도 보일지 (기본: 아니오, 지정한 폴더만)
_dir_cache: dict[str, tuple[float, list]] = {}   # 지정 폴더 → (읽은 시각, [(경로, 크기, 수정 시각)])


def _jget(settings, key, default):
    try:
        return json.loads(settings.value(key, "") or json.dumps(default))
    except ValueError:
        return default


def _jset(settings, key, v):
    settings.setValue(key, json.dumps(v, ensure_ascii=False))


def _kind_of(ext: str) -> int:
    for i, (_n, _i, exts) in enumerate(LIBRARY):
        if ext in exts:
            return i
    return -1


def _stat_item(path: str, cat: str) -> LibItem | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return LibItem(path, os.path.basename(path), cadpreview.lib_ext(path), st.st_mtime, st.st_size, cat, True)


def lib_use_brain(settings) -> bool:
    return str(settings.value(LIB_BRAIN, "false")).lower() in ("1", "true", "yes")


def _walk_dir(root: str) -> list:
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [x for x in dns if not x.startswith((".", "$", "~"))]
        for f in fns:
            if f.startswith("~$") or _kind_of(cadpreview.lib_ext(f)) < 0:
                continue
            p = os.path.join(dp, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            out.append((p, st.st_size, st.st_mtime))
        if len(out) > 50000:
            break
    return out


class _LibScan(QObject):
    """라이브러리 폴더 읽기는 뒤에서 (큰 폴더 · 네트워크 드라이브에서 Hub 가 '응답 없음' 이 되지 않게).
    다 읽으면 done 을 보내고, 대시보드 라이브러리 칸 · 라이브러리 창이 다시 그린다."""
    done = Signal()

    def __init__(self):
        super().__init__()
        self.busy: set[str] = set()
        self._ready.connect(self._finish)

    _ready = Signal(str, object)

    def start(self, root: str):
        if root in self.busy:
            return
        self.busy.add(root)
        import threading

        def run():
            try:
                out = _walk_dir(root)
            except Exception:                    # noqa: BLE001 — 읽지 못한 폴더는 빈 것으로
                out = []
            self._ready.emit(root, out)
        threading.Thread(target=run, daemon=True, name="lib-scan").start()

    def _finish(self, root, out):
        self.busy.discard(root)
        _dir_cache[root] = (time.time(), out)
        if not self.busy:
            self.done.emit()


_lib_scan: _LibScan | None = None


def lib_scan() -> _LibScan:
    global _lib_scan
    if _lib_scan is None:
        _lib_scan = _LibScan()
    return _lib_scan


def lib_scanning() -> bool:
    return bool(_lib_scan and _lib_scan.busy)


def _scan_dir(root: str, fresh=False) -> list:
    """지정 폴더(하위 폴더 포함) 안의 도면 · 3D 모델 · 문서. 1분 동안은 읽은 결과를 다시 쓴다.
    오래됐거나 처음이면 뒤에서 다시 읽고 (그동안은 지난 결과 · 빈 목록), 다 읽으면 lib_scan().done."""
    hit = _dir_cache.get(root)
    if hit and not fresh and time.time() - hit[0] < 60:
        return hit[1]
    lib_scan().start(root)
    return hit[1] if hit else []


def lib_dir_count(root: str) -> int:
    return len(_scan_dir(root))


def lib_items(settings, kind: int | None = None, fresh=False) -> list[LibItem]:
    """라이브러리 항목: 지정한 폴더(하위 폴더 포함) + 직접 추가한 파일 − 뺀 파일. kind=None 이면 모두.
    '세컨드 브레인이 읽은 업무 폴더도 같이 보기' 를 켜면 세컨드 브레인의 파일도 더한다 (기본은 끔)."""
    hidden = {fs.norm(p) for p in _jget(settings, LIB_HIDDEN, [])}
    out: dict[str, LibItem] = {}
    for root in _jget(settings, LIB_DIRS, []):
        base = os.path.dirname(root.rstrip("\\/")) or root
        for p, size, mt in _scan_dir(root, fresh):
            cat = os.path.relpath(os.path.dirname(p), base).replace("\\", " › ").replace("/", " › ")   # 분류: 폴더 › 하위 폴더
            out.setdefault(fs.norm(p), LibItem(p, os.path.basename(p), cadpreview.lib_ext(p), mt, size, cat, True))
    from .libgallery import gallery_sources           # 갤러리마다 따로 지정한 폴더 · 넣은 파일
    g_dirs, g_files = gallery_sources(settings)
    for root in g_dirs:
        base = os.path.dirname(root.rstrip("\\/")) or root
        for p, size, mt in _scan_dir(root, fresh):
            cat = os.path.relpath(os.path.dirname(p), base).replace("\\", " › ").replace("/", " › ")
            out.setdefault(fs.norm(p), LibItem(p, os.path.basename(p), cadpreview.lib_ext(p), mt, size, cat, True))
    mine = T("직접 추가")
    for p in _jget(settings, LIB_EXTRA, []) + g_files:
        it = _stat_item(p, mine)
        if it:
            out.setdefault(fs.norm(p), it)
    d = store().data if lib_use_brain(settings) else None
    if d is not None:
        for n in d.nodes:
            if n.kind == "file" and _kind_of(cadpreview.lib_ext(n.name)) >= 0:
                out.setdefault(fs.norm(n.path), LibItem(n.path, n.name, cadpreview.lib_ext(n.name), n.mtime, n.size,
                                                        d.cats[n.cat].name if n.cat >= 0 else ""))
    items = [it for k, it in out.items() if k not in hidden]
    if kind is not None:
        items = [it for it in items if _kind_of(it.ext) == kind]
    return items


def file_menu(parent, win, n, settings, after) -> QMenu:
    """파일 하나의 메뉴: 열기 · 폴더에서 보기 · 경로 복사 · 상태 정리 · 라이브러리에서 빼기."""
    m = QMenu(parent)
    m.addAction(T("열기"), lambda: win.open_path(n.path))
    m.addAction(T("폴더에서 보기"), lambda: reveal(n.path))
    m.addAction(T("경로 복사"), lambda: QGuiApplication.clipboard().setText(n.path))
    from . import libsave                                 # 내려받기: 다른 폴더에 복사 · ZIP
    m.addAction(T("다른 폴더에 저장…"), lambda: libsave.save_to_folder(parent, settings, [n.path]))
    m.addAction(T("ZIP 으로 묶어 저장…"), lambda: libsave.save_zip(parent, settings, [n.path]))
    m.addSeparator()
    sub = m.addMenu(T("상태 정리"))
    tag_menu(sub, parent, settings, _tags(settings).get(n.path), lambda t: _set_tag(settings, n.path, t, after))
    m.addSeparator()
    from .libpanel import pick_custom_image             # 미리보기 그림 직접 넣기 (카드 그림 · 미리보기 칸에 먼저 쓰임)
    m.addAction(T("미리보기 그림 넣기…"), lambda: pick_custom_image(parent, settings, n.path) and after())
    if cadpreview.custom_image(settings, n.path):
        m.addAction(T("미리보기 그림 지우기"), lambda: (cadpreview.clear_custom_image(settings, n.path), after()))
    m.addSeparator()
    m.addAction(T("라이브러리에서 빼기 (파일은 그대로)"), lambda: (lib_hide(settings, [n.path]), after()))
    return m


def custom_tags(settings) -> list[str]:
    """'직접 입력' 으로 적어 쓰고 있는 상태들 (많이 쓴 순, 최대 8개)."""
    from collections import Counter
    c = Counter(t for t in _tags(settings).values() if t and t not in dict(TAGS) and t not in OLD_TAGS)
    return [t for t, _n in c.most_common(8)]


def tag_menu(sub: QMenu, parent, settings, current, apply):
    """상태 정리 메뉴: 검토 중 · 승인 · (직접 적어 쓴 상태들) · 직접 입력… · 상태 지우기."""
    for name in [t for t, _c in TAGS] + custom_tags(settings):
        a = sub.addAction(T(name))
        a.setCheckable(True)
        a.setChecked(current == name)
        a.triggered.connect(lambda _=False, name=name: apply(name))
    sub.addSeparator()

    def ask():
        from PySide6.QtWidgets import QInputDialog
        t, ok = QInputDialog.getText(parent, T("상태 직접 입력"), T("상태 이름"),
                                     text=current if current and current not in dict(TAGS) else "")
        t = (t or "").strip()[:20]
        if ok and t:
            apply(t)
    sub.addAction(T("직접 입력…"), ask)
    sub.addAction(T("상태 지우기"), lambda: apply(None))


def lib_hide(settings, paths):
    hid = _jget(settings, LIB_HIDDEN, [])
    extra = [p for p in _jget(settings, LIB_EXTRA, []) if p not in paths]
    _jset(settings, LIB_EXTRA, extra)
    _jset(settings, LIB_HIDDEN, sorted(set(hid) | set(paths)))


class Tile(QFrame):
    """누를 수 있는 작은 판 (라이브러리 종류 고르기)."""

    def __init__(self, on_click):
        super().__init__()
        self.on_click = on_click
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            QTimer.singleShot(0, self.on_click)


class LibrarySection(Section):
    """내가 지정한 폴더(라이브러리 폴더)의 2D 도면 · 3D 모델 · 문서를 모아 보고, 상태(검토 중 · 승인 · 직접 입력)로 정리한다."""

    def __init__(self, page):
        super().__init__(page, "bookmark", T("라이브러리"))
        self.kind = 0
        lib_scan().done.connect(self._scanned)          # 폴더를 뒤에서 다 읽으면 수를 다시 센다

    def _scanned(self):
        self.page.refresh_section("library")

    def fill(self):
        """2D 도면 · 3D 모델 · 문서를 긴 가로 막대로 위에서 아래로. 막대를 누르면 그 종류로 라이브러리 창이 열린다."""
        k = pal()
        full = _tool("expand", T("라이브러리 전체 보기 · 정리"))
        full.clicked.connect(self.open_all)
        self.tools.addWidget(full)
        self.sub.setText(T("도면 · 문서"))
        loading = lib_use_brain(self.page.settings) and store().data is None
        items = [] if loading else lib_items(self.page.settings)
        loading = loading or (not items and lib_scanning())
        counts = [sum(1 for it in items if _kind_of(it.ext) == i) for i in range(len(LIBRARY))]
        lv = self.level()
        row = None
        one_row = lv > 0
        if one_row:                     # 창이 낮을 때: 세 막대를 한 줄에 나란히 (할 일 · 최근 파일 목록에 자리를 더 준다)
            row = QHBoxLayout()
            row.setSpacing(6)
            self.body.addLayout(row)
        for i, (name, ic, _exts) in enumerate(LIBRARY):
            b = Tile(lambda i=i: self._kind(i))
            b.setObjectName("libbar")
            b.setFixedHeight(32 if one_row else 40)
            b.setToolTip(T("{name} 갤러리 열기 (추가 · 빼기 · 상태 정리)", name=T(name)))
            b.setStyleSheet(f"QFrame#libbar {{ background:{k['card2']}; border:1.5px solid {k['line']}; border-radius:10px; }}"
                            f"QFrame#libbar:hover {{ border-color:{ACCENT}; }}")
            h = QHBoxLayout(b)
            h.setContentsMargins(*((10, 0, 10, 0) if one_row else (12, 0, 12, 0)))
            h.setSpacing(5 if one_row else 9)
            if not one_row:
                il = QLabel()
                il.setPixmap(icons.pixmap(ic, ACCENT, 16))
                h.addWidget(il)
            nm = QLabel(T(name))
            nm.setStyleSheet(f"font-size:{8.6 if one_row else 9.2}pt; color:{k['ink']}; font-weight:bold;")
            nm.setMinimumWidth(10)
            h.addWidget(nm, 1)
            cnt = QLabel("…" if loading else f"{counts[i]:,}")
            cnt.setStyleSheet(f"font-size:8.8pt; color:{k['sub']};")
            h.addWidget(cnt)
            if not one_row:
                ar = QLabel()
                ar.setPixmap(icons.pixmap("chevron_r", k["mut"], 12))
                h.addWidget(ar)
                self.body.addWidget(b)
            else:
                row.addWidget(b, 1)

    _dlg = None             # 라이브러리 창은 하나를 만들어 두고 다시 쓴다 (3D 보기 WebView2 를 매번 만들고 지우면 화면이 몇 초씩 멈춤)
    _dlg_key = None

    def open_all(self):
        cls = LibrarySection
        d, key = cls._dlg, (theme.dark_mode, dashlang.en())
        try:
            if d is not None and d.isVisible():             # 이미 열려 있으면 새로 만들지 않고 그 창을 앞으로
                d.set_kind(self.kind)
                d.raise_()
                d.activateWindow()
                return
            if d is not None and cls._dlg_key != key:       # 테마 · 언어가 바뀌었으면 새로 만든다
                d.deleteLater()
                d = None
        except RuntimeError:                                 # 이미 지워졌음
            d = None
        t0 = time.perf_counter()
        if d is None:
            d = LibraryDialog(self.win, self.kind, self.page)
            cls._dlg, cls._dlg_key = d, key
            how = "new"
        else:
            d.reopen(self.kind)
            how = "reuse"
        try:
            from . import office
            office.log(f"library: open {how} {time.perf_counter() - t0:.2f}s")
        except Exception:
            pass
        d.exec()
        try:
            from . import office
            office.log("library: closed")
        except Exception:
            pass

    def _kind(self, i):
        """종류 판을 누르면 그 종류를 고르고 갤러리(추가 · 빼기 · 상태 정리)를 연다."""
        self.kind = i
        self.refresh()
        self.open_all()


class CardDelegate(QStyledItemDelegate):
    """갤러리 카드: 위 그림 칸(확장자 · 크기, 그림 파일은 미리보기) + 왼쪽 위 상태 표 + 아래 이름 · 분류."""
    W, H, TH = 184, 172, 112

    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.thumbs: dict[str, QPixmap | None] = {}
        self.bgs: dict[str, QColor] = {}
        self.loader = cadpreview.Loader(self)           # DWG · PRT · STEP · Windows 썸네일은 백그라운드에서 만든다
        self.loader.ready.connect(self._ready)
        self.flags = {}
        self.forget()

    def forget(self, path: str | None = None):
        """그림을 다시 만든다 (설정 · 직접 넣은 그림 · 3D 그림이 바뀌었을 때)."""
        from .libpanel import flags
        self.flags = flags(self.dlg.st)
        if path is None:
            self.thumbs.clear()
            self.loader.forget()
        else:
            self.thumbs.pop(path, None)
            self.loader.forget(path)

    def _ready(self, path):
        self.thumbs.pop(path, None)
        self.dlg.grid.viewport().update()

    def sizeHint(self, _opt, _idx):
        return QSize(self.W + 14, self.H + 14)

    def _fit(self, path, img, fill=False):
        """카드 그림 칸에 맞춘다. 문서 · 사진은 칸을 채우고, 도면 · 모델 그림은 전체가 보이게 (남는 곳은 그림 가장자리 색)."""
        if img is None or img.isNull():
            return None
        dpr = self.dlg.devicePixelRatioF()
        box = QSize(round(self.W * dpr), round((self.TH - 6) * dpr))
        img = img.scaled(box, Qt.KeepAspectRatioByExpanding if fill else Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.bgs[path] = QColor(img.pixel(0, 0)) if not fill else QColor("#ffffff")
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(dpr)
        return pm

    def _thumb(self, path):
        if path in self.thumbs:
            return self.thumbs[path]
        from PySide6.QtGui import QImage
        f = self.flags
        ext = cadpreview.lib_ext(path)
        custom = cadpreview.custom_image(self.dlg.st, path)
        pm = None
        if custom:                                       # 직접 넣은 그림이 먼저
            pm = self._fit(path, QImage(custom))
        elif not f.get("library/pv_on", True):
            pm = None
        elif ext in cadpreview.IMG_EXTS:
            if f.get("library/pv_doc", True):
                from PySide6.QtGui import QImageReader
                r = QImageReader(path)
                r.setAutoTransform(True)
                sz = r.size()
                if sz.isValid() and sz.width() > 0:
                    sc = max(self.W / sz.width(), self.TH / sz.height())
                    r.setScaledSize(QSize(int(sz.width() * sc) + 1, int(sz.height() * sc) + 1))
                    pm = self._fit(path, r.read(), fill=True)
        elif ext in docpreview.DOC_EXTS:
            if f.get("library/pv_doc", True):
                try:
                    st = os.stat(path)
                    img = docpreview.card_image(path, ext, st.st_mtime) if st.st_size < 50_000_000 else None
                except OSError:
                    img = None
                if img is not None:                      # PDF 첫 쪽 · 워드 · 엑셀 · 피피티 · 한글 첫 쪽
                    pm = self._fit(path, img, fill=True)
        else:
            img = self.loader.get(path, ext, f, QSize(self.W, self.TH))
            if img is None and not self.loader.known(path):
                return None                              # 만드는 중: 다 되면 _ready 가 다시 그린다
            pm = self._fit(path, img)
        self.thumbs[path] = pm
        return pm

    def paint(self, p, opt, idx):
        it: LibItem = idx.data(Qt.UserRole)
        if it is None:
            return
        k = pal()
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(7, 7, -7, -7)
        sel = bool(opt.state & QStyle.State_Selected)
        hov = bool(opt.state & QStyle.State_MouseOver)
        card = QPainterPath()
        card.addRoundedRect(r, 12, 12)
        p.fillPath(card, QColor(k["card"]))
        p.setPen(QPen(QColor(ACCENT if sel else (k["line2"] if hov else k["line"])), 2 if sel else 1))
        p.drawPath(card)
        # 그림 칸
        tr = QRectF(r.left() + 6, r.top() + 6, r.width() - 12, self.TH - 6)
        clip = QPainterPath()
        clip.addRoundedRect(tr, 9, 9)
        p.setClipPath(clip)
        pm = self._thumb(it.path)
        kc = ["#0f6cbd", "#7a4cc2", "#6b7280"][max(0, _kind_of(it.ext))]     # 종류별 기본 색 (2D · 3D · 문서)
        label, tag_col = BADGE.get(it.ext, (it.ext[1:5].upper() or "?", kc))
        if pm is not None:
            p.fillRect(tr, self.bgs.get(it.path, QColor("#ffffff")))
            pw, ph = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            top = tr.top() if ph > tr.height() and ph > pw * 0.9 else tr.center().y() - ph / 2
            p.drawPixmap(QPointF(tr.center().x() - pw / 2, top), pm)   # 세로 문서는 윗부분(제목)을 보여 줌
        else:
            g = QLinearGradient(tr.topLeft(), tr.bottomRight())
            base = QColor(tag_col)
            g.setColorAt(0, base.lighter(125) if theme.dark_mode else base.lighter(150))
            g.setColorAt(1, base.darker(160) if theme.dark_mode else base)
            p.fillRect(tr, g)
            kind = _kind_of(it.ext)
            if kind >= 0:
                ip = icons.pixmap(LIBRARY[kind][1], "#ffffff", 22)
                p.setOpacity(0.55)
                p.drawPixmap(int(tr.right() - 32), int(tr.bottom() - 32), ip)
                p.setOpacity(1)
            f = QFont(opt.font)
            f.setPointSizeF(19)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 235))
            p.drawText(tr.adjusted(0, -6, 0, -6), Qt.AlignCenter, label)
            f.setPointSizeF(7.5)
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 190))
            p.drawText(tr.adjusted(0, 34, 0, 0), Qt.AlignCenter, human_size(it.size))
        p.setClipping(False)
        # 상태 표
        tag = self.dlg.tags.get(it.path)
        if tag:
            col = QColor(tag_color(tag))
            f = QFont(opt.font)
            f.setPointSizeF(7.5)
            f.setBold(False)
            p.setFont(f)
            # '폴더에서 보기' 같은 흰 알약 버튼 모양: 흰 바탕 + 검은 테두리 + 검은 글씨, 앞에 상태 색 점
            dot, pad = 6, 9
            tw = p.fontMetrics().horizontalAdvance(T(tag))
            br = QRectF(tr.left() + 7, tr.top() + 7, pad + dot + 5 + tw + pad + 1, 20)
            bp = QPainterPath()
            bp.addRoundedRect(br, 10, 10)
            p.fillPath(bp, QColor("#ffffff"))
            p.setPen(QPen(QColor("#131313"), 1.5))
            p.drawPath(bp)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QRectF(br.left() + pad, br.center().y() - dot / 2, dot, dot))
            p.setBrush(Qt.NoBrush)
            p.setPen(QColor("#131313"))
            p.drawText(br.adjusted(pad + dot + 5, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, T(tag))
        # 이름 · 분류
        f = QFont(opt.font)
        f.setPointSizeF(8.8)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(k["ink"]))
        nr = QRectF(r.left() + 10, r.top() + self.TH + 6, r.width() - 20, 20)
        p.drawText(nr, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(it.name, Qt.ElideMiddle, int(nr.width())))
        f.setPointSizeF(7.5)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(k["sub"]))
        mr = QRectF(r.left() + 10, nr.bottom(), r.width() - 20, 18)
        right = ago(it.mtime)
        rw = p.fontMetrics().horizontalAdvance(right) + 6
        p.drawText(mr, Qt.AlignRight | Qt.AlignVCenter, right)
        p.drawText(mr.adjusted(0, 0, -rw, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(it.cat or T(LIBRARY[_kind_of(it.ext)][0]), Qt.ElideRight, int(mr.width() - rw)))
        p.restore()


from .libgallery import GalleryMixin  # noqa: E402  (갤러리 카드 화면)


class LibraryDialog(GalleryMixin, QDialog):
    """라이브러리: 갤러리 카드 → 그 안의 2D 도면 · 3D 모델 · 문서 · 모두 / 상태 · 검색 / 격자 · 목록 / 추가 · 빼기 · 상태 정리."""

    def __init__(self, win, kind, page):
        super().__init__(win)
        self.win, self.page = win, page
        self.st = page.settings
        self.kind = kind
        self.items: list[LibItem] = []
        self.tags = _tags(self.st)
        k = pal()
        self.setWindowTitle(T("라이브러리 — 도면 · 문서 정리"))
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint
                            | Qt.WindowCloseButtonHint)        # 제목 막대에 최소화 · 최대화 · 닫기
        self.resize(1280 if cadpreview.opt(self.st, "library/pv_panel") else 1080, 720)
        self.setStyleSheet(f"QDialog {{ background:{k['stage']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(12)
        # 머리줄: 제목 + 종류 탭 + 보기 전환
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(text(T("라이브러리"), "h2"))
        self.count = text("", "sub")
        head.addWidget(self.count, 0, Qt.AlignBottom)
        head.addSpacing(10)
        self.kind_btns = []
        seg = QFrame()
        seg.setObjectName("seg")
        seg.setStyleSheet(f"QFrame#seg {{ background:{k['card2']}; border:1px solid {k['line']}; border-radius:10px; }}")
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(3, 3, 3, 3)
        sh.setSpacing(2)
        for i, (name, ic, _e) in enumerate(LIBRARY + [("모두", "grid", set())]):
            b = QToolButton()
            b.setText(T(name))
            b.setIcon(icons.icon(ic, k["mut"], 14, checked_col=k["ink"]))
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QToolButton {{ border:none; border-radius:8px; padding:5px 12px; color:{k['mut']};"
                            f" font-size:9pt; background:transparent; }}"
                            f"QToolButton:hover {{ color:{k['ink']}; }}"
                            f"QToolButton:checked {{ background:{k['card']}; color:{k['ink']}; font-weight:bold; }}")
            b.clicked.connect(lambda _=False, i=i: self.set_kind(i))
            sh.addWidget(b)
            self.kind_btns.append(b)
        head.addWidget(seg)
        self.seg = seg
        head.addStretch(1)
        b_pv = _tool("sliders", T("미리보기 설정"), 30)
        b_pv.clicked.connect(self.preview_settings)
        head.addWidget(b_pv)
        self.b_panel = _tool("panel", T("미리보기 칸 보이기 · 숨기기"), 30)
        self.b_panel.setCheckable(True)
        self.b_panel.clicked.connect(self.toggle_panel)
        head.addWidget(self.b_panel)
        self.view_btns = []
        for i, (ic, tip) in enumerate((("grid", T("격자로 보기")), ("list", T("목록으로 보기")))):
            b = _tool(ic, tip, 30)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, i=i: self.set_view(i))
            head.addWidget(b)
            self.view_btns.append(b)
        v.addLayout(head)
        # 도구 줄: 검색 · 상태 · 추가
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.q = QLineEdit()
        self.q.setPlaceholderText(T("이름 · 경로 검색"))
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self.fill)
        bar.addWidget(self.q, 1)
        self.tag_box = QComboBox()                  # 항목 값: "" 모든 상태 · 상태 이름 · "\0" 상태 없음 (reload 에서 채움)
        self.tag_box.currentIndexChanged.connect(self.fill)
        bar.addWidget(self.tag_box)
        self.sort_box = QComboBox()
        self.sort_box.addItems([T("최근 수정 순"), T("이름 순"), T("큰 파일 순")])
        self.sort_box.currentIndexChanged.connect(self.fill)
        bar.addWidget(self.sort_box)
        add = pill(T("＋ 추가"), "primary")
        am = QMenu(add)
        am.aboutToShow.connect(lambda: self._fill_add_menu(am))
        add.setMenu(am)
        self.dl = pill(T("내려받기"), "outline")       # 고른 항목을 폴더에 복사 · ZIP 으로 저장
        self.dl.setToolTip(T("고른 파일을 원하는 폴더에 복사하거나 ZIP 하나로 묶어 저장 (Ctrl+S)"))
        dm = QMenu(self.dl)
        dm.addAction(T("폴더에 저장…"), self.save_selected)
        dm.addAction(T("ZIP 으로 묶어 저장…"), self.save_selected_zip)
        self.dl.setMenu(dm)
        bar.addWidget(self.dl)
        bar.addWidget(add)
        v.addLayout(bar)
        # 격자 / 목록
        from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QStackedWidget
        self.stack = QStackedWidget()
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setSpacing(0)
        self.grid.setMouseTracking(True)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.delegate = CardDelegate(self)
        self.grid.setItemDelegate(self.delegate)
        self.grid.setStyleSheet("QListWidget { background:transparent; border:none; outline:0; }"
                                "QListWidget::item, QListWidget::item:selected, QListWidget::item:hover "
                                "{ background:transparent; border:none; }")
        self.grid.itemDoubleClicked.connect(lambda it: self.win.open_path(it.data(Qt.UserRole).path))
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(lambda pos: self._menu(self.grid, pos))
        self.stack.addWidget(self.grid)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("이름"), T("파일 형식"), T("상태"), T("분류"), T("수정"), T("크기")])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        hd = self.tree.header()
        hd.setStretchLastSection(False)
        hd.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 80), (2, 70), (3, 140), (4, 90), (5, 80)):
            self.tree.setColumnWidth(i, w)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self.win.open_path(it.data(0, Qt.UserRole).path))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(lambda pos: self._menu(self.tree, pos))
        self.tree.setStyleSheet(f"QTreeWidget {{ background:{k['card']}; color:{k['ink']}; border:1px solid {k['line']};"
                                f" border-radius:10px; font-size:9pt; }} QTreeWidget::item {{ height:26px; }}")
        self.stack.addWidget(self.tree)
        # 오른쪽 미리보기 칸 (DWG · PRT 그림, STEP 3D, 문서 쪽)
        from PySide6.QtWidgets import QSplitter

        from .libpanel import CadPanel
        self.panel = CadPanel(self.st, lambda p: self.win.open_path(p))
        self.panel.changed.connect(self._custom_changed)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(10)
        split.setStyleSheet("QSplitter::handle { background:transparent; }")
        split.addWidget(self.stack)
        split.addWidget(self.panel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.split = split
        self._fit_cols(cadpreview.opt(self.st, "library/pv_panel"))
        self._gal_setup(v)                          # 길 안내 줄 + 갤러리 카드 격자 (hub/libgallery.py)
        v.addWidget(split, 1)
        self.grid.itemSelectionChanged.connect(self._sel_changed)
        self.tree.itemSelectionChanged.connect(self._sel_changed)
        # 비었을 때 안내: 목록 칸 한가운데에 겹쳐 놓는다 (창 맨 아래 도움말 줄과 겹치지 않게)
        self.empty = text("", "sub", wrap=True)
        self.empty.setParent(self.stack)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.stack.installEventFilter(self)
        self.help = text(T("두 번 누르면 열기 · 오른쪽 버튼으로 갤러리에 넣기 · 폴더에서 보기 · 상태 정리 · 라이브러리에서 빼기  ·  "
                           "Ctrl+S 고른 항목 내려받기 · Backspace 갤러리로 돌아가기"), "sub")
        v.addWidget(self.help)
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence.Delete, self, activated=self._hide_selected)
        QShortcut(QKeySequence.Save, self, activated=self.save_selected)          # Ctrl+S: 고른 항목 내려받기
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.close)       # Esc: 창 닫기
        self.set_panel(cadpreview.opt(self.st, "library/pv_panel"))
        self.view = int(self.st.value("library/view", 0) or 0)
        self.reload()
        self.set_kind(kind)
        self.set_view(self.view)
        self._gal_apply()                           # 처음에는 갤러리 카드 화면
        self._dl_state()

    # 데이터 ----------------------------------------------------------------
    def reload(self, fresh=False):
        self.items = lib_items(self.st, fresh=fresh)
        if not getattr(self, "_scan_hooked", False):    # 폴더를 뒤에서 다 읽으면 다시 채운다 (창이 멈추지 않게)
            self._scan_hooked = True
            lib_scan().done.connect(self._scanned)
        self.tags = _tags(self.st)
        cur = self.tag_box.currentData()
        self.tag_box.blockSignals(True)
        self.tag_box.clear()
        self.tag_box.addItem(T("모든 상태"), "")
        for t in [t for t, _c in TAGS] + [t for t in custom_tags(self.st)] + \
                sorted({t for t in self.tags.values() if t in OLD_TAGS}):
            self.tag_box.addItem(T(t), t)
        self.tag_box.addItem(T("상태 없음"), "\0")
        i = self.tag_box.findData(cur) if cur is not None else 0
        self.tag_box.setCurrentIndex(max(0, i))
        self.tag_box.blockSignals(False)
        scope = self.items                          # 종류 단추 = 그 종류 전체 수 (갤러리 안에서도)
        for i, b in enumerate(self.kind_btns):
            n = len(scope) if i == len(LIBRARY) else sum(1 for x in scope if _kind_of(x.ext) == i)
            name = LIBRARY[i][0] if i < len(LIBRARY) else "모두"
            b.setText(f"{T(name)}  {n:,}")

    def _scanned(self):
        sel = {x.path for x in self.selected()}
        self.reload()
        self.fill()
        if sel:                                         # 고른 것은 그대로
            for r in range(self.grid.count()):
                it = self.grid.item(r)
                it.setSelected(it.data(Qt.UserRole).path in sel)

    def changed(self):
        self.delegate.forget()
        self.reload()
        self.fill()
        self.page.refresh_section("library")
        self._sel_changed()

    def eventFilter(self, obj, e):
        if obj is self.stack and e.type() in (QEvent.Resize, QEvent.Show):
            self._place_empty()
        return super().eventFilter(obj, e)

    def _place_empty(self):
        r = self.stack.rect()
        w = min(r.width() - 40, 560)
        h = self.empty.heightForWidth(w) if self.empty.hasHeightForWidth() else self.empty.sizeHint().height()
        self.empty.setGeometry((r.width() - w) // 2, (r.height() - h) // 2, w, h)
        self.empty.raise_()

    # 미리보기 칸 · 폴더 · 설정 ---------------------------------------------------------------
    COLS = 4                                   # 처음 열 때 한 줄에 보일 카드 수 (미리보기 칸이 꺼져 있을 때)
    COLS_PANEL = 3                             # 미리보기 칸이 켜져 있을 때: 카드 3개 + 넓은 미리보기 칸
    PANEL_W = 620

    def _grid_w(self, cols: int | None = None) -> int:
        """카드 cols 개가 한 줄에 들어가는 격자 폭 (스크롤바 · 테두리 포함)."""
        sb = self.grid.style().pixelMetric(QStyle.PM_ScrollBarExtent)
        return (cols or self.COLS) * (CardDelegate.W + 14) + sb + 2 * self.grid.frameWidth() + 8

    def _fit_cols(self, panel_on: bool):
        """창을 처음 열 때: 미리보기 칸이 켜져 있으면 카드 3개 + 넓은 미리보기 칸, 꺼져 있으면 카드 4개가 한 줄에 보이는 크기."""
        gw = self._grid_w(self.COLS_PANEL if panel_on else self.COLS)
        m = self.layout().contentsMargins()
        w = gw + m.left() + m.right() + ((self.split.handleWidth() + self.PANEL_W) if panel_on else 0)
        scr = (self.win.screen() if self.win is not None else None) or QGuiApplication.primaryScreen()
        avail = scr.availableGeometry()
        self.resize(min(w, avail.width() - 20), min(max(self.height(), 720), avail.height() - 40))
        self.split.setSizes([gw, self.PANEL_W])

    def set_panel(self, on: bool):
        self.panel.setVisible(on and self.gal is not None)     # 갤러리 카드 화면에서는 미리보기 칸을 숨긴다
        self.b_panel.setChecked(on)

    def toggle_panel(self):
        on = not self.panel.isVisible()
        self.st.setValue("library/pv_panel", on)
        self.set_panel(on)
        if not (self.isMaximized() or self.isFullScreen()):
            self._fit_cols(on)                   # 칸을 켜면 카드 3개 + 미리보기, 끄면 카드 4개
        if on:
            self._sel_changed()

    def _dl_state(self):
        n = len(self.selected())
        self.dl.setEnabled(n > 0)
        self.dl.setText(T("내려받기 ({n})", n=n) if n else T("내려받기"))

    def _sel_changed(self):
        self._dl_state()
        if not self.panel.isVisible():
            return
        sel = self.selected()
        it = sel[0] if len(sel) == 1 else None
        if it is not None and self.panel.batching:
            self.panel.batch_cancel = True              # 저절로 만들던 3D 카드 그림은 멈추고 고른 파일을 보여 준다
        if it is not self.panel.item:
            self.panel.show_item(it)

    def done(self, r):
        from . import office
        office.on_cad_thumb = None                     # 창을 닫으면 3D 그림 알림을 받을 곳이 없다
        self.panel.batch_cancel = True                 # 3D 카드 그림 만들기는 멈춘다 (창은 다음에 다시 씀)
        if self.panel.web is not None:
            # 숨긴 창 안의 WebView2 는 다시 보여 줘도 살아나지 않는다 (3D 보기가 '준비하는 중…' 에서 멈춤).
            # 닫을 때 지우고, 다음에 3D 파일을 고르면 새로 만든다
            self.panel.web.shutdown()
        super().done(r)

    def reopen(self, kind):
        """닫아 두었던 창을 다시 연다: 갤러리 카드 화면부터, 폴더 내용은 새로."""
        from . import office
        office.on_cad_thumb = self.panel.snapped.emit
        self.gal = None
        self.q.blockSignals(True)
        self.q.clear()
        self.q.blockSignals(False)
        self.grid.clearSelection()
        self.panel.item = None
        self.delegate.forget()
        self.reload()
        self.set_kind(kind)
        self._gal_apply()
        self._sel_changed()

    def _custom_changed(self, path):
        self.delegate.forget(path)
        self.grid.viewport().update()
        self.page.refresh_section("library")

    def manage_folders(self):
        from .libpanel import LibFoldersDialog
        LibFoldersDialog(self, self.st, LIB_DIRS, LIB_BRAIN, lib_dir_count).exec()
        self.reload(fresh=True)
        self.fill()
        self.page.refresh_section("library")

    def preview_settings(self):
        from .libpanel import PreviewSettingsDialog

        def missing():
            return [it.path for it in self.items if it.ext in cadpreview.STEP_EXTS and cadpreview.snapshot(it.path) is None
                    and not cadpreview.custom_image(self.st, it.path)]
        d = PreviewSettingsDialog(self, self.st, missing, self.panel)
        d.exec()
        self.delegate.forget()
        self.set_panel(cadpreview.opt(self.st, "library/pv_panel"))
        self.grid.viewport().update()
        self.panel.item = None
        self._sel_changed()

    def set_kind(self, i):
        i = i if 0 <= i < len(LIBRARY) else 0      # '모두' 없음: 2D · 3D · 문서를 따로 관리
        self.kind = i
        for j, b in enumerate(self.kind_btns):
            b.setChecked(j == i)
        self.fill()
        QTimer.singleShot(900, self._auto_3d)

    def _auto_3d(self):
        """3D 모델 카드 중 그림이 없는 것을 미리보기 칸의 3D 보기로 하나씩 열어 카드 그림을 저절로 만든다.
        파일을 고르면 멈추고, 한 번 해 본 파일은 이 창에서 다시 하지 않는다."""
        p = self.panel
        if self.kind != 1:                             # 3D 모델 탭을 볼 때만 (다른 탭에서 3D 보기를 띄우지 않음)
            return
        if not self.isVisible() or not p.isVisible() or p.web is None or p.batching or p.item is not None \
                or not cadpreview.opt(self.st, "library/pv_step"):
            return
        tried = self.__dict__.setdefault("_auto_tried", set())
        paths = [it.path for it in self.shown() if it.ext in cadpreview.STEP_EXTS and it.path not in tried
                 and cadpreview.snapshot(it.path) is None and not cadpreview.custom_image(self.st, it.path)]
        if not paths:
            return

        def progress(i, n):
            tried.add(paths[i - 1])
            p.src.setText(T("3D 카드 그림 만드는 중 {i} / {n}… (파일을 고르면 멈춤)", i=i, n=n))

        def done(_n):
            if p.item is None:
                p.show_item(None)
        p.batch_snapshots(paths, progress, done)

    def set_view(self, i):
        self.view = i
        self.st.setValue("library/view", i)
        for j, b in enumerate(self.view_btns):
            b.setChecked(j == i)
        self.stack.setCurrentIndex(i if self.gal is not None else 2)
        if hasattr(self, "dl"):
            self._dl_state()

    def shown(self) -> list[LibItem]:
        q = self.q.text().strip().lower()
        tv = self.tag_box.currentData()             # "" = 모든 상태, "\0" = 상태 없음, 그 밖 = 상태 이름 (저장 값은 한국어)
        tsel = None if tv == "\0" else (tv or "")
        out = []
        for it in self.scope_items():
            if self.kind < len(LIBRARY) and _kind_of(it.ext) != self.kind:
                continue
            if q and q not in it.path.lower():
                continue
            tag = self.tags.get(it.path, "")
            if (tsel is None and tag) or (tsel and tag != tsel):
                continue
            out.append(it)
        sk = self.sort_box.currentIndex()
        out.sort(key=[lambda x: -x.mtime, lambda x: x.name.lower(), lambda x: -x.size][sk])
        return out

    def fill(self):
        if self.gal_fill():
            return
        rows = self.shown()
        from PySide6.QtWidgets import QListWidgetItem
        self.grid.clear()
        self.tree.clear()
        for it in rows:
            li = QListWidgetItem()
            li.setData(Qt.UserRole, it)
            li.setToolTip(it.path)
            self.grid.addItem(li)
            tag = self.tags.get(it.path, "")
            ti = QTreeWidgetItem([it.name, file_type(it.ext), T(tag) if tag else "", it.cat,
                                  time.strftime("%Y-%m-%d", time.localtime(it.mtime)), human_size(it.size)])
            ti.setData(0, Qt.UserRole, it)
            ti.setToolTip(0, it.path)
            if tag:
                ti.setForeground(2, QColor(tag_color(tag)))
            self.tree.addTopLevelItem(ti)
        self.count.setText(T("{n}개", n=f"{len(rows):,}"))
        self.empty.setVisible(not rows)
        QTimer.singleShot(0, self._place_empty)
        no_dirs = not _jget(self.st, LIB_DIRS, []) and not lib_use_brain(self.st)
        if not rows and lib_scanning():
            self.empty.setText(T("폴더를 읽는 중…"))
        elif not rows and self.gal_empty_text():
            self.empty.setText(self.gal_empty_text())
        elif not rows:
            if no_dirs:
                self.empty.setText(T("라이브러리에 보일 폴더를 아직 고르지 않았습니다.") + "\n" +
                                   T("위 '＋ 추가' 로 폴더를 넣으면 그 안의 도면 · 3D 모델 · 문서가 여기에 보입니다."))
            else:
                self.empty.setText(T("항목이 없습니다. '＋ 추가' 로 파일이나 폴더를 넣거나, 세컨드 브레인에 업무 폴더를 추가하세요.")
                                   if not self.items else T("조건에 맞는 항목이 없습니다."))

    # 고르기 · 메뉴 --------------------------------------------------------------
    def selected(self) -> list[LibItem]:
        if self.gal is None:
            return []
        if self.view == 0:
            return [x.data(Qt.UserRole) for x in self.grid.selectedItems()]
        return [x.data(0, Qt.UserRole) for x in self.tree.selectedItems()]

    def _menu(self, w, pos):
        sel = self.selected()
        if not sel:
            return
        gpos = (w.viewport() if hasattr(w, "viewport") else w).mapToGlobal(pos)
        if len(sel) == 1:
            m = file_menu(w, self.win, sel[0], self.st, self.changed)
            self.gal_menu(m, sel)
            m.exec(gpos)
            return
        m = QMenu(w)
        sub = m.addMenu(T("상태 정리 ({n}개)", n=len(sel)))
        tag_menu(sub, w, self.st, None, lambda t: self._tag_many(sel, t))
        m.addSeparator()
        m.addAction(T("다른 폴더에 저장 ({n}개)…", n=len(sel)), self.save_selected)
        m.addAction(T("ZIP 으로 묶어 저장 ({n}개)…", n=len(sel)), self.save_selected_zip)
        self.gal_menu(m, sel)
        m.addAction(T("라이브러리에서 빼기 ({n}개, 파일은 그대로)", n=len(sel)), self._hide_selected)
        m.exec(gpos)

    def _tag_many(self, sel, tag):
        tags = _tags(self.st)
        for it in sel:
            if tag:
                tags[it.path] = tag
            else:
                tags.pop(it.path, None)
        self.st.setValue("library/tags", json.dumps(tags, ensure_ascii=False))
        self.changed()

    def save_selected(self):
        from . import libsave
        libsave.save_to_folder(self, self.st, [x.path for x in self.selected()])

    def save_selected_zip(self):
        from . import libsave
        libsave.save_zip(self, self.st, [x.path for x in self.selected()])

    def _hide_selected(self):
        sel = self.selected()
        if sel:
            lib_hide(self.st, [x.path for x in sel])
            self.changed()

    # 추가 --------------------------------------------------------------------
    def _fill_add_menu(self, m):
        m.clear()
        if self.gal_fill_add_menu(m):               # 갤러리 안: 그 갤러리의 폴더 · 파일
            return
        m.addAction(T("파일 추가"), self.add_files)
        m.addAction(T("폴더 추가"), self.add_folder)
        dirs = _jget(self.st, LIB_DIRS, [])
        extra = _jget(self.st, LIB_EXTRA, [])
        hidden = _jget(self.st, LIB_HIDDEN, [])
        if dirs or extra:
            m.addSeparator()
            sub = m.addMenu(T("폴더 관리 ({n})", n=len(dirs) + len(extra)))
            for d in dirs:
                sub.addAction(T("빼기: {p}", p=d), lambda d=d: self._remove_dir(d))
            if extra:
                sub.addAction(T("직접 추가한 파일 {n}개 모두 빼기", n=len(extra)), self._clear_extra)
        if hidden:
            m.addSeparator()
            m.addAction(T("뺀 항목 {n}개 다시 넣기", n=len(hidden)), self._unhide_all)
        m.addSeparator()                       # ('폴더 지정' 창에 있던 설정을 여기로)
        a = m.addAction(T("세컨드 브레인 업무 폴더도 같이 보기"), self._toggle_brain)
        a.setCheckable(True)
        a.setChecked(lib_use_brain(self.st))

    def add_files(self):
        exts = " ".join("*" + e for _n, _i, es in LIBRARY for e in sorted(es))
        paths, _ = QFileDialog.getOpenFileNames(self, T("라이브러리에 파일 추가"), self.st.value("library/last_dir", "") or "",
                                                T("도면 · 문서") + f" ({exts})")
        if not paths:
            return
        self.st.setValue("library/last_dir", os.path.dirname(paths[0]))
        extra = _jget(self.st, LIB_EXTRA, [])
        hid = set(_jget(self.st, LIB_HIDDEN, []))
        for p in paths:
            p = os.path.normpath(p)
            if p not in extra:
                extra.append(p)
            hid.discard(p)
        _jset(self.st, LIB_EXTRA, extra)
        _jset(self.st, LIB_HIDDEN, sorted(hid))
        k = _kind_of(os.path.splitext(paths[0])[1].lower())
        self.changed()
        if k >= 0 and self.kind < len(LIBRARY):
            self.set_kind(k)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, T("라이브러리에 폴더 추가"), self.st.value("library/last_dir", "") or "")
        if not d:
            return
        d = os.path.normpath(d)
        dirs = _jget(self.st, LIB_DIRS, [])
        if d not in dirs:
            dirs.append(d)
        _jset(self.st, LIB_DIRS, dirs)
        self.st.setValue("library/last_dir", d)
        self.changed()

    def _remove_dir(self, d):
        _jset(self.st, LIB_DIRS, [x for x in _jget(self.st, LIB_DIRS, []) if x != d])
        self.changed()

    def _toggle_brain(self):
        self.st.setValue(LIB_BRAIN, not lib_use_brain(self.st))
        self.changed()

    def _clear_extra(self):
        _jset(self.st, LIB_EXTRA, [])
        self.changed()

    def _unhide_all(self):
        _jset(self.st, LIB_HIDDEN, [])
        self.changed()


# 세컨드 브레인 (가운데) ------------------------------------------------------------
class BrainSection(Section):
    def _make_guide(self) -> FolderGuide:
        g = FolderGuide(opener=self.win.open_path, big=self.page.standalone,
                        on_big=None if self.page.standalone else self.page.open_window)
        g.stats_changed.connect(self.sub.setText)
        return g

    def __init__(self, page):
        super().__init__(page, "brain", T("세컨드 브레인"), stretch=True)
        self.guide = self._make_guide()
        self.sub.setText(T("업무 폴더를 살펴보는 중…"))
        self.open_btn = QPushButton(T("열기"))          # 데이터베이스 화면 (hub/braindb.py)
        self.open_btn.setObjectName("dbopen")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.setLayoutDirection(Qt.RightToLeft)
        self.open_btn.setToolTip(T("파일 · 일정 · 메일 · 할 일을 데이터베이스로 보기"))
        self.open_btn.clicked.connect(page.open_db)
        self.tools.addWidget(self.open_btn)

    def refresh(self):
        """폴더는 한 번만 살펴보고(결과를 같이 씀), 라이트 · 다크 모드가 바뀌면 맵 화면만 새로 만든다."""
        side = 2 if theme.dark_mode else 16
        self.layout().setContentsMargins(side, 12, side, 4)
        k = pal()
        self.open_btn.setIcon(icons.icon("arrow_ne", k["ink"], 12))
        self.open_btn.setIconSize(QSize(12, 12))
        self.open_btn.setStyleSheet(f"QPushButton#dbopen {{ background:{k['card2']}; color:{k['ink']}; border:1px solid {k['line']};"
                                    " border-radius:13px; padding:0 12px; min-height:24px; max-height:24px; font-size:8.8pt;"
                                    f" font-weight:bold; }} QPushButton#dbopen:hover {{ border-color:{ACCENT}; }}")
        self.ic.setPixmap(icons.pixmap(self.icon_name, ACCENT, 16))
        if self.guide.dark != theme.dark_mode:
            old = self.guide
            self.body.removeWidget(old)
            old.hide()
            old.release()
            old.deleteLater()
            self.guide = self._make_guide()
        if self.body.indexOf(self.guide) < 0:
            self.body.addWidget(self.guide, 1)


# E-Mail ----------------------------------------------------------------------
class HoverRow(QPushButton):
    """마우스를 올리고 잠시 있으면 hovered, 떠나면 left."""
    hovered = Signal(object)
    left = Signal()

    def __init__(self, data, height=46):
        super().__init__()
        self.data = data
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(height)
        self.setObjectName("row")
        k = pal()
        self.setStyleSheet(f"QPushButton#row {{ background:transparent; border:none; border-radius:8px; text-align:left;"
                           f" min-height:{height}px; max-height:{height}px; padding:0; }}"
                           f"QPushButton#row:hover {{ background:{k['hover']}; }}")
        self._t = QTimer(self, singleShot=True, interval=350, timeout=lambda: self.hovered.emit(self))

    def enterEvent(self, e):
        super().enterEvent(e)
        self._t.start()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._t.stop()
        self.left.emit()


class MailPreview(QFrame):
    """메일 미리보기 창 (마우스를 올린 메일 왼쪽에 뜸): 보낸 사람 · 주소 · 시각 · 제목 · 본문."""

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("mprev")
        self.setFixedWidth(400)
        k = pal()
        self.setStyleSheet(f"QFrame#mprev {{ background:{k['card']}; border:1px solid {k['line2']}; border-radius:12px; }}"
                           f"QLabel {{ background:transparent; color:{k['ink']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        self.who = QLabel()
        self.who.setStyleSheet("font-size:9.5pt; font-weight:bold;")
        v.addWidget(self.who)
        self.meta = QLabel()
        self.meta.setStyleSheet(f"font-size:8pt; color:{k['sub']};")
        v.addWidget(self.meta)
        self.subj = QLabel()
        self.subj.setWordWrap(True)
        self.subj.setStyleSheet(f"font-size:10pt; font-weight:bold; color:{k['ink']}; padding-top:4px;")
        v.addWidget(self.subj)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{k['line']};")
        v.addWidget(line)
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.PlainText)
        self.body.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.body.setStyleSheet(f"font-size:8.8pt; color:{k['mut']};")
        v.addWidget(self.body)
        self.uid = ""

    def show_mail(self, m, body: str | None, anchor: QWidget):
        self.uid = m.uid
        self.who.setText(m.sender + (f"  ·  {m.via}" if m.via else ""))
        self.meta.setText(f"{m.addr}  ·  {time.strftime('%Y-%m-%d %H:%M', time.localtime(m.when))}")
        self.subj.setText(m.subject)
        self.set_body(body)
        self.adjustSize()
        g = anchor.mapToGlobal(anchor.rect().topLeft())
        scr = anchor.screen().availableGeometry() if anchor.screen() else None
        x = g.x() - self.width() - 10
        y = g.y() - 10
        if scr is not None:
            if x < scr.left():
                x = g.x() + anchor.width() + 10
            y = max(scr.top() + 8, min(y, scr.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()

    def set_body(self, body: str | None):
        if body is None:
            self.body.setText(T("본문을 불러오는 중…"))
        else:
            lines = body.splitlines()
            txt = "\n".join(lines[:22])
            if len(txt) > 1100:
                txt = txt[:1100].rstrip() + " …"
            elif len(lines) > 22:
                txt += "\n…"
            self.body.setText(txt)
        self.adjustSize()


class MailSection(Section):
    def __init__(self, page):
        super().__init__(page, "mail", T("이메일"))
        self.box = Mailbox()
        self.box.updated.connect(self._updated)
        self.box.body_ready.connect(self._body_ready)
        self.preview = None
        self._timer = QTimer(self, interval=5 * 60 * 1000, timeout=self.box.fetch)
        self._timer.start()
        QTimer.singleShot(1500, self.box.fetch)

    def fill(self):
        k = pal()
        b = self.box
        self._hide_preview()
        if self.preview is not None:                # 테마가 바뀌었을 수 있으니 새로 만든다
            self.preview.deleteLater()
            self.preview = None
        if not b.connected():
            self.sub.setText("")
            self.body.addWidget(text(T("메일 계정을 연결하면 안 읽은 메일과 최근 메일을 여기서 봅니다. "
                                     "Gmail · 네이버 · 다음 등 IMAP 메일을 쓸 수 있습니다."), "sub", wrap=True))
            c = pill(T("메일 계정 연결"), "primary")
            c.clicked.connect(self.connect_dialog)
            self.body.addWidget(c, 0, Qt.AlignLeft)
            return
        self.sub.setText(T("안 읽음 {n}", n=b.unread) if not b.error else "")
        r = _tool("update", T("새로 고침"))
        r.clicked.connect(b.fetch)
        self.tools.addWidget(r)
        mm = _tool("more", T("더 보기"))
        menu = QMenu(mm)
        menu.addAction(T("웹메일 열기"), lambda: QDesktopServices.openUrl(QUrl(b.webmail)))
        menu.addAction(T("메일 쓰기"), lambda: QDesktopServices.openUrl(QUrl("mailto:")))
        if b.is_gmail:                          # Gmail: 기본(Primary) 탭만 / 받은편지함 전체 (기본은 전체)
            menu.addSeparator()
            for label, on in ((T("Primary 메일만 보기"), True), (T("받은편지함 전체 보기"), False)):
                a = menu.addAction(label, lambda on=on: b.set_primary_only(on) if b.primary_only != on else None)
                a.setCheckable(True)
                a.setChecked(b.primary_only == on)
        menu.addSeparator()
        menu.addAction(T("다른 계정으로 바꾸기"), self.connect_dialog)
        menu.addAction(T("연결 해제"), b.disconnect)
        mm.setMenu(menu)
        mm.setPopupMode(QToolButton.InstantPopup)
        self.tools.addWidget(mm)
        head = QHBoxLayout()
        head.setSpacing(6)
        addr = ElideLabel(b.address)
        addr.setStyleSheet(f"color:{k['sub']}; font-size:8.5pt;")
        addr.setMinimumWidth(30)
        head.addWidget(addr, 1)
        hidden = self.page.settings.value("mail/hidden", "0") == "1"
        # 보이기 / 숨기기: 숨기면 목록을 모자이크(흐림)로 가려 내용을 읽을 수 없게 한다
        for label, hide in ((T("보이기"), False), (T("숨기기"), True)):
            c = QToolButton()
            c.setText(label)
            c.setCheckable(True)
            c.setChecked(hidden == hide)
            c.setCursor(Qt.PointingHandCursor)
            c.setToolTip(T("메일 목록 숨기기 (옆 사람이 볼 때 등)") if hide else T("메일 목록 다시 보기"))
            c.setStyleSheet(f"QToolButton {{ border:1px solid {k['line']}; border-radius:9px; padding:2px 10px;"
                            f" color:{k['sub']}; background:transparent; font-size:8pt; }}"
                            f"QToolButton:hover {{ border-color:{ACCENT}; }}"
                            f"QToolButton:checked {{ border-color:{ACCENT}; color:{ACCENT}; font-weight:bold; }}")
            c.clicked.connect(lambda _=False, hide=hide: self._set_hidden(hide))
            head.addWidget(c)
        self.body.addLayout(head)
        if b.error:
            self.body.addWidget(text(b.error, "small", wrap=True))
        elif b.busy and not b.mails:
            self.body.addWidget(text(T("메일을 받는 중…"), "sub"))
        elif not b.mails:
            self.body.addWidget(text(T("받은편지함이 비어 있습니다."), "sub"))
        lst = self.list_area(1, 50) if b.mails else None
        if lst is not None and hidden:          # 모자이크: 목록을 흐리게 그리고, 누르기 · 미리보기는 막는다
            sc = self._list_scroll
            blur = QGraphicsBlurEffect(sc)
            blur.setBlurRadius(14)
            blur.setBlurHints(QGraphicsBlurEffect.QualityHint)
            sc.setGraphicsEffect(blur)
            sc.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            sc.setToolTip(T("메일 내용을 숨겼습니다. '보이기' 를 누르면 다시 보입니다."))
        for m in b.mails[:20]:
            row = HoverRow(m, 50)
            v = QVBoxLayout(row)
            v.setContentsMargins(8, 6, 8, 6)
            v.setSpacing(2)
            top = QHBoxLayout()
            top.setSpacing(6)
            if not m.seen:
                dot = QLabel()
                dot.setFixedSize(7, 7)
                dot.setStyleSheet(f"background:{ACCENT}; border-radius:3px;")
                top.addWidget(dot)
            s = ElideLabel(m.sender)
            f = s.font()
            f.setPointSizeF(8.8)
            f.setBold(not m.seen)
            s.setFont(f)
            s.setFixedHeight(18)
            top.addWidget(s, 1)
            if m.via:
                vl = QLabel(m.via)
                vl.setFixedHeight(16)
                vl.setStyleSheet(f"color:{k['sub']}; font-size:7.5pt; border:1px solid {k['line']}; border-radius:6px;"
                                 " padding:0 5px;")
                top.addWidget(vl)
            tm = text(m.ago(), "sub")
            tm.setFixedHeight(18)
            top.addWidget(tm)
            v.addLayout(top)
            bot = QHBoxLayout()
            bot.setSpacing(5)
            tag, rest = m.tag
            if tag and tag.lower() not in (m.sender.lower(), m.via.lower()):
                tl = QLabel(_short(tag, 16))
                tl.setFixedHeight(16)
                tl.setStyleSheet(f"color:{ACCENT}; font-size:7.5pt; font-weight:bold; background:{k['card2']};"
                                 " border-radius:5px; padding:0 4px;")
                bot.addWidget(tl)
            subj = ElideLabel(rest)
            f = subj.font()
            f.setPointSizeF(8.3)
            subj.setFont(f)
            subj.setStyleSheet(f"color:{k['mut']};")
            subj.setFixedHeight(16)
            bot.addWidget(subj, 1)
            v.addLayout(bot)
            row.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(b.webmail)))
            row.setContextMenuPolicy(Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(lambda pos, row=row, m=m: self._menu(row, m, pos))
            row.hovered.connect(self._show_preview)
            row.left.connect(self._hide_preview)
            lst.addWidget(row)
        if lst is not None:
            lst.addStretch(1)

    def _updated(self):
        """5분마다 다시 받아도 메일이 그대로면 줄을 다시 만들지 않는다 (받은 시각 글만 30분마다)."""
        b = self.box
        sig = (repr(b.mails), b.unread, b.error, b.connected(), b.address, b.primary_only,
               b.busy and not b.mails, int(time.time() // 1800))
        if sig != getattr(self, "_sig", None):
            self._sig = sig
            self.refresh()

    def _set_hidden(self, on):
        self.page.settings.setValue("mail/hidden", "1" if on else "0")
        if not on and self.box.is_gmail and self.box.primary_only:
            self.box.set_primary_only(False)    # 보이기 = 받은편지함 전체 (Primary 만은 ⋯ 메뉴에서)
        self.refresh()

    def _set_tabs(self, on):
        self.page.settings.setValue("mail/tabs", "1" if on else "0")
        if not on and self.box.primary_only:
            pass                                    # 탭을 숨겨도 고른 보기(Primary / 전체)는 그대로
        self.refresh()

    def _show_preview(self, row):
        m = row.data
        if self.preview is None:
            self.preview = MailPreview()
        self.preview.show_mail(m, self.box.bodies.get(m.uid), row)
        self._anchor = row
        self.box.load_body(m.uid)

    def _hide_preview(self):
        if self.preview is not None and self.preview.isVisible():
            self.preview.hide()
            self.preview.uid = ""

    def _body_ready(self, uid):
        p = self.preview
        if p is not None and p.isVisible() and p.uid == uid:
            p.set_body(self.box.bodies.get(uid))
            try:
                for m in self.box.mails:
                    if m.uid == uid:
                        p.show_mail(m, self.box.bodies.get(uid), self._anchor)
            except RuntimeError:                    # 줄이 이미 다시 그려졌으면 그대로 둔다
                pass

    def _menu(self, row, m, pos):
        self._hide_preview()
        menu = QMenu(row)
        menu.addAction(T("웹메일에서 열기"), lambda: QDesktopServices.openUrl(QUrl(self.box.webmail)))
        a = menu.addAction(T("읽음으로 표시"), lambda: self.box.mark_seen(m.uid))
        a.setEnabled(not m.seen)
        menu.exec(row.mapToGlobal(pos))

    def connect_dialog(self):
        if MailDialog(self.win, self.box).exec():
            self.refresh()
            self.box.fetch()


class MailDialog(QDialog):
    def __init__(self, parent, box: Mailbox):
        super().__init__(parent)
        self.box = box
        self.setWindowTitle(T("메일 계정 연결"))
        self.setMinimumWidth(440)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(text(T("메일 계정 연결"), "h2"))
        v.addWidget(text(T("메일 비밀번호 대신 메일 서비스에서 만든 '앱 비밀번호'를 넣으세요. 비밀번호는 이 PC 의 Windows "
                         "계정으로 암호화해서 이 PC 에만 저장합니다. 받은편지함은 읽기만 합니다."), "p", wrap=True))
        f = QFormLayout()
        f.setSpacing(8)
        self.prov = QComboBox()
        for key in PROVIDERS:                       # 보이는 이름은 언어에 맞게, 저장은 원래 이름(key)
            self.prov.addItem(T(key), key)
        self.prov.setCurrentIndex(max(0, self.prov.findData(box.provider)))
        f.addRow(T("메일 서비스"), self.prov)
        self.addr = QLineEdit(box.address)
        self.addr.setPlaceholderText("name@gmail.com")
        f.addRow(T("메일 주소"), self.addr)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(T("앱 비밀번호"))
        f.addRow(T("앱 비밀번호"), self.pw)
        self.host = QLineEdit(box.st.value("mail/host", "") or "")
        self.host.setPlaceholderText("imap.example.com")
        f.addRow(T("IMAP 서버"), self.host)
        self.web = QLineEdit(box.st.value("mail/web", "") or "")
        self.web.setPlaceholderText("https://mail.example.com")
        f.addRow(T("웹메일 주소"), self.web)
        v.addLayout(f)
        self.help = QLabel()
        self.help.setOpenExternalLinks(True)
        self.help.setWordWrap(True)
        v.addWidget(self.help)
        self.msg = text("", "small", wrap=True)
        v.addWidget(self.msg)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = pill(T("취소"), "outline")
        cancel.clicked.connect(self.reject)
        ok = pill(T("연결"), "primary")
        ok.clicked.connect(self._ok)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)
        self.prov.currentIndexChanged.connect(lambda _i: self._prov(self.prov.currentData()))
        self._prov(self.prov.currentData())

    def _prov(self, name):
        custom = name == "직접 입력"
        for w in (self.host, self.web):
            w.setEnabled(custom)
        url = PROVIDERS[name][2]
        self.help.setText(T("<a href='{url}'>{name} 앱 비밀번호 만드는 방법</a> · 메일 설정에서 IMAP 사용을 켜 주세요.", url=url, name=T(name))
                          if url else T("회사 메일의 IMAP 서버 주소(포트 993, SSL)를 넣으세요."))

    def _ok(self):
        prov, addr, pw = self.prov.currentData(), self.addr.text().strip(), self.pw.text()
        host = self.host.text().strip() if prov == "직접 입력" else ""
        if not addr or not pw or (prov == "직접 입력" and not host):
            self.msg.setText(T("메일 주소와 앱 비밀번호를 넣어 주세요."))
            return
        self.msg.setText(T("연결을 확인하는 중…"))
        QGuiApplication.processEvents()
        err = self.box.test(prov, addr, pw, host)
        if err:
            self.msg.setText(err)
            return
        self.box.save(prov, addr, pw, host, self.web.text().strip() if prov == "직접 입력" else "")
        self.accept()


# 스킬 (양식) --------------------------------------------------------------------
class SkillSection(Section):
    def __init__(self, page):
        super().__init__(page, "bolt", T("액션"))
        self.last_dir = page.settings.value("forms/last_dir", "") or os.path.dirname(forms.forms_dir())

    def fill(self):
        k = pal()
        own = forms.own_forms()
        self.sub.setText(T("양식 {n}개", n=len(forms.FORMS) + len(own)))
        fb = _tool("folder", T("내 양식 폴더 열기 (회사 양식 파일을 넣으면 여기에 나옵니다)"))
        fb.clicked.connect(self._open_folder)
        self.tools.addWidget(fb)
        rows = [(name, desc, None) for name, desc, _b in forms.FORMS] + \
               [(os.path.splitext(os.path.basename(p))[0], T("내 양식 · ") + os.path.splitext(p)[1][1:].upper(), p)
                for p in own]
        lst = self.list_area(2, 52)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 4, 0)
        grid.setSpacing(8)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lst.addLayout(grid)
        for i, (name, desc, path) in enumerate(rows):
            b = QPushButton()
            b.setObjectName("act")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(66)
            b.setMinimumWidth(10)
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setStyleSheet(f"QPushButton#act {{ background:{k['card2']}; border:1px solid {k['line']}; border-radius:10px;"
                            " min-height:62px; max-height:62px; padding:0; }"
                            f"QPushButton#act:hover {{ border-color:{ACCENT}; }}")
            b.setToolTip(T("{name} 양식으로 새 문서 만들기", name=T(name)) + "\n" + T(desc))
            v = QVBoxLayout(b)
            v.setContentsMargins(10, 7, 8, 7)
            v.setSpacing(2)
            nm = ElideLabel(T(name))
            f = nm.font()
            f.setPointSizeF(9)
            f.setBold(True)
            nm.setFont(f)
            nm.setStyleSheet(f"color:{k['ink']};")
            v.addWidget(nm)
            h = QHBoxLayout()
            h.setSpacing(6)
            go = QLabel()
            go.setFixedSize(22, 22)
            go.setAlignment(Qt.AlignCenter)
            go.setPixmap(icons.pixmap("plus", k["chip_on_ink"], 12))
            go.setStyleSheet(f"background:{k['chip_on']}; border-radius:11px;")
            h.addWidget(go)
            ds = ElideLabel(T(desc))
            f = ds.font()
            f.setPointSizeF(7.8)
            ds.setFont(f)
            ds.setStyleSheet(f"color:{k['sub']};")
            h.addWidget(ds, 1)
            v.addLayout(h)
            b.clicked.connect(lambda _=False, n=name, p=path: self.use(n, p))
            grid.addWidget(b, i // 2, i % 2)
        lst.addStretch(1)

    def _open_folder(self):
        d = forms.forms_dir()
        os.makedirs(d, exist_ok=True)              # 사용자가 눌렀을 때만 폴더를 만든다
        self.win.open_path(d)

    def use(self, name, path):
        """기본 양식: 편집 창을 띄워 내용을 쓰고 저장 (hub/formeditor.py).
        내 양식(회사 파일 .hwp · .docx …): 예전처럼 저장할 곳을 고르고 복사해 연다."""
        if not path:
            from .formeditor import open_form
            open_form(self.win, name)
            return
        self.last_dir = self.page.settings.value("forms/last_dir", "") or self.last_dir
        ext = os.path.splitext(path)[1].lower() if path else ".xlsx"
        ext = {".dotx": ".docx", ".xltx": ".xlsx"}.get(ext, ext)
        start = os.path.join(self.last_dir, forms.new_name(T(name), ext))
        dst, _ = QFileDialog.getSaveFileName(self, T("{name} 새 문서 저장", name=T(name)), start, T("{x} 파일", x=ext[1:].upper()) + f" (*{ext})")
        if not dst:
            return
        try:
            if path:
                forms.copy_own(path, dst)
            else:
                forms.build_xlsx(name, dst, getattr(self.win.user, "display", "") or "", T=T)
        except Exception as e:
            self.win.toast(T("문서를 만들지 못했습니다: {e}", e=e), error=True)
            return
        self.last_dir = os.path.dirname(dst)
        self.page.settings.setValue("forms/last_dir", self.last_dir)
        self.win.open_path(dst)


# 루틴 (Claude 예약 작업) -----------------------------------------------------------
def claude_tasks_dir() -> str:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "scheduled-tasks")


def claude_tasks() -> list[dict]:
    """Claude 데스크톱의 이 PC 예약 작업 (~/.claude/scheduled-tasks/<이름>/SKILL.md). 일정 자체는 파일에 없다."""
    d = claude_tasks_dir()
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        f = os.path.join(d, n, "SKILL.md")
        if not os.path.isfile(f):
            continue
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                txt = fh.read(8000)
            mt = os.path.getmtime(f)
        except OSError:
            continue
        meta, body = {}, txt
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", txt, re.S)
        if m:
            body = m.group(2)
            for line in m.group(1).splitlines():
                if ":" in line:
                    a, b = line.split(":", 1)
                    meta[a.strip()] = b.strip().strip("\"'")
        out.append({"name": meta.get("name", n), "desc": meta.get("description", "") or body.strip()[:80],
                    "path": f, "mtime": mt})
    return sorted(out, key=lambda t: -t["mtime"])


def _claude_targets() -> list[str]:
    """Claude 데스크톱 앱 실행 파일 (설치 프로그램으로 깐 경우)."""
    out = []
    la = os.environ.get("LOCALAPPDATA", "")
    for p in (os.path.join(la, "AnthropicClaude", "claude.exe"), os.path.join(la, "Programs", "Claude", "Claude.exe"),
              os.path.join(la, "Programs", "claude", "Claude.exe")):
        if la and os.path.isfile(p) and p not in out:
            out.append(p)
    return out


def _claude_app_id() -> str:
    """스토어(MSIX) 로 깐 Claude 의 앱 ID (예: Claude_xxxx!Claude).
    예전에는 PowerShell(Get-StartApps) 로 찾았는데, Hub 안에서 PowerShell 을 띄우면
    'powershell.exe - 응용 프로그램 오류 (0xc0000142)' 창이 뜨는 PC 가 있어 레지스트리에서 직접 읽는다."""
    try:
        import winreg
    except ImportError:
        return ""
    root = (r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
            r"\AppModel\Repository\Packages")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, root) as k:
            i = 0
            while True:
                try:
                    full = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                parts = full.split("_")
                if len(parts) < 5 or not (parts[0].lower() == "claude" or "anthropic" in parts[0].lower()):
                    continue
                apps = []
                try:
                    with winreg.OpenKey(k, full) as pk:
                        j = 0
                        while True:
                            try:
                                apps.append(winreg.EnumKey(pk, j))
                            except OSError:
                                break
                            j += 1
                except OSError:
                    continue
                if not apps:
                    continue
                app = next((a for a in apps if a.lower() == "claude"), None) or \
                    next((a for a in apps if a.lower() == "app"), apps[0])
                return f"{parts[0]}_{parts[-1]}!{app}"
    except OSError:
        pass
    return ""


def _claude_url_registered() -> bool:
    """claude:// 주소가 이 PC 에 등록돼 있는지 (등록 안 된 주소를 열면 아무 반응이 없다)."""
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "claude") as k:
            winreg.QueryValueEx(k, "URL Protocol")
        return True
    except OSError:
        return False


def open_claude_app(win):
    """'Claude 에서 예약 관리': Claude 데스크톱 앱을 연다.
    PowerShell · 명령 창 같은 다른 프로그램은 띄우지 않는다 (0xc0000142 오류 창 방지).
    순서: 설치 폴더의 Claude.exe → 스토어 앱 → claude:// 주소 → 못 찾으면 설치 페이지."""
    ok_msg = T("Claude 를 엽니다 — 왼쪽 메뉴의 '예약됨(Scheduled)' 에서 관리하세요.")
    if not sys.platform.startswith("win"):
        if QDesktopServices.openUrl(QUrl("claude://")):
            win.toast(ok_msg)
        else:
            win.toast(T("Claude 데스크톱 앱을 찾지 못했습니다."), error=True)
        return
    import subprocess
    from app import updates
    for exe in _claude_targets():
        try:
            subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True, env=updates.clean_env(),
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            win.toast(ok_msg)
            return
        except OSError:
            pass
    app_id = _claude_app_id()
    if app_id:
        try:
            os.startfile("shell:AppsFolder\\" + app_id)
            win.toast(ok_msg)
            return
        except OSError:
            pass
    if _claude_url_registered():
        try:
            os.startfile("claude://")
            win.toast(ok_msg)
            return
        except OSError:
            pass
    win.toast(T("이 PC 에서 Claude 데스크톱 앱을 찾지 못했습니다. 설치 페이지를 엽니다."), error=True)
    QDesktopServices.openUrl(QUrl("https://claude.ai/download"))


class RoutineSection(Section):
    def __init__(self, page):
        super().__init__(page, "clock", T("루틴"))

    def fill(self):
        k = pal()
        tasks = claude_tasks()
        self.sub.setText(T("Claude 예약 {n}개", n=len(tasks)) if tasks else T("Claude 예약"))
        r = _tool("update", T("새로 고침"))
        r.clicked.connect(self.refresh)
        self.tools.addWidget(r)
        fb = _tool("folder", T("예약 작업 폴더 열기"))
        fb.clicked.connect(lambda: self.win.open_path(claude_tasks_dir()) if os.path.isdir(claude_tasks_dir())
                           else self.win.toast(T("아직 이 PC 에 Claude 예약 작업이 없습니다.")))
        self.tools.addWidget(fb)
        if not tasks:
            self.body.addWidget(text(T("이 PC 에서 도는 Claude 예약(Code › 예약됨 › '이 컴퓨터에서만')이 여기에 나옵니다."), "sub",
                                     wrap=True))
        # 클라우드 예약 (Claude 앱 '내 라이브러리 › 예약됨' 에서 만든 작업) 은 Claude 서버에만 있어 이 PC 에서 읽을 수 없다
        note = text(T("'내 라이브러리 › 예약됨' 의 클라우드 예약은 Claude 서버에만 있어 여기에는 나오지 않습니다. "
                      "아래 단추로 Claude 를 열어 확인하세요."), "sub", wrap=True)
        note.setStyleSheet(f"color:{k['sub']}; font-size:7.8pt;")
        note.setToolTip(T("클라우드 예약은 PC 가 꺼져 있어도 Claude 서버에서 실행됩니다. "
                          "이 PC 의 파일을 쓰는 작업만 '이 컴퓨터에서만' 으로 만들면 여기에 나옵니다."))
        lst = self.list_area(1, 44) if tasks else None
        for t in tasks[:20]:
            b = _row_button(44)
            b.setToolTip(f"{t['name']}\n{t['desc']}\n\n" + T("누르면 작업 지시문(SKILL.md)을 엽니다."))
            v = QVBoxLayout(b)
            v.setContentsMargins(8, 3, 8, 3)
            v.setSpacing(0)
            top = QHBoxLayout()
            nm = QLabel(_short(t["name"], 24))
            nm.setStyleSheet("font-size:9pt; font-weight:bold;")
            top.addWidget(nm, 1)
            top.addWidget(text(ago(t["mtime"]), "sub"))
            v.addLayout(top)
            ds = QLabel(_short(t["desc"], 34))
            ds.setStyleSheet(f"font-size:7.8pt; color:{k['sub']};")
            v.addWidget(ds)
            b.clicked.connect(lambda _=False, p=t["path"]: self.win.open_path(p))
            lst.addWidget(b)
        if lst is not None:
            lst.addStretch(1)
        self.body.addWidget(note)
        op = pill(T("Claude 에서 예약 관리"), "chip")
        op.setToolTip(T("Claude 데스크톱 앱을 열어 예약 작업의 일정 · 실행 기록을 보고 새로 만듭니다"))
        op.clicked.connect(lambda: open_claude_app(self.win))
        self.body.addWidget(op, 0, Qt.AlignLeft)


# 자리가 남거나 모자랄 때 구역끼리 나누는 비율 (0 = 내용 높이 그대로, 캘린더처럼)
STRETCH = {"brain": 1, "todo": 4, "recent": 3, "library": 2, "mail": 4, "skill": 3, "routine": 2}

SECTIONS = {"todo": TodoSection, "calendar": CalendarSection, "recent": RecentSection, "library": LibrarySection,
            "brain": BrainSection, "mail": MailSection, "skill": SkillSection, "routine": RoutineSection}


# 화면 -------------------------------------------------------------------------
class ColumnScroll(QScrollArea):
    """옆 칸(왼쪽 · 오른쪽): 안쪽 폭을 늘 보이는 폭에 고정한다.
    긴 글이 들어와도 칸이 넓어지거나 옆으로 밀려 잘리지 않는다."""

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = self.widget()
        if w is not None:
            w.setFixedWidth(self.viewport().width())


class DashboardWindow(QWidget):
    """'새 창에서 보기': 대시보드 전체를 따로 띄운 창 (다른 모니터에 두고 쓰기 좋게)."""

    def __init__(self, win):
        super().__init__(None, Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint
                         | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.win = win
        self.setWindowTitle("Readystart Hub · " + T("대시보드"))
        self.setWindowIcon(win.windowIcon())
        self.setObjectName("page")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.page = DashboardPage(win, standalone=True)
        v.addWidget(self.page)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.restyle()
        self.page.refresh()
        scr = (win.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.resize(min(1680, scr.width() - 40), min(980, scr.height() - 40))

    def restyle(self):
        """본 창과 같은 모양 (글꼴 · 단추 · 카드 스타일) 을 쓴다."""
        self.setStyleSheet(self.win.styleSheet())
        self._title_bar()

    def showEvent(self, e):
        super().showEvent(e)
        self._title_bar()

    def _title_bar(self):
        """Windows 제목 표시줄을 대시보드 바탕색과 같게 (최소화 · 최대화 · 닫기 단추는 Windows 것 그대로).
        Windows 11 은 색을 그대로, Windows 10 은 다크 모드일 때 어두운 제목 표시줄로."""
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            from ctypes import wintypes
            hwnd = wintypes.HWND(int(self.winId()))
            dwm = ctypes.windll.dwmapi
            k = pal()

            def colorref(hexcol: str) -> ctypes.c_uint:
                c = QColor(hexcol)
                return ctypes.c_uint(c.red() | (c.green() << 8) | (c.blue() << 16))

            dark = ctypes.c_int(1 if theme.dark_mode else 0)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))      # 어두운 제목 표시줄
            bg, ink = colorref(k["stage"]), colorref(k["ink"])
            dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(bg), ctypes.sizeof(bg))          # 제목 표시줄 색
            dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(ink), ctypes.sizeof(ink))        # 제목 글자 색
            dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(bg), ctypes.sizeof(bg))          # 테두리 색
        except Exception:                       # 오래된 Windows: 기본 제목 표시줄 그대로
            pass


class DashboardPage(QWidget):
    def __init__(self, win, standalone=False):
        super().__init__()
        self.win = win
        self.standalone = standalone          # 새 창으로 띄운 대시보드인가
        self.window_ref = None
        self.setObjectName("page")
        self.settings = QSettings("WorkManager", "NexusHub")
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(28, 18, 28, 20)
        self.outer.setSpacing(14)
        self.sections: dict[str, Section] = {}
        self.compact = 0                       # 창 높이에 맞춘 촘촘함 (fit)
        self.head = self.body_w = None
        self.gcal = GCal()                     # 구글 캘린더 (언어를 바꿔 다시 만들어도 같이 씀)
        self.gcal.updated.connect(self._gcal_updated)
        self._gtimer = QTimer(self, interval=15 * 60 * 1000, timeout=self.gcal.fetch)
        self._gtimer.start()
        QTimer.singleShot(2000, self.gcal.fetch)
        self._build()
        store().loaded.connect(self._folders_loaded)   # 다른 스레드에서 옴: 메서드로 이어야 화면 스레드에서 실행된다

    def _build(self):
        """머리줄 + 3단 구역을 만든다 (언어를 바꾸면 통째로 다시 만든다)."""
        self._drop_db()
        for w in (self.head, self.body_w):
            if w is not None:
                self.outer.removeWidget(w)
                w.hide()
                w.deleteLater()
        self.head = QWidget()
        head = QHBoxLayout(self.head)
        head.setContentsMargins(0, 0, 0, 0)
        self.title = text(T("대시보드"), "h1")
        head.addWidget(self.title)
        self.greet = text("", "p")
        head.addSpacing(10)
        head.addWidget(self.greet, 0, Qt.AlignBottom)
        head.addStretch(1)
        self.lang_btns = []
        for code, label in (("ko", "한국어"), ("en", "English")):
            b = QToolButton()
            b.setText(label)
            b.setCheckable(True)
            b.setChecked(dashlang.lang() == code)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("대시보드 언어  ·  Dashboard language")
            b.clicked.connect(lambda _=False, code=code: self.set_lang(code))
            head.addWidget(b, 0, Qt.AlignBottom)
            self.lang_btns.append(b)
        self.outer.insertWidget(0, self.head)
        self.body_w = QWidget()
        body = QHBoxLayout(self.body_w)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(14)
        self.sections = {}
        cols = {}
        # 옆 칸은 스크롤하지 않는다: 모든 구역이 한 화면에 들어가고, 줄이 많은 목록만 제 구역 안에서 스크롤된다.
        for key, width in (("left", 288), ("right", 308)):
            col = QWidget()
            col.setFixedWidth(width)
            v = QVBoxLayout(col)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(12)
            cols[key] = (col, v)
        center = QVBoxLayout()
        center.setSpacing(14)
        for key, lay in (("left", cols["left"][1]), ("center", center), ("right", cols["right"][1])):
            for name in LAYOUT.get(key, []):
                cls = SECTIONS.get(name)
                if cls is None:
                    continue
                s = cls(self)
                self.sections[name] = s
                lay.addWidget(s, STRETCH.get(name, 0))
        body.addWidget(cols["left"][0])
        body.addLayout(center, 1)
        body.addWidget(cols["right"][0])
        # 대시보드는 스크롤하지 않는다: 모든 구역이 창 높이에 맞춰 줄어든다 (캘린더 줄 · 라이브러리 막대도 낮아진다).
        # 내용이 많은 구역(할 일 · 최근 파일 · 메일 …)은 커지지 않고 제 구역 안에서만 스크롤된다.
        self.outer.addWidget(self.body_w, 1)

    # 세컨드 브레인 데이터베이스 ------------------------------------------------
    db = None

    def open_db(self):
        """세컨드 브레인 '열기': 대시보드 자리에 데이터베이스 화면을 띄운다 (그동안 지구본은 쉰다)."""
        self._show_db(None)

    def _show_db(self, state):
        from .braindb import BrainDB
        self._drop_db()
        self.db = BrainDB(self, state)
        self.db.closed.connect(self.close_db)
        self.head.hide()
        self.body_w.hide()
        self.outer.addWidget(self.db, 1)
        self.db.setFocus()

    def _drop_db(self):
        if self.db is not None:
            self.outer.removeWidget(self.db)
            self.db.hide()
            self.db.deleteLater()
            self.db = None

    def close_db(self):
        self._drop_db()
        self.head.show()
        self.body_w.show()
        self._refit()

    # 창 높이에 맞추기 ---------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not hasattr(self, "_fit_timer"):
            self._fit_timer = QTimer(self, singleShot=True, interval=40, timeout=self.fit)   # 새 구역이 화면에 붙은 뒤에 잰다
        self._fit_timer.start()

    def _need(self) -> int:
        """옆 칸(왼쪽 · 오른쪽)이 겹치지 않고 들어가는 데 필요한 가장 작은 높이."""
        need = 0
        for name_list in (LAYOUT.get("left", []), LAYOUT.get("right", [])):
            secs = [self.sections[n] for n in name_list if n in self.sections]
            if secs:
                lay = secs[0].parentWidget().layout()
                h = sum(max(c.minimumSizeHint().height(), c.minimumHeight()) for c in secs)
                need = max(need, h + lay.spacing() * (len(secs) - 1))
        return need

    def fit(self):
        """대시보드는 스크롤 없이 한 화면에: 자리가 모자라면 구역을 촘촘하게(줄 높이 · 여백 · 라이브러리 막대),
        넉넉해지면 다시 보통으로 되돌린다. 목록이 긴 구역은 원래대로 제 구역 안에서만 스크롤된다."""
        if self.body_w is None or not self.isVisible():
            return
        avail = self.body_w.height()
        needs = getattr(self, "_needs", {})
        self._needs = needs
        lv = self.compact
        needs[lv] = self._need()
        if needs[lv] > avail and lv < 2:
            self._set_compact(lv + 1)
        elif lv > 0 and needs.get(lv - 1, 1 << 30) <= avail:
            self._set_compact(lv - 1)
        else:
            return
        self._fit_timer.start()             # 새로 그린 구역의 크기가 정해진 뒤 다시 잰다

    def _set_compact(self, lv):
        self.compact = lv
        for s in self.sections.values():
            if not isinstance(s, BrainSection):
                s.refresh()

    def open_window(self):
        """대시보드 전체를 새 창으로 (이미 열려 있으면 앞으로)."""
        w = self.window_ref
        try:
            if w is not None and w.isVisible():
                w.showNormal()
                w.raise_()
                w.activateWindow()
                return
        except RuntimeError:                  # 닫혀서 지워진 창
            pass
        self.window_ref = DashboardWindow(self.win)
        self.window_ref.show()

    def set_lang(self, code):
        if code == dashlang.lang():
            for b, c in zip(self.lang_btns, ("ko", "en")):
                b.setChecked(c == code)
            return
        dashlang.set_lang(code)
        self._build()
        self.refresh()
        win = self.win
        # Hub 안 대시보드 ↔ 새 창 대시보드도 같은 언어로
        main = getattr(win, "dash", None)
        others = [main]
        try:
            wr = getattr(main, "window_ref", None)
            if wr is not None:
                wr.setWindowTitle("Readystart Hub · " + T("대시보드"))
                others.append(wr.page)
        except RuntimeError:                  # 닫혀서 지워진 창
            pass
        for d in others:
            if d is not None and d is not self:
                try:
                    d._build()
                    d.refresh()
                except RuntimeError:
                    pass
        if hasattr(win, "retranslate"):
            win.retranslate()                 # Hub 전체(왼쪽 메뉴 · 검색 · 홈 · 앱 · 환경 설정 …)도 같은 언어로
        elif hasattr(win, "_fill_settings"):
            win._fill_settings()
        store().load(force=True)          # 분류 이름 중 '내 업무 폴더 · 낱개 파일' 도 새 언어로

    def _gcal_updated(self):
        gc = self.gcal                         # 15분마다 다시 받아도 내용이 그대로면 화면을 다시 만들지 않는다
        sig = (repr(gc.shown()), gc.error, gc.connected(), gc.google_expired(), repr(gc.google_calendars()), dt.date.today())
        if sig == getattr(self, "_gsig", None):
            return
        self._gsig = sig
        self.refresh_section("calendar")
        self.refresh_section("todo")

    def _folders_loaded(self, _d):
        self.refresh_section("library")

    def refresh_section(self, name):
        s = self.sections.get(name)
        if s is not None:
            s.refresh()
            self._refit()

    def _refit(self):
        """내용이 바뀐 뒤에도 한 화면에 들어가는지 다시 맞춘다."""
        if hasattr(self, "_fit_timer"):
            self._fit_timer.start()

    def refresh(self):
        global ACCENT
        ACCENT = ACCENT_DARK if theme.dark_mode else ACCENT_LIGHT
        h = time.localtime().tm_hour
        hello = T("좋은 아침입니다") if h < 12 else (T("좋은 오후입니다") if h < 18 else T("오늘도 수고하셨습니다"))
        name = getattr(self.win.user, "display", "") or getattr(self.win.user, "username", "")
        today = dt.date.today()
        if dashlang.en():
            self.greet.setText(f"{today:%A, %B} {today.day}, {today.year} · {hello}" + (f", {name}" if name else ""))
        else:
            self.greet.setText(f"{today:%Y년 %m월 %d일} {WEEK[(today.weekday() + 1) % 7]}요일 · {name}님, {hello}")
        k = pal()
        for b in self.lang_btns:
            b.setStyleSheet(f"QToolButton {{ border:1px solid {k['line']}; border-radius:9px; padding:3px 10px;"
                            f" background:transparent; color:{k['sub']}; font-size:8.5pt; }}"
                            f"QToolButton:hover {{ color:{k['ink']}; }}"
                            f"QToolButton:checked {{ background:{ACCENT}; border-color:{ACCENT}; color:white;"
                            f" font-weight:bold; }}")
        for s in self.sections.values():
            s.refresh()
        if self.db is not None:                # 라이트 · 다크가 바뀌면 데이터베이스 화면도 보던 그대로 새로 그린다
            self._show_db(self.db.state())
        self._refit()
        try:                                   # 새 창으로 띄운 대시보드도 같이 (라이트 · 다크 모드 등)
            if self.window_ref is not None and self.window_ref.isVisible():
                self.window_ref.restyle()
                self.window_ref.page.refresh()
        except RuntimeError:
            self.window_ref = None
