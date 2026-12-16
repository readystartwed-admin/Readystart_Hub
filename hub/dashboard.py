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
import time

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QGuiApplication, QLinearGradient, QPainter, QPainterPath,
                           QPolygonF)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from app import theme
from app.ui import icons

from . import folderscan as fs
from . import forms, recent
from .foldermap import FolderGuide, ago, human_size, reveal, store
from .mailbox import PROVIDERS, Mailbox
from .widgets import Card, clear, pal, pill, text
from . import dashlang
from .dashlang import T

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
    ("3D 모델", "layers", {".step", ".stp", ".igs", ".iges", ".sldprt", ".sldasm", ".x_t", ".stl", ".obj", ".fbx",
                          ".glb", ".3dm", ".ipt", ".iam", ".catpart", ".catproduct"}),
    ("문서", "doc", {".pdf", ".docx", ".doc", ".hwp", ".hwpx", ".xlsx", ".xls", ".pptx", ".ppt"}),
]

TAGS = [("사용 중", "#3fbf7f"), ("검토 중", "#f0a23b"), ("승인", "#4b75ff"), ("보관", "#8f8f8f")]

# ----------------------------------------------------------------------------
WEEK = ["일", "월", "화", "수", "목", "금", "토"]
BADGE = {".dwg": ("DWG", "#0f6cbd"), ".dxf": ("DXF", "#0f6cbd"), ".pdf": ("PDF", "#c4291c"),
         ".xlsx": ("XLS", "#1d7a45"), ".xls": ("XLS", "#1d7a45"), ".docx": ("DOC", "#2b579a"),
         ".hwp": ("HWP", "#1f8ad6"), ".hwpx": ("HWP", "#1f8ad6"), ".pptx": ("PPT", "#c43e1c")}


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
        clear(self.tools)
        clear(self.body)
        self.fill()

    def fill(self):
        pass

    def paintEvent(self, e):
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
class TodoSection(Section):
    KEY = "dashboard/todos"

    def __init__(self, page):
        super().__init__(page, "check_circle", T("할 일"))

    def items(self) -> list[dict]:
        try:
            return json.loads(self.page.settings.value(self.KEY, "[]") or "[]")
        except ValueError:
            return []

    def save(self, items, focus=False):
        self.page.settings.setValue(self.KEY, json.dumps(items, ensure_ascii=False))
        self.refresh()
        if focus:
            QTimer.singleShot(0, lambda: self.input.setFocus())

    def fill(self):
        k = pal()
        items = self.items()
        left = sum(1 for t in items if not t.get("done"))
        self.sub.setText(T("{n}개 남음", n=left) if items else "")
        if any(t.get("done") for t in items):
            cl = _tool("trash", T("끝낸 일 지우기"))
            cl.clicked.connect(lambda: self.save([t for t in self.items() if not t.get("done")]))
            self.tools.addWidget(cl)
        self.input = QLineEdit()
        self.input.setPlaceholderText(T("할 일을 적고 Enter"))
        self.input.setStyleSheet(f"QLineEdit {{ background:{k['card2']}; border:1px solid {k['line']}; border-radius:8px;"
                                 f" padding:6px 10px; color:{k['ink']}; font-size:9pt; }}"
                                 f"QLineEdit:focus {{ border-color:{ACCENT}; }}")
        self.input.returnPressed.connect(self._add)
        self.body.addWidget(self.input)
        order = sorted(items, key=lambda t: (t.get("done", False), -t.get("ts", 0)))
        for t in order[:8]:
            row = QHBoxLayout()
            row.setSpacing(6)
            done = bool(t.get("done"))
            cb = QCheckBox(_short(t["text"], 28))
            cb.setToolTip(t["text"])
            cb.setChecked(done)
            cb.setCursor(Qt.PointingHandCursor)
            cb.setStyleSheet(f"QCheckBox {{ color:{k['sub'] if done else k['ink']}; font-size:9pt; spacing:8px;"
                             f" {'text-decoration:line-through;' if done else ''} }}"
                             f"QCheckBox::indicator {{ width:15px; height:15px; border-radius:4px;"
                             f" border:1.5px solid {k['line2']}; background:{k['card']}; }}"
                             f"QCheckBox::indicator:checked {{ background:{ACCENT}; border-color:{ACCENT}; }}")
            cb.toggled.connect(lambda on, ts=t.get("ts"): self._set(ts, on))
            row.addWidget(cb, 1)
            x = _tool("close", T("지우기"), 22)
            x.clicked.connect(lambda _=False, ts=t.get("ts"): self.save([u for u in self.items() if u.get("ts") != ts]))
            row.addWidget(x)
            self.body.addLayout(row)
        if len(items) > 8:
            self.body.addWidget(text(T("외 {n}개", n=len(items) - 8), "sub"))
        if not items:
            self.body.addWidget(text(T("오늘 할 일을 적어 두세요. 끝내면 체크합니다."), "sub", wrap=True))

    def _add(self):
        t = self.input.text().strip()
        if t:
            self.save(self.items() + [{"text": t, "done": False, "ts": time.time()}], focus=True)

    def _set(self, ts, on):
        items = self.items()
        for t in items:
            if t.get("ts") == ts:
                t["done"] = on
        self.save(items)


# 캘린더 ------------------------------------------------------------------------
class MonthView(QWidget):
    """이번 달 달력: 오늘은 강조색 원, 일정이 있는 날은 밑줄 (마우스를 올리면 내용)."""

    def __init__(self):
        super().__init__()
        today = dt.date.today()
        self.y, self.m = today.year, today.month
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
        g = QGridLayout()
        g.setSpacing(2)
        for i, w in enumerate(WEEK):
            l = QLabel(T(w))
            l.setAlignment(Qt.AlignCenter)
            l.setStyleSheet(f"color:{k['neg'] if i == 0 else k['sub']}; font-size:7.5pt;")
            g.addWidget(l, 0, i)
        today = dt.date.today()
        cal = calendar.Calendar(firstweekday=6)
        for r, week in enumerate(cal.monthdatescalendar(self.y, self.m)):
            for c, day in enumerate(week):
                key = day.isoformat()
                l = QLabel(str(day.day))
                l.setAlignment(Qt.AlignCenter)
                l.setFixedHeight(24)
                other = day.month != self.m
                col = k["sub"] if other else (k["neg"] if c == 0 else k["ink"])
                css = f"font-size:8.5pt; color:{col};"
                if day == today:
                    css = f"font-size:8.5pt; color:white; background:{ACCENT}; border-radius:12px; font-weight:bold;"
                elif key in SCHEDULE and not other:
                    css += f"border-bottom:2px solid {ACCENT};"
                if key in SCHEDULE:
                    l.setToolTip(SCHEDULE[key])
                l.setStyleSheet(css)
                g.addWidget(l, r + 1, c)
        self.v.addLayout(g)
        items = sorted((d, t) for d, t in SCHEDULE.items() if d.startswith(f"{self.y}-{self.m:02d}"))
        for d, t in items[:4]:
            self.v.addWidget(text(T("{d}일", d=int(d[-2:])) + f"  ·  {t}", "small"))
        if not items:
            self.v.addWidget(text(T("이번 달 일정이 없습니다."), "sub"))


class CalendarSection(Section):
    def __init__(self, page):
        super().__init__(page, "calendar", T("캘린더"))

    def fill(self):
        self.body.addWidget(MonthView())


# 최근 파일 ---------------------------------------------------------------------
class RecentSection(Section):
    def __init__(self, page):
        super().__init__(page, "history", T("최근 파일"))

    def fill(self):
        files = recent.recent_files(10)[:5]
        self.sub.setText(T("{n}개", n=len(files)) if files else "")
        if not files:
            self.body.addWidget(text(T("최근에 연 엑셀 · PDF · 도면 파일이 여기에 표시됩니다."), "sub", wrap=True))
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
            self.body.addWidget(b)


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


def _lib_files(kind: int) -> list[fs.Node]:
    d = store().data
    if d is None:
        return []
    exts = LIBRARY[kind][2]
    return [n for n in d.nodes if n.kind == "file" and n.ext in exts]


def file_menu(parent, win, n: fs.Node, settings, after) -> QMenu:
    m = QMenu(parent)
    m.addAction(T("열기"), lambda: win.open_path(n.path))
    m.addAction(T("폴더에서 보기"), lambda: reveal(n.path))
    m.addAction(T("경로 복사"), lambda: QGuiApplication.clipboard().setText(n.path))
    m.addSeparator()
    sub = m.addMenu(T("상태 정리"))
    tags = _tags(settings)
    for name, _col in TAGS:
        a = sub.addAction(T(name))
        a.setCheckable(True)
        a.setChecked(tags.get(n.path) == name)
        a.triggered.connect(lambda _=False, name=name: _set_tag(settings, n.path, name, after))
    sub.addSeparator()
    sub.addAction(T("상태 지우기"), lambda: _set_tag(settings, n.path, None, after))
    return m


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
    """세컨드 브레인이 읽은 업무 폴더에서 2D 도면 · 3D 모델 · 문서를 모아 보고, 상태(사용 중 · 검토 중 …)로 정리한다."""

    def __init__(self, page):
        super().__init__(page, "bookmark", T("라이브러리"))
        self.kind = 0

    def fill(self):
        k = pal()
        full = _tool("expand", T("라이브러리 전체 보기 · 정리"))
        full.clicked.connect(self.open_all)
        self.tools.addWidget(full)
        loading = store().data is None
        self.sub.setText(T("도면 · 문서"))
        tiles = QHBoxLayout()
        tiles.setSpacing(6)
        for i, (name, ic, _exts) in enumerate(LIBRARY):
            on = i == self.kind
            b = Tile(lambda i=i: self._kind(i))
            b.setObjectName("libtile")
            b.setFixedHeight(34)
            b.setToolTip(T("{name} 파일 보기", name=T(name)))
            b.setStyleSheet(f"QFrame#libtile {{ background:{k['sel'] if on else k['card2']}; border:1.5px solid "
                            f"{ACCENT if on else k['line']}; border-radius:9px; }}"
                            f"QFrame#libtile:hover {{ border-color:{ACCENT}; }}")
            top = QHBoxLayout(b)
            top.setContentsMargins(8, 0, 8, 0)
            top.setSpacing(5)
            top.addStretch(1)
            il = QLabel()
            il.setPixmap(icons.pixmap(ic, ACCENT if on else k["mut"], 14))
            top.addWidget(il)
            nm = QLabel({"2D 도면": "2D", "3D 모델": "3D", "문서": "Docs"}.get(name, name) if dashlang.en() else name)
            nm.setStyleSheet(f"font-size:8.5pt; color:{k['ink'] if on else k['mut']};"
                             f" font-weight:{'bold' if on else 'normal'};")
            top.addWidget(nm)
            top.addStretch(1)
            tiles.addWidget(b, 1)
        self.body.addLayout(tiles)
        if loading:
            self.body.addWidget(text(T("세컨드 브레인이 업무 폴더를 살펴보는 중입니다…"), "sub", wrap=True))
            return
        files = sorted(_lib_files(self.kind), key=lambda n: -n.mtime)[:5]
        tags = _tags(self.page.settings)
        if not files:
            self.body.addWidget(text(T("업무 폴더에 {kind} 파일이 없습니다. 세컨드 브레인의 ⋯ 메뉴에서 도면 · 문서 폴더를 추가하세요.",
                                       kind=T(LIBRARY[self.kind][0])), "sub", wrap=True))
        for n in files:
            b = _row_button()
            b.setToolTip(n.path + "\n" + T("오른쪽 버튼: 폴더에서 보기 · 상태 정리"))
            h = QHBoxLayout(b)
            h.setContentsMargins(6, 0, 6, 0)
            h.setSpacing(8)
            h.addWidget(_badge(n.ext))
            nm = QLabel(_short(n.name, 20))
            nm.setStyleSheet("font-size:8.8pt;")
            h.addWidget(nm, 1)
            tag = tags.get(n.path)
            if tag:
                col = dict(TAGS).get(tag, k["sub"])
                tl = QLabel(T(tag))
                tl.setStyleSheet(f"color:{col}; border:1px solid {col}; border-radius:7px; padding:0 5px; font-size:7pt;")
                h.addWidget(tl)
            else:
                h.addWidget(text(ago(n.mtime), "sub"))
            b.clicked.connect(lambda _=False, p=n.path: self.win.open_path(p))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(
                lambda pos, b=b, n=n: file_menu(b, self.win, n, self.page.settings, self.refresh).exec(b.mapToGlobal(pos)))
            self.body.addWidget(b)
        more = pill(T("전체 보기 · 정리"), "chip")
        more.clicked.connect(self.open_all)
        self.body.addWidget(more)

    def open_all(self):
        LibraryDialog(self.win, self.kind, self.page).exec()

    def _kind(self, i):
        self.kind = i
        self.refresh()


class LibraryDialog(QDialog):
    """라이브러리 전체: 종류 · 상태 · 검색으로 거르고, 열기 · 폴더 · 경로 복사 · 상태 정리."""

    def __init__(self, win, kind, page):
        super().__init__(win)
        self.win, self.page = win, page
        k = pal()
        self.setWindowTitle(T("라이브러리 — 도면 · 문서 정리"))
        self.resize(920, 600)
        self.setStyleSheet(f"QDialog {{ background:{k['stage']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(text(T("라이브러리"), "h2"))
        top = QHBoxLayout()
        self.kind_box = QComboBox()
        self.kind_box.addItems([T(x[0]) for x in LIBRARY] + [T("모두")])
        self.kind_box.setCurrentIndex(kind)
        self.kind_box.currentIndexChanged.connect(self.fill)
        top.addWidget(self.kind_box)
        self.tag_box = QComboBox()
        self.tag_box.addItems([T("모든 상태")] + [T(t) for t, _ in TAGS] + [T("상태 없음")])
        self.tag_box.currentIndexChanged.connect(self.fill)
        top.addWidget(self.tag_box)
        self.q = QLineEdit()
        self.q.setPlaceholderText(T("이름 · 경로 검색"))
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self.fill)
        top.addWidget(self.q, 1)
        self.count = text("", "sub")
        top.addWidget(self.count)
        v.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("이름"), T("종류"), T("상태"), T("분류"), T("수정"), T("크기")])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        hd = self.tree.header()
        hd.setStretchLastSection(False)
        hd.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 70), (2, 70), (3, 130), (4, 90), (5, 80)):
            self.tree.setColumnWidth(i, w)
        self.tree.itemDoubleClicked.connect(lambda it, _c: win.open_path(it.data(0, Qt.UserRole)))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.setStyleSheet(f"QTreeWidget {{ background:{k['card']}; color:{k['ink']}; border:1px solid {k['line']};"
                                f" border-radius:10px; font-size:9pt; }} QTreeWidget::item {{ height:26px; }}")
        v.addWidget(self.tree, 1)
        v.addWidget(text(T("두 번 누르면 열기 · 오른쪽 버튼으로 폴더에서 보기 · 경로 복사 · 상태 정리(사용 중 · 검토 중 · 승인 · 보관)"),
                         "sub"))
        self.fill()

    def fill(self):
        tags = _tags(self.page.settings)
        q = self.q.text().strip().lower()
        ti = self.tag_box.currentIndex()            # 0 = 모든 상태, 끝 = 상태 없음, 그 사이 = TAGS (저장 값은 한국어)
        tsel = TAGS[ti - 1][0] if 0 < ti <= len(TAGS) else ("" if ti == 0 else None)
        d = store().data
        i = self.kind_box.currentIndex()
        kinds = range(len(LIBRARY)) if i >= len(LIBRARY) else [i]
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        rows = 0
        for kk in kinds:
            for n in _lib_files(kk):
                tag = tags.get(n.path, "")
                if q and q not in n.path.lower():
                    continue
                if (tsel is None and tag) or (tsel and tag != tsel):
                    continue
                cat = d.cats[n.cat].name if d and n.cat >= 0 else ""
                it = QTreeWidgetItem([n.name, T(LIBRARY[kk][0]), T(tag) if tag else "", cat,
                                      time.strftime("%Y-%m-%d", time.localtime(n.mtime)), human_size(n.size)])
                it.setData(0, Qt.UserRole, n.path)
                it.setData(1, Qt.UserRole, n.id)
                it.setToolTip(0, n.path)
                if tag:
                    it.setForeground(2, QColor(dict(TAGS).get(tag, "#888")))
                self.tree.addTopLevelItem(it)
                rows += 1
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(4, Qt.DescendingOrder)
        self.count.setText(T("{n}개", n=f"{rows:,}"))

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if not it:
            return
        n = store().data.nodes[it.data(1, Qt.UserRole)]

        def after():
            self.fill()
            self.page.refresh_section("library")

        file_menu(self.tree, self.win, n, self.page.settings, after).exec(self.tree.viewport().mapToGlobal(pos))


# 세컨드 브레인 (가운데) ------------------------------------------------------------
class BrainSection(Section):
    def __init__(self, page):
        super().__init__(page, "brain", T("세컨드 브레인"), stretch=True)
        self.guide = FolderGuide(opener=self.win.open_path)
        self.guide.stats_changed.connect(self.sub.setText)
        self.sub.setText(T("업무 폴더를 살펴보는 중…"))

    def refresh(self):
        """폴더는 한 번만 살펴보고(결과를 같이 씀), 라이트 · 다크 모드가 바뀌면 맵 화면만 새로 만든다."""
        self.ic.setPixmap(icons.pixmap(self.icon_name, ACCENT, 16))
        if self.guide.dark != theme.dark_mode:
            old = self.guide
            self.body.removeWidget(old)
            old.hide()
            old.deleteLater()
            self.guide = FolderGuide(opener=self.win.open_path)
            self.guide.stats_changed.connect(self.sub.setText)
        if self.body.indexOf(self.guide) < 0:
            self.body.addWidget(self.guide, 1)


# E-Mail ----------------------------------------------------------------------
class MailSection(Section):
    def __init__(self, page):
        super().__init__(page, "mail", "E-Mail")
        self.box = Mailbox()
        self.box.updated.connect(self.refresh)
        self._timer = QTimer(self, interval=5 * 60 * 1000, timeout=self.box.fetch)
        self._timer.start()
        QTimer.singleShot(1500, self.box.fetch)

    def fill(self):
        k = pal()
        b = self.box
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
        menu.addSeparator()
        menu.addAction(T("다른 계정으로 바꾸기"), self.connect_dialog)
        menu.addAction(T("연결 해제"), b.disconnect)
        mm.setMenu(menu)
        mm.setPopupMode(QToolButton.InstantPopup)
        self.tools.addWidget(mm)
        self.body.addWidget(text(b.address, "sub"))
        if b.error:
            self.body.addWidget(text(b.error, "small", wrap=True))
        elif b.busy and not b.mails:
            self.body.addWidget(text(T("메일을 받는 중…"), "sub"))
        elif not b.mails:
            self.body.addWidget(text(T("받은편지함이 비어 있습니다."), "sub"))
        for m in b.mails[:6]:
            row = _row_button(42)
            row.setToolTip(f"{m.sender}\n{m.subject}\n" + T("(누르면 웹메일 열기 · 오른쪽 버튼: 읽음 표시)"))
            v = QVBoxLayout(row)
            v.setContentsMargins(8, 3, 8, 3)
            v.setSpacing(0)
            top = QHBoxLayout()
            top.setSpacing(6)
            if not m.seen:
                dot = QLabel()
                dot.setFixedSize(7, 7)
                dot.setStyleSheet(f"background:{ACCENT}; border-radius:3px;")
                top.addWidget(dot)
            s = QLabel(_short(m.sender, 22))
            s.setStyleSheet(f"font-size:8.8pt; font-weight:{'bold' if not m.seen else 'normal'};")
            top.addWidget(s, 1)
            top.addWidget(text(m.ago(), "sub"))
            v.addLayout(top)
            subj = QLabel(_short(m.subject, 30))
            subj.setStyleSheet(f"font-size:8.3pt; color:{k['mut']};")
            v.addWidget(subj)
            row.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(b.webmail)))
            row.setContextMenuPolicy(Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(lambda pos, row=row, m=m: self._menu(row, m, pos))
            self.body.addWidget(row)

    def _menu(self, row, m, pos):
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
        for name, desc, path in rows:
            b = _row_button(42)
            b.setToolTip(T("{name} 양식으로 새 문서 만들기", name=T(name)) + "\n" + T(desc))
            h = QHBoxLayout(b)
            h.setContentsMargins(8, 3, 6, 3)
            h.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("doc_add", ACCENT if path is None else k["brand"], 18))
            ic.setFixedSize(18, 18)
            h.addWidget(ic)
            col = QVBoxLayout()
            col.setSpacing(0)
            nm = QLabel(T(name))
            nm.setStyleSheet("font-size:9pt; font-weight:bold;")
            col.addWidget(nm)
            ds = QLabel(_short(T(desc), 26))
            ds.setStyleSheet(f"font-size:7.8pt; color:{k['sub']};")
            col.addWidget(ds)
            h.addLayout(col, 1)
            go = QLabel()
            go.setPixmap(icons.pixmap("plus", k["mut"], 14))
            h.addWidget(go)
            b.clicked.connect(lambda _=False, n=name, p=path: self.use(n, p))
            self.body.addWidget(b)

    def _open_folder(self):
        d = forms.forms_dir()
        os.makedirs(d, exist_ok=True)              # 사용자가 눌렀을 때만 폴더를 만든다
        self.win.open_path(d)

    def use(self, name, path):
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
            self.body.addWidget(text(T("Claude 데스크톱에서 '이 컴퓨터에서만' 실행하도록 예약한 작업이 여기에 표시됩니다. "
                                     "Claude 의 예약됨(Scheduled)에서 새 작업을 만들 수 있습니다."), "sub", wrap=True))
        for t in tasks[:6]:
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
            self.body.addWidget(b)
        op = pill(T("Claude 에서 예약 관리"), "chip")
        op.setToolTip(T("Claude 데스크톱 앱을 열어 예약 작업의 일정 · 실행 기록을 보고 새로 만듭니다"))
        op.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("claude://")))
        self.body.addWidget(op, 0, Qt.AlignLeft)


SECTIONS = {"todo": TodoSection, "calendar": CalendarSection, "recent": RecentSection, "library": LibrarySection,
            "brain": BrainSection, "mail": MailSection, "skill": SkillSection, "routine": RoutineSection}


# 화면 -------------------------------------------------------------------------
class DashboardPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.settings = QSettings("WorkManager", "NexusHub")
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(28, 18, 28, 20)
        self.outer.setSpacing(14)
        self.sections: dict[str, Section] = {}
        self.head = self.body_w = None
        self._build()
        store().loaded.connect(self._folders_loaded)   # 다른 스레드에서 옴: 메서드로 이어야 화면 스레드에서 실행된다

    def _build(self):
        """머리줄 + 3단 구역을 만든다 (언어를 바꾸면 통째로 다시 만든다)."""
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
        for key, width in (("left", 280), ("right", 300)):
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.NoFrame)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            sc.setFixedWidth(width + 8)
            inner = QWidget(objectName="inner")
            v = QVBoxLayout(inner)
            v.setContentsMargins(0, 0, 8, 0)
            v.setSpacing(14)
            sc.setWidget(inner)
            cols[key] = (sc, v)
        center = QVBoxLayout()
        center.setSpacing(14)
        for key, lay in (("left", cols["left"][1]), ("center", center), ("right", cols["right"][1])):
            for name in LAYOUT.get(key, []):
                cls = SECTIONS.get(name)
                if cls is None:
                    continue
                s = cls(self)
                self.sections[name] = s
                lay.addWidget(s, 1 if name == "brain" else 0)
            if key != "center":
                lay.addStretch(1)
        body.addWidget(cols["left"][0])
        body.addLayout(center, 1)
        body.addWidget(cols["right"][0])
        self.outer.addWidget(self.body_w, 1)

    def set_lang(self, code):
        if code == dashlang.lang():
            for b, c in zip(self.lang_btns, ("ko", "en")):
                b.setChecked(c == code)
            return
        dashlang.set_lang(code)
        self._build()
        self.refresh()
        store().load(force=True)          # 분류 이름 중 '내 업무 폴더 · 낱개 파일' 도 새 언어로

    def _folders_loaded(self, _d):
        self.refresh_section("library")

    def refresh_section(self, name):
        s = self.sections.get(name)
        if s is not None:
            s.refresh()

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
