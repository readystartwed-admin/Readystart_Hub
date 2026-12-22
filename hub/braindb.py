"""세컨드 브레인 데이터베이스: 파일 · 일정 · 메일 · 할 일을 한 표에 모아 보고, 걸러서 '뷰' 로 저장한다.

대시보드의 세컨드 브레인 '열기' 단추 → DashboardPage.open_db() 가 이 화면을 대시보드 자리에 띄운다.
- 왼쪽: 전체보기 · 정리할 것 · 저장한 뷰 · 프로젝트(= 세컨드 브레인 분류)
- 가운데: 출처 칩 · 필터 · 표. 저장한 뷰와 프로젝트는 위에 '진행 요약' 이 붙는다
- 오른쪽: 고른 항목의 속성, 또는 '보기 편집' (데이터 · 레이아웃(표 · 목록 · 갤러리 · 보드 · 구체, hub/braincards.py) · 속성 표시 · 필터 · 정렬 · 묶기 · 새 뷰로 저장)

진행 요약은 표에 있는 날짜 · 개수로 계산한 글이다 (AI 를 부르지 않고, 자료가 PC 밖으로 나가지 않는다).
저장 위치 (QSettings): braindb/views 뷰, braindb/tags 태그, braindb/projects 일정 · 메일 · 할 일의 프로젝트.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import time
from collections import Counter

from PySide6.QtCore import QAbstractTableModel, QDate, QEvent, QItemSelectionModel, QModelIndex, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QStyle, QStyledItemDelegate, QTableView, QToolButton,
                               QVBoxLayout, QWidget)

from app import theme
from app.ui import icons

from . import folderscan as fs
from .dashlang import T
from .foldermap import human_size, reveal, store, tone
from .widgets import clear, pal

VIEWS, TAGS_KEY, PROJ_KEY = "braindb/views", "braindb/tags", "braindb/projects"
SRC = {"file": ("파일", "doc", "#5b8ee0"), "event": ("캘린더", "calendar", "#8a7bea"),
       "mail": ("메일", "mail", "#d9705f"), "todo": ("할 일", "check_circle", "#3fa77f")}
# 필터에서 고를 수 있는 분류값: (이름, 종류)  values = 값 고르기 / text = 들어 있는 글 / date = 기간
FIELDS = {"src": ("출처", "values"), "title": ("제목", "text"), "date": ("날짜", "date"), "proj": ("프로젝트", "values"),
          "tag": ("태그", "values"), "summary": ("요약", "text"), "ftype": ("파일 종류", "values"),
          "ext": ("확장자", "values"), "folder": ("폴더", "text"), "any": ("모든 글", "text")}
COLS = [("title", "제목"), ("src", "출처"), ("date", "날짜"), ("proj", "프로젝트"), ("summary", "요약"), ("tag", "태그"),
        ("ftype", "파일 종류")]
LAYOUTS = [("table", "표", "table"), ("list", "목록", "list"), ("gallery", "갤러리", "image"), ("board", "보드", "columns"),
           ("globe", "구체", "globe")]
GROUPS = [("", "묶지 않음"), ("proj", "프로젝트"), ("src", "출처"), ("month", "달"), ("ftype", "파일 종류"), ("tag", "태그")]
PERIODS = [("all", "전체"), ("today", "오늘"), ("7", "최근 7일"), ("30", "최근 30일"), ("year", "올해"),
           ("next", "앞으로"), ("range", "직접 고르기")]
SORTS = [("date", True, "날짜 최근순"), ("date", False, "날짜 오래된순"), ("title", False, "제목 가나다순"),
         ("src", False, "출처순"), ("proj", False, "프로젝트순")]
NONE = "\x00"                                  # 값 없음 (프로젝트 없음 · 태그 없음)


def new_view() -> dict:
    return {"name": "", "data": list(SRC), "layout": "table", "cols": ["title", "src", "date", "summary", "tag"],
            "period": ["all", "", ""], "filters": [], "sort": ["date", True], "group": "", "goal": "", "start": "", "end": ""}


SHAPE = ("data", "layout", "cols", "period", "filters", "sort", "group")     # '보기 편집' 으로 바뀌는 것


def shape(v: dict) -> str:
    return json.dumps([v[k] for k in SHAPE], ensure_ascii=False)


# 자료 --------------------------------------------------------------------------
class Rec:
    __slots__ = ("key", "src", "title", "ts", "timed", "proj", "tags", "summary", "ext", "ftype", "path", "folder", "size",
                 "done", "ref", "low")

    def __init__(self, key, src, title, ts, proj="", summary="", timed=False, ext="", ftype="", path="", folder="", size=0,
                 done=False, ref=None):
        self.key, self.src, self.title, self.timed = key, src, title, timed
        self.ts = ts if 0 < ts < 4e9 else 0.0            # Windows 는 1970년 이전 날짜(깨진 파일 날짜)를 글로 못 바꾼다
        self.proj, self.summary, self.ext, self.ftype, self.path, self.folder = proj, summary, ext, ftype, path, folder
        self.size, self.done, self.ref, self.tags = size, done, ref, []
        self.low = f"{title}\n{summary}\n{folder}".lower()

    def values(self, f) -> list[str]:
        """필터 · 묶기에 쓰는 값들."""
        if f == "tag":
            return self.tags or [NONE]
        if f == "month":
            return [time.strftime("%Y-%m", time.localtime(self.ts)) if self.ts else NONE]
        return [getattr(self, f) or NONE]

    def day(self) -> str:
        if not self.ts:
            return ""
        return time.strftime("%Y-%m-%d %H:%M" if self.timed else "%Y-%m-%d", time.localtime(self.ts))


def _jget(st, key, default):
    try:
        v = json.loads(st.value(key, "") or "null")
    except ValueError:
        v = None
    return v if isinstance(v, type(default)) else default


def _ts(s: str) -> float:
    try:
        return dt.datetime.fromisoformat(s).timestamp()
    except (ValueError, OSError, OverflowError):
        return 0.0


def load_records(page) -> tuple[list[Rec], list[str]]:
    """대시보드가 이미 읽어 둔 것만 모은다 (디스크 · 인터넷을 새로 읽지 않아 바로 열린다). (항목들, 프로젝트 이름들)"""
    from .dashboard import _tags, todos
    st = page.settings
    out: list[Rec] = []
    d = store().data
    projects = [c.name for c in d.cats] if d is not None else []
    if d is not None:
        types: dict[str, str] = {}
        nodes = d.nodes
        folder: dict[int, str] = {}                      # 폴더 노드 → '하위 › 폴더'
        for n in nodes:                                  # 부모 번호가 늘 자식보다 작다
            if n.kind == "file":
                ext = n.ext
                if ext not in types:
                    types[ext] = fs.KIND_NAMES.get(ext) or (ext[1:].upper() + " 파일" if ext else "파일")
                f = folder.get(n.parent, "")
                out.append(Rec(n.path, "file", n.name, n.mtime, d.cats[n.cat].name if n.cat >= 0 else "", f, False, ext,
                               types[ext], n.path, f, n.size, ref=n))
            elif n.kind == "dir":
                up = folder.get(n.parent, "")
                folder[n.id] = f"{up} › {n.name}" if up else n.name
    lows = sorted(((p.lower(), p) for p in projects if len(p) >= 2), key=lambda t: -len(t[0]))
    mine = _jget(st, PROJ_KEY, {})

    def guess(key, txt):
        """일정 · 메일 · 할 일: 직접 정한 프로젝트, 없으면 글에 이름이 들어 있는 프로젝트."""
        if key in mine:
            return mine[key]
        low = txt.lower()
        return next((p for lp, p in lows if lp in low), "")

    for e in page.gcal.shown():
        k = "event:" + e.key
        note = " · ".join(x for x in (e.where, " ".join(_plain(e.note).split())[:160]) if x)
        out.append(Rec(k, "event", e.title, _ts(e.start), guess(k, e.title + " " + e.note), note, "T" in e.start, ref=e))
    mail = page.sections.get("mail")
    if mail is not None and st.value("mail/hidden", "0") != "1":        # 메일을 '숨기기' 로 가려 두었으면 여기에도 안 보인다
        for m in mail.box.mails:
            k = "mail:" + m.uid
            out.append(Rec(k, "mail", m.subject, m.when, guess(k, m.subject), m.sender, True, ref=m))
    for t in todos(st):
        k = f"todo:{t.get('ts')}"
        due, done = t.get("due"), bool(t.get("done"))
        s = T("끝냄") if done else (T("마감 {d}", d=due) if due else T("오늘 할 일"))
        out.append(Rec(k, "todo", t.get("text", ""), _ts(due) if due else float(t.get("ts") or 0), guess(k, t.get("text", "")), s,
                       done=done, ref=t))
    tags, status = _jget(st, TAGS_KEY, {}), _tags(st)
    for r in out:
        a = list(tags.get(r.key, ()))
        if r.src == "file" and r.path in status and status[r.path] not in a:     # 라이브러리에서 붙인 상태도 태그로 보인다
            a.insert(0, status[r.path])
        r.tags = a
    return out, projects


def _plain(v):
    from .dashboard import _plain as f
    return f(v)


def period_range(p) -> tuple[float, float]:
    kind, a, b = p
    now = dt.datetime.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    inf = float("inf")
    if kind == "today":
        return day.timestamp(), (day + dt.timedelta(days=1)).timestamp()
    if kind in ("7", "30"):
        return (day - dt.timedelta(days=int(kind) - 1)).timestamp(), (day + dt.timedelta(days=1)).timestamp()
    if kind == "year":
        return dt.datetime(now.year, 1, 1).timestamp(), dt.datetime(now.year + 1, 1, 1).timestamp()
    if kind == "next":
        return day.timestamp(), inf
    if kind == "range":
        return (_ts(a) if a else -inf), (_ts(b) + 86400 if b else inf)
    return -inf, inf


def finder(q: str):
    """찾기: 띄어 쓴 낱말이 모두 제목 · 요약 · 폴더 · 태그 어딘가에 있으면 True."""
    ws = q.lower().split()
    return lambda r: all(w in r.low or any(w in t.lower() for t in r.tags) for w in ws)


def matcher(f: dict):
    """필터 하나 → 항목을 넣고 True / False. 아직 값을 안 골랐으면 None (거르지 않음)."""
    kind = FIELDS[f["field"]][1]
    if kind == "values":
        want, fld = set(f.get("values") or ()), f["field"]
        return (lambda r: not want.isdisjoint(r.values(fld))) if want else None
    if kind == "text":
        q, fld = (f.get("text") or "").strip().lower(), f["field"]
        if fld == "any":
            return finder(q) if q else None
        return (lambda r: q in getattr(r, fld).lower()) if q else None
    lo, hi = period_range(f.get("period") or ["all", "", ""])
    return (lambda r: lo <= r.ts < hi and r.ts > 0) if (lo, hi) != (float("-inf"), float("inf")) else None


def run_view(recs: list[Rec], v: dict, query="") -> list[Rec]:
    tests = [m for m in map(matcher, v["filters"] + [{"field": "date", "period": v["period"]}]) if m]
    data = set(v["data"])
    if len(data) < len(SRC):
        tests.insert(0, lambda r: r.src in data)
    if query.strip():
        tests.append(finder(query))
    out = [r for r in recs if all(t(r) for t in tests)] if tests else list(recs)
    fld, desc = v["sort"]
    key = {"date": lambda r: r.ts, "title": lambda r: fs.nat_key(r.title), "src": lambda r: list(SRC).index(r.src),
           "proj": lambda r: (r.proj == "", r.proj), "ftype": lambda r: r.ftype, "summary": lambda r: r.summary,
           "tag": lambda r: (not r.tags, r.tags)}[fld]
    if fld != "date":
        out.sort(key=lambda r: -r.ts)
    out.sort(key=key, reverse=desc)
    return out


def type_label(v: str) -> str:
    """파일 종류 이름을 지금 언어로 (저장한 필터가 언어를 바꿔도 맞도록 자료에는 늘 한국어로 둔다)."""
    return T(v) if v in fs.KIND_NAMES.values() or not v.endswith(" 파일") else v[:-3] + T(" 파일")


def label_of(f: str, v: str) -> str:
    if v == NONE:
        return T("프로젝트 없음") if f == "proj" else T("태그 없음") if f == "tag" else T("없음")
    return T(SRC[v][0]) if f == "src" else type_label(v) if f == "ftype" else v


# 진행 요약 -----------------------------------------------------------------------
def summarize(recs: list[Rec]) -> dict:
    """항목들의 날짜 · 개수로 지금까지의 진행을 정리한다."""
    now = time.time()
    today = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
    q = lambda r: f"'{r.title[:40]}{'…' if len(r.title) > 40 else ''}'"          # noqa: E731
    md = lambda r: time.strftime("%Y-%m-%d", time.localtime(r.ts))                # noqa: E731
    files = sorted((r for r in recs if r.src == "file" and 0 < r.ts <= now), key=lambda r: -r.ts)
    events = [r for r in recs if r.src == "event" and r.ts]
    td = [r for r in recs if r.src == "todo"]
    mails = [r for r in recs if r.src == "mail"]
    ahead = sorted((r for r in events if r.ts >= today), key=lambda r: r.ts)
    past = sorted((r for r in events if r.ts < today), key=lambda r: -r.ts)
    left = [r for r in td if not r.done]
    dated = sorted((r for r in left if r.ref.get("due")), key=lambda r: r.ts)
    late = [r for r in dated if r.ts < today]
    week = [r for r in files if r.ts >= now - 7 * 86400]
    lines = []
    if files:
        s = T("{d} {t} 파일까지 작업했습니다.", d=md(files[0]), t=q(files[0]))
        s += " " + (T("최근 7일 동안 파일 {n}개가 바뀌었습니다.", n=f"{len(week):,}") if week
                    else T("최근 7일 동안 바뀐 파일은 없습니다."))
        lines.append(s)
    if past:
        lines.append(T("지난 일정은 {d} {t} 입니다.", d=md(past[0]), t=q(past[0])))
    if ahead:
        lines.append(T("다음 일정은 {x} 입니다.", x=", ".join(f"{md(r)} {q(r)}" for r in ahead[:2]))
                     + (" " + T("그 뒤로 {n}건 더 있습니다.", n=len(ahead) - 2) if len(ahead) > 2 else ""))
    if td:
        s = T("할 일은 {n}개 중 {d}개를 끝냈습니다.", n=len(td), d=len(td) - len(left))
        if late:
            s += " " + T("마감이 지난 일이 {n}개 있습니다: {t}", n=len(late), t=", ".join(q(r) for r in late[:2]))
        lines.append(s)
    if mails:
        m = max(mails, key=lambda r: r.ts)
        lines.append(T("관련 메일 {n}통, 가장 최근은 {d} {w} 의 {t} 입니다.", n=len(mails), d=md(m), w=m.summary, t=q(m)))
    if files:
        kinds = Counter(r.ftype for r in files).most_common(4)
        lines.append(T("보관된 파일: {x}", x=" · ".join(f"{type_label(k)} {n:,}" for k, n in kinds)))
    if not lines:
        lines.append(T("이 뷰에 맞는 자료가 아직 없습니다."))
    weeks = [0] * 12                                   # 12주 활동 (지난 일정 · 파일 수정 · 메일)
    for r in recs:
        if r.src != "todo" and 0 < r.ts <= now:
            i = int((now - r.ts) // (7 * 86400))
            if i < 12:
                weeks[11 - i] += 1
    nxt = (late or [r for r in dated if r.ts >= today] or left or [None])[0]
    return {"lines": lines, "weeks": weeks, "todo": (len(td) - len(left), len(td)), "week": len(week), "ahead": len(ahead),
            "next": nxt.title if nxt else ""}


class WeekBars(QWidget):
    """최근 12주 활동 막대."""

    def __init__(self, weeks):
        super().__init__()
        self.weeks = weeks
        self.setMinimumSize(100, 58)
        self.setToolTip("\n".join(T("{n}주 전: {c}건", n=11 - i, c=c) if i < 11 else T("이번 주: {c}건", c=c)
                                  for i, c in enumerate(weeks)))

    def paintEvent(self, e):
        k, p = pal(), QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n, top, H = len(self.weeks), max(self.weeks + [1]), self.height()
        w = self.width() / n
        for i, c in enumerate(self.weeks):
            h = max(3.0, (H - 2) * (c / top) ** 0.6) if c else 3.0
            p.setPen(Qt.NoPen)
            col = QColor(accent() if c else k["line"])
            if c and i < n - 1:
                col.setAlpha(150)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(i * w + 2, H - h, w - 4, h), 2, 2)


class Bar(QWidget):
    """진행 막대 (0 ~ 1)."""

    def __init__(self, v):
        super().__init__()
        self.v = v
        self.setFixedHeight(6)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(pal()["chip"]))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 6), 3, 3)
        if self.v > 0:
            p.setBrush(QColor(accent()))
            p.drawRoundedRect(QRectF(0, 0, max(6.0, self.width() * min(1.0, self.v)), 6), 3, 3)


# 모양 --------------------------------------------------------------------------
def accent() -> str:
    from . import dashboard
    return dashboard.ACCENT


def field() -> str:
    """입력 칸 바탕 (라이트는 흰색)."""
    return pal()["card2" if theme.dark_mode else "card"]


def arrow(w):
    """펼침 칸 오른쪽의 ⌄ (기본 화살표는 라이트에서 네모 단추로 보인다)."""
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 7, 0)
    a = QLabel()
    a.setStyleSheet("background:transparent;")
    a.setAttribute(Qt.WA_TransparentForMouseEvents)
    a.setPixmap(icons.pixmap("chevron_d", pal()["mut"], 11))
    h.addWidget(a, 0, Qt.AlignRight)


def lab(t, size=9.0, col="ink", bold=False, wrap=False) -> QLabel:
    l = QLabel(t)
    l.setTextFormat(Qt.PlainText)
    l.setWordWrap(wrap)
    l.setStyleSheet(f"color:{pal()[col]}; font-size:{size}pt; background:transparent;" + (" font-weight:bold;" if bold else ""))
    return l


def btn(t, on=False, icon="", tip="", flat=False, h=26) -> QPushButton:
    """작은 알약 단추. on = 켜진 상태(밝게)."""
    k = pal()
    b = QPushButton(t)
    b.setObjectName("dbb")
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip)
    bg, ink = (k["chip_on"], k["chip_on_ink"]) if on else ("transparent", k["ink"])
    if icon:
        b.setIcon(icons.icon(icon, ink, 14))
        b.setIconSize(QSize(14, 14))
    b.setStyleSheet(f"QPushButton#dbb {{ background:{bg}; color:{ink}; border:1px solid {'transparent' if flat else k['line']};"
                    f" border-radius:{h // 2}px; padding:0 11px; font-size:8.6pt; font-weight:{'bold' if on else 'normal'};"
                    f" min-height:{h - 2}px; max-height:{h - 2}px; min-width:0; text-align:center; }}"
                    f"QPushButton#dbb:hover {{ border-color:{accent()}; }}"
                    f"QPushButton#dbb:disabled {{ color:{k['sub']}; }}"
                    "QPushButton#dbb::menu-indicator { image:none; width:0; }")
    b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return b


def edit(ph="", txt="") -> QLineEdit:
    k = pal()
    e = QLineEdit(txt)
    e.setPlaceholderText(ph)
    e.setStyleSheet(f"QLineEdit {{ background:{field()}; color:{k['ink']}; border:1px solid {k['line']}; border-radius:8px;"
                    f" padding:4px 9px; font-size:9pt; min-height:18px; }} QLineEdit:focus {{ border-color:{accent()}; }}")
    return e


class RowBtn(QPushButton):
    """왼쪽 목록 한 줄: (아이콘 · 색 점) 이름 ……… 개수."""

    def __init__(self, name, count, on=False, icon="", dot="", bold=False):
        super().__init__()
        self.bold = on or bold
        self.name, self.count, self.on, self.icon_name, self.dot = name, count, on, icon, dot
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(name)
        self.setObjectName("dbr")
        self.setStyleSheet("QPushButton#dbr { min-height:28px; max-height:28px; border:none; background:transparent; padding:0; }")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def paintEvent(self, e):
        k, p = pal(), QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if self.on or self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(k["chip"] if self.on else k["hover"]))
            p.drawRoundedRect(r.adjusted(0, 1, 0, -1), 7, 7)
        x = 9.0
        if self.icon_name:
            p.drawPixmap(int(x), int(r.center().y() - 7), icons.pixmap(self.icon_name, k["mut"], 14))
            x += 22
        elif self.dot:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.dot))
            p.drawEllipse(QRectF(x, r.center().y() - 3, 6, 6))
            x += 14
        f = QFont(self.font())
        f.setPointSizeF(8.8)
        f.setBold(self.bold)
        p.setFont(f)
        fm = QFontMetricsF(f)
        c = f"{self.count:,}" if self.count is not None else ""
        cw = fm.horizontalAdvance(c)
        p.setPen(QColor(k["ink"]))
        p.drawText(QRectF(x, 0, r.width() - x - cw - 18, r.height()), Qt.AlignVCenter,
                   fm.elidedText(self.name, Qt.ElideRight, r.width() - x - cw - 20))
        p.setPen(QColor(k["sub"]))
        p.drawText(QRectF(0, 0, r.width() - 9, r.height()), Qt.AlignVCenter | Qt.AlignRight, c)


def scroller() -> tuple[QScrollArea, QVBoxLayout]:
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    s.setStyleSheet("QScrollArea { background:transparent; border:none; } QWidget#dbin { background:transparent; }")
    s.viewport().setAutoFillBackground(False)
    w = QWidget(objectName="dbin")
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 8, 0)
    s.setWidget(w)
    return s, v


# 표 ----------------------------------------------------------------------------
class Model(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows: list = []           # Rec 또는 (묶음 이름, 개수)
        self.cols = ["title"]

    def fill(self, rows, cols):
        self.beginResetModel()
        self.rows, self.cols = rows, cols
        self.endResetModel()

    def rowCount(self, _p=QModelIndex()):
        return len(self.rows)

    def columnCount(self, _p=QModelIndex()):
        return len(self.cols)

    def headerData(self, i, o, role=Qt.DisplayRole):
        if o == Qt.Horizontal and role == Qt.DisplayRole:
            return T(dict(COLS)[self.cols[i]])
        if o == Qt.Horizontal and role == Qt.TextAlignmentRole:
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def data(self, ix, role=Qt.DisplayRole):
        r = self.rows[ix.row()]
        if role == Qt.ToolTipRole and isinstance(r, Rec):
            c = self.cols[ix.column()]
            return r.path or r.title if c == "title" else r.summary if c == "summary" else None
        return None

    def flags(self, ix):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable if isinstance(self.rows[ix.row()], Rec) else Qt.ItemIsEnabled


def chip(p, rc: QRectF, t: str, col: str, font: QFont) -> float:
    """색 이름표 하나 (출처 · 태그). 쓴 너비를 돌려준다."""
    f = QFont(font)
    f.setPointSizeF(8)
    f.setBold(False)
    p.setFont(f)
    fm = QFontMetricsF(f)
    w = min(fm.horizontalAdvance(t) + 14, rc.width())
    b = QRectF(rc.left(), rc.top(), w, rc.height())
    q = QColor(col)
    q.setAlpha(60 if theme.dark_mode else 34)
    p.setPen(Qt.NoPen)
    p.setBrush(q)
    p.drawRoundedRect(b, 5, 5)
    p.setBrush(Qt.NoBrush)
    p.setPen(QColor(col).lighter(150) if theme.dark_mode else QColor(col).darker(150))
    p.drawText(b, Qt.AlignCenter, fm.elidedText(t, Qt.ElideRight, w - 10))
    return w


class CellPainter(QStyledItemDelegate):
    def paint(self, p, opt, ix):
        k = pal()
        m = ix.model()
        r, c = m.rows[ix.row()], m.cols[ix.column()]
        rc = QRectF(opt.rect)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(opt.font)
        f.setPointSizeF(8.8)
        if not isinstance(r, Rec):                       # 묶음 머리줄
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(k["ink"]))
            w = QFontMetricsF(f).horizontalAdvance(r[0])
            p.drawText(rc.adjusted(8, 6, 0, 0), Qt.AlignVCenter, r[0])
            p.setPen(QColor(k["sub"]))
            p.drawText(rc.adjusted(16 + w, 6, 0, 0), Qt.AlignVCenter, f"{r[1]:,}")
            p.restore()
            return
        if opt.state & QStyle.State_Selected:
            p.fillRect(rc, QColor(k["chip"]))
        p.setPen(QPen(QColor(k["line"]), 1))
        p.drawLine(rc.bottomLeft(), rc.bottomRight())
        x = rc.adjusted(8, 0, -8, 0)
        if c == "title":
            name, ic, col = SRC[r.src]
            p.drawPixmap(int(x.left()), int(x.center().y() - 7), icons.pixmap(ic, k["mut"], 14))
            x.setLeft(x.left() + 23)
            f.setBold(True)
            f.setStrikeOut(r.done)
            txt, ink = r.title, k["sub"] if r.done else k["ink"]
        elif c == "date":
            txt, ink = r.day(), k["mut"]
        elif c in ("src", "tag"):
            for t, col in ([(T(SRC[r.src][0]), SRC[r.src][2])] if c == "src" else [(t, tag_col(t)) for t in r.tags]):
                if x.width() < 26:
                    break
                x.setLeft(x.left() + chip(p, QRectF(x.left(), x.center().y() - 9, x.width(), 18), t, col, f) + 5)
            p.restore()
            return
        else:
            txt, ink = type_label(r.ftype) if c == "ftype" and r.ftype else getattr(r, c), k["mut"]
        p.setFont(f)
        p.setPen(QColor(ink))
        p.drawText(x, Qt.AlignVCenter, QFontMetricsF(f).elidedText(txt, Qt.ElideMiddle if c == "title" else Qt.ElideRight, x.width()))
        p.restore()


def tag_col(t: str) -> str:
    from .dashboard import TAG_CUSTOM, tag_color
    c = tag_color(t)
    if c != TAG_CUSTOM:
        return c
    return ("#5b8ee0", "#8a7bea", "#c0699c", "#a8892f", "#3fa77f", "#c9774a")[sum(map(ord, t)) % 6]


# 화면 --------------------------------------------------------------------------
class BrainDB(QWidget):
    closed = Signal()

    def __init__(self, page, state: dict | None = None):
        super().__init__()
        self.page, self.st = page, page.settings
        self.views: list[dict] = [{**new_view(), **v} for v in _jget(self.st, VIEWS, []) if isinstance(v, dict)]
        self.recs: list[Rec] = []
        self.projects: list[str] = []
        self.rows: list[Rec] = []
        self.where = ("all", "")            # ("all" | "loose" | "view" | "proj", 이름)
        self.view = new_view()
        self.query, self.only = "", ""      # 여기서 찾기 · 출처 칩
        self.panel = ""                     # 오른쪽: "" 속성 / "edit" 보기 편집
        self.open_sec = "layout"
        self.saving = False
        self.cur: Rec | None = None
        self.summed = 0.0
        if state:
            self.__dict__.update(state)
        self._soon = QTimer(self, singleShot=True, interval=300, timeout=self._auto)
        self._typing = QTimer(self, singleShot=True, interval=180, timeout=self.apply)
        store().loaded.connect(self._changed)
        page.gcal.updated.connect(self._changed)
        mail = page.sections.get("mail")
        if mail is not None:
            mail.box.updated.connect(self._changed)
        self._ui()
        self.reload()

    def state(self) -> dict:
        return {k: getattr(self, k) for k in ("where", "view", "query", "only", "panel", "open_sec")}

    def _changed(self, *_a):
        if self.isVisible():
            self._soon.start(300)

    def _auto(self):
        """새 자료가 들어오면 다시 그린다. 이름 · 목표 · 필터 글을 쓰는 중이면 다 쓸 때까지 미룬다."""
        f = self.focusWidget()
        if isinstance(f, QLineEdit) and f.hasFocus() and (self.right.isAncestorOf(f) or self.card.isAncestorOf(f)):
            self._soon.start(1500)
        else:
            self.reload()

    # 틀 -------------------------------------------------------------------
    def _ui(self):
        k = pal()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(18)
        left = QWidget()
        left.setFixedWidth(224)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(8)
        back = btn(T("대시보드"), icon="chevron_l", tip=T("대시보드로 돌아가기 (Esc)"))
        back.clicked.connect(self.closed)
        top = QHBoxLayout()
        top.addWidget(back)
        top.addStretch(1)
        lv.addLayout(top)
        sc, self.side = scroller()
        self.side.setSpacing(0)
        lv.addWidget(sc, 1)
        h.addWidget(left)
        mid = QVBoxLayout()
        mid.setSpacing(9)
        self.head = QHBoxLayout()
        self.head.setSpacing(8)
        mid.addLayout(self.head)
        self.card = QFrame(objectName="dbsum")
        self.card.setStyleSheet(f"QFrame#dbsum {{ background:{k['card2'] if theme.dark_mode else k['card']};"
                                f" border:1px solid {k['line']}; border-radius:12px; }}")
        self.card_l = QVBoxLayout(self.card)
        self.card_l.setContentsMargins(16, 12, 16, 12)
        self.card_l.setSpacing(8)
        mid.addWidget(self.card)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(6)
        bar.addLayout(self.chips)
        bar.addStretch(1)
        self.find = edit(T("여기서 찾기"), self.query)
        self.find.setFixedWidth(190)
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self._find)
        bar.addWidget(self.find)
        self.edit_btn = btn(T("보기 편집"), icon="sliders")
        self.edit_btn.clicked.connect(lambda: self.show_panel("" if self.panel == "edit" else "edit"))
        bar.addWidget(self.edit_btn)
        mid.addLayout(bar)
        self.pills = QHBoxLayout()
        self.pills.setSpacing(6)
        mid.addLayout(self.pills)
        self.gbar = QWidget()                              # 보드 · 구체 위: 묶음 고르기 줄
        self.gbar_l = QHBoxLayout(self.gbar)
        self.gbar_l.setContentsMargins(0, 0, 0, 0)
        self.gbar_l.setSpacing(8)
        mid.addWidget(self.gbar)
        self.model = Model()
        t = self.table = QTableView()
        t.setModel(self.model)
        t.setItemDelegate(CellPainter(t))
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setShowGrid(False)
        t.setFrameShape(QFrame.NoFrame)
        t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.verticalHeader().hide()
        t.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        t.verticalHeader().setDefaultSectionSize(34)
        t.horizontalHeader().setFixedHeight(30)
        t.horizontalHeader().setHighlightSections(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        t.viewport().installEventFilter(self)
        t.horizontalHeader().sectionClicked.connect(self._head_sort)
        t.horizontalHeader().setSectionsClickable(True)
        t.setStyleSheet(("QTableView { background:transparent; border:none; outline:0; }" if theme.dark_mode else
                        f"QTableView {{ background:{k['card']}; border:1px solid {k['line']}; border-radius:12px; outline:0;"
                        " padding:2px 6px; }") +
                        f"QHeaderView, QHeaderView::section {{ background:transparent; color:{k['sub']}; border:none;"
                        f" border-bottom:1px solid {k['line']}; padding-left:8px; font-size:8.3pt; font-weight:normal; }}")
        t.setContextMenuPolicy(Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(self._menu)
        t.selectionModel().selectionChanged.connect(lambda *_: self._picked())
        t.doubleClicked.connect(lambda ix: self._open(self.model.rows[ix.row()]))
        mid.addWidget(t, 1)
        self.mid = mid
        self.gallery = self.board = self.globe = None      # 처음 고를 때 만든다
        self.empty = lab("", 9.5, "mut")
        self.empty.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.empty, 1)
        h.addLayout(mid, 1)
        self.right = QFrame(objectName="dbright")
        self.right.setFixedWidth(300)
        self.right.setStyleSheet(f"QFrame#dbright {{ background:transparent; border:none; border-left:1px solid {k['line']}; }}")
        self.right_l = QVBoxLayout(self.right)
        self.right_l.setContentsMargins(16, 0, 0, 0)
        self.right_l.setSpacing(8)
        h.addWidget(self.right)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.closed.emit()
            return
        super().keyPressEvent(e)

    # 자료 → 화면 ------------------------------------------------------------
    def reload(self):
        self.recs, self.projects = load_records(self.page)
        self.summed = time.time()
        self._side()
        self.apply()
        self._panel()

    def _side(self):
        v = self.side
        clear(v)
        recs = self.recs
        loose = sum(1 for r in recs if self._loose(r))

        def head(t):
            v.addSpacing(12)
            v.addWidget(lab(t, 8, "sub", True))
            v.addSpacing(3)

        def row(name, n, where, **kw):
            b = RowBtn(name, n, self.where == where, **kw)
            b.clicked.connect(lambda: self.go(where))
            v.addWidget(b)
            return b
        row(T("전체보기"), len(recs), ("all", ""), icon="brain")
        b = row(T("정리할 것"), loose, ("loose", ""), icon="check")
        b.setToolTip(T("아직 프로젝트가 정해지지 않은 일정 · 메일 · 할 일"))
        if self.views:
            head(T("저장한 뷰"))
            for w in self.views:
                b = row(w["name"], len(run_view(recs, w)), ("view", w["name"]), icon="bookmark")
                b.setContextMenuPolicy(Qt.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda pos, b=b, w=w: self._view_menu(w).exec(b.mapToGlobal(pos)))
        cnt, last = Counter(), {}
        for r in recs:
            if r.proj:
                cnt[r.proj] += 1
                last[r.proj] = max(last.get(r.proj, 0.0), r.ts)
        d = store().data
        cols = {c.name: tone(c.color) for c in d.cats} if d is not None else {}
        lim = time.time() - 30 * 86400
        names = sorted(self.projects, key=fs.nat_key)
        for title, group in ((T("프로젝트 · 진행 중"), [p for p in names if last.get(p, 0) >= lim]),
                             (T("프로젝트 · 30일 넘게 조용함"), [p for p in names if last.get(p, 0) < lim])):
            if group:
                head(title)
                for p in group:
                    row(p, cnt[p], ("proj", p), dot=cols.get(p, "#888888"))
        v.addStretch(1)

    @staticmethod
    def _loose(r):
        return r.src != "file" and not r.proj

    def _base(self) -> dict:
        """지금 자리의 처음 모양 (되돌리기 · 바뀌었는지 비교)."""
        kind, name = self.where
        if kind == "view":
            w = next((w for w in self.views if w["name"] == name), None)
            if w is not None:
                return copy.deepcopy(w)
        v = new_view()
        if kind == "proj":
            v["filters"] = [{"field": "proj", "values": [name]}]
        elif kind == "loose":
            v["data"] = ["event", "mail", "todo"]
            v["filters"] = [{"field": "proj", "values": [NONE]}]
        return v

    def go(self, where):
        self.where, self.view = where, None
        self.view = self._base()
        self.only, self.query, self.cur, self.saving = "", "", None, False
        self.find.clear()
        self._typing.stop()
        self._side()
        self.apply()
        self._panel()

    def _find(self, t):
        self.query = t
        self._typing.start()

    def apply(self):
        """필터 · 정렬 · 묶기를 다시 계산해 가운데를 그린다."""
        v = self.view
        found = run_view(self.recs, v, self.query)
        by = Counter(r.src for r in found)
        if self.only and not by[self.only]:
            self.only = ""
        self.rows = [r for r in found if r.src == self.only] if self.only else found
        globe = v["layout"] == "globe" and not self.only      # 구체에는 분류 칩이 따로 있어 출처 칩을 감춘다
        self._head(len(found))
        self._summary(found)
        clear(self.chips)
        for s, n in [] if globe else [("", len(found))] + [(s, by[s]) for s in SRC if by[s]]:
            b = btn(f"{T(SRC[s][0]) if s else T('모두')}  {n:,}", on=self.only == s)
            b.clicked.connect(lambda _=False, s=s: self._only(s))
            self.chips.addWidget(b)
        self._pills()
        lay = v["layout"] if self.rows else ""
        for name, w in (("gallery", self.gallery), ("board", self.board), ("globe", self.globe)):
            if w is not None and name != lay:
                w.hide()
        self.table.setVisible(lay in ("table", "list"))
        self.gbar.setVisible(lay in ("board", "globe"))
        if lay in ("board", "globe"):
            self._group_bar()
        if lay:
            keep = self.cur.key if self.cur else None
            self.cur = next((r for r in self.rows if r.key == keep), None) if keep else None
            getattr(self, "_show_" + ("table" if lay == "list" else lay))(keep if self.cur else None)
        self.empty.setVisible(not lay)
        busy = store().data is None
        self.empty.setText(T("업무 폴더를 살펴보는 중…") if busy else T("조건에 맞는 항목이 없습니다."))

    def _grouped(self, field) -> list[tuple[str, list]]:
        """지금 항목을 field 값으로 묶는다: [(보이는 이름, 항목들)]"""
        g: dict[str, list] = {}
        for r in self.rows:
            for x in r.values(field):
                g.setdefault(x, []).append(r)
        keys = sorted(g, key=lambda x: (x == NONE, x), reverse=field == "month")
        if field == "src":
            keys = [x for x in SRC if x in g]
        return [(label_of(field, x), g[x]) for x in keys]

    def _by(self) -> str:
        """보드 · 구체가 나누는 기준: 묶기에서 고른 것, 없으면 보드는 출처 · 구체는 프로젝트."""
        return self.view["group"] or ("src" if self.view["layout"] == "board" else "proj")

    def _color_of(self):
        """묶음 이름 → 색."""
        by, d = self._by(), store().data
        m = {c.name: c.color for c in d.cats} if by == "proj" and d is not None else \
            {T(n): c for n, _i, c in SRC.values()} if by == "src" else {}
        return lambda name: m.get(name) or tag_col(name)

    def _group_bar(self):
        """묶음 [프로젝트 | 출처 | …]  ……  n개 · 끌어서 돌리기 · 휠로 확대  처음 모습"""
        h, k, by = self.gbar_l, pal(), self._by()
        clear(h)
        h.addWidget(lab(T("묶음"), 8.3, "sub"))
        seg = QFrame(objectName="dbseg")
        seg.setStyleSheet(f"QFrame#dbseg {{ background:{k['chip']}; border:none; border-radius:14px; }}")
        l = QHBoxLayout(seg)
        l.setContentsMargins(2, 2, 2, 2)
        l.setSpacing(0)
        for key, name in GROUPS[1:]:
            b = btn(T(name), on=key == by, flat=True, h=24)
            b.clicked.connect(lambda _=False, key=key: QTimer.singleShot(0, self, lambda: self._set(group=key)))
            l.addWidget(b)
        h.addWidget(seg)
        h.addStretch(1)
        if self.view["layout"] == "globe":
            h.addWidget(lab(T("{n}개 · 끌어서 돌리기 · 휠로 확대", n=f"{len(self.rows):,}"), 8.3, "sub"))
            b = btn(T("처음 모습"), icon="update", flat=True)
            b.clicked.connect(lambda: self.globe.home())
            h.addWidget(b)

    def _show_table(self, keep):
        v = self.view
        cols = [c for c, _n in COLS if c in v["cols"] or c == "title"] if v["layout"] == "table" else ["title", "date"]
        out, spans = self.rows, []
        if v["group"]:
            out = []
            for name, recs in self._grouped(v["group"]):
                spans.append(len(out))
                out.append((name, len(recs)))
                out += recs
        sm = self.table.selectionModel()
        keys = ({r.key for r in self._selected(self.table)} if self.table.isVisible() else set()) | {keep}
        sm.blockSignals(True)
        self.table.clearSpans()
        self.model.fill(out, cols)
        if len(cols) > 1:
            for i in spans:
                self.table.setSpan(i, 0, 1, len(cols))
        self._fit_cols()
        if keep:
            for i, r in enumerate(out):
                if isinstance(r, Rec) and r.key in keys:
                    sm.select(self.model.index(i, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        sm.blockSignals(False)

    def _show_gallery(self, keep):
        from .braincards import CardView, Thumbs
        g = self.gallery
        if g is None:
            g = self.gallery = CardView([], Thumbs(self.st, self))
            g.selectionModel().selectionChanged.connect(lambda *_: self._picked())
            g.doubleClicked.connect(lambda ix: self._open(ix.data(Qt.UserRole)))
            g.customContextMenuRequested.connect(lambda pos: self._menu(pos, g))
            self.mid.insertWidget(self.mid.indexOf(self.table), g, 1)
        rows = [r for _n, recs in self._grouped(self.view["group"]) for r in recs] if self.view["group"] else self.rows
        g.cols = self.view["cols"]
        at = g.verticalScrollBar().value() if [r.key for r in rows[:50]] == [r.key for r in g.model().recs[:50]] else 0
        sm = g.selectionModel()
        keys = {r.key for r in self._selected(g)} if g.isVisible() else set()
        sm.blockSignals(True)
        g.model().fill(rows)
        if keep:
            g.keep(keys | {keep}, keep)
        sm.blockSignals(False)
        g.show()
        g.doItemsLayout()
        g.verticalScrollBar().setValue(at)

    def _show_board(self, keep):
        from .braincards import Board
        b = self.board
        if b is None:
            b = self.board = Board()
            b.picked.connect(lambda r, _lv: self._pick(r))
            b.opened.connect(self._open)
            b.menu.connect(lambda lv, pos: self._menu(pos, lv))
            self.mid.insertWidget(self.mid.indexOf(self.table), b, 1)
        by = self._by()
        b.fill(self._grouped(by), [c for c in self.view["cols"] if c != by], self._color_of(), keep)
        b.show()

    def _show_globe(self, keep):
        from .braincards import GlobeView
        g = self.globe
        if g is None:
            g = self.globe = GlobeView()
            g.picked.connect(self._pick)
            g.opened.connect(self._open)
            self.mid.insertWidget(self.mid.indexOf(self.table), g, 1)
        by = self._by()
        g.fill((by, hash(tuple((r.key, r.values(by)[0]) for r in self.rows))), lambda: self._grouped(by), self._color_of())
        g.select(keep)
        g.show()

    def _fit_cols(self):
        """칸 너비: 출처 · 날짜 … 는 정해진 너비, 남는 폭은 제목 6 : 요약 4."""
        cols, w = self.model.cols, self.table.viewport().width()
        fixed = {"src": 84, "date": 126, "proj": 120, "ftype": 92, "tag": 150 if w > 900 else 96}
        rest = max(160, w - sum(fixed.get(c, 0) for c in cols))
        for i, c in enumerate(cols):
            self.table.setColumnWidth(i, fixed.get(c) or int(rest * (1 if "summary" not in cols else 0.6 if c == "title" else 0.4)))

    def eventFilter(self, o, e):
        if e.type() == QEvent.Resize:
            self._fit_cols()
        return False

    def _only(self, s):
        self.only = s
        self.apply()

    def _head(self, n):
        clear(self.head)
        kind, name = self.where
        self.head.addWidget(lab({"all": T("전체보기"), "loose": T("정리할 것")}.get(kind, name), 14, "ink", True))
        c = lab(f"{n:,}", 8.5, "mut", True)
        c.setStyleSheet(c.styleSheet() + f" background:{pal()['chip']}; border-radius:9px; padding:2px 8px;")
        self.head.addWidget(c)
        if kind == "view" and shape(self.view) != shape(self._base()):
            b = btn(T("바뀐 모양 저장"), tip=T("이 뷰에 지금 필터 · 정렬을 덮어씁니다"))
            b.clicked.connect(self.overwrite)
            self.head.addWidget(b)
        self.head.addStretch(1)

    def _pills(self):
        clear(self.pills)
        v = self.view
        s = next((T(n) for f, d, n in SORTS if [f, d] == list(v["sort"])), T(dict(COLS)[v["sort"][0]]))
        b = btn(T("정렬") + "  " + s)
        m = QMenu(b)
        for f, d, n in SORTS:
            m.addAction(T(n), lambda f=f, d=d: self._set(sort=[f, d]))
        b.setMenu(m)
        self.pills.addWidget(b)
        if v["group"]:
            b = btn(T("묶기") + "  " + T(dict(GROUPS)[v["group"]]) + "   ✕")
            b.clicked.connect(lambda: self._set(group=""))
            self.pills.addWidget(b)
        if v["period"][0] != "all":
            b = btn(T("기간") + "  " + self._period_txt(v["period"]) + "   ✕", on=True)
            b.clicked.connect(lambda: self._set(period=["all", "", ""]))
            self.pills.addWidget(b)
        for i, f in enumerate(v["filters"]):
            if matcher(f) is None:
                continue
            txt = self._filter_txt(f)
            b = btn(f"{T(FIELDS[f['field']][0])}  {txt if len(txt) < 28 else txt[:27] + '…'}   ✕", on=True, tip=T("눌러서 이 필터 빼기"))
            b.clicked.connect(lambda _=False, i=i: self._drop(i))
            self.pills.addWidget(b)
        b = btn(T("필터"), icon="plus", flat=True)
        b.clicked.connect(lambda: self.show_panel("edit", "filter"))
        self.pills.addWidget(b)
        self.pills.addStretch(1)

    @staticmethod
    def _period_txt(p):
        if p[0] == "range":
            return f"{p[1] or '…'} ~ {p[2] or '…'}"
        return T(dict(PERIODS)[p[0]])

    def _filter_txt(self, f):
        kind = FIELDS[f["field"]][1]
        if kind == "values":
            vs = [label_of(f["field"], x) for x in f.get("values") or ()]
            return "" if not vs else vs[0] + (T(" 외 {n}", n=len(vs) - 1) if len(vs) > 1 else "")
        return f.get("text", "") if kind == "text" else self._period_txt(f.get("period") or ["all", "", ""])

    def _set(self, **kw):
        self.view.update(kw)
        self.apply()
        self._panel()

    def _drop(self, i):
        del self.view["filters"][i]
        self.apply()
        self._panel()

    def _head_sort(self, i):
        c = self.model.cols[i]
        f, d = self.view["sort"]
        self._set(sort=[c, not d if f == c else c == "date"])

    # 진행 요약 --------------------------------------------------------------
    def _summary(self, recs):
        on = self.where[0] in ("view", "proj")
        self.card.setVisible(on)
        if not on:
            return
        clear(self.card_l)
        s = summarize(recs)
        top = QHBoxLayout()
        top.addWidget(lab(T("진행 요약"), 9.5, "ink", True))
        a = lab(T("항목 {n}개 · {t} 기준", n=f"{len(recs):,}", t=time.strftime("%Y-%m-%d %H:%M", time.localtime(self.summed))), 8, "sub")
        a.setToolTip(T("파일 수정일 · 일정 · 할 일 · 메일의 날짜와 개수로 계산한 요약입니다."))
        top.addWidget(a)
        top.addStretch(1)
        r = btn(T("새로고침"), icon="update")
        r.clicked.connect(self.refresh_all)
        top.addWidget(r)
        self.card_l.addLayout(top)
        body = QHBoxLayout()
        body.setSpacing(22)
        tv = QVBoxLayout()
        tv.setSpacing(5)
        for t in s["lines"]:
            tx = lab(t, 9, "ink", wrap=True)
            tx.setTextInteractionFlags(Qt.TextSelectableByMouse)
            tv.addWidget(tx)
        body.addLayout(tv, 1)
        g = QVBoxLayout()
        g.setSpacing(5)
        g.addWidget(lab(T("최근 12주 활동"), 8, "sub"))
        g.addWidget(WeekBars(s["weeks"]))
        done, total = s["todo"]
        g.addWidget(lab(T("할 일 {d} / {n} 끝냄", d=done, n=total) if total else T("연결된 할 일 없음"), 8, "sub"))
        g.addWidget(Bar(done / total if total else 0))
        v = self.view
        if self.where[0] == "view" and v["start"] and v["end"]:
            a, b, now = _ts(v["start"]), _ts(v["end"]), time.time()
            t = max(0.0, min(1.0, (now - a) / (b - a))) if b > a else 0.0
            left = (dt.date.fromisoformat(v["end"]) - dt.date.today()).days
            g.addWidget(lab(T("기간 {p}% 지남", p=round(t * 100)) + " · " + (f"D-{left}" if left > 0 else "D-day" if left == 0
                            else T("{n}일 지남", n=-left)), 8, "sub"))
            g.addWidget(Bar(t))
        w = QWidget()
        w.setLayout(g)
        g.setContentsMargins(0, 0, 0, 0)
        w.setFixedWidth(210 if self.width() > 1300 else 130)
        body.addWidget(w, 0, Qt.AlignTop)
        self.card_l.addLayout(body)
        if self.where[0] == "view":
            f = QGridLayout()
            f.setHorizontalSpacing(10)
            f.setVerticalSpacing(6)
            f.addWidget(lab(T("다음 할 일"), 8.5, "sub"), 0, 0)
            f.addWidget(lab(s["next"] or T("비어 있음"), 8.8, "ink" if s["next"] else "sub"), 0, 1)
            f.addWidget(lab(T("목표"), 8.5, "sub"), 0, 2)
            e = edit(T("비어 있음"), v["goal"])
            e.editingFinished.connect(lambda: self._meta(goal=e.text().strip()))
            f.addWidget(e, 0, 3)
            for c, (key, name) in enumerate((("start", "시작일"), ("end", "종료일"))):
                f.addWidget(lab(T(name), 8.5, "sub"), 1, c * 2)
                f.addWidget(self._date(v[key], lambda d, key=key: self._meta(**{key: d})), 1, c * 2 + 1)
            f.setColumnStretch(1, 1)
            f.setColumnStretch(3, 1)
            tv.addSpacing(5)
            tv.addLayout(f)
        tv.addStretch(1)

    def _date(self, cur, done) -> QWidget:
        """날짜 칸: 비어 있으면 '날짜 정하기', 있으면 날짜 + 지우기."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        if not cur:
            b = btn(T("날짜 정하기"), icon="calendar", flat=True)
            b.clicked.connect(lambda: done(dt.date.today().isoformat()))
            h.addWidget(b)
        else:
            k = pal()
            d = QDateEdit(QDate.fromString(cur, "yyyy-MM-dd"))
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd")
            d.setStyleSheet(f"QDateEdit {{ background:{field()}; color:{k['ink']}; border:1px solid {k['line']};"
                            " border-radius:7px; padding:2px 7px; font-size:8.8pt; min-height:20px; }"
                            "QDateEdit::drop-down { border:none; background:transparent; width:20px; }")
            d.setMinimumWidth(116)
            arrow(d)
            d.dateChanged.connect(lambda q: QTimer.singleShot(0, self, lambda: done(q.toString("yyyy-MM-dd"))))
            h.addWidget(d)
            x = btn("✕", flat=True, tip=T("지우기"))
            x.clicked.connect(lambda: done(""))
            h.addWidget(x)
        h.addStretch(1)
        return w

    def _meta(self, **kw):
        """저장한 뷰의 목표 · 기간은 바꾸면 바로 저장."""
        w = next((w for w in self.views if w["name"] == self.where[1]), None)
        if w is None or all(w[a] == b for a, b in kw.items()):
            return
        w.update(kw)
        self.view.update(kw)
        self._store()
        if "goal" not in kw:
            self.apply()

    def refresh_all(self):
        """폴더 · 캘린더 · 메일을 다시 읽는다. 다 읽으면 저절로 다시 그린다."""
        self.page.gcal.fetch()
        mail = self.page.sections.get("mail")
        if mail is not None:
            mail.box.fetch()
        store().load(force=True)
        self.reload()

    # 뷰 저장 ----------------------------------------------------------------
    def _store(self):
        self.st.setValue(VIEWS, json.dumps(self.views, ensure_ascii=False))

    def save_view(self, name: str) -> bool:
        name = name.strip()[:40]
        if not name:
            return False
        old = next((w for w in self.views if w["name"] == name), None)
        if old is not None and QMessageBox.question(self, T("새 뷰로 저장"), T("'{n}' 뷰가 이미 있습니다. 덮어쓸까요?", n=name)) \
                != QMessageBox.Yes:
            return False
        w = copy.deepcopy(self.view)
        w["name"] = name
        w["filters"] = [f for f in w["filters"] if matcher(f)]
        if self.only:                            # 출처 칩으로 좁혀 둔 것도 함께
            w["data"] = [self.only]
        if self.query.strip():
            w["filters"].append({"field": "any", "text": self.query.strip()})
        if old is not None:
            w.update({a: old[a] for a in ("goal", "start", "end")})
            self.views[self.views.index(old)] = w
        else:
            self.views.append(w)
        self._store()
        self.panel = ""
        self.go(("view", name))                  # 저장한 뷰로 바로 가서 진행 요약을 보여 준다
        return True

    def overwrite(self):
        w = next((w for w in self.views if w["name"] == self.where[1]), None)
        if w is not None:
            w.update({a: copy.deepcopy(self.view[a]) for a in SHAPE})
            self._store()
            self._side()
            self.apply()
            self._panel()

    def _view_menu(self, w) -> QMenu:
        m = QMenu(self)

        def rename():
            t, ok = QInputDialog.getText(self, T("이름 바꾸기"), T("뷰 이름"), text=w["name"])
            t = t.strip()[:40]
            if ok and t and all(x["name"] != t for x in self.views):
                if self.where == ("view", w["name"]):
                    self.where = ("view", t)
                w["name"] = t
                self._store()
                self._side()
                self.apply()

        def drop():
            if QMessageBox.question(self, T("뷰 지우기"), T("'{n}' 뷰를 지울까요? 안의 자료는 그대로 있습니다.", n=w["name"])) \
                    == QMessageBox.Yes:
                self.views.remove(w)
                self._store()
                self.go(("all", "")) if self.where == ("view", w["name"]) else self._side()
        m.addAction(T("이름 바꾸기"), rename)
        m.addAction(T("뷰 지우기"), drop)
        return m

    # 오른쪽: 속성 / 보기 편집 --------------------------------------------------
    def show_panel(self, name, sec=None):
        self.panel, self.saving = name, False
        if sec:
            self.open_sec = sec
        self._panel()

    def _panel(self):
        clear(self.right_l)
        self.right.setVisible(self.panel == "edit" or self.cur is not None)
        if self.panel == "edit":
            self._edit_panel()
        elif self.cur is not None:
            self._props(self.cur)

    def _edit_panel(self):
        v = self.view
        top = QHBoxLayout()
        top.addWidget(lab(T("보기 편집"), 11, "ink", True))
        top.addStretch(1)
        x = btn("✕", flat=True, tip=T("닫기"))
        x.clicked.connect(lambda: self.show_panel(""))
        top.addWidget(x)
        self.right_l.addLayout(top)
        sc, body = scroller()
        body.setSpacing(4)
        nf = sum(1 for f in v["filters"] if matcher(f)) + (v["period"][0] != "all")
        for key, ic, name, val, fill in (
                ("data", "brain", "데이터", T("전체") if len(v["data"]) == len(SRC) else " · ".join(T(SRC[s][0]) for s in v["data"]), self._p_data),
                ("layout", "table", "레이아웃", T(next(n for a, n, _i in LAYOUTS if a == v["layout"])), self._p_layout),
                ("cols", "eye", "속성 표시", T("{n}개", n=len(v["cols"])), self._p_cols),
                ("filter", "sliders", "필터", T("{n}개", n=nf) if nf else "", self._p_filter),
                ("sort", "down", "정렬", next((T(n) for f, d, n in SORTS if [f, d] == list(v["sort"])), T(dict(COLS)[v["sort"][0]])), self._p_sort),
                ("group", "layers", "묶기", T(dict(GROUPS)[v["group"]]) if v["group"] else "", self._p_group)):
            on = self.open_sec == key
            b = RowBtn(T(name), None, icon=ic, bold=on)
            h = QHBoxLayout(b)
            h.setContentsMargins(0, 0, 8, 0)
            h.addStretch(1)
            h.addWidget(lab(val, 8.3, "sub"))
            a = QLabel()
            a.setPixmap(icons.pixmap("chevron_d" if on else "chevron_r", pal()["sub"], 12))
            h.addWidget(a)
            b.clicked.connect(lambda _=False, key=key, on=on: self.show_panel("edit", "-" if on else key))
            body.addWidget(b)
            if on:
                w = QWidget()
                l = QVBoxLayout(w)
                l.setContentsMargins(0 if key == "layout" else 6, 4, 0, 10)
                l.setSpacing(6)
                fill(l)
                body.addWidget(w)
        body.addStretch(1)
        self.right_l.addWidget(sc, 1000)                 # 펼친 만큼만 차지하고, 넘치면 안에서 스크롤
        sc.widget().layout().activate()
        sc.setMaximumHeight(sc.widget().sizeHint().height() + 2)
        ln = QFrame()
        ln.setFixedHeight(1)
        ln.setStyleSheet(f"background:{pal()['line']}; border:none;")
        self.right_l.addWidget(ln)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        if self.saving:
            e = edit(T("뷰 이름"), "")
            e.setMaxLength(40)
            ok = btn(T("저장"), on=True, h=30)
            no = btn(T("취소"), flat=True, h=30)
            later = lambda: QTimer.singleShot(0, self, lambda: self.save_view(e.text()))      # noqa: E731
            e.returnPressed.connect(later)
            ok.clicked.connect(later)
            no.clicked.connect(lambda: self.show_panel("edit"))
            foot.addWidget(e, 1)
            foot.addWidget(ok)
            foot.addWidget(no)
            QTimer.singleShot(0, e, e.setFocus)
        else:
            changed = shape(v) != shape(self._base())
            b = btn(T("되돌리기") if self.where[0] == "view" else T("처음 모양으로"), flat=True, h=30)
            b.setEnabled(changed)
            b.clicked.connect(self._revert)
            foot.addWidget(b)
            foot.addStretch(1)
            s = btn(T("새 뷰로 저장"), h=30, tip=T("지금 필터 · 정렬을 이름을 붙여 저장하고, 진행 요약을 봅니다"))
            s.clicked.connect(self._ask_save)
            foot.addWidget(s)
        self.right_l.addLayout(foot)
        self.right_l.addStretch(1)

    def _ask_save(self):
        self.saving = True
        self._panel()

    def _revert(self):
        self.view = self._base()
        self.apply()
        self._panel()

    def _choices(self, l, items, cur, pick):
        """하나 고르기: 고른 것에 체크."""
        for val, name in items:
            b = RowBtn(name, None, on=val == cur, icon="check" if val == cur else "")
            b.clicked.connect(lambda _=False, val=val: pick(val))
            l.addWidget(b)

    def _checks(self, l, items, on, changed, height=None):
        """여러 개 고르기 (개수가 많아도 가벼운 목록). items: [(값, 이름, 개수)]"""
        k = pal()
        w = QListWidget()
        w.setStyleSheet(f"QListWidget {{ background:transparent; border:none; outline:0; font-size:8.8pt; color:{k['ink']}; }}"
                        f"QListWidget::item {{ height:26px; border-radius:6px; }} QListWidget::item:hover {{ background:{k['hover']}; }}"
                        "QListWidget::item:selected { background:transparent; }"
                        f"QListWidget::indicator {{ width:13px; height:13px; border-radius:4px; border:1px solid {k['line2']}; }}"
                        f"QListWidget::indicator:checked {{ background:{accent()}; border-color:{accent()}; }}")
        w.setSelectionMode(QAbstractItemView.NoSelection)
        w.setFocusPolicy(Qt.NoFocus)
        w.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for val, name, n in items:
            it = QListWidgetItem(name + (f"   {n:,}" if n is not None else ""))
            it.setData(Qt.UserRole, val)
            it.setFlags(Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked if val in on else Qt.Unchecked)
            w.addItem(it)

        def click(it):
            it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)
            changed([w.item(i).data(Qt.UserRole) for i in range(w.count()) if w.item(i).checkState() == Qt.Checked])
        w.itemClicked.connect(click)
        w.setFixedHeight(height or min(26 * len(items) + 6, 162))
        l.addWidget(w)
        return w

    def _p_data(self, l):
        c = Counter(r.src for r in self.recs)

        def ch(vals):
            self.view["data"] = vals or list(SRC)
            self.apply()
        self._checks(l, [(s, T(SRC[s][0]), c[s]) for s in SRC], self.view["data"], ch)

    def _p_layout(self, l):
        """그림 단추 한 줄: 표 · 목록 · 갤러리 · 보드 · 구체."""
        k = pal()
        h = QHBoxLayout()
        h.setSpacing(5)
        for key, name, ic in LAYOUTS:
            on = self.view["layout"] == key
            b = QToolButton()
            b.setObjectName("dbl")
            b.setText(T(name))
            b.setIcon(icons.icon(ic, k["ink"] if on else k["mut"], 16))
            b.setIconSize(QSize(16, 16))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setFixedHeight(50)
            b.setStyleSheet(f"QToolButton#dbl {{ background:{field()}; color:{k['ink'] if on else k['mut']}; border-radius:8px;"
                            f" border:{2 if on else 1}px solid {k['ink'] if on else k['line']}; padding:5px 0 3px 0;"
                            f" min-width:0; font-size:8pt; font-weight:{'bold' if on else 'normal'}; }}"
                            f"QToolButton#dbl:hover {{ border-color:{k['ink'] if on else k['line2']}; }}")
            b.clicked.connect(lambda _=False, key=key: QTimer.singleShot(0, self, lambda: self._set(layout=key)))
            h.addWidget(b, 1)
        l.addLayout(h)

    def _p_cols(self, l):
        def ch(vals):
            self.view["cols"] = ["title"] + vals
            self.apply()
        self._checks(l, [(c, T(n), None) for c, n in COLS if c != "title"], self.view["cols"], ch)

    def _p_sort(self, l):
        self._choices(l, [((f, d), T(n)) for f, d, n in SORTS], tuple(self.view["sort"]), lambda x: self._set(sort=list(x)))

    def _p_group(self, l):
        self._choices(l, [(g, T(n)) for g, n in GROUPS], self.view["group"], lambda x: self._set(group=x))

    def _p_filter(self, l):
        v = self.view
        l.addWidget(self._period(v["period"], T("기간"), lambda p: self._set(period=p)))
        for i, f in enumerate(v["filters"]):
            l.addWidget(self._filter_card(i, f))
        b = btn(T("필터 추가"), icon="plus", flat=True)
        m = QMenu(b)
        for key, (name, _k) in FIELDS.items():
            m.addAction(T(name), lambda key=key: QTimer.singleShot(0, self, lambda: self._add_filter(key)))
        b.setMenu(m)
        l.addWidget(b, 0, Qt.AlignLeft)

    def _add_filter(self, key):
        self.view["filters"].append({"field": key, "period": ["7", "", ""]} if FIELDS[key][1] == "date" else {"field": key})
        self.apply()
        self._panel()

    def _combo(self, items, cur, pick) -> QComboBox:
        k = pal()
        c = QComboBox()
        for val, name in items:
            c.addItem(name, val)
        c.setCurrentIndex(max(0, c.findData(cur)))
        c.setStyleSheet(f"QComboBox {{ background:{field()}; color:{k['ink']}; border:1px solid {k['line']}; border-radius:8px;"
                        " padding:3px 9px; font-size:8.8pt; min-height:20px; }"
                        "QComboBox::drop-down { border:none; background:transparent; width:20px; }")
        c.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        c.setMinimumWidth(90)
        arrow(c)
        c.activated.connect(lambda i: QTimer.singleShot(0, self, lambda: pick(c.itemData(i)) if _alive(c) else None))
        return c

    def _period(self, p, title, done) -> QWidget:
        w = QWidget()
        g = QVBoxLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(5)
        h = QHBoxLayout()
        if title:
            h.addWidget(lab(title, 8.8, "ink", True))
        today = dt.date.today()
        h.addWidget(self._combo([(a, T(b)) for a, b in PERIODS], p[0], lambda x: done(
            [x, p[1] or (today - dt.timedelta(days=30)).isoformat(), p[2] or today.isoformat()] if x == "range" else [x, "", ""])), 1)
        g.addLayout(h)
        if p[0] == "range":
            for i, name in ((1, "부터"), (2, "까지")):
                r = QHBoxLayout()
                r.addWidget(self._date(p[i], lambda d, i=i: done([p[0], d if i == 1 else p[1], d if i == 2 else p[2]])), 1)
                r.addWidget(lab(T(name), 8.5, "sub"))
                g.addLayout(r)
        return w

    def _filter_card(self, i, f) -> QFrame:
        k = pal()
        card = QFrame(objectName="dbf")
        card.setStyleSheet(f"QFrame#dbf {{ border:1px solid {k['line']}; border-radius:10px; background:transparent; }}")
        g = QVBoxLayout(card)
        g.setContentsMargins(9, 8, 9, 8)
        g.setSpacing(6)
        h = QHBoxLayout()
        h.setSpacing(4)

        def swap(key):                                   # 분류값(출처 · 제목 · 날짜 …) 바꾸기
            self.view["filters"][i] = {"field": key, "period": ["7", "", ""]} if FIELDS[key][1] == "date" else {"field": key}
            self.apply()
            self._panel()
        h.addWidget(self._combo([(a, T(n)) for a, (n, _k) in FIELDS.items()], f["field"], swap), 1)
        x = btn("✕", flat=True, tip=T("이 필터 빼기"))
        x.clicked.connect(lambda: self._drop(i))
        h.addWidget(x)
        g.addLayout(h)
        fld, kind = f["field"], FIELDS[f["field"]][1]
        if kind == "date":
            def done(p):
                f["period"] = p
                self.apply()
                self._panel()
            g.addWidget(self._period(f.get("period") or ["all", "", ""], "", done))
        elif kind == "text":
            e = edit(T("들어 있는 글"), f.get("text", ""))
            e.textChanged.connect(lambda t: (f.__setitem__("text", t), self._typing.start()))
            g.addWidget(e)
        else:
            c = Counter(x for r in self.recs for x in r.values(fld))
            on = set(f.get("values") or ())
            for x in on:
                c.setdefault(x, 0)
            items = [(x, label_of(fld, x), n) for x, n in sorted(c.items(), key=lambda t: (t[0] not in on, -t[1], t[0]))]
            g.addWidget(lab(T("이 값 중 하나"), 8, "sub"))
            q = edit(T("값 찾기")) if len(items) > 8 else None
            if q is not None:
                g.addWidget(q)

            def ch(vals):
                f["values"] = vals
                self.apply()
            w = self._checks(g, items, on, ch)
            if q is not None:
                q.textChanged.connect(lambda t: [w.item(j).setHidden(t.strip().lower() not in w.item(j).text().lower())
                                                 for j in range(w.count())])
        return card

    # 고른 항목 ---------------------------------------------------------------
    def _picked(self):
        rs = self._selected()
        self._pick(rs[-1] if rs else None)

    def _pick(self, r):
        self.cur = r if isinstance(r, Rec) else None
        if self.globe is not None and self.globe.isVisible():
            self.globe.select(self.cur.key if self.cur else None)
        if self.cur is not None:
            self.panel = ""
        self._panel()

    def _unpick(self):
        for w in [self.table, self.gallery] + (self.board.lists if self.board is not None else []):
            if w is not None:
                w.clearSelection()
        self._pick(None)

    def _selected(self, view=None) -> list[Rec]:
        view = view or (self.gallery if self.view["layout"] == "gallery" else self.table)
        if view is not self.table:
            return [i.data(Qt.UserRole) for i in view.selectionModel().selectedIndexes()]
        return [r for r in (self.model.rows[i.row()] for i in self.table.selectionModel().selectedRows()) if isinstance(r, Rec)]

    def _props(self, r: Rec):
        top = QHBoxLayout()
        top.addWidget(lab(T(SRC[r.src][0]), 8.3, "mut", True))
        top.addStretch(1)
        x = btn("✕", flat=True, tip=T("닫기"))
        x.clicked.connect(self._unpick)
        top.addWidget(x)
        self.right_l.addLayout(top)
        t = lab(r.title, 12, "ink", True, True)
        t.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.right_l.addWidget(t)
        acts = QHBoxLayout()
        acts.setSpacing(6)
        if r.src != "todo":
            b = btn(T("열기"), on=True, icon="external")
            b.clicked.connect(lambda: self._open(r))
            acts.addWidget(b)
        if r.src == "file":
            b = btn(T("폴더에서 보기"), icon="folder")
            b.clicked.connect(lambda: reveal(r.path))
            acts.addWidget(b)
        acts.addStretch(1)
        self.right_l.addLayout(acts)
        sc, body = scroller()
        body.setSpacing(0)
        g = QGridLayout()
        g.setVerticalSpacing(11)
        g.setHorizontalSpacing(10)
        g.setColumnStretch(1, 1)
        rows = [(T("날짜") if r.src != "file" else T("수정일"), r.day())]
        if r.src == "file":
            rows += [(T("파일 종류"), type_label(r.ftype)), (T("크기"), human_size(r.size)), (T("폴더"), r.folder)]
        else:
            rows += [(T("보낸 사람") if r.src == "mail" else T("요약"), r.summary)]
        for i, (a, b) in enumerate(rows):
            g.addWidget(lab(a, 8.5, "sub"), i, 0, Qt.AlignTop)
            g.addWidget(lab(b or T("비어 있음"), 8.8, "ink" if b else "sub", wrap=True), i, 1)
        i = len(rows)
        g.addWidget(lab(T("프로젝트"), 8.5, "sub"), i, 0)
        if r.src == "file":                             # 파일은 들어 있는 폴더가 곧 프로젝트
            g.addWidget(lab(r.proj, 8.8), i, 1)
        else:
            g.addWidget(self._combo([("", T("프로젝트 없음"))] + [(p, p) for p in sorted(self.projects, key=fs.nat_key)], r.proj,
                                    lambda p: self.set_project([r], p)), i, 1)
        g.addWidget(lab(T("태그"), 8.5, "sub"), i + 1, 0, Qt.AlignTop)
        tv = QVBoxLayout()
        tv.setSpacing(5)
        own = _jget(self.st, TAGS_KEY, {}).get(r.key, [])
        for t in r.tags:
            mine = t in own
            b = btn(t + ("   ✕" if mine else ""), tip=T("눌러서 이 태그 빼기") if mine else T("라이브러리에서 붙인 상태"))
            if mine:
                b.clicked.connect(lambda _=False, t=t: self.set_tag([r], t, False))
            tv.addWidget(b)
        e = edit(T("+ 추가 후 Enter"))
        e.setMaxLength(24)
        e.returnPressed.connect(lambda: QTimer.singleShot(0, self, lambda: self.set_tag([r], e.text(), True)))
        tv.addWidget(e)
        g.addLayout(tv, i + 1, 1)
        body.addLayout(g)
        body.addStretch(1)
        self.right_l.addWidget(sc, 1)

    def set_tag(self, recs, tag, on):
        tag = tag.strip()
        if not tag:
            return
        allt = _jget(self.st, TAGS_KEY, {})
        for r in recs:
            a = [t for t in allt.get(r.key, []) if t != tag] + ([tag] if on else [])
            if a:
                allt[r.key] = a
            else:
                allt.pop(r.key, None)
        self.st.setValue(TAGS_KEY, json.dumps(allt, ensure_ascii=False))
        self.reload()

    def set_project(self, recs, p):
        m = _jget(self.st, PROJ_KEY, {})
        for r in recs:
            if r.src != "file":
                m[r.key] = p
        self.st.setValue(PROJ_KEY, json.dumps(m, ensure_ascii=False))
        self.reload()

    def _open(self, r):
        if not isinstance(r, Rec):
            return
        if r.src == "file":
            self.page.win.open_path(r.path)
        elif r.src == "event":
            from .gcal import WEB_URL
            d = dt.date.fromisoformat(r.ref.day)
            QDesktopServices.openUrl(QUrl(f"{WEB_URL}/day/{d.year}/{d.month}/{d.day}"))
        elif r.src == "mail":
            QDesktopServices.openUrl(QUrl(self.page.sections["mail"].box.webmail))

    def _menu(self, pos, view=None):
        view = view or self.table
        rs = self._selected(view)
        if not rs:
            return
        m = QMenu(self)
        if len(rs) == 1 and rs[0].src != "todo":
            m.addAction(T("열기"), lambda: self._open(rs[0]))
            if rs[0].src == "file":
                m.addAction(T("폴더에서 보기"), lambda: reveal(rs[0].path))
                m.addAction(T("경로 복사"), lambda: QGuiApplication.clipboard().setText(rs[0].path))
            m.addSeparator()

        def ask():
            t, ok = QInputDialog.getText(self, T("태그 넣기"), T("{n}개 항목에 넣을 태그", n=len(rs)))
            if ok:
                self.set_tag(rs, t[:24], True)
        m.addAction(T("태그 넣기…"), ask)
        if any(r.src != "file" for r in rs) and self.projects:
            sub = m.addMenu(T("프로젝트 정하기"))
            for p in [""] + sorted(self.projects, key=fs.nat_key):
                sub.addAction(p or T("프로젝트 없음"), lambda p=p: self.set_project(rs, p))
        m.exec(view.viewport().mapToGlobal(pos))


def _alive(w) -> bool:
    try:
        w.objectName()
        return True
    except RuntimeError:
        return False
