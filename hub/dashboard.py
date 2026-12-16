"""대시보드 화면 (왼쪽 메뉴 '앱' 과 '업데이트' 사이).

3단 구성
- 왼쪽: 요약 숫자 · 목표 · 캘린더 · 최근 파일 · 바로가기
- 가운데: 업무 폴더 길잡이 (hub/foldermap.py — 내 PC 업무 폴더 지도 · 계층 · 목록, 검색, 미리보기)
- 오른쪽: 알림 · 앱 실행 · 오늘의 루틴

구성을 바꾸려면 아래 표만 고치면 된다.
  LAYOUT   : 칸별 구역 순서 (이름은 SECTIONS 참고, 빼면 안 보임)
  GOALS    : 목표 (이름, 진행률 0~100)
  SCHEDULE : 캘린더 일정 {"YYYY-MM-DD": "내용"}
  BOARDS   : 바로가기 (이름, 이동할 화면: home / apps / updates / office / settings)
  ROUTINES : 오늘의 루틴 (체크 상태는 날짜별로 저장, 다음 날 새로 시작)
  ACCENT   : 구역 위 강조선 · 오늘 표시 색
"""
from __future__ import annotations

import calendar
import datetime as dt
import time

from PySide6.QtCore import QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from app import theme
from app.products import APPS
from app.ui import icons
from app.ui.spectrum import AppTile

from . import recent
from .foldermap import FolderGuide
from .widgets import Card, clear, pal, pill, text

# 편집하는 곳 -------------------------------------------------------------------
ACCENT = "#ff7a45"

LAYOUT = {
    "left": ["stats", "goals", "calendar", "recent", "boards"],
    "center": ["folders"],
    "right": ["alerts", "launch", "routines"],
}

GOALS = [
    ("이번 달 견적 회신", 70),
    ("도면 검토 마감", 45),
    ("신규 앱 테스트", 20),
]

SCHEDULE = {
    # "2026-12-24": "연말 정산 서류 마감",
}

BOARDS = [
    ("앱 둘러보기", "apps"),
    ("업데이트 관리", "updates"),
    ("READY START 사옥", "office"),
]

ROUTINES = [
    "업데이트 확인",
    "메일 · 메신저 확인",
    "오늘 할 일 정리",
    "업무 일지 쓰기",
    "퇴근 전 백업",
]

# ----------------------------------------------------------------------------
WEEK = ["일", "월", "화", "수", "목", "금", "토"]


def _dash_icon(p, c):
    """메뉴 아이콘: 대시보드 판 (큰 칸 하나 + 작은 칸 셋). 공용 icons.py 는 건드리지 않고 여기서 등록한다."""
    p.drawRoundedRect(QRectF(4, 4, 9, 9.5), 1.8, 1.8)
    p.drawRoundedRect(QRectF(15, 4, 5, 5.5), 1.5, 1.5)
    p.drawRoundedRect(QRectF(15, 12, 5, 8), 1.5, 1.5)
    p.drawRoundedRect(QRectF(4, 16, 9, 4), 1.5, 1.5)


icons._ICONS.setdefault("dashboard", _dash_icon)


class Section(Card):
    """대시보드 구역: 위 강조선 + 아이콘 · 제목 · 보조 글 + 내용."""

    def __init__(self, icon: str, title: str, sub: str = "", right: QWidget | None = None, stretch=False):
        super().__init__("card", 14, True)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(16, 15, 16, 14)
        self.v.setSpacing(10)
        h = QHBoxLayout()
        h.setSpacing(7)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon, ACCENT, 16))
        ic.setFixedSize(16, 16)
        h.addWidget(ic)
        t = text(title, "h3")
        h.addWidget(t)
        self.sub = text(sub, "sub")
        h.addWidget(self.sub)
        h.addStretch(1)
        if right is not None:
            h.addWidget(right)
        self.v.addLayout(h)
        if stretch:
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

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


def _tool(name: str, tip: str) -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(name, theme.t("mut"), 16))
    b.setToolTip(tip)
    b.setFixedSize(26, 26)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(f"QToolButton{{border:none;border-radius:13px;background:transparent;}}"
                    f"QToolButton:hover{{background:{theme.t('hover')};}}")
    return b


class StatTile(QFrame):
    def __init__(self, label: str, value: str, note: str = "", color: str | None = None):
        super().__init__()
        k = pal()
        self.setObjectName("stat")
        self.setStyleSheet(f"QFrame#stat {{ background:{k['card2']}; border-radius:10px; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(2)
        v.addWidget(text(label, "sub"))
        n = QLabel(value)
        n.setStyleSheet(f"font-size:20pt; font-weight:bold; color:{color or k['ink']};")
        v.addWidget(n)
        if note:
            v.addWidget(text(note, "sub"))


class MonthView(QWidget):
    """이번 달 달력: 오늘은 강조색 원, 일정이 있는 날은 아래 점 (마우스를 올리면 내용)."""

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
        title = text(f"{self.y}년 {self.m}월", "ink")
        title.setStyleSheet("font-weight:bold;")
        head.addWidget(title)
        head.addStretch(1)
        for nm, d, tip in (("chevron_l", -1, "이전 달"), ("chevron_r", 1, "다음 달")):
            b = _tool(nm, tip)
            b.clicked.connect(lambda _=False, d=d: self.shift(d))
            head.addWidget(b)
        self.v.addLayout(head)
        g = QGridLayout()
        g.setSpacing(2)
        for i, w in enumerate(WEEK):
            l = QLabel(w)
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
        # 이번 달 일정 목록
        items = sorted((d, t) for d, t in SCHEDULE.items() if d.startswith(f"{self.y}-{self.m:02d}"))
        if items:
            for d, t in items[:4]:
                row = text(f"{int(d[-2:])}일  ·  {t}", "small")
                self.v.addWidget(row)
        else:
            self.v.addWidget(text("이번 달 일정이 없습니다.", "sub"))


class DashboardPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.settings = QSettings("WorkManager", "NexusHub")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 18, 28, 20)
        outer.setSpacing(14)
        head = QHBoxLayout()
        t = text("대시보드", "h1")
        head.addWidget(t)
        self.greet = text("", "p")
        head.addSpacing(10)
        head.addWidget(self.greet, 0, Qt.AlignBottom)
        head.addStretch(1)
        outer.addLayout(head)
        body = QHBoxLayout()
        body.setSpacing(14)
        self.left = self._column(270)
        self.right = self._column(290)
        self.center = QVBoxLayout()
        self.center.setSpacing(14)
        # 길잡이 맵은 한 번만 만든다 (테마를 바꿔도 다시 살펴보지 않게)
        self.guide = FolderGuide(opener=win.open_path)
        self.guide_sec = Section("folder", "업무 폴더 길잡이", "살펴보는 중…", stretch=True)
        self.guide_sec.v.addWidget(self.guide, 1)
        self.guide.stats_changed.connect(self.guide_sec.sub.setText)
        body.addWidget(self.left[0])
        body.addLayout(self.center, 1)
        body.addWidget(self.right[0])
        outer.addLayout(body, 1)

    def _column(self, width):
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
        return sc, v

    # 다시 그리기 ------------------------------------------------------------
    def refresh(self):
        h = time.localtime().tm_hour
        hello = "좋은 아침입니다" if h < 12 else ("좋은 오후입니다" if h < 18 else "오늘도 수고하셨습니다")
        name = getattr(self.win.user, "display", "") or getattr(self.win.user, "username", "")
        self.greet.setText(f"{dt.date.today():%Y년 %m월 %d일} {WEEK[(dt.date.today().weekday() + 1) % 7]}요일 · "
                           f"{name}님, {hello}")
        for col, key in ((self.left[1], "left"), (self.right[1], "right")):
            clear(col)
            for name in LAYOUT.get(key, []):
                w = self._make(name)
                if w is not None:
                    col.addWidget(w)
            col.addStretch(1)
        # 가운데: 길잡이는 그대로 두고 다른 구역만 다시 만든다
        while self.center.count():
            it = self.center.takeAt(0)
            w = it.widget()
            if w is not None and w is not self.guide_sec:
                w.hide()
                w.deleteLater()
        for name in LAYOUT.get("center", []):
            w = self.guide_sec if name == "folders" else self._make(name)
            if w is not None:
                self.center.addWidget(w, 1 if name == "folders" else 0)
        self.guide_sec.update()

    def _make(self, name):
        fn = getattr(self, "_sec_" + name, None)
        return fn() if fn else None

    # 구역들 ---------------------------------------------------------------
    def _sec_stats(self):
        m = self.win.model
        inst = sum(1 for p in APPS if m.installed.get(p.id))
        ups = len(m.updatable())
        s = Section("chart", "요약")
        g = QHBoxLayout()
        g.setSpacing(8)
        g.addWidget(StatTile("설치된 앱", f"{inst}", f"전체 {len(APPS)}개 중"), 1)
        g.addWidget(StatTile("업데이트", f"{ups}", "모두 최신" if not ups else "새 버전 있음",
                             ACCENT if ups else None), 1)
        s.v.addLayout(g)
        return s

    def _sec_goals(self):
        k = pal()
        s = Section("check_circle", "목표")
        for name, pct in GOALS:
            row = QHBoxLayout()
            row.addWidget(text(name, "ink"))
            row.addStretch(1)
            row.addWidget(text(f"{pct}%", "sub"))
            s.v.addLayout(row)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(pct)
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar.setStyleSheet(f"QProgressBar {{ background:{k['chip']}; border:none; border-radius:3px; }}"
                              f"QProgressBar::chunk {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                              f"stop:0 {ACCENT}, stop:1 #ffb874); border-radius:3px; }}")
            s.v.addWidget(bar)
        if not GOALS:
            s.v.addWidget(text("dashboard.py 의 GOALS 에 목표를 적으세요.", "sub", wrap=True))
        return s

    def _sec_calendar(self):
        s = Section("calendar", "캘린더")
        s.v.addWidget(MonthView())
        return s

    def _sec_recent(self):
        s = Section("doc", "최근 파일")
        files = recent.recent_files(10)[:5]
        if not files:
            s.v.addWidget(text("최근에 연 엑셀 · PDF · 도면 파일이 여기에 표시됩니다.", "sub", wrap=True))
        for f in files:
            b = QPushButton()
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f.name)
            b.setFixedHeight(34)
            b.setProperty("kind", "ghost")
            h = QHBoxLayout(b)
            h.setContentsMargins(6, 0, 6, 0)
            h.setSpacing(8)
            badge = QLabel(f.badge)
            badge.setFixedSize(30, 18)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(f"background:{f.color}; color:white; border-radius:4px; font-size:6.5pt;"
                                f" font-weight:bold;")
            h.addWidget(badge)
            nm = QLabel(f.name if len(f.name) <= 22 else f.name[:20] + "…")
            nm.setStyleSheet("font-size:8.8pt;")
            h.addWidget(nm, 1)
            h.addWidget(text(f.when(), "sub"))
            b.clicked.connect(lambda _=False, p=f.path: self.win.open_path(p))
            s.v.addWidget(b)
        return s

    def _sec_boards(self):
        s = Section("bookmark", "바로가기")
        for name, target in BOARDS:
            b = pill(name, "chip")
            b.setIcon(icons.icon("arrow_ne", theme.t("mut"), 14))
            b.setLayoutDirection(Qt.RightToLeft)
            b.setStyleSheet("text-align:left;")
            if target == "office":
                b.clicked.connect(self._open_office)
            else:
                b.clicked.connect(lambda _=False, t=target: self.win.go(t))
            s.v.addWidget(b)
        return s

    def _open_office(self):
        if getattr(self.win, "office", None) is not None:
            self.win.go("office")
        else:
            self.win.open_office()

    def _sec_alerts(self):
        m = self.win.model
        k = pal()
        s = Section("bell", "알림")
        rows = []
        if m.hub_update():
            rows.append(("update", f"Readystart Hub v{m.hub_update().version} 새 버전", "지금", ACCENT))
        for p in m.updatable():
            rows.append(("update", f"{p.name} v{m.latest[p.id].version} 새 버전", "업데이트 가능", ACCENT))
        for t, app, msg, ok in reversed(m.history[-6:]):
            rows.append(("check" if ok else "close", f"{app} · {msg}", time.strftime("%H:%M", time.localtime(t)),
                         k["ok"] if ok else k["neg"]))
        if m.error:
            rows.append(("cloud", "서버에 연결하지 못했습니다", "", k["neg"]))
        if not rows:
            s.v.addWidget(text("새 알림이 없습니다. 모든 앱이 최신 상태입니다.", "sub", wrap=True))
        for ic, msg, when, col in rows[:6]:
            h = QHBoxLayout()
            h.setSpacing(8)
            dot = QLabel()
            dot.setPixmap(icons.pixmap(ic, col, 14))
            dot.setFixedSize(14, 14)
            h.addWidget(dot)
            l = text(msg, "ink", wrap=True)
            h.addWidget(l, 1)
            h.addWidget(text(when, "sub"))
            s.v.addLayout(h)
        if m.updatable():
            b = pill("업데이트 관리", "outline")
            b.clicked.connect(lambda: self.win.go("updates"))
            s.v.addWidget(b, 0, Qt.AlignLeft)
        return s

    def _sec_launch(self):
        m = self.win.model
        s = Section("apps", "앱 실행")
        for p in APPS:
            st = m.state(p)
            h = QHBoxLayout()
            h.setSpacing(10)
            h.addWidget(AppTile(p, 30))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(text(p.name, "ink"))
            inst = m.installed.get(p.id)
            col.addWidget(text({"installed": f"v{inst['version']}" if inst else "", "update": "업데이트 있음",
                                "busy": "진행 중…", "none": "설치 안 됨", "offline": "연결 안 됨",
                                "nomac": "Mac 버전 준비 중"}.get(st, ""), "sub"))
            h.addLayout(col, 1)
            allowed = m.can_use(p.id)
            label, act = {"installed": ("열기", "open"), "update": ("업데이트", "update"),
                          "none": ("설치", "install")}.get(st, ("", ""))
            if not allowed:
                label, act = "권한 필요", ""
            if label:
                b = pill(label, "primary" if act == "open" else "outline")
                b.setEnabled(bool(act))
                if act:
                    b.clicked.connect(lambda _=False, pid=p.id, a=act: self.win.do(pid, a))
                h.addWidget(b)
            s.v.addLayout(h)
        return s

    def _sec_routines(self):
        key = "dashboard/routine/" + dt.date.today().isoformat()
        done = set(self.settings.value(key, []) or [])
        n_done = sum(1 for r in ROUTINES if r in done)
        s = Section("history", "오늘의 루틴", f"{n_done}/{len(ROUTINES)}")
        k = pal()
        for r in ROUTINES:
            cb = QCheckBox(r)
            cb.setChecked(r in done)
            cb.setCursor(Qt.PointingHandCursor)
            cb.setStyleSheet(f"QCheckBox {{ color:{k['sub'] if r in done else k['ink']}; font-size:9pt; spacing:8px;"
                             f" {'text-decoration:line-through;' if r in done else ''} }}"
                             f"QCheckBox::indicator {{ width:15px; height:15px; border-radius:4px;"
                             f" border:1.5px solid {k['line2']}; background:{k['card']}; }}"
                             f"QCheckBox::indicator:checked {{ background:{ACCENT}; border-color:{ACCENT}; }}")
            cb.toggled.connect(lambda on, r=r: self._routine(key, r, on))
            s.v.addWidget(cb)
        return s

    def _routine(self, key, r, on):
        done = set(self.settings.value(key, []) or [])
        done.add(r) if on else done.discard(r)
        self.settings.setValue(key, sorted(done))
        self.refresh()
