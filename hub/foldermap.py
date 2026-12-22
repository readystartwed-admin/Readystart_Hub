"""대시보드 가운데 '업무 폴더 길잡이': 내 PC 의 업무 폴더를 한눈에 보고 빨리 찾는 탐색기.

보기 3가지 (오른쪽 위 전환)
- 지도: 분류(등록 폴더 바로 아래 폴더)마다 색 하나로 된 무리. 가운데 길잡이에서 분류로, 분류에서 하위 폴더 · 파일로 선이 이어진다.
- 계층: 길잡이 → 분류 → 하위 폴더 카드 나무. 카드를 누르면 펼치고 접는다 (+N = 들어 있는 파일 수).
- 목록: 이름 · 분류 · 수정한 날짜 · 크기 표.
공통: 이름 · 경로 · 본문(.md · .txt) 검색, 확대 · 축소 · 끌어서 이동, 노드를 누르면 오른쪽 미리보기(경로 · 열기 · 내용),
두 번 누르면 바로 열기. 왼쪽 위 분류 목록을 누르면 그 분류를 숨기거나 다시 보인다.
등록 폴더 · '길잡이 문서 만들기'(마크다운으로 저장) · 크게 보기는 ⋯ 메뉴에 있다.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QEvent, QLineF, QObject, QPointF, QRectF, QSettings, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient, QTextOption, QBrush, QLinearGradient)
from PySide6.QtWidgets import (QApplication, QSizePolicy, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget, QTextBrowser,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from app.ui import icons

from . import folderscan as fs
from . import docpreview
from .dashlang import T
from .watchdog import proc_mem_mb  # noqa: E402
from . import brain_gl  # noqa: E402 (세컨드 브레인 그래픽카드 그리기)
from PySide6.QtGui import QImage as _QImage, QStaticText, QTransform  # noqa: E402 (세컨드 브레인 그리기 최적화)

CHIPS_KEY = "dashboard/brain_chips"        # 위쪽 분류 줄: "1" 펼침 / "0" 접음
HIDDEN_KEY = "dashboard/brain_hidden"      # 분류 필터에서 숨긴 분류 이름들
ROOTS_KEY = "dashboard/folder_roots"
EXCLUDE_KEY = "dashboard/folder_exclude"     # 분류 설정에서 끈 분류

# 대시보드와 같은 바탕 (다크: 화면 바탕 #1d1d1d = widgets.pal 의 stage / 라이트: 흰 카드) — 세컨드 브레인만 다른 색으로 떠 보이지 않게.
# 분류 색은 다크에서 밝은 색, 라이트에서 진한 색 (글자 대비를 위해)
DARK_C = {
    "bg1": "#1d1d1d", "bg2": "#1d1d1d", "panel": "#262626", "panel2": "#2e2e2e", "line": "#333333",
    "line2": "#404040", "ink": "#f2f2f2", "mut": "#a8a8a8", "sub": "#767676", "acc": "#6f9cf0",
    "hover": "#2e2e2e", "sel": "#343a46", "halo": "#ffffff", "shadow": "#000000", "tagbg": "#1d1d1d",
    "root_fill": "#bcd3ff", "root_ring": "#eef4ff", "root_star": "#1d3f7a", "on_acc": "#06101f", "grid": "#ffffff",
}
LIGHT_C = {
    "bg1": "#ffffff", "bg2": "#ffffff", "panel": "#ffffff", "panel2": "#f5f5f5", "line": "#e6e6e6",
    "line2": "#d2d2d2", "ink": "#161616", "mut": "#525252", "sub": "#808080", "acc": "#2b5ea7",
    "hover": "#f0f0f0", "sel": "#e1e8f5", "halo": "#161616", "shadow": "#ffffff", "tagbg": "#ffffff",
    "root_fill": "#2b5ea7", "root_ring": "#ffffff", "root_star": "#ffffff", "on_acc": "#ffffff", "grid": "#2a2a2a",
}
C = dict(DARK_C)
# 라이트 모드의 분류 색: 같은 순서의 진한 색
LIGHT_PALETTE = ["#1f6fd1", "#d0701a", "#13906a", "#d23f50", "#6a4ed6", "#a88508",
                 "#138aa3", "#c2418c", "#4a9120", "#cc5a26", "#3f56c6", "#8b4ec6"]
_LIGHT_OF = dict(zip(fs.PALETTE, LIGHT_PALETTE))


def set_palette(dark: bool):
    C.clear()
    C.update(DARK_C if dark else LIGHT_C)


def tone(col: str) -> str:
    """분류 색을 지금 모드에 맞게 (라이트 모드면 진한 색)."""
    if C is not None and C.get("bg1") == DARK_C["bg1"]:
        return col
    lc = _LIGHT_OF.get(col)
    if lc is None:                        # 13번째 이후 분류 색: 라이트 모드용으로 같은 색상을 진하게
        q = QColor(col)
        h, sat, _l, _a = q.getHslF()
        q.setHslF(max(h, 0.0), min(1.0, sat * 1.05), 0.40)
        lc = _LIGHT_OF[col] = q.name()
    return lc


def star(col: str) -> str:
    """지구본의 별 색: 다크 모드에서는 분류 색을 흰빛에 가깝게 (밤하늘처럼), 라이트 모드는 진한 색 그대로."""
    q = QColor(tone(col))
    if C["bg1"] != DARK_C["bg1"]:
        return q.name()
    k = 0.42
    return QColor.fromRgbF(*(v + (1 - v) * k for v in (q.redF(), q.greenF(), q.blueF()))).name()


MONO = "Consolas" if sys.platform.startswith("win") else ("Menlo" if sys.platform == "darwin" else "DejaVu Sans Mono")


def qc(hexs: str, a: int = 255) -> QColor:
    c = QColor(hexs)
    c.setAlpha(a)
    return c


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024
    return ""


def ago(t: float) -> str:
    if not t:
        return "-"
    d = time.time() - t
    if d < 3600:
        return T("{n}분 전", n=max(1, int(d // 60)))
    if d < 86400:
        return T("{n}시간 전", n=int(d // 3600))
    if d < 86400 * 30:
        return T("{n}일 전", n=int(d // 86400))
    return time.strftime("%Y-%m-%d", time.localtime(t))


def reveal(path: str):
    """파일 탐색기에서 보기: 폴더는 그 폴더 안을 열고, 파일은 들어 있는 폴더를 그 파일을 고른 채로 연다."""
    try:
        if os.path.isdir(path):
            if sys.platform.startswith("win"):
                os.startfile(os.path.normpath(path))
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
            return
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path) or path])
    except OSError:
        pass


try:                               # 3D 도면 라이브러리(ezdxf)가 이미 쓰는 것. 없으면 파이썬으로 찾는다
    import numpy as np
except ImportError:
    np = None

import weakref  # noqa: E402
_LIVE_MAPS: "weakref.WeakSet" = weakref.WeakSet()     # 살아 있는 지도 (진단 기록용)


# 데이터 (대시보드 · 크게 보기 창이 같이 쓴다) ---------------------------------------
class Store(QObject):
    loaded = Signal(object)        # FolderData
    progress = Signal(int)         # 지금까지 센 파일 수
    started = Signal()

    def __init__(self):
        super().__init__()
        self.data: fs.FolderData | None = None
        self.busy = False
        self.settings = QSettings("WorkManager", "NexusHub")

    def roots(self) -> list[str]:
        v = self.settings.value(ROOTS_KEY)
        if v is None:
            return fs.default_roots()
        if isinstance(v, str):
            v = [v] if v else []
        return [r for r in v if os.path.isdir(r)]

    def set_roots(self, roots: list[str]):
        self.settings.setValue(ROOTS_KEY, list(roots))
        self.load(force=True)

    def excluded(self) -> set[str]:
        v = self.settings.value(EXCLUDE_KEY) or []
        if isinstance(v, str):
            v = [v] if v else []
        return set(v)

    def configure(self, roots: list[str], excluded: set[str]):
        self.settings.setValue(ROOTS_KEY, list(roots))
        self.settings.setValue(EXCLUDE_KEY, sorted(excluded))
        self.load(force=True)

    def load(self, force=False):
        if self.busy or (self.data is not None and not force):
            return
        self.busy = True
        self.started.emit()
        roots = self.roots()
        excl = self.excluded()

        def work():
            try:
                d = fs.scan(roots, progress=self.progress.emit, exclude=excl)
            except Exception:              # 폴더를 못 읽어도 화면은 비워서라도 보여 준다
                d = fs.scan([])
            self.data = d
            self.busy = False
            self.loaded.emit(d)

        threading.Thread(target=work, daemon=True).start()


STORE: Store | None = None


def store() -> Store:
    global STORE
    if STORE is None:
        STORE = Store()
    return STORE


# 지도 · 계층 공통: 확대 · 축소 · 끌어서 이동 ----------------------------------------
class Canvas(QWidget):
    picked = Signal(int)           # 노드를 누름
    opened = Signal(int)           # 두 번 누름
    view_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.data: fs.FolderData | None = None
        self.cx = self.cy = 0.0
        self.scale = 1.0
        self.inset = 0.0          # 오른쪽 미리보기가 가리는 너비 (가운데를 그만큼 왼쪽으로)
        self.sel: int | None = None
        self.hover: int | None = None
        self.hidden: set[int] = set()      # 숨긴 분류
        self.matches: set[int] = set()     # 검색에 맞는 노드
        self._drag = None
        self._moved = False
        self._anim = QVariantAnimation(self, duration=420, easingCurve=QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._anim_step)
        self._from = self._to = (0.0, 0.0, 1.0)
        # 가운데 지키기: 대시보드가 창보다 커서 판 일부가 가려지거나, 끌다가 가운데(길잡이)가 화면 밖으로
        # 나가면 보이는 곳 가운데로 다시 데려온다.
        self._user_moved = False   # 사용자가 끌기 · 휠로 직접 옮겼는지 (아니면 보이는 칸이 바뀔 때 다시 맞춤)
        self._last_view = QRectF()
        self._roam = False         # 노드를 골라 그쪽으로 이동함 → 길잡이가 밖에 있어도 둔다
        self._fit_scale = 1.0      # 전체 맞춤 배율 (이보다 많이 확대했으면 길잡이가 밖에 있어도 둔다)
        self._keep = QTimer(self, interval=500, timeout=self._keep_in_view)
        self._keep.start()

    # 좌표 -----------------------------------------------------------------
    def to_screen(self, x, y) -> QPointF:
        return QPointF((x - self.cx) * self.scale + self.mid(), (y - self.cy) * self.scale + self.height() / 2)

    def mid(self) -> float:
        return (self.width() - self.inset) / 2

    def to_world(self, p: QPointF) -> tuple[float, float]:
        return ((p.x() - self.mid()) / self.scale + self.cx, (p.y() - self.height() / 2) / self.scale + self.cy)

    def bounds(self) -> QRectF:
        return QRectF(-100, -100, 200, 200)

    def view_rect(self) -> QRectF:
        """판에서 실제로 보이는 부분 (스크롤로 잘린 곳 · 오른쪽 미리보기 자리는 뺀다)."""
        r = QRectF(self.visibleRegion().boundingRect())
        if r.width() < 10 or r.height() < 10:
            r = QRectF(self.rect())
        r.setRight(min(r.right(), self.width() - self.inset))
        if r.width() < 10:
            r.setWidth(10)
        return r

    def anchor(self) -> tuple[float, float]:
        """화면에서 꼭 보여야 하는 가운데 점 (세계 좌표)."""
        b = self.bounds()
        return b.center().x(), b.center().y()

    def fit(self, animate=True):
        b = self.bounds()
        if b.isEmpty() or self.width() < 10:
            return
        v = self.view_rect()
        s = min((v.width() - 60) / b.width(), (v.height() - 60) / b.height())
        s = max(0.05, min(s, 2.5))
        self._user_moved = self._roam = False
        self._fit_scale = s
        self.fly(b.center().x(), b.center().y(), s, animate)

    def _keep_in_view(self):
        if not self.data or not self.isVisible() or self._drag is not None \
                or self._anim.state() == QVariantAnimation.Running:
            return
        v = self.view_rect()
        changed = (abs(v.width() - self._last_view.width()) > 2 or abs(v.height() - self._last_view.height()) > 2
                   or abs(v.top() - self._last_view.top()) > 2 or abs(v.left() - self._last_view.left()) > 2)
        self._last_view = v
        if changed and not self._user_moved:
            self.fit()                                  # 창 크기 · 스크롤이 바뀜 → 보이는 칸에 다시 맞춤
            return
        ax, ay = self.anchor()
        if not self._roam and self.scale <= self._fit_scale * 1.6:
            lost = not v.adjusted(24, 24, -24, -24).contains(self.to_screen(ax, ay))
        else:                                           # 크게 확대해 둘러보는 중: 지도가 통째로 사라졌을 때만
            b = self.bounds()
            sb = QRectF(self.to_screen(b.left(), b.top()), self.to_screen(b.right(), b.bottom()))
            lost = not sb.intersects(v)
        if lost:
            self.fly(ax, ay)                            # 가운데(길잡이)를 크기는 그대로 두고 보이는 칸 가운데로

    def fly(self, x, y, s=None, animate=True):
        """세계 좌표 (x, y) 를 보이는 칸 가운데에 오게 옮긴다."""
        s = self.scale if s is None else s
        vc = self.view_rect().center()
        x -= (vc.x() - self.mid()) / s
        y -= (vc.y() - self.height() / 2) / s
        if not animate:
            self.cx, self.cy, self.scale = x, y, s
            self.update()
            self.view_changed.emit()
            return
        self._from, self._to = (self.cx, self.cy, self.scale), (x, y, s)
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _anim_step(self, t):
        t = float(t)
        a, b = self._from, self._to
        self.cx = a[0] + (b[0] - a[0]) * t
        self.cy = a[1] + (b[1] - a[1]) * t
        self.scale = a[2] * (b[2] / a[2]) ** t      # 확대는 비율로 보간해야 자연스럽다
        self.update()
        self.view_changed.emit()

    ZOOM_MAX = 12.0

    def zoom(self, f, at: QPointF | None = None):
        at = at or self.view_rect().center()
        wx, wy = self.to_world(at)
        self.scale = max(0.05, min(self.scale * f, self.ZOOM_MAX))
        self.cx = wx - (at.x() - self.mid()) / self.scale
        self.cy = wy - (at.y() - self.height() / 2) / self.scale
        self.update()
        self.view_changed.emit()

    # 마우스 ---------------------------------------------------------------
    def hit(self, pos: QPointF) -> int | None:
        return None

    def wheelEvent(self, e):
        self._anim.stop()
        self._user_moved = True
        self._wheel_t = time.perf_counter()
        self.zoom(1.0015 ** e.angleDelta().y(), e.position())

    def mousePressEvent(self, e):
        if e.button() in (Qt.LeftButton, Qt.MiddleButton):
            self._anim.stop()
            self._drag = (e.position(), self.cx, self.cy)
            self._moved = False

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            p0, cx, cy = self._drag
            d = e.position() - p0
            if abs(d.x()) + abs(d.y()) > 3:
                self._moved = True
            if self._moved:
                self._user_moved = True
                self.cx = cx - d.x() / self.scale
                self.cy = cy - d.y() / self.scale
                self.setCursor(Qt.ClosedHandCursor)
                self.update()
                self.view_changed.emit()
            return
        h = self.hit(e.position())
        if h != self.hover:
            self.hover = h
            self.setCursor(Qt.PointingHandCursor if h is not None else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        moved = self._moved
        self._drag = None
        self._moved = False
        self.setCursor(Qt.PointingHandCursor if self.hover is not None else Qt.ArrowCursor)
        if not moved and e.button() == Qt.LeftButton:
            h = self.hit(e.position())
            if h is not None:
                self.picked.emit(h)

    def mouseDoubleClickEvent(self, e):
        h = self.hit(e.position())
        if h is not None:
            self.opened.emit(h)

    def leaveEvent(self, e):
        if self.hover is not None:
            self.hover = None
            self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom(1.25)
        elif e.key() == Qt.Key_Minus:
            self.zoom(0.8)
        elif e.key() == Qt.Key_0:
            self.fit()
        else:
            super().keyPressEvent(e)

    # 공통 그리기 ----------------------------------------------------------
    def paint_bg(self, p: QPainter, dots=False):
        r = QRectF(self.rect())
        g = QRadialGradient(r.center(), max(r.width(), r.height()) * 0.75)
        g.setColorAt(0, QColor(C["bg1"]))
        g.setColorAt(1, QColor(C["bg2"]))
        p.fillRect(r, g)
        if dots:                                       # 계층 보기: 모눈 점
            step = 26 * self.scale
            while step < 14:
                step *= 2
            ox = (self.mid() - self.cx * self.scale) % step
            oy = (self.height() / 2 - self.cy * self.scale) % step
            pts = QPolygonF()
            y = oy
            while y < r.height():
                x = ox
                while x < r.width():
                    pts.append(QPointF(x, y))
                    x += step
                y += step
            p.setPen(QPen(qc(C["grid"], 22), 1.4))
            p.drawPoints(pts)

    def label(self, p: QPainter, pt: QPointF, txt: str, col=None, bold=False, size=8.5, center=False, bg=False):
        f = QFont(self.font())
        f.setPointSizeF(size)
        f.setBold(bold)
        p.setFont(f)
        fm = QFontMetricsF(f)
        txt = fm.elidedText(txt, Qt.ElideMiddle, 220)
        w = fm.horizontalAdvance(txt)
        x = pt.x() - w / 2 if center else pt.x()
        y = pt.y() + fm.ascent() / 2 - 1
        if bg:
            path = QPainterPath()
            path.addRoundedRect(QRectF(x - 5, pt.y() - fm.height() / 2 - 2, w + 10, fm.height() + 4), 6, 6)
            p.fillPath(path, qc(C["tagbg"], 215))
        p.setPen(qc(C["shadow"], 160))
        p.drawText(QPointF(x + 0.8, y + 0.8), txt)
        p.setPen(QColor(col or C["ink"]))
        p.drawText(QPointF(x, y), txt)

    def visible_cat(self, cat: int) -> bool:
        return cat < 0 or cat not in self.hidden


# 지도 보기 ---------------------------------------------------------------------
_HANDS: dict = {}


def _eye_off(p, c):              # 숨김: 눈 + 빗금 (공용 icons.py 는 건드리지 않고 여기서 등록)
    icons._ICONS["eye"](p, c)
    p.drawLine(QPointF(4, 20), QPointF(20, 4))


icons._ICONS.setdefault("eye_off", _eye_off)


# 손 그림 (사용자가 준 그림을 따라 그린 것, 그림 좌표 그대로). 첫 점 뒤로 곡선 (조절점 2개 + 끝점) 이 이어진다
_HAND = {
    "open": ((160, 218),
             (157, 192, 142, 184, 133, 170), (124, 157, 117, 151, 109, 144), (96, 130, 112, 119, 124, 129),        # 엄지
             (135, 138, 143, 150, 155, 157), (158, 140, 149, 100, 142, 66), (137, 47, 159, 44, 163, 62),           # 검지
             (169, 84, 174, 104, 179, 121), (181, 100, 181, 74, 181, 50), (182, 32, 204, 32, 205, 50),             # 중지
             (206, 74, 206, 98, 207, 121), (212, 100, 215, 78, 219, 58), (224, 41, 245, 46, 241, 65),              # 약지
             (238, 88, 234, 110, 231, 130), (238, 116, 244, 102, 250, 88), (258, 73, 276, 81, 270, 99),            # 새끼
             (262, 122, 254, 142, 252, 162), (250, 188, 238, 194, 236, 218)),
    "closed": ((488, 206),
               (484, 188, 463, 178, 456, 152), (449, 126, 452, 128, 474, 106), (474, 100, 474, 94, 474, 88),
               (476, 71, 500, 71, 501, 86), (502, 66, 529, 65, 530, 85), (532, 69, 557, 69, 558, 92),
               (562, 85, 582, 87, 582, 104), (582, 124, 584, 142, 580, 160), (576, 180, 568, 186, 568, 206)),
    "pick": ((488, 206),
             (484, 188, 463, 178, 456, 152), (449, 126, 452, 128, 474, 106), (474, 84, 474, 62, 474, 40),
             (476, 22, 500, 22, 501, 40), (501, 56, 501, 70, 501, 90), (503, 74, 529, 74, 530, 92),
             (532, 77, 557, 77, 558, 98), (562, 90, 582, 92, 582, 108), (582, 126, 584, 142, 580, 160),
             (576, 180, 568, 186, 568, 206)),
}
_HAND_LINES = {"open": (), "closed": ((501, 86, 501, 107), (530, 85, 530, 108), (558, 92, 558, 113), (474, 106, 471, 145)),
               "pick": ((501, 88, 501, 112), (530, 92, 530, 112), (558, 98, 558, 116), (474, 106, 471, 145))}
_HAND_CUFF = {"open": (155, 219, 86, 25), "closed": (482, 207, 91, 24), "pick": (482, 207, 91, 24)}
_HAND_HOT = {"open": (196, 165), "closed": (522, 140), "pick": (487, 28)}         # 누르는 자리 (손바닥 · 검지 끝)


def hand_cursor(kind: str, dpr: float) -> QCursor:
    """지구본 위의 손: "open" 다섯 손가락을 편 손 · "closed" 움켜쥔 손 · "pick" 검지로 가리키는 손.
    다크 모드는 흰색, 라이트 모드는 검정 (반대색 테두리로 별 위에서도 보이게)."""
    dark = C["bg1"] == DARK_C["bg1"]
    key = (kind, round(dpr, 2), dark)
    if key in _HANDS:
        return _HANDS[key]
    size, k = 36, 0.155
    first, *curves = _HAND[kind]
    hand = QPainterPath(QPointF(*first))
    for c in curves:
        hand.cubicTo(*c)
    hand.closeSubpath()
    cuff = QPainterPath()
    cuff.addRoundedRect(QRectF(*_HAND_CUFF[kind]), 6, 6)
    box = hand.boundingRect().united(cuff.boundingRect())
    ox, oy = size / 2 - box.center().x() * k, size / 2 - box.center().y() * k
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(ox, oy)
    p.scale(k, k)
    fill, line, halo = ("#ffffff", "#22303c", QColor(255, 255, 255, 70)) if dark else ("#17191c", "#ffffff", QColor(0, 0, 0, 80))
    p.setPen(QPen(halo, 13.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))        # 바깥 옅은 테: 바탕과 같은 색 윤곽선이 묻히지 않게
    p.drawPath(hand)
    p.drawPath(cuff)
    p.setPen(QPen(QColor(line), 7.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(fill))
    p.drawPath(hand)
    for x1, y1, x2, y2 in _HAND_LINES[kind]:
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    p.drawPath(cuff)
    p.end()
    hx, hy = _HAND_HOT[kind]
    _HANDS[key] = QCursor(pm, round(hx * k + ox), round(hy * k + oy))
    return _HANDS[key]


class MapCanvas(Canvas):
    """지도 보기. 3D 공 모양 무리를 천천히 360도 돌린다 (구체 안을 왼쪽 버튼으로 잡아 끌면 직접 돌리기,
    오른쪽 · 휠 버튼도 같음. 구체 밖이나 Shift + 왼쪽 버튼으로 끌면 옮기기)."""
    SPIN = 0.003            # 속도 1.0 일 때 자동 회전 (50ms 마다 라디안, 한 바퀴 약 105초)
    SPEED_MIN, SPEED_MAX = 0.1, 2.0     # 속도 막대 범위 (2.0 = v2.9.1 의 처음 속도)
    FILE_NAMES_ZOOM = 3.2               # 이만큼 확대하면 파일 이름까지 보임
    ZOOM_MAX = 40.0                     # 마우스 휠 최대 확대 (예전 12배, 사용자 2026-12-18 더 크게)
    SPIN_ZOOM = 12.0                    # 예전 최대 확대(12배)까지 확대하면 자동 회전을 잠시 멈춤 (사용자 2026-12-18)
    REST_MS = 250                       # 쉬는 동안 다시 돌아도 되는지 보는 간격
    LABELS = True                       # 분류 이름표 (홈 배너의 지구본은 끈다)
    BEAT_MIN, BEAT_MAX, BEAT_SEC = 0.2, 2.0, 2.0   # 박동 속도 범위, 1.0 배일 때 한 번 뛰는 데 걸리는 초

    def __init__(self, parent=None):
        super().__init__(parent)
        _LIVE_MAPS.add(self)
        self._cache = None        # 분류별 선 · 점 (회전 · 숨김 · 검색이 바뀌면 다시 만든다)
        self._pulse = 0.0
        self._timer = QTimer(self, interval=50, timeout=self._tick)
        self.yaw, self.pitch = 0.0, 0.5
        st = QSettings("WorkManager", "NexusHub")
        self.spin = st.value("dashboard/brain_spin", "1") != "0"
        try:
            self.speed = min(self.SPEED_MAX, max(self.SPEED_MIN, float(st.value("dashboard/brain_speed", 1.0))))
        except (TypeError, ValueError):
            self.speed = 1.0
        try:                      # 네온 심장 박동 속도 0.2 ~ 2.0 (1.0 = 2초에 한 번)
            self.beat = min(self.BEAT_MAX, max(self.BEAT_MIN, float(st.value("dashboard/brain_beat", 1.0))))
        except (TypeError, ValueError):
            self.beat = 1.0
        self.beat_on = st.value("dashboard/brain_beat_on", "1") != "0"   # 박동 효과 끄기
        self._beat_ph, self._beat_t = 0.0, None
        self._rot = None          # 회전 끌기 중: (시작 위치, yaw, pitch)
        self._rot_btn = Qt.NoButton
        self._rot_moved = False
        self._cur_key = None      # 지금 마우스 모양
        self._turn = None         # 분류로 날아가는 중: (처음 yaw, pitch, 끝 yaw, pitch)
        self._eat_menu = False    # 오른쪽 끌기 직후 메뉴 막기
        self._desc: list[list[int]] = []
        self._radius = 300.0
        self._centers = None
        # 빠르게 그리기 (파일 · 폴더가 수천 개여도 끊기지 않게)
        self._ver = 0             # 선 · 점 · 이름표가 바뀔 때마다 올림 (아래 판 캐시 열쇠)
        self._groups = []         # 분류별 (파일 id, 폴더 id, 선 [자식, 부모, ...]) — 데이터 · 검색이 바뀔 때만 다시 나눔
        self._groups_for = None
        self._layer = None        # 배경 · 무리 · 선 · 점 · 이름표를 미리 그려 둔 판 (돌거나 움직일 때만 다시 그림)
        self._layer_key = None
        self._layer_ms = 0.0      # 판 그리기에 걸린 시간 (느린 PC 면 회전 간격을 늘림)
        self._last_tick = 0.0
        self._sprites = {}        # 점 모양 그림 캐시
        self._lbl = {}            # 이름표 글자 캐시: (id, 크기) -> (QStaticText, 너비, 높이)
        # 파일이 수만 개일 때: 점 · 선은 그래픽카드(brain_gl.GLView)가 그리고, 파이썬은 필요할 때만 위치를 계산
        self._full_proj = True    # 모든 노드의 n.x, n.y 가 지금 회전에 맞는지 (아니면 길잡이 · 분류만)
        self._data_ver = 0        # 점 · 선 모양이 바뀔 때(데이터 · 검색 · 숨김) 올림
        self._gbuf_ver = -1       # 그래픽카드에 올려 둔 판본
        self._c3 = []             # 분류별 3D 상자 가운데 (무리 빛 위치)
        self._names = None        # (열쇠, 자리 잡은 이름표)
        self._names_img = None    # (열쇠, 이름표를 그려 둔 그림) — 멈춰 있을 때 그대로 붙임
        self._backdrop = None     # (열쇠, 1/4 크기 배경 그림)
        self._dir_nodes = None    # (데이터, 폴더 노드 목록) 이름표용
        self._over = None
        self._gl = brain_gl.GLView(self) if brain_gl.available() else None
        self._arcs = None         # 분류 사이 호의 3D 점들
        self._hit_arr = None      # numpy 배열 (3D 위치 · 분류): 마우스 밑의 점 찾기용
        self._mouse = None        # 아직 찾아보지 않은 마우스 위치
        self._hover_t = QTimer(self, singleShot=True, interval=40, timeout=self._hover_now)

    def set_data(self, d: fs.FolderData):
        self.data = d
        self.sel = self.hover = None
        self._desc = [[c.node] + fs._descendants(d, c.node) for c in d.cats]
        self._groups_for = None
        self._lbl = {}
        self._c3 = []
        for ids in self._desc:
            xs = [d.nodes[i].bx for i in ids]
            ys = [d.nodes[i].by for i in ids]
            zs = [d.nodes[i].bz for i in ids]
            self._c3.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))
        self._hit_arr = None
        self._arcs = None
        self._data_ver += 1
        self._radius = max([math.sqrt(n.bx ** 2 + n.by ** 2 + n.bz ** 2) for n in d.nodes] + [100.0])
        self.project()
        QTimer.singleShot(0, self, lambda: self.fit(animate=False))   # 화면이 지워지면(언어 바꾸기 등) 부르지 않음

    def set_speed(self, v: float):
        self.speed = min(self.SPEED_MAX, max(self.SPEED_MIN, v))
        QSettings("WorkManager", "NexusHub").setValue("dashboard/brain_speed", self.speed)

    def set_beat(self, v: float):
        self.beat = min(self.BEAT_MAX, max(self.BEAT_MIN, v))
        QSettings("WorkManager", "NexusHub").setValue("dashboard/brain_beat", self.beat)
        self.update()

    def set_beat_on(self, on: bool):
        self.beat_on = on
        QSettings("WorkManager", "NexusHub").setValue("dashboard/brain_beat_on", "1" if on else "0")
        self.update()

    def _beat_now(self):
        """심장 박동 위치 0 ~ 1. 속도를 바꿔도 튀지 않게 시간을 쌓아 간다. 끄면 -1."""
        now = time.perf_counter()
        dt = 0.0 if self._beat_t is None else min(0.25, max(0.0, now - self._beat_t))
        self._beat_t = now
        if not self.beat_on:
            return -1.0
        self._beat_ph = (self._beat_ph + dt * self.beat / self.BEAT_SEC) % 1.0
        return self._beat_ph

    def set_spin(self, on: bool):
        self.spin = on
        QSettings("WorkManager", "NexusHub").setValue("dashboard/brain_spin", "1" if on else "0")

    def project(self):
        """3D 기본 위치를 지금 회전 각도로 돌리고 원근을 넣어 n.x, n.y 에 담는다."""
        if not self.data:
            return
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
        D = self._radius * 4.0
        d = self.data
        # 그래픽카드로 그릴 때는 길잡이 · 분류만 바로 계산하고, 나머지는 필요할 때(_ensure_proj) 계산한다
        nodes = d.nodes if self._gl is None else [d.root] + [d.nodes[c.node] for c in d.cats]
        for n in nodes:
            x1 = n.bx * cy_ + n.bz * sy_
            z1 = -n.bx * sy_ + n.bz * cy_
            y2 = n.by * cx_ - z1 * sx_
            z2 = n.by * sx_ + z1 * cx_
            f = D / (D - z2)
            n.x, n.y = x1 * f, y2 * f
            n.depth = z2
        self._full_proj = self._gl is None
        self._centers = None
        self._cache = None
        d.proj_for = id(self)
        self._ver += 1                     # 화면만 바뀜 (점 · 선 모양은 그대로)
        self.update()

    def _own(self):
        """같은 자료를 다른 지도(홈 배너 · 새 창)도 돌리므로, 그쪽이 바꾼 화면 위치를 그리기 직전에 내 회전으로 되돌린다."""
        d = self.data
        if d.proj_for == id(self):
            return
        d.proj_for = id(self)
        self._full_proj = False
        self._cache = None
        if self._gl is None:
            self._ensure_proj()
        else:
            self._proj_nodes([d.root] + [d.nodes[c.node] for c in d.cats])

    def _proj_nodes(self, nodes):
        """이 노드들만 n.x, n.y 를 지금 회전에 맞춘다 (고른 것 · 마우스 밑 표시용, 전체 계산을 피함)."""
        if self._full_proj:
            return
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
        D = self._radius * 4.0
        for n in nodes:
            x1 = n.bx * cy_ + n.bz * sy_
            z1 = -n.bx * sy_ + n.bz * cy_
            y2 = n.by * cx_ - z1 * sx_
            z2 = n.by * sx_ + z1 * cx_
            f = D / (D - z2)
            n.x, n.y = x1 * f, y2 * f
            n.depth = z2

    def _ensure_proj(self):
        """모든 노드의 n.x, n.y 를 지금 회전에 맞춘다 (마우스 찾기 · 이름표 · 고른 것 표시 때만)."""
        if self._full_proj or not self.data:
            return
        self._full_proj = True
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
        D = self._radius * 4.0
        for n in self.data.nodes:
            x1 = n.bx * cy_ + n.bz * sy_
            z1 = -n.bx * sy_ + n.bz * cy_
            y2 = n.by * cx_ - z1 * sx_
            z2 = n.by * sx_ + z1 * cx_
            f = D / (D - z2)
            n.x, n.y = x1 * f, y2 * f
            n.depth = z2

    def update(self, *a):
        # 그래픽카드 판이 이 칸을 통째로 덮으므로 그 판만 다시 그린다. 이 칸까지 update() 하면 매 장마다
        # 뒤에 깔린 카드 · 바탕(QPainter)도 다시 그려져 화면이 버벅인다.
        gl = getattr(self, "_gl", None)
        if gl is not None:
            gl.update()
        else:
            super().update(*a)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._gl is not None:
            self._gl.setGeometry(self.rect())

    def gl_failed(self):
        """OpenGL 준비에 실패하면 예전 방식(QPainter)으로 돌아간다."""
        gl, self._gl = self._gl, None
        if gl is not None:
            gl.hide()
            gl.free()
            gl.deleteLater()
        self._full_proj = False
        self._groups_for = None
        self.project()

    def _ordered(self):
        """뒤(먼 것)부터 그리도록 분류 순서를 정한다."""
        d = self.data
        return sorted(enumerate(d.cats), key=lambda t: getattr(d.nodes[t[1].node], "depth", 0.0))

    def invalidate(self):
        self._cache = None
        self._ver += 1
        self._data_ver += 1
        self.update()

    def bounds(self) -> QRectF:
        r = self._radius * 0.95 + 20
        return QRectF(-r, -r, 2 * r, 2 * r)

    def anchor(self):
        r = self.data.root if self.data else None
        return (r.x, r.y) if r is not None else (0.0, 0.0)

    def _diag(self, now):
        """1분마다 hub_log.txt 에 한 줄: 초당 그린 장 수, 한 장 시간, 노드 수, 메모리 (버벅임 원인 찾기용)."""
        st = self.__dict__.setdefault("_dg", {"t": now, "frames": 0, "ticks": 0})
        st["ticks"] += 1
        if now - st["t"] < 60:
            return
        try:
            from . import office
            mem = proc_mem_mb()
            live = len(_LIVE_MAPS)
            office.log("brain:", f"fps={st['frames'] / (now - st['t']):.1f}", f"ticks={st['ticks'] / (now - st['t']):.1f}",
                       f"paint_ms={self._layer_ms:.1f}", f"gpu_ms={self._gl.gpu_ms if self._gl else -1:.1f}",
                       f"lod={self._gl.lod if self._gl else 1:.2f}", f"nodes={len(self.data.nodes) if self.data else 0}",
                       f"scale={self.scale:.2f}", f"spin={int(self._spinning())}", f"gl={int(self._gl is not None)}",
                       f"maps={live}", f"data_objs={fs.LIVE_DATA[0]}", f"scan_busy={int(store().busy)}",
                       f"mem_mb={mem}")
        except Exception:
            pass
        st.update(t=now, frames=0, ticks=0)

    # 메모리 안전장치 -------------------------------------------------------
    GUARD_S, GUARD_N, GUARD_MB = 10.0, 18, 5      # 10초마다 재서, 3분 내내 10초에 5MB 넘게 계속 늘면 새는 것으로 본다

    def _guard(self, now):
        """지도가 움직이는 동안 메모리가 쉬지 않고 늘면 스스로 멈춘다: 1) 그래픽카드 그리기를 끄고 예전 방식으로
        2) 그래도 늘면 움직임까지 끈다. 어느 단계에서 멎었는지 hub_log.txt 로 알 수 있다."""
        g = self.__dict__.setdefault("_gd", {"t": now, "mem": -1, "up": 0, "from": -1, "stage": 0})
        if g["stage"] >= 2 or now - g["t"] < self.GUARD_S:
            return
        mem, rest = proc_mem_mb(), now - g["t"] > self.GUARD_S * 2      # rest: 쉬었다 돌아옴 → 처음부터 다시 잰다
        if mem < 0 or g["mem"] < 0 or rest or mem - g["mem"] < self.GUARD_MB:
            g["up"], g["from"] = 0, mem
        else:
            g["up"] += 1
        g["t"], g["mem"] = now, mem
        if g["up"] < self.GUARD_N:
            return
        g["stage"] = 1 if self._gl is not None else 2
        try:
            from . import office
            office.log("brain: memory guard", f"stage={g['stage']}", f"mem_mb={g['from']}->{mem}",
                       f"nodes={len(self.data.nodes) if self.data else 0}")
        except Exception:
            pass
        g["up"], g["mem"] = 0, -1
        if g["stage"] == 1:
            self.gl_failed()
        else:
            self._timer.stop()

    def _tick(self):
        # 다른 창(라이브러리 등)이 앞에 떠 있거나 창을 내려 두었으면 쉰다: 보이지 않는 회전 · 박동으로 그래픽카드를 쓰지 않게
        # 다른 프로그램(CAD · 엑셀 …)을 쓰는 동안에도 쉰다: 그림은 그대로 멈춰 있고, Hub 로 돌아오면 이어서 돈다
        w = self.window()
        if (w.isMinimized() or QApplication.activeModalWidget() not in (None, w)
                or QApplication.applicationState() != Qt.ApplicationActive):
            self._last_tick = 0
            if self._timer.interval() != self.REST_MS:
                self._timer.setInterval(self.REST_MS)
            return
        now = time.perf_counter()
        self._diag(now)
        self._guard(now)
        dt = min(0.25, now - self._last_tick) if self._last_tick else 0.05
        self._last_tick = now
        k = dt / 0.05                      # 간격이 늘어도 도는 속도 · 맥박은 그대로
        self._pulse = (self._pulse + 0.06 * k) % (2 * math.pi)
        # 고른 것이 있거나 끄는 중이면 멈춘다 (보던 것이 돌아가 버리지 않게)
        # 크게 확대해서 보는 중에는 자동 회전을 잠시 멈춘다 (글자를 읽는 중이고, 확대할수록 화면이 빨리 지나가 버벅임)
        if self._spinning():
            self.yaw = (self.yaw + self.SPIN * self.speed * k) % (2 * math.pi)
            self.project()
        else:
            if self.sel is not None or (self._gl is not None and self.beat_on):
                self.update()              # 고른 것의 네온 · 박동 (배경 판은 그대로 두고 위에만 다시 그림)
        # 판 그리기가 오래 걸리는 PC 에서는 간격을 늘려 마우스 · 다른 화면이 버벅이지 않게
        if self._gl is not None:      # 그래픽카드: 네온 박동이 끊겨 보이지 않게 초당 약 30장
            want = int(min(100, max(33, self._layer_ms * 2.0)))
        else:
            want = int(min(150, max(50, self._layer_ms * 2.5)))
        if abs(want - self._timer.interval()) >= 10:
            self._timer.setInterval(want)

    def showEvent(self, e):
        super().showEvent(e)
        if self.__dict__.get("_gd", {}).get("stage", 0) < 2:
            self._timer.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._timer.stop()

    # 분류로 이동 (위쪽 칩) ---------------------------------------------------
    def fly(self, x, y, s=None, animate=True):
        self._turn = None
        self._anim.setDuration(420)
        super().fly(x, y, s, animate)

    def goto(self, ci: int):
        """분류 ci 가 정면에 오게 지구본을 돌리면서 그 구역이 화면을 채울 만큼 확대한다."""
        c = self.data.cats[ci]
        n = self.data.nodes[c.node]
        yaw = math.atan2(-n.bx, n.bz)
        pitch = max(-1.45, min(1.45, math.atan2(n.by, math.hypot(n.bx, n.bz))))
        dy = (yaw - self.yaw + math.pi) % (2 * math.pi) - math.pi        # 가까운 쪽으로 돈다
        v = self.view_rect()
        f = self._fit_scale
        s = max(f * 1.7, min(f * 5.0, min(v.width(), v.height()) / (2.5 * max(1.0, c.radius))))
        self._user_moved = self._roam = True
        self.sel = c.node
        self.fly(0.0, 0.0, s)
        self._turn = (self.yaw, self.pitch, self.yaw + dy, pitch)
        self._anim.stop()
        self._anim.setDuration(950)
        self._anim.start()

    def _anim_step(self, t):
        if self._turn is not None:
            a, b, c, d = self._turn
            self.yaw, self.pitch = a + (c - a) * float(t), b + (d - b) * float(t)
            self.project()
        super()._anim_step(t)

    def neon(self, p: QPainter, q: QPointF, col: str, b: float):
        """고른 것 표시: 분류 색 네온이 b(0 ~ 1)에 따라 밝아졌다 어두워진다."""
        rad = 20 + 14 * b
        g = QRadialGradient(q, rad)
        g.setColorAt(0, qc(col, int(110 + 145 * b)))
        g.setColorAt(0.3, qc(col, int(50 + 130 * b)))
        g.setColorAt(0.65, qc(col, int(12 + 50 * b)))
        g.setColorAt(1, qc(col, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(q, rad, rad)
        p.setBrush(QColor(col).lighter(int(100 + 14 * b)))
        r = 4.2 + 1.6 * b
        p.drawEllipse(q, r, r)

    @staticmethod
    def _glow() -> float:
        """네온 밝기 0 ~ 1 (1.8초에 한 번 숨쉬듯)."""
        return 0.5 - 0.5 * math.cos(time.perf_counter() * 2 * math.pi / 1.8)

    def in_globe(self, pos: QPointF) -> bool:
        """화면의 이 점이 지구본(구체) 안인지."""
        if not self.data:
            return False
        c = self.to_screen(0.0, 0.0)
        return math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= self._radius * self.scale * 1.03

    def _point(self, pos: QPointF):
        """마우스 모양: 끄는 중 쥔 손, 분류 중심점 위 가리키는 손, 구체 안 펼친 손, 밖은 화살표."""
        cats = {c.node for c in self.data.cats} if self.data else ()
        if self._rot is not None:
            kind = "closed"
        elif self.hover is not None and (self.hover in cats or not self.in_globe(pos)):
            kind = "pick"
        else:
            kind = "open" if self.in_globe(pos) else ""
        key = (kind, self.devicePixelRatioF(), C["bg1"])
        if key == self._cur_key:
            return
        self._cur_key = key
        self.setCursor(hand_cursor(kind, key[1]) if kind else Qt.ArrowCursor)

    # 회전 끌기: 구체 안에서 왼쪽 버튼, 어디서나 오른쪽 · 휠(가운데) 버튼. 왼쪽으로 끌지 않고 누르기만 하면 고르기
    def mousePressEvent(self, e):
        b = e.button()
        if self._rot is not None or self._drag is not None:      # 끄는 중 다른 버튼은 무시
            return
        if b in (Qt.RightButton, Qt.MiddleButton) or (
                b == Qt.LeftButton and not e.modifiers() & Qt.ShiftModifier and self.in_globe(e.position())):
            self._anim.stop()
            self._rot = (e.position(), self.yaw, self.pitch)
            self._rot_btn = b
            self._rot_moved = False
            if b != Qt.RightButton:               # 오른쪽은 실제로 끌 때만 커서를 바꾼다
                self._point(e.position())
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._rot is not None:
            p0, yaw, pitch = self._rot
            d = e.position() - p0
            if not self._rot_moved and abs(d.x()) + abs(d.y()) > 3:
                self._rot_moved = True
                self._point(e.position())
            if self._rot_moved:                   # 잡은 자리가 손을 따라오게: 확대할수록 조금씩 돈다
                k = min(0.02, 1.0 / max(1.0, self._radius * self.scale))
                self.yaw = yaw + d.x() * k
                self.pitch = max(-1.45, min(1.45, pitch - d.y() * k))
                self.project()
            return
        if self._drag is None:             # 마우스 밑의 점 찾기는 모아서 1초에 25번까지만 (마우스는 1초에 수백 번 움직임)
            self._point(e.position())
            self._mouse = e.position()
            if not self._hover_t.isActive():
                self._hover_t.start()
            return
        super().mouseMoveEvent(e)
        self._cur_key = None               # 옮기는 동안의 커서는 Canvas 가 정한다

    def _hover_now(self):
        if self._mouse is None or self._drag is not None or self._rot is not None:
            return
        pos, self._mouse = self._mouse, None
        h = self.hit(pos)
        if h != self.hover:
            self.hover = h
            self._point(pos)
            self.update()

    def leaveEvent(self, e):
        self._mouse = None
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._rot is not None:
            if e.button() != self._rot_btn:     # 끄는 중 다른 버튼을 뗀 것은 무시
                return
            self._rot = None
            # 오른쪽 버튼으로 끌어서 돌렸으면 곧이어 오는 오른쪽 메뉴는 띄우지 않는다
            self._eat_menu = self._rot_btn == Qt.RightButton and self._rot_moved
            if self._rot_btn != Qt.LeftButton or self._rot_moved:
                self._point(e.position())
                return
        super().mouseReleaseEvent(e)              # 끌지 않고 뗀 왼쪽 버튼: 별 · 분류 고르기
        self._cur_key = None
        self._point(e.position())

    def contextMenuEvent(self, e):
        # 오른쪽 끌기 회전 중 · 직후에는 메뉴를 막는다 (Windows 는 버튼을 뗄 때 메뉴 이벤트가 온다)
        if self._eat_menu or (self._rot is not None and self._rot_btn == Qt.RightButton):
            self._eat_menu = False
            e.accept()
            return
        super().contextMenuEvent(e)

    def hit(self, pos):
        if not self.data:
            return None
        self._proj_nodes([self.data.root] + [self.data.nodes[c.node] for c in self.data.cats])
        wx, wy = self.to_world(pos)
        # 길잡이 · 분류 중심점은 화면에서 크게 그리므로 먼저 본다
        for n in [self.data.nodes[c.node] for c in self.data.cats]:
            if n.depth > -0.25 * self._radius and self.visible_cat(n.cat) and (n.x - wx) ** 2 + (n.y - wy) ** 2 < (12 / self.scale) ** 2:
                return n.id
        if np is not None:
            return self._hit_np(wx, wy)
        self._ensure_proj()
        best, bd = None, (9 / self.scale) ** 2
        for n in self.data.nodes:
            dx = n.x - wx
            if dx * dx > bd:
                continue
            d = dx * dx + (n.y - wy) ** 2
            if d < bd and self.visible_cat(n.cat):
                best, bd = n.id, d
        return best

    def _hit_np(self, wx, wy):
        """hit() 의 점 찾기를 numpy 로 한 번에 (3만 개에서 11ms → 1ms 이하)."""
        if self._hit_arr is None:
            ns = self.data.nodes
            self._hit_arr = (np.array([(n.bx, n.by, n.bz) for n in ns], dtype=np.float32).T,
                             np.array([n.cat for n in ns], dtype=np.int32))
        (bx, by, bz), cat = self._hit_arr
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
        D = self._radius * 4.0
        z1 = bz * cy_ - bx * sy_
        f = D / (D - (by * sx_ + z1 * cx_))
        dd = ((bx * cy_ + bz * sy_) * f - wx) ** 2 + ((by * cx_ - z1 * sx_) * f - wy) ** 2
        if self.hidden:
            dd[np.isin(cat, list(self.hidden))] = np.inf
        i = int(np.argmin(dd))
        return i if dd[i] < (9 / self.scale) ** 2 else None

    LINE_MAX = 6000         # 파일 → 폴더 선은 이만큼까지만 (수만 개면 서로 겹쳐 구분되지 않고 느리기만 함)
    CPU_MAX = 6000          # 그래픽카드를 못 쓸 때 지도에 그리는 최대 파일 수

    def _split(self):
        """분류별로 파일 · 폴더 · 선을 나눠 둔다 (검색 결과가 있으면 밝은 것 / 흐린 것). 데이터 · 검색이 바뀔 때만."""
        d = self.data
        m = self.matches
        out = []
        # 그래픽카드 없이 그릴 때는 파일을 고르게 솎아 CPU_MAX 개까지만 (검색에 걸린 것은 늘 그림)
        nfiles = sum(1 for n in d.nodes if n.kind == "file")
        step = 1 if self._gl is not None else max(1, math.ceil(nfiles / self.CPU_MAX))
        lstep = max(1, math.ceil(nfiles / self.LINE_MAX))      # 파일 선은 고르게 솎는다 (폴더 선은 모두)
        k = 0
        for ci in range(len(d.cats)):
            files, dirs, files_dim, dirs_dim, pairs = [], [], [], [], []
            for nid in self._desc[ci]:
                n = d.nodes[nid]
                if n.kind == "file" and step > 1:
                    k += 1
                    if k % step and not (m and nid in m):
                        continue
                if n.parent is not None and n.parent != 0 and (n.kind != "file" or nid % lstep == 0):
                    pairs.append(nid)
                    pairs.append(n.parent)
                if n.kind == "cat":
                    continue
                lit = not m or nid in m
                if n.kind == "file":
                    (files if lit else files_dim).append(nid)
                else:
                    (dirs if lit else dirs_dim).append(nid)
            out.append((pairs, files, dirs, files_dim, dirs_dim))
        self._groups = out
        self._groups_for = (id(d), frozenset(m))

    def _build(self):
        """지금 회전으로 바뀐 위치에서 분류별 선 · 점 묶음을 만든다 (점 하나당 QPointF 한 번만)."""
        d = self.data
        key = (id(d), frozenset(self.matches))
        if self._groups_for != key:
            self._split()
        P = [QPointF(n.x, n.y) for n in d.nodes]
        self._cache = [[P[i] for i in g[0]] for g in self._groups]

    def _sprite(self, col: str, kind: str, dot: float, dpr: float):
        """점 하나 모양을 작은 그림으로 미리 그려 둔다 (수천 개를 펜으로 그리는 것보다 3~4배 빠름)."""
        dot = round(dot * 4) / 4
        key = (col, kind, dot, dpr)
        hit = self._sprites.get(key)
        if hit is not None:
            return hit
        r = math.ceil(dot * 1.3) + 2
        pm = QPixmap(max(1, math.ceil(2 * r * dpr)), max(1, math.ceil(2 * r * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        q.setPen(Qt.NoPen)
        c = QPointF(r, r)
        if kind == "file":                 # 은은한 빛 + 또렷한 점
            q.setBrush(qc(col, 70))
            q.drawEllipse(c, dot * 1.3, dot * 1.3)
            q.setBrush(qc(col, 235))
            q.drawEllipse(c, dot / 2, dot / 2)
        elif kind == "file_dim":
            q.setBrush(qc(col, 40))
            q.drawEllipse(c, dot / 2, dot / 2)
        else:                              # 폴더: 네모
            h = dot * 0.95
            q.setBrush(qc(col, 255 if kind == "dir" else 60))
            q.drawRect(QRectF(r - h, r - h, 2 * h, 2 * h))
        q.end()
        if len(self._sprites) > 400:
            self._sprites.clear()
        self._sprites[key] = (pm, r)
        return pm, r

    def _paint_layer(self, p: QPainter):
        """움직일 때만 바뀌는 바탕 판: 배경 · 무리 빛 · 길잡이 선 · 폴더 안 선 · 점 · 이름표."""
        if self._cache is None:
            self._build()
        s = self.scale
        order = self._ordered()
        self._paint_backdrop(p, order)
        dim_on = bool(self.matches)
        # 3) 폴더 안 선 · 점 (세계 좌표로 바꿔서 한 번에 그림)
        self._paint_points_cpu(p, order, s, dim_on)
        # 7-1) 확대하면 폴더 · 파일 이름표 (겹치지 않는 것만, 큰 폴더 · 앞쪽 먼저)
        if s > 1.3:
            self._paint_names(p, s, order)

    def _backdrop_for(self, order):
        """(key, 배경 그림): 확대 · 위치 · 크기가 그대로면 만들어 둔 것을 다시 쓴다."""
        s = self.scale
        dim_on = bool(self.matches)
        # 배경 + 1) 분류 무리의 은은한 빛: 흐릿한 빛이라 1/4 크기로 그려서 늘린다 (큰 원 그라데이션이 가장 느림)
        q = 4
        W, H = self.width(), self.height()
        bkey = (self.cx, self.cy, s, W, H, self.inset, self._radius, C["bg1"])      # 회전과 상관없음 → 도는 동안 다시 그리지 않는다
        img = self._backdrop[1] if self._backdrop and self._backdrop[0] == bkey else None
        if img is None:
            img = self._backdrop_img(order, q, W, H, s, dim_on)
            self._backdrop = (bkey, img)
        return bkey, img

    def _paint_backdrop(self, p: QPainter, order):
        """배경 · 1) 분류 무리 빛 · 2) 길잡이 → 분류 곡선."""
        q = 4
        W, H = self.width(), self.height()
        _key, img = self._backdrop_for(order)
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, W, H), img, QRectF(0, 0, W / q, H / q))
        p.restore()
        self._paint_curves(p, order)

    def _backdrop_img(self, order, q, W, H, s, dim_on):
        img = _QImage(max(1, math.ceil(W / q)), max(1, math.ceil(H / q)), _QImage.Format_ARGB32_Premultiplied)
        # 새 QImage 는 메모리를 비우지 않아서, 크기가 4로 나눠떨어지지 않으면 오른쪽 · 아래 끝 한 줄에
        # 쓰레기 값(알록달록한 점)이 남는다 → 먼저 배경색으로 채우고, 실제로 그린 부분만 늘려 쓴다.
        img.fill(QColor(C["bg2"]))
        bp = QPainter(img)
        bp.setRenderHint(QPainter.Antialiasing)
        bp.scale(1 / q, 1 / q)
        self.paint_bg(bp)
        # 지구본: 가장자리로 갈수록 옅게 밝아지는 은은한 구
        o = self.to_screen(0, 0)
        rad = max(1.0, self._radius * s * 1.03)
        g = QRadialGradient(o, rad)
        g.setColorAt(0, qc(C["acc"], 5))
        g.setColorAt(0.75, qc(C["acc"], 10))
        g.setColorAt(0.97, qc(C["acc"], 26))
        g.setColorAt(1, qc(C["acc"], 0))
        bp.setPen(Qt.NoPen)
        bp.setBrush(g)
        bp.drawEllipse(o, rad, rad)
        bp.end()
        return img

    def _paint_curves(self, p: QPainter, order):
        """분류와 분류를 잇는 호: 이름이 같은 파일이 있는 분류끼리 지구본 겉면을 따라 이어 준다."""
        d = self.data
        if self._arcs is None:
            self._arcs = [self._arc(a, b) for a, b, _k in d.links]
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
        R = self._radius
        D = R * 4.0
        s, mx, my = self.scale, self.mid(), self.height() / 2
        p.setBrush(Qt.NoBrush)
        for (a, b, _k), strands in zip(d.links, self._arcs):
            if not (self.visible_cat(a) and self.visible_cat(b)):
                continue
            on = self.sel in (d.cats[a].node, d.cats[b].node)
            for pts in strands:
                poly, z = QPolygonF(), 0.0
                for bx, by, bz in pts:
                    z1 = -bx * sy_ + bz * cy_
                    z2 = by * sx_ + z1 * cx_
                    f = D / (D - z2) * s
                    poly.append(QPointF((bx * cy_ + bz * sy_) * f - self.cx * s + mx,
                                        (by * cx_ - z1 * sx_) * f - self.cy * s + my))
                    z += z2
                t = max(0.0, min(1.0, z / len(pts) / R * 0.5 + 0.5))
                g = QLinearGradient(poly[0], poly[-1])
                al = int((200 if on else 95) * (0.12 + 0.88 * t * t))
                g.setColorAt(0, qc(star(d.cats[a].color), al))
                g.setColorAt(1, qc(star(d.cats[b].color), al))
                p.setPen(QPen(QBrush(g), 1.0))
                p.drawPolyline(poly)

    def _arc(self, a, b):
        """두 분류 사이 구 겉면 호 3가닥 (가운데가 살짝 벌어짐). 3D 점들."""
        d, R = self.data, self._radius
        A, B = (((n.bx, n.by, n.bz)) for n in (d.nodes[d.cats[a].node], d.nodes[d.cats[b].node]))
        la, lb = (math.sqrt(sum(v * v for v in q)) or 1.0 for q in (A, B))
        A, B = [v / la for v in A], [v / lb for v in B]
        dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(A, B))))
        U = [y - dot * x for x, y in zip(A, B)]
        lu = math.sqrt(sum(v * v for v in U))
        U = [v / lu for v in U] if lu > 1e-3 else list(fs._basis(tuple(A))[0])     # 정반대쪽이면 아무 쪽으로나 돌아간다
        N = (A[1] * U[2] - A[2] * U[1], A[2] * U[0] - A[0] * U[2], A[0] * U[1] - A[1] * U[0])
        om = math.acos(dot)
        out = []
        for off in (-0.035, 0.0, 0.035):
            pts = []
            for i in range(25):
                t = i / 24
                c, s_, k = math.cos(om * t), math.sin(om * t), math.sin(math.pi * t) * off
                q = [x * c + y * s_ + z * k for x, y, z in zip(A, U, N)]
                l = math.sqrt(sum(v * v for v in q))
                pts.append(tuple(v / l * R for v in q))
            out.append(pts)
        return out

    def _paint_points_cpu(self, p: QPainter, order, s, dim_on):
        d = self.data
        p.save()
        p.translate(self.mid(), self.height() / 2)
        p.scale(s, s)
        p.translate(-self.cx, -self.cy)
        dot = self._dot(s)
        many = len(d.nodes) > 2500
        dpr = p.device().devicePixelRatioF()
        nodes = d.nodes
        W, H = self.width(), self.height()
        mx, my, cx, cy = self.mid(), H / 2, self.cx, self.cy
        for ci, c in order:
            if not self.visible_cat(ci):
                continue
            lines = self._cache[ci]
            _pairs, files, dirs, files_dim, dirs_dim = self._groups[ci]
            if lines:
                pen = QPen(qc(tone(c.color), 22 if dim_on else 40), 0.8)
                pen.setCosmetic(True)
                p.setPen(pen)
                # 선은 아주 많고 가늘어서 매끈하게(안티에일리어싱) 그리지 않아도 거의 티가 안 난다 → 많을 때는 끔
                p.setRenderHint(QPainter.Antialiasing, not many)
                p.drawLines(lines)
                p.setRenderHint(QPainter.Antialiasing, True)
            # 점은 화면 좌표로: 미리 그린 모양을 찍고, 화면 밖은 건너뜀
            p.save()
            p.resetTransform()
            for ids, kind in ((files_dim, "file_dim"), (files, "file"), (dirs_dim, "dir_dim"), (dirs, "dir")):
                if not ids:
                    continue
                pm, r = self._sprite(tone(c.color), kind, dot, dpr)
                ox, oy = mx - r, my - r
                dp = p.drawPixmap
                for i in ids:
                    n = nodes[i]
                    x = (n.x - cx) * s + ox
                    if x < -2 * r or x > W:
                        continue
                    y = (n.y - cy) * s + oy
                    if y < -2 * r or y > H:
                        continue
                    dp(QPointF(x, y), pm)
            p.restore()
        p.restore()

    LABEL_CELL = 48

    def _paint_names(self, p: QPainter, s: float, order):
        self._draw_names(p, self._place_names(s, order))

    def _draw_names(self, p: QPainter, placed):
        if not placed:
            return
        p.setFont(self._name_font())
        p.setPen(qc(C["shadow"], 160))
        for st, x, y in placed:
            p.drawStaticText(QPointF(x + 0.8, y + 0.8), st)
        p.setPen(QColor(C["mut"]))
        for st, x, y in placed:
            p.drawStaticText(QPointF(x, y), st)

    def _moving(self) -> bool:
        """지금 지도가 움직이는 중인지 (자동 회전 · 직접 돌리기 · 끌기)."""
        return (self._rot is not None or self._drag is not None or self._spinning()
                or self._anim.state() == QVariantAnimation.Running
                or time.perf_counter() - getattr(self, "_wheel_t", 0.0) < 0.25)

    def _dot(self, s: float) -> float:
        """점 크기: 파일이 많을수록 작은 별로 (서로 뭉개지지 않게), 확대하면 커진다."""
        n = len(self.data.nodes)
        base = 1.0 if n > 15000 else (1.25 if n > 5000 else 1.6)
        return max(base, min(2.4 * s, 7))

    def _spinning(self) -> bool:
        return (self.spin and self._rot is None and self._drag is None and self.sel is None
                and self.data is not None and self.scale < self.SPIN_ZOOM)

    def _place_names(self, s: float, order, limit=None) -> list:
        d = self.data
        W, H = self.width(), self.height()
        mx, my = self.mid(), H / 2
        cx, cy = self.cx, self.cy
        show_files = s >= self.FILE_NAMES_ZOOM and not limit      # 움직이는 중에는 폴더 이름만 (파일 수만 개 위치 계산을 건너뜀)
        hidden = self.hidden
        cand = []
        if show_files:
            self._ensure_proj()
            pool = d.nodes
        else:                              # 폴더 이름만: 폴더 위치만 계산 (파일이 수만 개여도 빠르게)
            if self._dir_nodes is None or self._dir_nodes[0] is not d:
                self._dir_nodes = (d, [n for n in d.nodes if n.kind == "dir"])
            pool = self._dir_nodes[1]
            if not self._full_proj:
                cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
                cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
                D = self._radius * 4.0
                for n in pool:
                    x1 = n.bx * cy_ + n.bz * sy_
                    z1 = -n.bx * sy_ + n.bz * cy_
                    y2 = n.by * cx_ - z1 * sx_
                    z2 = n.by * sx_ + z1 * cx_
                    f = D / (D - z2)
                    n.x, n.y = x1 * f, y2 * f
                    n.depth = z2
        for n in pool:
            k = n.kind
            if k == "file":
                if not show_files:
                    continue
            elif k != "dir":
                continue
            if n.cat in hidden:
                continue
            x = (n.x - cx) * s + mx
            if x < -10 or x > W:
                continue
            y = (n.y - cy) * s + my
            if y < -10 or y > H + 10:
                continue
            cand.append((k == "file", -n.files, -n.depth, n.id, x, y))
        if not cand:
            return []
        cand.sort()
        # 이미 자리를 차지한 것: 길잡이 · 분류 이름 (오버레이에서 그림)
        cell = self.LABEL_CELL
        grid: dict = {}

        def take(r: QRectF, test=True) -> bool:
            x0, x1 = int(r.left() // cell), int(r.right() // cell)
            y0, y1 = int(r.top() // cell), int(r.bottom() // cell)
            if test:
                for gx in range(x0, x1 + 1):
                    for gy in range(y0, y1 + 1):
                        for o in grid.get((gx, gy), ()):
                            if o.intersects(r):
                                return False
            for gx in range(x0, x1 + 1):
                for gy in range(y0, y1 + 1):
                    grid.setdefault((gx, gy), []).append(r)
            return True

        for ci, c in order:
            if self.visible_cat(ci):
                q = self.to_screen(d.nodes[c.node].x, d.nodes[c.node].y)
                take(QRectF(q.x() - 8, q.y() - 10, 190, 20), False)
        f = self._name_font()
        budget = max(30, min(300, int(W * H / 5200)))     # 화면 크기에 맞춘 최대 개수
        if limit:
            budget = min(budget, limit)
        placed = []
        for _f, _n, _dp, nid, x, y in cand:
            st, w, h = self._name_text(nid, f)
            r = QRectF(x + 5, y - h / 2, w + 4, h)
            if not take(r):
                continue
            placed.append((st, x + 6, y - h / 2))
            if len(placed) >= budget:
                break
        return placed

    def _name_font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        return f

    def _name_text(self, nid: int, f: QFont):
        t = self._lbl.get(nid)
        if t is None:
            fm = QFontMetricsF(f)
            txt = fm.elidedText(self.data.nodes[nid].name, Qt.ElideMiddle, 220)
            st = QStaticText(txt)
            st.setTextFormat(Qt.PlainText)
            st.prepare(font=f)
            t = (st, fm.horizontalAdvance(txt), fm.height())
            if len(self._lbl) > 20000:
                self._lbl.clear()
            self._lbl[nid] = t
        return t

    def paint_gl_frame(self, view):
        """그래픽카드 판 한 장: 배경 그림 → 점 · 선(그래픽카드) → 곡선 · 이름표 · 표시 그림.
        그림은 QImage 에 그려 늘 같은 텍스처에 덮어 올린다 (brain_gl.GLView.paintGL 설명 참고)."""
        t0 = time.perf_counter()
        if "_dg" in self.__dict__:
            self._dg["frames"] += 1
        d = self.data
        W, H = self.width(), self.height()
        if not d or not d.cats:
            img = self._over_img(view)
            p = QPainter(img)
            self.paint_bg(p)
            p.end()
            view.draw_image("over", img)
            return
        self._own()
        if self._gbuf_ver != self._data_ver or self._groups_for != (id(d), frozenset(self.matches)):
            self._split()
            vis = [self.visible_cat(ci) for ci in range(len(d.cats))]
            pts, lns, n_files = brain_gl.build_buffers(d, self._groups, vis, [star(c.color) for c in d.cats], bool(self.matches))
            view.upload(pts, lns, n_files)
            self._gbuf_ver = self._data_ver
        s = self.scale
        order = self._ordered()
        key, bg = self._backdrop_for(order)
        view.draw_image("bg", bg, key, (W / 4 / bg.width(), H / 4 / bg.height()))
        view.draw_scene({
            "rot": brain_gl.rot_uniform(self.yaw, self.pitch), "D": self._radius * 4.0, "R": self._radius, "time": time.perf_counter() % 3600.0, "beat": self._beat_now(), "c": (self.cx, self.cy),
            "s": s, "mid": (self.mid(), H / 2), "size": (float(W), float(H)), "dot": self._dot(s),
            "full": bool(self.matches) or s > 4,          # 검색 중 · 크게 확대하면 점을 솎지 않는다
        })
        img = self._over_img(view)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_curves(p, order)
        if s > 1.3:
            mv = self._moving()
            nkey = (self._ver, self._data_ver, self.cx, self.cy, s, W, H, self.inset, mv, self.devicePixelRatioF())
            if not self._names or self._names[0] != nkey:
                # 움직이는 중(회전 · 끌기)에는 이름표를 적게: 매 장마다 자리 잡기 · 글자 그리기가 가장 무겁다
                self._names = (nkey, self._place_names(s, order, 90 if mv else None))
                self._names_img = None
                self._draw_names(p, self._names[1])
            else:
                # 멈춰 있으면(네온 박동만 움직임) 이름표를 그림 한 장으로 만들어 두고 붙이기만 한다
                if self._names_img is None or self._names_img[0] != nkey:
                    dpr = self.devicePixelRatioF()
                    img = _QImage(max(1, int(W * dpr)), max(1, int(H * dpr)), _QImage.Format_ARGB32_Premultiplied)
                    img.setDevicePixelRatio(dpr)
                    img.fill(0)
                    ip = QPainter(img)
                    ip.setRenderHint(QPainter.TextAntialiasing)
                    self._draw_names(ip, self._names[1])
                    ip.end()
                    self._names_img = (nkey, img)
                p.drawImage(0, 0, self._names_img[1])
        self._paint_overlay(p)
        p.end()
        view.draw_image("over", img)
        ms = (time.perf_counter() - t0) * 1000
        self._layer_ms = ms if not self._layer_ms else self._layer_ms * 0.7 + ms * 0.3

    def _over_img(self, view):
        """곡선 · 이름표를 그리는 그림 한 장 (크기가 바뀔 때만 새로 만들고 계속 다시 쓴다)."""
        w, h = view.px_size()
        img = self._over
        if img is None or (img.width(), img.height()) != (w, h):
            img = self._over = _QImage(w, h, _QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(view.devicePixelRatioF())
        return img

    def paintEvent(self, e):
        if self._gl is not None:
            return                         # 위를 덮은 그래픽카드 판이 그린다
        d = self.data
        if not d or not d.cats:
            p = QPainter(self)
            self.paint_bg(p)
            return
        self._own()
        dpr = self.devicePixelRatioF()
        key = (self._ver, self.cx, self.cy, self.scale, self.width(), self.height(), self.inset, self.sel, dpr)
        if self._layer is None or self._layer_key != key:
            t0 = time.perf_counter()
            size = QSize(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            if self._layer is None or self._layer.size() != size:
                self._layer = QPixmap(size)
            self._layer.setDevicePixelRatio(dpr)
            self._layer.fill(QColor(C["bg2"]))      # 화면 배율 반올림으로 남는 끝 1px 도 깨끗하게
            lp = QPainter(self._layer)
            lp.setRenderHint(QPainter.Antialiasing)
            self._paint_layer(lp)
            lp.end()
            self._layer_key = key
            ms = (time.perf_counter() - t0) * 1000
            self._layer_ms = ms if not self._layer_ms else self._layer_ms * 0.7 + ms * 0.3
        p = QPainter(self)
        p.drawPixmap(0, 0, self._layer)
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_overlay(p)

    def _paint_overlay(self, p: QPainter):
        """매 장면 그리는 것: 고른 것의 선 · 분류 점 · 길잡이 · 이름 · 마우스 표시."""
        d = self.data
        hi = self._focus_set()
        glow = self._glow()
        if hi or self.sel is not None or self.hover is not None:
            ids = set(hi)
            if self.hover is not None:
                ids.add(self.hover)
            if self.sel is not None:
                sn = d.nodes[self.sel]
                ids.add(self.sel)
                ids.update(sn.children[:300])
                if sn.parent:
                    ids.add(sn.parent)
            self._proj_nodes([d.nodes[i] for i in ids])
        # 4) 고른 노드와 이어진 선을 밝게
        if self.sel is not None and self.sel != 0:
            n = d.nodes[self.sel]
            col = tone(d.cats[n.cat].color) if n.cat >= 0 else C["acc"]
            p.setPen(QPen(qc(col, int(90 + 150 * glow)), 1.3))
            sp = self.to_screen(n.x, n.y)
            for k in n.children[:300] + ([n.parent] if n.parent else []):
                m = d.nodes[k]
                p.drawLine(sp, self.to_screen(m.x, m.y))
        # 5) 분류 = 가장 밝은 별 (앞쪽일수록 크고 밝게)
        R = self._radius
        front = []
        whole = self.scale <= self._fit_scale * 1.4          # 전체 보기: 뒷면 분류 이름도 흐리게 모두 보인다
        for ci, c in self._ordered():
            if not self.visible_cat(ci):
                continue
            n = d.nodes[c.node]
            q = self.to_screen(n.x, n.y)
            t = max(0.0, min(1.0, n.depth / R * 0.5 + 0.5))
            col = star(c.color)
            rad = 9 + 11 * t
            g = QRadialGradient(q, rad)
            g.setColorAt(0, qc(col, int(40 + 170 * t * t)))
            g.setColorAt(0.35, qc(col, int(12 + 60 * t * t)))
            g.setColorAt(1, qc(col, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(q, rad, rad)
            p.setBrush(qc(C["root_ring"] if C["bg1"] == DARK_C["bg1"] else col, int(70 + 185 * t)))
            p.drawEllipse(q, 1.6 + 2.2 * t, 1.6 + 2.2 * t)
            back = n.depth <= 0.12 * R
            if not back or whole or c.node == self.sel:
                front.append((c.node != self.sel, back, -n.depth, ci, q))
        if not self.LABELS:
            return
        # 6) 이름표: 표시한 분류는 모두. 겹치면 옆 · 위아래 빈자리로 옮긴다 (고른 것 · 앞면이 먼저 자리를 잡음)
        used = []
        sel_ci = d.nodes[self.sel].cat if self.sel is not None else -1
        f = QFont(self.font())
        f.setPointSizeF(8)
        fm = QFontMetricsF(f)
        for _s, back, _z, ci, q in sorted(front, key=lambda t: t[:4]):
            c = d.cats[ci]
            txt = fm.elidedText(c.name, Qt.ElideMiddle, 150)
            cnt = f"  {c.count:,}"
            w1, w2 = fm.horizontalAdvance(txt), fm.horizontalAdvance(cnt)
            bw, bh = w1 + w2 + 12, fm.height() + 4
            box = None
            for k in (0, 1, -1, 2, -2, 3, -3, 4, -4):
                for x in (q.x() + 9, q.x() - 9 - bw):
                    b = QRectF(x, q.y() - bh / 2 + k * (bh + 2), bw, bh)
                    if not any(b.intersects(u) for u in used):
                        box = b
                        break
                if box is not None:
                    break
            if box is None:
                box = QRectF(q.x() + 9, q.y() - bh / 2, bw, bh)
            used.append(box)
            p.setOpacity(0.5 if back and ci != sel_ci else 1.0)
            if abs(box.center().y() - q.y()) > bh:           # 멀리 옮긴 이름은 가는 선으로 잇는다
                p.setPen(QPen(qc(star(c.color), 120), 1))
                p.drawLine(q, QPointF(box.left() if box.left() > q.x() else box.right(), box.center().y()))
            p.setPen(Qt.NoPen)
            p.setBrush(qc(C["tagbg"], 215))
            p.drawRoundedRect(box, 6, 6)
            p.setFont(f)
            y = box.top() + 2 + fm.ascent()
            p.setPen(QColor(C["ink"]))
            p.drawText(QPointF(box.left() + 6, y), txt)
            p.setPen(QColor(C["mut"]))
            p.drawText(QPointF(box.left() + 6 + w1, y), cnt)
        p.setOpacity(1.0)
        for nid in list(hi)[:40]:
            n = d.nodes[nid]
            if not self.visible_cat(n.cat):
                continue
            q = self.to_screen(n.x, n.y)
            col = tone(d.cats[n.cat].color) if n.cat >= 0 else C["acc"]
            if nid != self.sel:
                p.setPen(QPen(QColor(C["root_ring"]), 1.5))
                p.setBrush(qc(col, 255))
                p.drawEllipse(q, 4.5, 4.5)
            self.label(p, QPointF(q.x() + 9, q.y()), n.name, bold=nid == self.sel, size=8, bg=True)
        if self.sel is not None:
            n = d.nodes[self.sel]
            q = self.to_screen(n.x, n.y)
            self.neon(p, q, tone(d.cats[n.cat].color) if n.cat >= 0 else C["acc"], glow)
        if self.hover is not None and self.hover != self.sel:
            n = d.nodes[self.hover]
            q = self.to_screen(n.x, n.y)
            self.neon(p, q, tone(d.cats[n.cat].color) if n.cat >= 0 else C["acc"], 0.15)
            if n.kind != "root":
                self.label(p, QPointF(q.x() + 10, q.y()), n.name, size=8, bg=True)

    def _focus_set(self) -> set[int]:
        out = set()
        if self.matches and len(self.matches) <= 40:
            out |= self.matches
        if self.sel is not None and self.data.nodes[self.sel].kind in ("dir", "file"):
            out.add(self.sel)
        return out

    def _cluster_center(self, ci) -> tuple[float, float]:
        if self._centers is None:            # 3D 상자 가운데를 지금 회전으로 (노드 수와 상관없이 빠름)
            cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
            cx_, sx_ = math.cos(self.pitch), math.sin(self.pitch)
            D = self._radius * 4.0
            cs = []
            for bx, by, bz in self._c3:
                x1 = bx * cy_ + bz * sy_
                z1 = -bx * sy_ + bz * cy_
                y2 = by * cx_ - z1 * sx_
                z2 = by * sx_ + z1 * cx_
                f = D / (D - z2)
                cs.append((x1 * f, y2 * f))
            self._centers = cs
        return self._centers[ci]

    def focus_node(self, nid: int):
        self._roam = self._user_moved = True
        n = self.data.nodes[nid]
        s = self.scale
        self._ensure_proj()
        if n.kind == "file":
            s = max(s, 2.6)
        elif n.kind == "dir":
            s = max(s, 1.8)
        elif n.kind == "cat":
            c = self.data.cats[n.cat]
            x, y = self._cluster_center(n.cat)
            v = self.view_rect()
            s = min((v.width() - 80) / (2 * c.radius * 1.2), (v.height() - 80) / (2 * c.radius * 1.2), 3.0)
            self.fly(x, y, max(s, 0.3))
            return
        else:
            self.fit()
            return
        self.fly(n.x, n.y, s)


# 계층 보기 ---------------------------------------------------------------------
class TreeCanvas(Canvas):
    W, H = 176.0, 118.0
    CW, CH = 152.0, 46.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.expanded: set[int] = {0}
        self.pos: dict[int, tuple[float, float]] = {}

    def set_data(self, d):
        self.data = d
        self.expanded = {0}
        self.sel = self.hover = None
        self.relayout()
        QTimer.singleShot(0, self, lambda: self.fit(animate=False))   # 화면이 지워지면(언어 바꾸기 등) 부르지 않음

    def anchor(self):
        return self.pos.get(0, (0.0, 0.0))

    def relayout(self):
        self.pos = fs.layout_tree(self.data, self.expanded, self.W, self.H) if self.data else {}
        self.update()

    def bounds(self):
        if not self.pos:
            return QRectF(-100, -100, 200, 200)
        xs = [p[0] for p in self.pos.values()]
        ys = [p[1] for p in self.pos.values()]
        return QRectF(min(xs) - self.W / 2, min(ys) - 60, max(xs) - min(xs) + self.W, max(ys) - min(ys) + 120)

    def fit(self, animate=True):
        b = self.bounds()
        if self.width() < 10:
            return
        v = self.view_rect()
        s = max(min((v.width() - 40) / b.width(), (v.height() - 40) / b.height(), 1.2), 0.7)
        # 화면보다 넓으면 맨 위 길잡이가 보이게 위쪽에 맞춘다 (나머지는 끌어서 이동)
        cy = b.top() + (v.height() / 2 - 30) / s            # 길잡이(맨 위)가 보이는 칸 위쪽에 오게
        self._user_moved = self._roam = False
        self._fit_scale = s
        self.fly(b.center().x(), cy, s, animate)

    def _rect(self, nid) -> QRectF:
        x, y = self.pos[nid]
        if nid == 0:
            return QRectF(x - 48, y - 48, 96, 96)
        return QRectF(x - self.CW / 2, y - self.CH / 2, self.CW, self.CH)

    def hit(self, pos):
        if not self.data:
            return None
        wx, wy = self.to_world(pos)
        for nid in self.pos:
            if self.data.nodes[nid].kind != "root" and not self.visible_cat(self.data.nodes[nid].cat):
                continue
            if self._rect(nid).adjusted(-2, -2, 2, 14).contains(QPointF(wx, wy)):
                return nid
        return None

    def toggle(self, nid):
        n = self.data.nodes[nid]
        if not any(self.data.nodes[c].kind != "file" for c in n.children):
            return
        if nid in self.expanded:
            stack = [nid]
            while stack:                      # 접으면 아래 펼친 것도 같이 접는다
                i = stack.pop()
                self.expanded.discard(i)
                stack.extend(self.data.nodes[i].children)
            if nid == 0:
                self.expanded.add(0)
        else:
            self.expanded.add(nid)
        self.relayout()

    def collapse_all(self):
        self.expanded = {0}
        self.relayout()
        self.fit()

    def reveal(self, nid):
        """검색 · 지도에서 고른 노드가 보이도록 위 폴더를 펼친다 (파일이면 그 폴더)."""
        n = self.data.nodes[nid]
        if n.kind == "file":
            nid = n.parent
        i = self.data.nodes[nid].parent
        while i is not None:
            self.expanded.add(i)
            i = self.data.nodes[i].parent
        self.relayout()
        x, y = self.pos.get(nid, (0, 0))
        self._roam = self._user_moved = True
        self.fly(x, y, max(self.scale, 0.8))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.paint_bg(p, dots=True)
        d = self.data
        if not d or not self.pos:
            return
        p.translate(self.mid(), self.height() / 2)
        p.scale(self.scale, self.scale)
        p.translate(-self.cx, -self.cy)
        f = QFont(self.font())
        f.setPointSizeF(10)
        fs_ = QFont(self.font())
        fs_.setPointSizeF(8)
        fm = QFontMetricsF(f)
        # 선
        for nid, (x, y) in self.pos.items():
            n = d.nodes[nid]
            if n.parent is None or n.parent not in self.pos or not self.visible_cat(n.cat):
                continue
            px, py = self.pos[n.parent]
            top = y - self.CH / 2
            bot = py + (48 if n.parent == 0 else self.CH / 2 + 8)
            col = tone(d.cats[n.cat].color)
            a = 230 if self.sel in (nid, n.parent) else 150
            pen = QPen(qc(col, a), 1.4)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            path = QPainterPath(QPointF(px, bot))
            path.cubicTo(QPointF(px, bot + 40), QPointF(x, top - 40), QPointF(x, top))
            p.drawPath(path)
        # 노드
        for nid, (x, y) in self.pos.items():
            n = d.nodes[nid]
            if nid == 0:
                r = self._rect(0)
                g = QRadialGradient(r.center(), 70)
                g.setColorAt(0, qc(C["acc"], 90))
                g.setColorAt(1, qc(C["acc"], 0))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawEllipse(r.center(), 70, 70)
                p.setBrush(QColor(C["panel"]))
                p.setPen(QPen(QColor(C["acc"]), 2.4))
                p.drawEllipse(r)
                p.setPen(QPen(qc(C["acc"], 110), 1))
                p.drawEllipse(r.adjusted(5, 5, -5, -5))
                p.setFont(f)
                p.setPen(QColor(C["ink"]))
                p.drawText(r, Qt.AlignCenter, T("내 업무 폴더"))
                self._badge(p, QPointF(x, r.bottom()), f"− {len(d.cats)}", C["acc"], fs_)
                continue
            if not self.visible_cat(n.cat):
                continue
            col = tone(d.cats[n.cat].color)
            r = self._rect(nid)
            path = QPainterPath()
            path.addRoundedRect(r, 9, 9)
            p.fillPath(path, QColor(C["sel"] if nid == self.sel else (C["hover"] if nid == self.hover else C["panel"])))
            p.setPen(QPen(qc(col, 255 if nid in (self.sel, self.hover) or nid in self.matches else 170),
                          2 if nid == self.sel else 1.2))
            p.drawPath(path)
            # 폴더 아이콘 (분류는 채운 점, 폴더는 빈 사각)
            ic = QRectF(r.left() + 12, r.center().y() - 5, 10, 10)
            if n.kind == "cat":
                p.setBrush(QColor(col))
                p.setPen(Qt.NoPen)
                p.drawEllipse(ic)
            else:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(col), 1.4))
                p.drawRoundedRect(ic, 2, 2)
            p.setFont(f)
            p.setPen(QColor(C["ink"]))
            name = fm.elidedText(n.name, Qt.ElideRight, self.CW - 40)
            p.drawText(QRectF(r.left() + 30, r.top(), r.width() - 36, r.height()), Qt.AlignVCenter, name)
            has_kids = any(d.nodes[c].kind != "file" for c in n.children)
            if has_kids:
                txt = "−" if nid in self.expanded else f"+ {sum(1 for c in n.children if d.nodes[c].kind != 'file')}"
            else:
                txt = T("{n}개", n=f"{n.files:,}")
            self._badge(p, QPointF(x, r.bottom()), txt, col, fs_)

    def _badge(self, p, c: QPointF, txt, col, f):
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(txt) + 14
        r = QRectF(c.x() - w / 2, c.y() - 8, w, 16)
        p.setBrush(QColor(C["bg2"]))
        p.setPen(QPen(qc(col, 200), 1))
        p.drawRoundedRect(r, 5, 5)
        p.setFont(f)
        p.setPen(QColor(C["ink"]))
        p.drawText(r, Qt.AlignCenter, txt)


# 목록 보기 ---------------------------------------------------------------------
class ListView(QTreeWidget):
    picked = Signal(int)
    opened = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = None
        self.setColumnCount(4)
        self.setHeaderLabels([T("이름"), T("분류"), T("수정한 날짜"), T("크기")])
        self.setRootIsDecorated(True)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(False)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 120), (2, 110), (3, 80)):
            self.header().setSectionResizeMode(i, QHeaderView.Interactive)
            self.setColumnWidth(i, w)
        self.itemClicked.connect(lambda it, _c: self.picked.emit(it.data(0, Qt.UserRole)))
        self.itemDoubleClicked.connect(lambda it, _c: self.opened.emit(it.data(0, Qt.UserRole)))
        self.itemExpanded.connect(self._fill_kids)
        self.setStyleSheet(f"""
            QTreeWidget {{ background:{C['bg2']}; color:{C['ink']}; border:none; font-size:9pt; outline:0; }}
            QTreeWidget::item {{ height:26px; border:none; }}
            QTreeWidget::item:hover {{ background:{C['hover']}; }}
            QTreeWidget::item:selected {{ background:{C['sel']}; color:{C['ink']}; }}
            QHeaderView::section {{ background:{C['panel']}; color:{C['mut']}; border:none;
                                   border-bottom:1px solid {C['line']}; padding:6px 8px; font-size:8.5pt; }}
            QScrollBar:vertical {{ background:transparent; width:8px; }}
            QScrollBar::handle:vertical {{ background:{C['line2']}; border-radius:4px; min-height:30px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
        """)

    def _item(self, n: fs.Node) -> QTreeWidgetItem:
        d = self.data
        it = QTreeWidgetItem([n.name + ("/" if n.is_dir else ""), d.cats[n.cat].name if n.cat >= 0 else "",
                              ago(n.mtime), T("{n}개", n=f"{n.files:,}") if n.is_dir else human_size(n.size)])
        it.setData(0, Qt.UserRole, n.id)
        col = tone(d.cats[n.cat].color) if n.cat >= 0 else C["acc"]
        it.setIcon(0, _dot_icon(col, square=n.is_dir))
        it.setForeground(1, QColor(col))
        for c in (2, 3):
            it.setForeground(c, QColor(C["mut"]))
        if n.is_dir and n.children:
            it.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        return it

    def _fill_kids(self, it):
        if it.data(1, Qt.UserRole):
            return
        it.setData(1, Qt.UserRole, True)
        n = self.data.nodes[it.data(0, Qt.UserRole)]
        kids = sorted((self.data.nodes[c] for c in n.children), key=lambda m: (m.kind == "file", fs.nat_key(m.name)))
        for m in kids:
            it.addChild(self._item(m))

    def set_data(self, d, hidden=frozenset()):
        self.data = d
        self.show_all(hidden)

    def show_all(self, hidden=frozenset()):
        self.clear()
        if not self.data:
            return
        for ci, c in enumerate(self.data.cats):
            if ci not in hidden:
                self.addTopLevelItem(self._item(self.data.nodes[c.node]))

    def show_results(self, nodes: list[fs.Node]):
        self.clear()
        for n in nodes:
            it = self._item(n)
            it.setChildIndicatorPolicy(QTreeWidgetItem.DontShowIndicator)
            it.setText(0, self.data.rel(n))
            self.addTopLevelItem(it)


def _dot_icon(col, square=False):
    from PySide6.QtGui import QIcon
    pm = QPixmap(24, 24)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if square:
        p.setPen(QPen(QColor(col), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(2.5, 2.5, 7, 7), 1.5, 1.5)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col))
        p.drawEllipse(QRectF(3, 3, 6, 6))
    p.end()
    return QIcon(pm)


# 겹쳐 놓는 판 (분류 목록 · 미리보기 · 확대 단추) ------------------------------------------
def _btn(txt="", tip="", icon=None, checkable=False) -> QToolButton:
    b = QToolButton()
    b.setText(txt)
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    if icon:
        b.setIcon(icons.icon(icon, C["mut"], 16, checked_col=C["ink"]))
        b.setIconSize(QSize(16, 16))
    b.setStyleSheet(f"""
        QToolButton {{ background:transparent; color:{C['mut']}; border:none; border-radius:8px;
                       padding:4px 8px; font-size:8.5pt; }}
        QToolButton:hover {{ background:{C['hover']}; color:{C['ink']}; }}
        QToolButton:checked {{ background:{C['line2']}; color:{C['ink']}; font-weight:bold; }}
        QToolButton::menu-indicator {{ image:none; width:0; }}
    """)
    return b


class Legend(QFrame):
    """분류 필터: 줄을 누르면 그 분류를 표시 / 숨기기."""
    toggled = Signal(int)              # 분류 번호
    all = Signal(bool)                 # 모두 표시 / 모두 숨기기

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("legend")
        self.setStyleSheet(f"QFrame#legend {{ background:{qc(C['panel'], 225).name(QColor.HexArgb)};"
                           f" border:1px solid {C['line']}; border-radius:12px; }}"
                           f"QLabel {{ background:transparent; }}")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(10, 8, 8, 8)
        self.v.setSpacing(1)
        self.head_w = QWidget()
        self.head_w.setStyleSheet("background:transparent;")
        head = QHBoxLayout(self.head_w)
        head.setContentsMargins(0, 0, 0, 0)
        t = QLabel(T("분류"))
        t.setStyleSheet(f"color:{C['sub']}; font-size:8pt; font-weight:bold;")
        head.addWidget(t)
        head.addStretch(1)
        self.setup = _btn(T("설정"), T("분류 설정 — 보여 줄 폴더 · 드라이브와 분류를 고릅니다"))
        head.addWidget(self.setup)
        self.fold = _btn(T("숨기기"), T("분류 목록 숨기기 / 보기"))
        self.fold.clicked.connect(self._fold)
        head.addWidget(self.fold)
        self.v.addWidget(self.head_w)
        al = QHBoxLayout()                       # 표시 n / n   [모두 표시] [모두 숨기기]
        al.setContentsMargins(6, 0, 0, 2)
        al.setSpacing(0)
        self.count = QLabel()
        self.count.setStyleSheet(f"color:{C['sub']}; font-size:8pt;")
        al.addWidget(self.count)
        al.addStretch(1)
        for name, on in (("모두 표시", True), ("모두 숨기기", False)):
            b = _btn(T(name))
            b.clicked.connect(lambda _=False, on=on: self.all.emit(on))
            al.addWidget(b)
        self.v.addLayout(al)
        self.box = QWidget()
        self.box.setStyleSheet("background:transparent;")
        self.rows = QVBoxLayout(self.box)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(0)
        sc = QScrollArea()
        sc.setWidget(self.box)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }"
                         f"QScrollBar:vertical {{ background:transparent; width:6px; }}"
                         f"QScrollBar::handle:vertical {{ background:{C['line2']}; border-radius:3px; }}"
                         "QScrollBar::add-line, QScrollBar::sub-line { height:0; }")
        self.sc = sc
        self.v.addWidget(sc)
        self.folded = False
        self.setFixedWidth(250)

    def _fold(self):
        self.folded = not self.folded
        self.sc.setVisible(not self.folded)
        self.fold.setText(T("보기") if self.folded else T("숨기기"))
        self.adjustSize()
        self.parent() and self.parent().update()
        if hasattr(self.parent(), "zoombar"):
            self.parent().place_overlays()

    def fill(self, d: fs.FolderData, hidden: set[int]):
        n = len(d.cats)
        self.count.setText(T("표시 {a} / {n}", a=n - len([h for h in hidden if h < n]), n=n))
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w:
                w.hide()                         # 지워지기 전까지 새 줄과 겹쳐 보이지 않게
                w.deleteLater()
        fm = QFontMetricsF(self.font())
        for ci, c in sorted(enumerate(d.cats), key=lambda t: fs.nat_key(t[1].name)):
            b = QPushButton()
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(T("누르면 표시 / 숨기기"))
            on = ci not in hidden
            h = QHBoxLayout(b)
            h.setContentsMargins(6, 0, 6, 0)
            h.setSpacing(8)
            dot = QLabel()
            dot.setFixedSize(8, 8)
            dot.setStyleSheet(f"background:{tone(c.color) if on else C['line2']}; border-radius:4px;")
            h.addWidget(dot)
            nm = QLabel(fm.elidedText(c.name, Qt.ElideRight, 138))
            nm.setStyleSheet(f"color:{C['ink'] if on else C['sub']}; font-size:8.5pt;")
            nm.setMinimumWidth(10)
            nm.setToolTip(c.name)
            h.addWidget(nm, 1)
            ct = QLabel(f"{c.count:,}")
            ct.setStyleSheet(f"color:{C['sub']}; font-size:8pt;")
            h.addWidget(ct)
            eye = QLabel()
            eye.setFixedSize(16, 16)
            eye.setPixmap(icons.pixmap("eye" if on else "eye_off", C["ink"] if on else C["sub"], 15))
            h.addWidget(eye)
            b.setFixedHeight(25)
            b.setStyleSheet(f"QPushButton {{ background:transparent; border:none; border-radius:6px; }}"
                            f"QPushButton:hover {{ background:{C['hover']}; }}")
            b.clicked.connect(lambda _=False, ci=ci: self.toggled.emit(ci))
            self.rows.addWidget(b)
        self.rows.addStretch(1)
        self.sc.setFixedHeight(min(25 * len(d.cats) + 4, 430))
        self.adjustSize()


class ChipBar(QWidget):
    """지구본 위 분류 칩: ● 이름 개수. 누르면 지구본이 그 분류로 돌아가며 확대, 다시 누르면 전체 보기,
    오른쪽 버튼은 숨기기. 표시한 분류를 모두 보이게 줄을 늘린다 (아주 많으면 끝에 '외 n개').
    대시보드에서는 첫 줄 오른쪽 끝의 화살표로 줄 전체를 접고(∧) 편다(∨)."""
    FOLD = -2                                    # 접기 단추의 번호 (칩은 0부터, '외 n개' 는 -1)
    toggled = Signal(int)
    focus = Signal(int)
    H, GAP, ROWS = 24, 6, 6

    def __init__(self, parent=None, left=False):
        super().__init__(parent)
        self.left = left                         # 왼쪽 맞춤 (데이터베이스의 구체 보기)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.items, self.boxes = [], []          # (분류 번호, 이름, 개수, 색, 켜짐, 노드) / (QRectF, 번째 또는 -1)
        self.over = None
        self.sel = None                          # 고른 분류 (노드 번호)
        self._dbl = False
        self.folded = not left and str(QSettings("WorkManager", "NexusHub").value(CHIPS_KEY, "1")) == "0"
        self.setFixedHeight(0)

    def fold(self, on: bool):
        """분류 줄 전체를 접거나 편다 (다음에 켜도 기억)."""
        self.folded = on
        QSettings("WorkManager", "NexusHub").setValue(CHIPS_KEY, "0" if on else "1")
        self.over = None
        self.setToolTip("")
        self._layout()

    def select(self, node):
        if node != self.sel:
            self.sel = node
            self.update()

    def fill(self, d, hidden):
        cs = sorted(enumerate(d.cats), key=lambda t: fs.nat_key(t[1].name))      # 숫자 → ABC → 가나다 ('분류' 목록과 같은 순서)
        self.items = [(ci, c.name, f"{c.count:,}", star(c.color), ci not in hidden, c.node) for ci, c in cs
                      if self.left or ci not in hidden]      # 대시보드: 숨긴 분류는 빼고, 데이터베이스: 흐리게 남긴다
        self._layout()

    def _font(self):
        f = QFont(self.font())
        f.setPointSizeF(8.2)
        return f

    def _layout(self):
        fm = QFontMetricsF(self._font())
        W = max(120, self.width() - (24 if self.left else 84))       # 양쪽에 접기 단추 자리
        rows, x = [[]], 0.0
        more_w = 70
        for i, (_ci, name, cnt, _col, _on, _n) in enumerate([] if self.folded else self.items):
            w = 32 + fm.horizontalAdvance(fm.elidedText(name, Qt.ElideRight, 130)) + 6 + fm.horizontalAdvance(cnt)
            last = len(rows) == self.ROWS
            room = W - (more_w if last and i < len(self.items) - 1 else 0)
            if x + w > room and rows[-1]:
                if last:
                    rows[-1].append((-1, more_w - self.GAP, len(self.items) - i))
                    break
                rows.append([])
                x = 0.0
            rows[-1].append((i, w, 0))
            x += w + self.GAP
        self.boxes = []
        for r, row in enumerate(rows):
            tot = sum(w for _i, w, _m in row) + self.GAP * (len(row) - 1)
            x = 0.0 if self.left else (self.width() - tot) / 2
            for i, w, m in row:
                self.boxes.append((QRectF(x, 8 + r * (self.H + 5), w, self.H), i, m))
                x += w + self.GAP
        if not self.left and self.items:
            self.boxes.append((QRectF(self.width() - 34, 8, 30, self.H), self.FOLD, 0))
        h = 8 + len(rows) * (self.H + 5) if self.items else 0
        if h != self.height():
            self.setFixedHeight(h)
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():
            self._layout()

    def _at(self, pos):
        return next((b for b in self.boxes if b[0].contains(pos)), None)

    def mouseMoveEvent(self, e):
        b = self._at(e.position())
        i = b[1] if b else None
        if i != self.over:
            self.over = i
            self.setCursor(Qt.PointingHandCursor if b else Qt.ArrowCursor)
            self.setToolTip((T("분류 줄 펴기") if self.folded else T("분류 줄 접기")) if i == self.FOLD else
                            "" if i is None or i < 0 else self.items[i][1] + "\n" + T("누르면 그 분류로 이동 · 다시 누르면 전체 보기 · 오른쪽 버튼은 표시 / 숨기기"))
            self.update()

    def leaveEvent(self, e):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, e):
        b = self._at(e.position())
        dbl, self._dbl = self._dbl, False
        if b is None or dbl:                     # 두 번 누름의 두 번째는 무시 (갔다가 바로 돌아오지 않게)
            return
        if b[1] == self.FOLD:
            if e.button() == Qt.LeftButton:
                self.fold(not self.folded)
        elif b[1] < 0:
            m = QMenu(self)
            for it in self.items[len(self.items) - b[2]:]:
                m.addAction(f"{it[1]}   {it[2]}", lambda n=it[5]: self.focus.emit(n))
            m.exec(self.mapToGlobal(b[0].bottomLeft().toPoint()))
        elif e.button() == Qt.LeftButton:
            self.focus.emit(self.items[b[1]][5])
        elif e.button() == Qt.RightButton:
            self.toggled.emit(self.items[b[1]][0])

    def contextMenuEvent(self, e):
        e.accept()                               # 오른쪽 버튼은 숨기기 / 보이기로 쓴다

    def mouseDoubleClickEvent(self, e):
        self._dbl = e.button() == Qt.LeftButton

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = self._font()
        p.setFont(f)
        fm = QFontMetricsF(f)
        for r, i, m in self.boxes:
            p.setPen(QPen(QColor(C["line2"] if i == self.over else C["line"]), 1))
            p.setBrush(QColor(C["hover"]) if i == self.over else Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), self.H / 2, self.H / 2)
            y = r.center().y() + (fm.ascent() - fm.descent()) / 2
            if i == self.FOLD:                   # ∧ 접기 · ∨ 펴기
                c, d = r.center(), 2.5 if self.folded else -2.5
                p.setPen(QPen(QColor(C["ink"] if i == self.over else C["mut"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPolyline(QPolygonF([c + QPointF(-5, -d), c + QPointF(0, d), c + QPointF(5, -d)]))
                continue
            if i < 0:
                p.setPen(QColor(C["mut"]))
                p.drawText(r, Qt.AlignCenter, T("외 {n}개", n=m))
                continue
            _ci, name, cnt, col, on, node = self.items[i]
            if node == self.sel:                 # 고른 분류: 제 색 테두리 + 옅은 바탕
                p.setPen(QPen(QColor(tone(col)), 1.4))
                p.setBrush(qc(tone(col), 45))
                p.drawRoundedRect(r.adjusted(.7, .7, -.7, -.7), self.H / 2, self.H / 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col if on else C["line2"]))
            p.drawEllipse(QPointF(r.left() + 13, r.center().y()), 3, 3)
            name = fm.elidedText(name, Qt.ElideRight, 130)
            p.setPen(QColor(C["ink"] if on else C["sub"]))
            p.drawText(QPointF(r.left() + 22, y), name)
            p.setPen(QColor(C["sub"]))
            p.drawText(QPointF(r.left() + 28 + fm.horizontalAdvance(name), y), cnt)


class PathEdit(QPlainTextEdit):
    """미리보기의 경로 칸: 탐색기 주소 줄처럼 고쳐 쓰거나 붙여 넣고 Enter 로 그 폴더 · 파일로 간다 (Esc 는 되돌리기).
    긴 경로는 줄을 바꿔 다 보여 준다."""
    entered = Signal(str)

    def __init__(self):
        super().__init__()
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.setToolTip(T("경로를 고쳐 쓰거나 붙여 넣고 Enter 로 이동 · Esc 로 되돌리기"))
        self.orig = ""
        self.textChanged.connect(self._fit)
        self.set_error(False)

    def set_path(self, path: str, editable=True):
        self.orig = path
        self.setReadOnly(not editable)
        self.blockSignals(True)
        self.setPlainText(path)
        self.blockSignals(False)
        self.set_error(False)
        self._fit()

    def set_error(self, bad: bool):
        col = "#e5484d" if bad else C["bg2"]
        self.setStyleSheet(f"QPlainTextEdit {{ background:{C['bg2']}; color:{C['mut']}; border:1px solid {col};"
                           f" border-radius:8px; padding:3px 5px; font-family:'{MONO}'; font-size:7.8pt; }}"
                           f"QPlainTextEdit:focus {{ color:{C['ink']}; border-color:{'#e5484d' if bad else C['acc']}; }}")

    def _fit(self):
        lines = max(1, int(self.document().documentLayout().documentSize().height()))
        self.setFixedHeight(max(28, int(lines * QFontMetricsF(self.font()).lineSpacing()) + 16))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            if not self.isReadOnly():
                self.entered.emit(self.toPlainText().replace("\n", "").strip())
            return
        if e.key() == Qt.Key_Escape:
            self.set_path(self.orig, not self.isReadOnly())
            self.clearFocus()
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if self.toPlainText() != self.orig and e.reason() != Qt.PopupFocusReason:
            self.set_path(self.orig, not self.isReadOnly())       # Enter 없이 나가면 원래 경로로


class ZoomImage(QScrollArea):
    """미리보기 그림 (그림 파일 · PDF 쪽 · 문서 첫 쪽): 판 너비에 맞춘 것이 100%, 확대하면 끌어서 · 휠로 움직인다.
    Ctrl+휠은 zoom_wheel 로 알린다 (글 미리보기와 같은 배율을 쓰도록 Preview 가 정한다)."""
    zoom_wheel = Signal(int)
    reset = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignCenter)
        self.setFrameShape(QFrame.NoFrame)
        self.lbl = QLabel()
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setStyleSheet("background:transparent; border:none;")
        self.setWidget(self.lbl)
        self.img: QImage | None = None
        self.zoom = 1.0
        self._drag = None
        self.viewport().installEventFilter(self)
        self.viewport().setCursor(Qt.OpenHandCursor)

    def set_image(self, img: QImage | None, zoom: float = 1.0):
        self.img = img
        self.zoom = zoom
        self.horizontalScrollBar().setValue(0)
        self.verticalScrollBar().setValue(0)
        self._render()

    def set_zoom(self, zoom: float):
        if self.img is None:
            self.zoom = zoom
            return
        hs, vs = self.horizontalScrollBar(), self.verticalScrollBar()
        fx = (hs.value() + self.viewport().width() / 2) / max(1, self.lbl.width())
        fy = (vs.value() + self.viewport().height() / 2) / max(1, self.lbl.height())
        self.zoom = zoom
        self._render()
        hs.setValue(int(fx * self.lbl.width() - self.viewport().width() / 2))       # 가운데를 그대로 두고 확대
        vs.setValue(int(fy * self.lbl.height() - self.viewport().height() / 2))

    def _render(self):
        if self.img is None or self.img.isNull():
            self.lbl.clear()
            self.lbl.resize(10, 10)
            return
        vw, vh = max(50, self.viewport().width() - 4), max(50, self.viewport().height() - 4)
        iw, ih = self.img.width(), self.img.height()
        fit = min(vw / iw, vh / ih) if iw >= ih else vw / iw      # 가로 그림은 판 안에 다, 세로(문서 쪽)는 너비에 맞춤
        sc = fit * self.zoom
        dpr = self.devicePixelRatioF()
        w, h = max(1, round(iw * sc)), max(1, round(ih * sc))
        pm = QPixmap.fromImage(self.img.scaled(QSize(round(w * dpr), round(h * dpr)), Qt.KeepAspectRatio,
                                               Qt.SmoothTransformation))
        pm.setDevicePixelRatio(dpr)
        self.lbl.setPixmap(pm)
        self.lbl.resize(max(w, vw), max(h, vh))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._render()

    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.Wheel and e.modifiers() & Qt.ControlModifier:
            self.zoom_wheel.emit(1 if e.angleDelta().y() > 0 else -1)
            return True
        if t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            self._drag = (e.position(), self.horizontalScrollBar().value(), self.verticalScrollBar().value())
            self.viewport().setCursor(Qt.ClosedHandCursor)
            return True
        if t == QEvent.MouseMove and self._drag is not None:
            p0, hx, vy = self._drag
            d = e.position() - p0
            self.horizontalScrollBar().setValue(int(hx - d.x()))
            self.verticalScrollBar().setValue(int(vy - d.y()))
            return True
        if t == QEvent.MouseButtonRelease and self._drag is not None:
            self._drag = None
            self.viewport().setCursor(Qt.OpenHandCursor)
            return True
        if t == QEvent.MouseButtonDblClick:
            self.reset.emit()
            return True
        return super().eventFilter(obj, e)


ZOOMS = (0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)


class Preview(QFrame):
    """오른쪽 미리보기: 분류 · 종류 / 이름 / 경로 / 수정 · 크기 / 열기 · 폴더 · 경로 복사 / 내용 / 들어 있는 항목."""
    picked = Signal(int)
    picked_path = Signal(str)          # 지도에 없는(깊거나 생략된) 항목
    path_entered = Signal(str)         # 경로 칸에 적고 Enter
    closed = Signal()
    back = Signal()

    def __init__(self, opener, parent=None):
        super().__init__(parent)
        self.opener = opener
        self.setObjectName("preview")
        self.setFixedWidth(330)
        self.setStyleSheet(f"""
            QFrame#preview {{ background:{C['panel']}; border:1px solid {C['line']}; border-radius:14px; }}
            QLabel {{ background:transparent; color:{C['ink']}; }}
            QTextBrowser {{ background:{C['bg2']}; color:{C['ink']}; border:1px solid {C['line']}; border-radius:10px;
                            padding:6px; font-size:9pt; selection-background-color:{C['sel']}; }}
            QListWidget {{ background:transparent; color:{C['ink']}; border:none; font-size:8.8pt; outline:0; }}
            QListWidget::item {{ height:24px; border-radius:6px; padding-left:4px; }}
            QListWidget::item:hover {{ background:{C['hover']}; }}
            QScrollBar:vertical {{ background:transparent; width:6px; }}
            QScrollBar::handle:vertical {{ background:{C['line2']}; border-radius:3px; min-height:24px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
        """)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 14, 14)
        v.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.back_btn = _btn("←", T("이전으로 (Backspace · Alt+← · 마우스 뒤로 단추)"))
        self.back_btn.setStyleSheet(self.back_btn.styleSheet() + "QToolButton { font-size:11pt; padding:0 7px; }")
        self.back_btn.clicked.connect(self.back.emit)
        top.addWidget(self.back_btn)
        self.badge = QLabel()
        top.addWidget(self.badge)
        top.addStretch(1)
        x = _btn("", T("닫기"), "close")
        x.clicked.connect(self.closed.emit)
        top.addWidget(x)
        v.addLayout(top)
        self.name = QLabel()
        self.name.setWordWrap(True)
        self.name.setStyleSheet(f"color:{C['ink']}; font-size:11pt; font-weight:bold;")
        v.addWidget(self.name)
        self.path = PathEdit()
        self.path.entered.connect(self.path_entered.emit)
        v.addWidget(self.path)
        self.meta = QLabel()
        self.meta.setStyleSheet(f"color:{C['mut']}; font-size:8.5pt;")
        v.addWidget(self.meta)
        acts = QHBoxLayout()
        acts.setSpacing(4)
        self.b_open = _btn(T("열기"), T("기본 앱으로 열기"), "external")
        self.b_open.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.b_reveal = _btn(T("폴더에서 보기"), T("파일 탐색기에서 보기"), "folder")
        self.b_reveal.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.b_copy = _btn(T("경로 복사"), T("경로를 클립보드에 복사"), "duplicate")
        self.b_copy.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        for b in (self.b_open, self.b_reveal, self.b_copy):
            acts.addWidget(b)
        acts.addStretch(1)
        v.addLayout(acts)
        self.b_open.clicked.connect(lambda: self.node and self.opener(self.node.path))
        self.b_reveal.clicked.connect(lambda: self.node and reveal(self.node.path))
        self.b_copy.clicked.connect(self._copy)
        v.addWidget(self._viewbar())                # 이전 · 다음 쪽 / 축소 · 배율 · 확대 · 맞춤
        self.image = ZoomImage()                    # 그림 · 문서 쪽 (글보다 위)
        self.image.setMinimumHeight(120)
        self.image.setStyleSheet(f"QScrollArea {{ background:{C['bg2']}; border:1px solid {C['line']}; border-radius:10px; }}"
                                 f"QScrollArea > QWidget > QWidget {{ background:{C['bg2']}; }}")
        self.image.zoom_wheel.connect(self._wheel_zoom)
        self.image.reset.connect(lambda: self._set_zoom(1.0))
        v.addWidget(self.image, 4)
        self.body = QTextBrowser()
        self.body.setOpenLinks(False)
        self.body.viewport().installEventFilter(self)
        v.addWidget(self.body, 3)
        self.zoom = 1.0
        self.page = 0
        self._content = None                        # 글 미리보기 다시 그리기용: ("html", html, 그림들) · ("text", 글, md)
        self.list_t = QLabel()
        self.list_t.setStyleSheet(f"color:{C['sub']}; font-size:8pt; font-weight:bold;")
        v.addWidget(self.list_t)
        self.list = QListWidget()
        self.list.setIconSize(QSize(12, 12))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.itemClicked.connect(self._list_clicked)
        self.list.itemDoubleClicked.connect(self._list_double)
        v.addWidget(self.list, 2)
        self.node = None
        self.data = None

    def _list_clicked(self, it):
        v = it.data(Qt.UserRole)
        if isinstance(v, int):
            self.picked.emit(v)
        elif isinstance(v, str):
            self.picked_path.emit(v)                # 지도에 없는 항목: 미리보기만 (두 번 누르면 열기)

    def _list_double(self, it):
        v = it.data(Qt.UserRole)
        path = self.data.nodes[v].path if isinstance(v, int) and self.data is not None else v
        if isinstance(path, str) and path:
            self.opener(path)

    def show_path(self, d: fs.FolderData, path: str):
        """지도에 없는 폴더 · 파일을 미리보기 (디스크에서 바로 읽음)."""
        by_path = self._by_path(d)
        cat, up = -1, os.path.dirname(path)
        while up and up != os.path.dirname(up):
            nid = by_path.get(fs.norm(up))
            if nid is not None:
                cat = d.nodes[nid].cat
                break
            up = os.path.dirname(up)
        try:
            st = os.stat(path)
            size, mt = st.st_size, st.st_mtime
        except OSError:
            size, mt = 0, 0.0
        isdir = os.path.isdir(path)
        v = fs.Node(-1, os.path.basename(path.rstrip("\\/")) or path, path, "dir" if isdir else "file", None, cat, 0,
                    0 if isdir else size, mt)
        self.show_node(d, v)

    def _copy(self):
        if self.node:
            QGuiApplication.clipboard().setText(self.node.path)
            self.b_copy.setText(T("복사함"))
            QTimer.singleShot(1200, lambda: self.b_copy.setText(T("경로 복사")))

    def show_node(self, d: fs.FolderData, n: fs.Node):
        self.data, self.node = d, n
        col = tone(d.cats[n.cat].color) if n.cat >= 0 else C["acc"]
        cat = d.cats[n.cat].name if n.cat >= 0 else T("길잡이")
        self.badge.setText(f"{cat} · {n.type_name()}")
        self.badge.setStyleSheet(f"color:{col}; border:1px solid {col}; border-radius:9px; padding:2px 9px;"
                                 f"font-size:8pt; font-weight:bold;")
        self.name.setText(n.name)
        is_root = n.kind == "root"
        self.path.set_path("\n".join(d.roots) if is_root else n.path, editable=not is_root)
        for b in (self.b_open, self.b_reveal, self.b_copy):
            b.setVisible(not is_root)
        if n.is_dir:
            nd = sum(1 for c in n.children if d.nodes[c].kind != "file")
            self.meta.setText(T("수정  {ago}     ·     파일 {f}개 · 폴더 {d}개 · {size}", ago=ago(n.mtime), f=f"{n.files:,}", d=nd, size=human_size(n.size)))
        else:
            self.meta.setText(T("수정  {ago}     ·     {size}", ago=ago(n.mtime), size=human_size(n.size)))
        self.body.hide()
        self.image.hide()
        self.image.setMinimumHeight(120)
        self.vbar.hide()
        self._content = None
        self.zoom, self.page = 1.0, 0
        # 내용 미리보기
        if is_root:
            self._show_text(fs.guide_markdown(d, depth=1), md=True)
        elif n.is_dir and n.id >= 0:
            g = d.guide_file(n)
            if g:
                self._show_file(g)
        else:
            self._show_file(n)
        # 들어 있는 항목 / 같은 폴더 — 폴더는 디스크에서 바로 읽어 실제 폴더와 똑같이 보여 준다
        #   (세컨드 브레인은 파일이 많으면 일부만 읽으므로, 지도에 없는 항목은 흐리게 · 누르면 바로 열기)
        self.list.clear()
        loose = n.kind == "cat" and fs.norm(n.path) in {fs.norm(r) for r in d.roots}   # '낱개 파일' 분류
        live_dir = None
        if n.id < 0:                                # 지도에 없는 항목
            live_dir = n.path if n.is_dir else os.path.dirname(n.path)
        elif not is_root and not loose:
            live_dir = n.path if n.is_dir else (d.nodes[n.parent].path if n.parent is not None
                                                and d.nodes[n.parent].kind not in ("root",) else None)
            if live_dir is not None and n.parent is not None and not n.is_dir:
                par = d.nodes[n.parent]
                if par.kind == "cat" and fs.norm(par.path) in {fs.norm(r) for r in d.roots}:
                    live_dir = None
        live = self._live(d, live_dir) if live_dir else None
        if live is not None:
            rows = [x for x in live if not (not n.is_dir and fs.norm(x[3]) == fs.norm(n.path))]
            missing = sum(1 for x in rows if x[1] is None)
            if n.is_dir:
                self.list_t.setText(T("들어 있는 항목 {n}", n=len(rows)))
                if n.id < 0:
                    self.meta.setText(T("수정  {ago}     ·     파일 {f}개 · 폴더 {d}개 · {size}", ago=ago(n.mtime),
                                        f=sum(1 for x in rows if not x[2]), d=sum(1 for x in rows if x[2]), size="—"))
                else:                               # 폴더 수는 실제 폴더 기준 (깊은 곳은 지도에 없을 수 있음)
                    self.meta.setText(T("수정  {ago}     ·     파일 {f}개 · 폴더 {d}개 · {size}", ago=ago(n.mtime),
                                        f=f"{n.files:,}", d=sum(1 for x in rows if x[2]), size=human_size(n.size)))
            else:
                self.list_t.setText(T("같은 폴더") + f"  ·  {os.path.basename(live_dir.rstrip(chr(92) + '/'))}  ({len(rows)})")
            if missing:
                self.list_t.setText(self.list_t.text() + "  ·  " + T("지도에 없는 항목 {n}", n=missing))
            for name, nid, is_dir, path, mt in rows[:300]:
                if nid is not None:
                    m = d.nodes[nid]
                    icon = _dot_icon(tone(d.cats[m.cat].color) if m.cat >= 0 else C["acc"], m.is_dir)
                else:
                    icon = _dot_icon(C["mut"], is_dir)
                it = QListWidgetItem(icon, name + ("/" if is_dir else ""))
                it.setData(Qt.UserRole, nid if nid is not None else path)
                tip = f"{name}\n{ago(mt)}"
                if nid is None:
                    it.setForeground(QColor(C["sub"]))
                    tip += "\n" + T("지도에 없는 항목 (너무 깊거나 파일이 많음) · 두 번 누르면 엽니다")
                it.setToolTip(tip)
                self.list.addItem(it)
            self.list_t.setVisible(bool(rows))
            self.list.setVisible(bool(rows))
            return
        if is_root:
            ids = [c.node for c in sorted(d.cats, key=lambda c: fs.nat_key(c.name))]
            self.list_t.setText(T("분류 {n}", n=len(ids)))
        elif n.is_dir:
            ids = sorted(n.children, key=lambda i: (d.nodes[i].kind == "file", fs.nat_key(d.nodes[i].name)))
            self.list_t.setText(T("들어 있는 항목 {n}", n=len(ids)))
        else:
            par = d.nodes[n.parent]
            ids = [i for i in sorted(par.children, key=lambda i: (d.nodes[i].kind == "file", fs.nat_key(d.nodes[i].name)))
                   if i != n.id]
            self.list_t.setText(T("같은 폴더") + f"  ·  {par.name}  ({len(ids)})")
        for i in ids[:200]:
            m = d.nodes[i]
            it = QListWidgetItem(_dot_icon(tone(d.cats[m.cat].color) if m.cat >= 0 else C["acc"], m.is_dir),
                                 m.name + ("/" if m.is_dir else ""))
            it.setData(Qt.UserRole, i)
            it.setToolTip(f"{m.name}\n{ago(m.mtime)}")
            self.list.addItem(it)
        self.list_t.setVisible(bool(ids))
        self.list.setVisible(bool(ids))

    @staticmethod
    def _by_path(d: fs.FolderData) -> dict:
        by_path = getattr(d, "_by_path", None)
        if by_path is None:
            roots = {fs.norm(r) for r in d.roots}
            by_path = {fs.norm(m.path): m.id for m in d.nodes
                       if m.kind in ("dir", "file") or (m.kind == "cat" and fs.norm(m.path) not in roots)}
            d._by_path = by_path
        return by_path

    @staticmethod
    def _live(d: fs.FolderData, path: str):
        """폴더 안 항목을 디스크에서 읽는다: [(이름, 노드 id | None, 폴더인가, 경로, 수정 시각)] (폴더 먼저, 사람 순서)."""
        try:
            with os.scandir(path) as it:
                es = [e for e in it if not fs._hidden(e)]
        except OSError:
            return None
        by_path = Preview._by_path(d)
        out = []
        for e in es:
            try:
                is_dir = e.is_dir(follow_symlinks=False)
                if is_dir and e.name.lower() in fs.SKIP:
                    continue
                mt = e.stat(follow_symlinks=False).st_mtime
            except OSError:
                continue
            out.append((e.name, by_path.get(fs.norm(e.path)), is_dir, e.path, mt))
        out.sort(key=lambda x: (not x[2], fs.nat_key(x[0])))
        return out

    def _show_text(self, txt, md=False):
        self.body.show()
        self._content = ("text", txt, md)
        self._render_body()
        self.body.verticalScrollBar().setValue(0)

    # 보기 막대: 쪽 넘기기 · 확대 / 축소 -------------------------------------------------
    def _viewbar(self):
        self.vbar = QWidget()
        h = QHBoxLayout(self.vbar)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self.b_prev = _btn("", T("이전 쪽 (Ctrl+PgUp)"), "chevron_l")
        self.b_next = _btn("", T("다음 쪽 (Ctrl+PgDn)"), "chevron_r")
        self.page_l = QLabel()
        self.page_l.setStyleSheet(f"color:{C['sub']}; font-size:8.5pt;")
        self.page_l.setAlignment(Qt.AlignCenter)
        self.page_l.setMinimumWidth(56)
        self.b_prev.clicked.connect(lambda: self._go_page(self.page - 1))
        self.b_next.clicked.connect(lambda: self._go_page(self.page + 1))
        for w in (self.b_prev, self.page_l, self.b_next):
            h.addWidget(w)
        h.addStretch(1)
        self.b_zout = _btn("−", T("축소 (Ctrl+휠 아래 · Ctrl+−)"))
        self.b_zin = _btn("+", T("확대 (Ctrl+휠 위 · Ctrl++)"))
        for b in (self.b_zout, self.b_zin):
            b.setStyleSheet(b.styleSheet() + "QToolButton { font-size:11pt; padding:0 8px; }")
        self.zoom_l = QToolButton()
        self.zoom_l.setToolTip(T("눌러서 맞춤 (100%)"))
        self.zoom_l.setCursor(Qt.PointingHandCursor)
        self.zoom_l.setStyleSheet(f"QToolButton {{ background:transparent; color:{C['sub']}; border:none; font-size:8.5pt;"
                                  f" min-width:40px; }} QToolButton:hover {{ color:{C['ink']}; }}")
        self.b_fit = _btn(T("맞춤"), T("판 너비에 맞춤 (Ctrl+0)"))
        self.b_zout.clicked.connect(lambda: self._step_zoom(-1))
        self.b_zin.clicked.connect(lambda: self._step_zoom(1))
        self.zoom_l.clicked.connect(lambda: self._set_zoom(1.0))
        self.b_fit.clicked.connect(lambda: self._set_zoom(1.0))
        for w in (self.b_zout, self.zoom_l, self.b_zin, self.b_fit):
            h.addWidget(w)
        from PySide6.QtGui import QKeySequence, QShortcut
        for keys, fn in ((("Ctrl++", "Ctrl+="), lambda: self._step_zoom(1)), (("Ctrl+-",), lambda: self._step_zoom(-1)),
                         (("Ctrl+0",), lambda: self._set_zoom(1.0)), (("Ctrl+PgUp",), lambda: self._go_page(self.page - 1)),
                         (("Ctrl+PgDown",), lambda: self._go_page(self.page + 1))):
            for k in keys:
                sc = QShortcut(QKeySequence(k), self)
                sc.setContext(Qt.WidgetWithChildrenShortcut)
                sc.activated.connect(fn)
        self.vbar.hide()
        return self.vbar

    def _update_vbar(self, pages: int = 0, unit: str = ""):
        multi = pages > 1
        for w in (self.b_prev, self.page_l, self.b_next):
            w.setVisible(multi)
        if multi:
            self.page_l.setText(f"{self.page + 1} / {pages}")
            self.page_l.setToolTip(T("전체 {n}{u}", n=pages, u=unit))
            self.b_prev.setEnabled(self.page > 0)
            self.b_next.setEnabled(self.page < pages - 1)
        self.zoom_l.setText(f"{round(self.zoom * 100)}%")
        self.vbar.show()

    def _step_zoom(self, d: int):
        if not self.vbar.isVisible():
            return
        i = min(range(len(ZOOMS)), key=lambda k: abs(ZOOMS[k] - self.zoom))
        self._set_zoom(ZOOMS[max(0, min(len(ZOOMS) - 1, i + d))])

    def _wheel_zoom(self, d: int):
        self._step_zoom(d)

    def _set_zoom(self, z: float):
        if not self.vbar.isVisible() or abs(z - self.zoom) < 1e-6:
            return
        self.zoom = z
        self.zoom_l.setText(f"{round(z * 100)}%")
        if self.image.isVisible():
            self.image.set_zoom(z)
        if self.body.isVisible() and self._content is not None:
            sb = self.body.verticalScrollBar()
            frac = sb.value() / max(1, sb.maximum())
            self._render_body()
            sb.setValue(int(frac * sb.maximum()))

    def _go_page(self, p: int):
        n = getattr(self, "_doc_node", None)
        if n is None or not self.b_next.isVisible():
            return
        pages = getattr(self, "_pages", 0)
        if not 0 <= p < pages or p == self.page:
            return
        self.page = p
        self._show_doc(n)

    def eventFilter(self, obj, e):
        if obj is self.body.viewport() and e.type() == QEvent.Wheel and e.modifiers() & Qt.ControlModifier:
            if self.vbar.isVisible():
                self._step_zoom(1 if e.angleDelta().y() > 0 else -1)
            return True                              # QTextBrowser 기본 Ctrl+휠 글꼴 바꾸기는 쓰지 않음
        return super().eventFilter(obj, e)

    def _render_body(self):
        """저장해 둔 글 미리보기를 지금 배율로 다시 그린다."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QTextDocument
        kind, a, b = self._content
        doc = self.body.document()
        if kind == "html":
            for name, img in b.items():
                doc.addResource(QTextDocument.ImageResource, QUrl(name), img)
            self.body.setHtml(a)
            for name, img in b.items():        # setHtml 이 비우는 판도 있어 다시 넣는다
                doc.addResource(QTextDocument.ImageResource, QUrl(name), img)
        elif b:
            self.body.setMarkdown(a)
            self._tame_headings()
        else:
            self.body.setPlainText(a)
        if abs(self.zoom - 1.0) > 1e-6:
            _scale_doc(doc, self.zoom, self.body.font().pointSizeF())

    def _tame_headings(self):
        """마크다운 제목이 좁은 판에서 너무 크지 않게."""
        from PySide6.QtGui import QTextCharFormat, QTextCursor, QTextFormat
        doc = self.body.document()
        b = doc.begin()
        while b.isValid():
            lvl = b.blockFormat().headingLevel()
            if lvl:
                cur = QTextCursor(b)
                cur.setPosition(b.position() + max(0, b.length() - 1), QTextCursor.KeepAnchor)
                fmt = QTextCharFormat()
                fmt.setProperty(QTextFormat.FontSizeAdjustment, 0)
                fmt.setFontPointSize({1: 12.5, 2: 11, 3: 10}.get(lvl, 9.5))
                cur.mergeCharFormat(fmt)
            b = b.next()

    def _show_file(self, n: fs.Node):
        ext = n.ext
        if ext in fs.IMAGE_EXTS and n.size < 60_000_000:
            from PySide6.QtGui import QImageReader
            r = QImageReader(n.path)
            r.setAutoTransform(True)
            sz = r.size()
            if sz.isValid() and max(sz.width(), sz.height()) > 4000:     # 아주 큰 그림은 줄여서 읽는다
                k = 4000 / max(sz.width(), sz.height())
                r.setScaledSize(QSize(int(sz.width() * k), int(sz.height() * k)))
            img = r.read()
            if not img.isNull():
                self.image.setMinimumHeight(260)
                self.image.show()
                self.image.set_image(img, self.zoom)
                self._update_vbar()
                return
        if ext in docpreview.DOC_EXTS and n.size < 200_000_000:
            if self._show_doc(n):
                return
        if ext in fs.TEXT_EXTS:
            try:
                with open(n.path, "r", encoding="utf-8", errors="replace") as f:
                    txt = f.read(30000)
                self._show_text(txt, md=ext == ".md")
                self._update_vbar()
                return
            except OSError:
                pass
        self.body.show()
        self.body.setHtml(f"<div style='color:{C['sub']};padding:18px 6px;text-align:center'>"
                          + T("이 형식({t})은 미리보기가 없습니다.<br>두 번 누르거나 <b>열기</b>로 여세요.", t=n.type_name()) + "</div>")

    def _show_doc(self, n: fs.Node) -> bool:
        """문서 한 쪽(self.page)을 보여 준다. 못 만들면 False."""
        ext = n.ext
        pv = docpreview.preview(n.path, ext, n.mtime, self.page)
        if pv is None:
            return False
        self.page = pv.page
        self._pages = pv.pages
        self._doc_node = n
        if pv.image is not None:
            self.image.setMinimumHeight(250)
            self.image.show()
            self.image.set_image(pv.image, self.zoom)
        else:
            self.image.hide()
            self.image.set_image(None)
        if pv.html:
            self.body.show()
            self._content = ("html", f"<div style='font-size:8.8pt'>{pv.html}</div>", pv.images)
            self._render_body()
            self.body.verticalScrollBar().setValue(0)
        else:
            self.body.hide()
            self._content = None
        unit = T("슬라이드") if ext == ".pptx" else (T("시트") if ext in (".xlsx", ".xlsm") else T("쪽"))
        self._update_vbar(pv.pages, unit)
        return True


def _scale_doc(doc, z: float, base_pt: float):
    """글 미리보기 확대 · 축소: 글자 크기와 그림 크기에 배율을 곱한다."""
    from PySide6.QtGui import QTextCharFormat, QTextCursor
    f = doc.defaultFont()
    f.setPointSizeF(max(4.0, (base_pt if base_pt > 0 else 9.0) * z))
    doc.setDefaultFont(f)
    frags = []
    b = doc.begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            fr = it.fragment()
            if fr.isValid():
                frags.append((fr.position(), fr.length(), fr.charFormat()))
            it += 1
        b = b.next()
    cur = QTextCursor(doc)
    cur.beginEditBlock()
    for pos, ln, fmt in frags:
        cur.setPosition(pos)
        cur.setPosition(pos + ln, QTextCursor.KeepAnchor)
        if fmt.isImageFormat():
            im = fmt.toImageFormat()
            if im.width() > 0:
                im.setWidth(im.width() * z)
            if im.height() > 0:
                im.setHeight(im.height() * z)
            cur.setCharFormat(im)
        else:
            ps = fmt.fontPointSize()
            nf = QTextCharFormat()
            nf.setFontPointSize(max(4.0, (ps if ps > 0 else (base_pt if base_pt > 0 else 9.0)) * z))
            cur.mergeCharFormat(nf)
    cur.endEditBlock()


# 길잡이 전체 ------------------------------------------------------------------
class FolderGuide(QFrame):
    """대시보드 가운데 카드 안에 넣는 길잡이 맵 (크게 보기 창에서도 같은 것을 쓴다)."""
    stats_changed = Signal(str)

    def __init__(self, opener=None, big=False, parent=None, on_big=None):
        super().__init__(parent)
        self.on_big = on_big                  # '새 창에서 보기' 를 누르면 (대시보드 전체 창을 연다)
        from app import theme
        set_palette(theme.dark_mode)          # 만들 때의 라이트 · 다크 모드로 그린다 (모드를 바꾸면 대시보드가 새로 만든다)
        self.dark = theme.dark_mode
        self.opener = opener or self._open_default
        self.big = big
        self.st = store()
        self.data: fs.FolderData | None = None
        self.hidden: set[int] = set()
        self.setObjectName("guide")
        self.setStyleSheet(f"QFrame#guide {{ background:{C['bg2']}; border-radius:14px; }}")
        self.setMinimumSize(420, 380)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._toolbar())
        self.stack = QStackedWidget()
        self.map = MapCanvas()
        self.tree = TreeCanvas()
        self.list = ListView()
        for w in (self.map, self.tree, self.list):
            self.stack.addWidget(w)
            w.picked.connect(self.pick)
            w.opened.connect(self.open_node)
        self.chips = ChipBar()
        self.chips.toggled.connect(self.toggle_cat)
        self.chips.focus.connect(self.goto_cat)
        v.addWidget(self.chips)
        v.addWidget(self.stack, 1)
        # 겹쳐 놓는 판
        self.legend = Legend(self)
        self.legend.toggled.connect(self.toggle_cat)
        self.legend.all.connect(self.show_cats)
        self.legend.head_w.hide()            # 제목 · 설정 · 보기 단추는 위 도구 줄로 옮김
        self.legend.folded = True            # 분류는 지구본 위 칩으로 보인다. 이 목록은 '분류' 단추를 누르면 펼침
        cat = QFrame()
        cat.setObjectName("seg")
        cat.setStyleSheet(f"QFrame#seg {{ background:{C['panel2']}; border-radius:10px; }}")
        ch = QHBoxLayout(cat)
        ch.setContentsMargins(3, 3, 3, 3)
        ch.setSpacing(2)
        self.cat_btn = _btn(T("분류"), T("분류 표시 / 숨기기"), checkable=True)
        self.cat_btn.setChecked(not self.legend.folded)
        self.cat_btn.clicked.connect(self._toggle_legend)
        ch.addWidget(self.cat_btn)
        setup = _btn(T("설정"), T("분류 설정 — 보여 줄 폴더 · 드라이브와 분류를 고릅니다"))
        setup.clicked.connect(self.open_setup)
        ch.addWidget(setup)
        self.cat_bar = cat
        cat.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.cat_slot.addWidget(cat)
        self.preview = Preview(self.opener, self)
        self.preview.picked.connect(self.pick)
        self.preview.closed.connect(self.close_preview)
        from PySide6.QtGui import QKeySequence, QShortcut
        self._esc = QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self._on_esc)     # Esc: 미리보기 창 닫기
        self._esc.setContext(Qt.WidgetWithChildrenShortcut)
        self._esc.setEnabled(False)                    # 미리보기가 떠 있을 때만 (없으면 Esc 를 가로채지 않는다)
        self.preview.installEventFilter(self)
        self.preview.back.connect(self.go_back)
        self.preview.picked_path.connect(self.pick_path)
        self.preview.path_entered.connect(self.go_path)
        self.hist: list[int] = []            # 이전에 본 노드 (뒤로)
        self.fwd: list[int] = []             # 뒤로 간 뒤 앞으로
        self.cur: int | str | None = None
        for w in (self, self.map, self.tree, self.list.viewport(), self.preview, self.preview.list.viewport(),
                  self.preview.body.viewport(), self.preview.image):
            w.installEventFilter(self)       # 마우스 뒤로 · 앞으로 단추
        self.preview.hide()
        self.zoombar = self._zoombar()
        self.zoombar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.zoom_slot.addWidget(self.zoombar)
        self.results = QListWidget(self)
        self.results.setStyleSheet(f"""
            QListWidget {{ background:{C['panel']}; color:{C['ink']}; border:1px solid {C['line2']};
                           border-radius:10px; padding:4px; font-size:8.8pt; outline:0; }}
            QListWidget::item {{ height:26px; border-radius:6px; padding-left:4px; }}
            QListWidget::item:hover, QListWidget::item:selected {{ background:{C['sel']}; }}
        """)
        self.results.setIconSize(QSize(12, 12))
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setTextElideMode(Qt.ElideMiddle)
        self.results.itemClicked.connect(lambda it: self._choose(it.data(Qt.UserRole)))
        self.results.hide()
        self.status = QLabel(self)
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color:{C['mut']}; background:transparent; font-size:9.5pt;")
        self.empty_btn = QPushButton(T("업무 폴더 추가"), self)
        self.empty_btn.setCursor(Qt.PointingHandCursor)
        self.empty_btn.setStyleSheet(f"QPushButton {{ background:{C['acc']}; color:{C['on_acc']}; border:none; border-radius:14px;"
                                     f" padding:7px 18px; font-weight:bold; }}")
        self.empty_btn.clicked.connect(self.open_setup)
        self.empty_btn.hide()
        self.st.loaded.connect(self.set_data)
        # lambda 로 이으면 이 화면이 지워져도 연결이 남아 화면 전체(지도 데이터 포함)가 메모리에 계속 남고,
        # 다시 살펴볼 때 지워진 글자칸을 건드려 오류가 났다 → 메서드로 이어 화면과 함께 끊기게 한다
        self.st.started.connect(self._scan_started)
        self.st.progress.connect(self._progress)     # 다른 스레드에서 옴: 메서드로 이어야 화면 스레드에서 실행된다
        self.map.view_changed.connect(self._view_changed)
        self.set_view(0)
        if self.st.data is not None:
            QTimer.singleShot(0, lambda: self.set_data(self.st.data))
        elif self.st.busy:
            self._status(T("업무 폴더를 살펴보는 중…"))
        else:
            QTimer.singleShot(300, self.st.load)

    # 구성 -----------------------------------------------------------------
    def _toolbar(self):
        bar = QFrame()
        bar.setObjectName("gbar")
        bar.setStyleSheet(f"QFrame#gbar {{ background:transparent; border:none; }}")
        h = QHBoxLayout(bar)
        h.setContentsMargins(0, 4, 0, 4)
        h.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("파일 · 폴더 · 본문 검색"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icons.icon("search", C["sub"], 16), QLineEdit.LeadingPosition)
        self.search.setStyleSheet(f"QLineEdit {{ background:{C['bg2']}; color:{C['ink']}; border:1px solid {C['line2']};"
                                  f" border-radius:15px; padding:5px 10px; font-size:9pt; }}"
                                  f"QLineEdit:focus {{ border-color:{C['acc']}; }}")
        self.search.setMinimumWidth(150)
        self.search.setMaximumWidth(360)
        self.search.textChanged.connect(self._on_search)
        self.search.returnPressed.connect(self._search_enter)
        self.search.installEventFilter(self)
        h.addWidget(self.search, 1)
        # 검색창 옆 빈자리에 도구를 둔다: 분류 · 설정 (왼쪽), 회전 · 속도 (오른쪽) — 지도 위를 가리지 않게
        self.cat_slot = QHBoxLayout()
        h.addLayout(self.cat_slot)
        h.addStretch(0)
        self.zoom_slot = QHBoxLayout()
        h.addLayout(self.zoom_slot)
        seg = QFrame()
        seg.setObjectName("seg")
        seg.setStyleSheet(f"QFrame#seg {{ background:{C['bg2']}; border-radius:10px; }}")
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(3, 3, 3, 3)
        sh.setSpacing(2)
        self.view_btns = []
        for i, t in enumerate((T("지도"), T("계층"), T("목록"))):
            b = _btn(T(t), T("{t} 보기", t=T(t)), checkable=True)
            b.clicked.connect(lambda _=False, i=i: self.set_view(i))
            sh.addWidget(b)
            self.view_btns.append(b)
        h.addWidget(seg)
        more = _btn("", T("더 보기"), "more")
        self.menu = QMenu(more)
        self.menu.aboutToShow.connect(self._fill_menu)
        more.setMenu(self.menu)
        more.setPopupMode(QToolButton.InstantPopup)
        h.addWidget(more)
        if not self.big:
            ex = _btn("", T("새 창에서 보기"), "external")
            ex.clicked.connect(self.open_big)
            h.addWidget(ex)
        return bar

    def _zoombar(self):
        f = QFrame()
        f.setObjectName("zbar")
        f.setStyleSheet(f"QFrame#zbar {{ background:{C['bg2']}; border-radius:10px; }}")
        h = QHBoxLayout(f)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(0)
        # 도구 막대 표시 / 숨기기: 숨기면 이 작은 단추 하나만 남는다 (상태는 기억)
        self.bar_shown = QSettings("WorkManager", "NexusHub").value("dashboard/brain_bar", "1") != "0"
        self.bar_btn = _btn("", "")
        self.bar_btn.clicked.connect(lambda: self._set_bar(not self.bar_shown))
        h.addWidget(self.bar_btn)
        self.bar_items = []
        self.spin_btn = _btn("", T("자동 회전 켜기 / 끄기  ·  지구본을 왼쪽 버튼으로 잡아 끌면 직접 돌립니다 (Shift + 끌기: 옮기기)"),
                             checkable=True)
        self.spin_btn.clicked.connect(self._toggle_spin)
        h.addWidget(self.spin_btn)
        self.bar_items.append(self.spin_btn)
        # 회전 속도 막대: 0.1 ~ 2.0 (1.0 = 기본, 2.0 = 예전 v2.9.1 속도)
        from PySide6.QtWidgets import QSlider
        self.speed_box = QWidget()
        sb = QHBoxLayout(self.speed_box)
        sb.setContentsMargins(6, 0, 4, 0)
        sb.setSpacing(6)
        sl = QLabel(T("속도"))
        sl.setStyleSheet(f"color:{C['mut']}; font-size:8pt; background:transparent;")
        sb.addWidget(sl)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 20)                     # 0.1 단위
        self.speed.setPageStep(1)
        self.speed.setFixedWidth(110)
        self.speed.setToolTip(T("회전 속도 0.1 ~ 2.0배 (1.0 = 기본)  ·  두 번 누르면 1.0 으로"))
        self.speed.setStyleSheet(f"""
            QSlider::groove:horizontal {{ height:4px; background:{C['line2']}; border-radius:2px; }}
            QSlider::sub-page:horizontal {{ background:{C['acc']}; border-radius:2px; }}
            QSlider::handle:horizontal {{ width:12px; height:12px; margin:-5px 0; border-radius:6px;
                                         background:{C['ink']}; border:2px solid {C['acc']}; }}
        """)
        self.speed.setValue(round(self.map.speed * 10))
        self.speed.valueChanged.connect(self._speed_changed)
        self.speed.mouseDoubleClickEvent = lambda e: self.speed.setValue(10)
        sb.addWidget(self.speed)
        self.speed_lbl = QLabel()
        self.speed_lbl.setFixedWidth(34)
        self.speed_lbl.setStyleSheet(f"color:{C['ink']}; font-size:8pt; font-weight:bold; background:transparent;")
        sb.addWidget(self.speed_lbl)
        self._speed_changed(self.speed.value())
        h.addWidget(self.speed_box)
        self.bar_items.append(self.speed_box)
        self.collapse_btn = _btn(T("모두 접기"), T("계층을 모두 접기"))
        self.collapse_btn.clicked.connect(lambda: self.tree.collapse_all())
        h.addWidget(self.collapse_btn)
        self.bar_items.append(self.collapse_btn)
        return f

    def _set_bar(self, shown):
        self.bar_shown = shown
        QSettings("WorkManager", "NexusHub").setValue("dashboard/brain_bar", "1" if shown else "0")
        self._bar_vis()
        self.place_overlays()

    def _bar_vis(self):
        # 회전 · 속도는 ⋯ 메뉴 '효과 설정' 으로 옮겨서 지도 위 막대(›, 회전 멈춤, 속도)는 없앴다 (사용자 2026-12-17).
        # 막대 칸에는 계층 보기의 '모두 접기' 만 남는다.
        i = self.stack.currentIndex()
        self.bar_btn.setVisible(False)
        self.spin_btn.setVisible(False)
        self.speed_box.setVisible(False)
        self.collapse_btn.setVisible(i == 1)
        if hasattr(self, "zoombar"):
            self.zoombar.setVisible(i == 1)
        if hasattr(self, "zoombar"):                   # 숨기면 막대 칸도 '‹ 도구' 단추 크기로 줄인다
            self.zoombar.layout().invalidate()
            self.zoombar.adjustSize()
            self.zoombar.updateGeometry()

    def _legend_vis(self):
        has = self.data is not None and bool(self.data.cats)
        i = self.stack.currentIndex()
        self.cat_bar.setVisible(i == 0)
        self.chips.setVisible(i == 0 and has)
        self.legend.setVisible(i == 0 and has and not self.legend.folded)

    def _toggle_legend(self):
        self.legend.folded = not self.cat_btn.isChecked()
        self._legend_vis()
        self.place_overlays()

    def _toggle_spin(self):
        self.map.set_spin(not self.map.spin)
        self._spin_label()

    def _speed_changed(self, v):
        self.map.set_speed(v / 10)
        self.speed_lbl.setText(f"{v / 10:.1f}x")

    def _spin_label(self):
        self.spin_btn.setChecked(self.map.spin)
        self.spin_btn.setText(T("회전 멈춤") if self.map.spin else T("회전"))

    def _fill_menu(self):
        m = self.menu
        m.clear()
        m.addAction(T("분류 설정 (폴더 · 드라이브 · 분류 고르기)…"), self.open_setup)
        m.addAction(T("업무 폴더 추가…"), self.add_root)
        roots = self.st.roots()
        m.addAction(T("다시 살펴보기 (새로 고침)"), lambda: self.st.load(force=True))
        m.addSeparator()
        a = m.addAction(T("길잡이 문서 만들기 (.md)…"), self.export_guide)
        a.setEnabled(self.data is not None and bool(self.data.cats))
        if not self.big:
            m.addAction(T("새 창에서 보기"), self.open_big)
        m.addAction(T("효과 설정 (회전 · 박동 속도)…"), self.open_effects)
        m.addSeparator()
        info = m.addAction(T("등록 폴더: ") + (" · ".join(os.path.basename(r.rstrip('\\/')) or r for r in roots) or T("없음")))
        info.setEnabled(False)

    def open_effects(self):
        EffectsDialog(self, self.map).exec()
        self._spin_label()

    def _canvas(self) -> Canvas:
        w = self.stack.currentWidget()
        return w if isinstance(w, Canvas) else self.map

    # 데이터 ---------------------------------------------------------------
    def set_data(self, d: fs.FolderData):
        self.data = d
        off = set(self._hidden_names())                      # 번호는 다시 살펴볼 때 바뀔 수 있어 이름으로 기억한다
        self.hidden = {i for i, c in enumerate(d.cats) if c.name in off}
        self.chips.select(None)
        for w in (self.map, self.tree):
            w.hidden = self.hidden
            w.matches = set()
            w.set_data(d)
        self.list.set_data(d, self.hidden)
        self.legend.fill(d, self.hidden)
        self.chips.fill(d, self.hidden)
        self.preview.hide()
        has = bool(d.cats)
        self._legend_vis()
        if not has:
            self._status(T("등록한 업무 폴더가 없거나 비어 있습니다.\n자주 쓰는 업무 폴더를 추가해 주세요."), button=True)
        else:
            self._status("")
        nd = sum(1 for n in d.nodes if n.kind in ("dir", "cat"))
        nf = sum(1 for n in d.nodes if n.kind == "file")
        msg = T("분류 {c} · 폴더 {d} · 파일 {f}", c=len(d.cats), d=f"{nd:,}", f=f"{nf:,}")
        if getattr(d, "partial", False):
            msg += T(" (한도를 넘은 폴더 · 파일은 생략)")
        elif d.skipped:
            msg += T(" (+{n} 생략)", n=f"{d.skipped:,}")
        self.stats_changed.emit(msg)
        if self.search.text():
            self._on_search(self.search.text())
        self.place_overlays()

    def _progress(self, n):
        self._status(T("업무 폴더를 살펴보는 중…  파일 {n}개", n=f"{n:,}"))

    def release(self):
        """화면을 지우기 전에 부른다: 지도 데이터 · 그림 캐시를 놓아 Python 쪽에 남은 참조가 있어도 메모리가 크게 남지 않게."""
        for sig, slot in ((self.st.loaded, self.set_data), (self.st.started, self._scan_started),
                          (self.st.progress, self._progress)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        try:
            self.map._timer.stop()
            if self.map._gl is not None:
                self.map._gl.free()
        except RuntimeError:
            pass
        for w in (self.map, self.tree):
            for k in ("data", "_cache", "_names", "_names_img", "_backdrop", "_over", "_dir_nodes"):
                if k in w.__dict__:
                    w.__dict__[k] = None
            if "_groups" in w.__dict__:
                w.__dict__["_groups"] = []
            if "_lbl" in w.__dict__:
                w.__dict__["_lbl"] = {}
        self.data = None

    def _scan_started(self):
        self._status(T("업무 폴더를 살펴보는 중…"))

    def _status(self, txt, button=False):
        self.status.setText(txt)
        self.status.setVisible(bool(txt))
        self.empty_btn.setVisible(button)
        self.place_overlays()

    # 동작 -----------------------------------------------------------------
    def set_view(self, i):
        self.stack.setCurrentIndex(i)
        for j, b in enumerate(self.view_btns):
            b.setChecked(j == i)
        self._bar_vis()
        self._spin_label()
        self._legend_vis()
        if i == 1 and self.preview.node is not None and self.preview.isVisible():
            self.tree.reveal(self.preview.node.id)
        self.place_overlays()

    def goto_cat(self, nid):
        """위쪽 분류 칩: 그 분류로 돌아가며 확대. 이미 고른 분류면 고른 것을 풀고 전체 보기로."""
        if self.data is None:
            return
        ci = self.data.nodes[nid].cat
        if self.map.sel == nid:
            self.close_preview()
            self.map.sel = self.tree.sel = None
            self.chips.select(None)
            self.map.fit()
            return
        if ci in self.hidden:
            self.toggle_cat(ci)
        if self.preview.isVisible():             # 미리보기를 열어 둔 채면 내용도 따라간다
            self.pick(nid)
        self.tree.sel = nid
        self.map.goto(ci)
        self.chips.select(nid)

    def pick(self, nid, record=True):
        if self.data is None or nid is None:
            return
        n = self.data.nodes[nid]
        if record and self.cur is not None and self.cur != nid and self.preview.isVisible():
            self.hist.append(self.cur)
            del self.hist[:-50]
            self.fwd.clear()
        self.cur = nid
        if n.cat >= 0 and n.cat in self.hidden:
            self.toggle_cat(n.cat)
        for w in (self.map, self.tree):
            w.sel = nid
            w.update()
        self.chips.select(nid)
        if self.stack.currentIndex() == 1 and nid in self.tree.pos:
            self.tree.toggle(nid)
        self.preview.show_node(self.data, n)
        self.preview.back_btn.setEnabled(bool(self.hist) or n.parent is not None)
        self.preview.show()
        self.preview.raise_()
        self.place_overlays()
        self._grab_focus()

    def pick_path(self, path, record=True):
        """지도에 없는 항목(깊은 폴더 · 생략된 파일)을 미리보기로 연다."""
        if self.data is None:
            return
        if record and self.cur is not None and self.cur != path:
            self.hist.append(self.cur)
            del self.hist[:-50]
            self.fwd.clear()
        self.cur = path
        self.preview.show_path(self.data, path)
        self.preview.back_btn.setEnabled(True)
        self.preview.show()
        self.preview.raise_()
        self.place_overlays()
        self._grab_focus()

    def go_path(self, path: str):
        """경로 칸에 적은 곳으로 간다 (지도에 있으면 그 점, 없으면 디스크에서 바로 읽어서)."""
        if self.data is None:
            return
        path = os.path.expandvars(os.path.expanduser(path.strip().strip('"').strip("'")))
        if not path or not os.path.exists(path):
            self.preview.path.set_error(True)
            self.preview.path.setToolTip(T("이 경로를 찾을 수 없습니다: {p}", p=path))
            return
        path = os.path.normpath(path)
        self.preview.path.setToolTip(T("경로를 고쳐 쓰거나 붙여 넣고 Enter 로 이동 · Esc 로 되돌리기"))
        nid = Preview._by_path(self.data).get(fs.norm(path))
        if nid is not None:
            self.pick(nid)
        else:
            self.pick_path(path)

    def go_back(self):
        """이전에 보던 곳으로. 기록이 없으면 한 단계 위 폴더로."""
        if self.data is None or self.cur is None:
            return
        if self.hist:
            nid = self.hist.pop()
        elif isinstance(self.cur, str):            # 지도에 없는 곳: 위 폴더 (지도에 있으면 그 노드)
            up = os.path.dirname(self.cur.rstrip("\\/"))
            nid = Preview._by_path(self.data).get(fs.norm(up), up)
        else:
            nid = self.data.nodes[self.cur].parent
            if nid is None:
                return
        self.fwd.append(self.cur)
        self._jump(nid)

    def go_forward(self):
        if self.fwd and self.data is not None and self.cur is not None:
            self.hist.append(self.cur)
            self._jump(self.fwd.pop())

    def _jump(self, nid):
        if isinstance(nid, str):
            self.pick_path(nid, record=False)
            return
        if nid >= len(self.data.nodes):
            return
        self.pick(nid, record=False)
        if self.stack.currentIndex() == 0:
            self.map.focus_node(nid)
        elif self.stack.currentIndex() == 1:
            self.tree.reveal(nid)

    def _mouse_nav(self, ev) -> bool:
        """마우스 뒤로 · 앞으로 단추."""
        if ev.type() == QEvent.MouseButtonPress and ev.button() in (Qt.BackButton, Qt.ForwardButton):
            (self.go_back if ev.button() == Qt.BackButton else self.go_forward)()
            return True
        return False

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Backspace or (e.key() == Qt.Key_Left and e.modifiers() & Qt.AltModifier):
            self.go_back()
        elif e.key() == Qt.Key_Right and e.modifiers() & Qt.AltModifier:
            self.go_forward()
        else:
            super().keyPressEvent(e)

    def _choose(self, nid):
        """검색 결과 · 미리보기 목록에서 고름: 지도에서 그 자리로 날아간다."""
        self.results.hide()
        self.pick(nid)
        if self.stack.currentIndex() == 0:
            self.map.focus_node(nid)
        elif self.stack.currentIndex() == 1:
            self.tree.reveal(nid)

    def open_node(self, nid):
        n = self.data.nodes[nid]
        if n.kind != "root":
            self.opener(n.path)

    def _on_esc(self):
        """Esc 를 한 번 누를 때마다 맨 위의 것부터: 고치던 경로 되돌리기 → 검색 결과 → 미리보기 창."""
        path = self.preview.path
        if path.hasFocus() and path.toPlainText() != path.orig:
            path.set_path(path.orig, not path.isReadOnly())
        elif self.results.isVisible():
            self.results.hide()
        else:
            self.close_preview()
            self.stack.currentWidget().setFocus()

    def _grab_focus(self):
        """미리보기를 띄운 뒤 키보드(Esc · Backspace)가 바로 듣게 한다."""
        w = QApplication.focusWidget()
        if w is None or not self.isAncestorOf(w):
            self.stack.currentWidget().setFocus()

    def close_preview(self):
        self.preview.hide()
        self.cur = None
        self.hist.clear()
        self.fwd.clear()
        for w in (self.map, self.tree):
            w.sel = None
            w.update()
        self.chips.select(None)
        self.place_overlays()

    def toggle_cat(self, ci):
        if ci in self.hidden:
            self.hidden.discard(ci)
        else:
            self.hidden.add(ci)
        self._cats_changed()

    def show_cats(self, on: bool):
        """분류 필터의 모두 표시 / 모두 숨기기."""
        if self.data is None:
            return
        self.hidden.clear()
        if not on:
            self.hidden.update(range(len(self.data.cats)))
        self._cats_changed()

    @staticmethod
    def _hidden_names() -> list[str]:
        v = QSettings("WorkManager", "NexusHub").value(HIDDEN_KEY, "")
        try:
            v = json.loads(v or "[]")
        except ValueError:
            v = []
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []

    def _cats_changed(self):
        now = {c.name for c in self.data.cats}
        names = [x for x in self._hidden_names() if x not in now] + [self.data.cats[i].name for i in sorted(self.hidden)]
        QSettings("WorkManager", "NexusHub").setValue(HIDDEN_KEY, json.dumps(names, ensure_ascii=False))
        sel = self.map.sel
        if sel is not None and self.data.nodes[sel].cat in self.hidden:      # 숨긴 분류를 보고 있었으면 고른 것을 푼다
            self.close_preview()
        self.legend.fill(self.data, self.hidden)
        self.chips.fill(self.data, self.hidden)
        self.map.invalidate()
        self.tree.update()
        if not self.search.text():
            self.list.show_all(self.hidden)
        self.place_overlays()
        self.map.fit()                           # 표시한 분류가 모두 화면에 들어오게

    def _on_search(self, q):
        if self.data is None:
            return
        res = self.data.search(q, limit=400) if q.strip() else []
        ids = {n.id for n in res}
        for w in (self.map, self.tree):
            w.matches = ids
        self.map.invalidate()
        self.tree.update()
        if q.strip():
            self.list.show_results(res)
        else:
            self.list.show_all(self.hidden)
        self.results.clear()
        if q.strip() and self.stack.currentIndex() != 2:
            if not res:
                it = QListWidgetItem(T("맞는 파일 · 폴더가 없습니다"))
                it.setFlags(Qt.NoItemFlags)
                self.results.addItem(it)
            for n in res[:30]:
                it = QListWidgetItem(_dot_icon(tone(self.data.cats[n.cat].color) if n.cat >= 0 else C["acc"], n.is_dir),
                                     f"{n.name}    ·  {self.data.rel(n)}")
                it.setData(Qt.UserRole, n.id)
                it.setToolTip(n.path)
                self.results.addItem(it)
            self.results.show()
            self.results.raise_()
        else:
            self.results.hide()
        self.place_overlays()

    def _search_enter(self):
        for i in range(self.results.count()):
            nid = self.results.item(i).data(Qt.UserRole)
            if nid is not None:
                self._choose(nid)
                return

    def eventFilter(self, obj, ev):
        if self._mouse_nav(ev):
            return True
        if ev.type() in (QEvent.ShowToParent, QEvent.HideToParent) and obj is getattr(self, "preview", None):
            self._esc.setEnabled(ev.type() == QEvent.ShowToParent)
        if obj is self.search and ev.type() == QEvent.KeyPress:
            if ev.key() == Qt.Key_Escape:
                self.results.hide()
                return True
            if ev.key() == Qt.Key_Down and self.results.isVisible():
                self.results.setFocus()
                self.results.setCurrentRow(0)
                return True
        if obj is self.search and ev.type() == QEvent.FocusIn and self.search.text():
            QTimer.singleShot(0, lambda: self._on_search(self.search.text()))
        return super().eventFilter(obj, ev)

    def _view_changed(self):
        pass

    def add_root(self):
        start = self.st.roots()[0] if self.st.roots() else os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, T("업무 폴더 추가"), start)
        if path:
            roots = self.st.roots()
            if os.path.normpath(path) not in [os.path.normpath(r) for r in roots]:
                roots.append(path)
                self.st.set_roots(roots)

    def open_setup(self):
        dlg = SetupDialog(self.st, self.window())
        dlg.exec()

    def remove_root(self, r):
        self.st.set_roots([x for x in self.st.roots() if x != r])

    def export_guide(self):
        if not self.data:
            return
        start = os.path.join(self.data.roots[0] if self.data.roots else os.path.expanduser("~"), T("업무폴더_길잡이.md"))
        path, _ = QFileDialog.getSaveFileName(self, T("길잡이 문서 저장"), start, T("마크다운 (*.md)"))
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(fs.guide_markdown(self.data))
        except OSError as e:
            self._status(T("저장하지 못했습니다: {e}", e=e))
            QTimer.singleShot(3000, lambda: self._status(""))
            return
        self.opener(path)

    def open_big(self):
        if self.on_big is not None:
            self.on_big()
            return
        dlg = QDialog(self.window())
        dlg.setWindowTitle(T("업무 폴더 길잡이"))
        dlg.setStyleSheet(f"QDialog {{ background:{C['bg2']}; }}")
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        g = FolderGuide(self.opener, big=True)
        lay.addWidget(g)
        top = self.window()
        dlg.resize(int(top.width() * 0.94), int(top.height() * 0.92))
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.finished.connect(g.release)
        dlg.show()

    @staticmethod
    def _open_default(path):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except OSError:
            pass

    # 겹쳐 놓는 판 자리 ------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.place_overlays()

    def showEvent(self, e):
        super().showEvent(e)
        # 처음 보일 때는 아직 배치 전이라 분류 목록이 검색 줄 위로 겹칠 수 있다 → 배치 뒤 다시 놓기
        QTimer.singleShot(0, self.place_overlays)
        # 대시보드로 돌아왔을 때 읽은 지 10분이 넘었으면 다시 읽는다 (그사이 바뀐 폴더 · 파일 반영)
        d = self.st.data
        # 살펴보는 데 오래 걸리는 큰 폴더(드라이브 전체 등)는 덜 자주: 걸린 시간의 60배, 최소 10분
        again = max(600.0, getattr(d, "scan_secs", 0.0) * 60) if d is not None else 600.0
        if d is not None and not self.st.busy and time.time() - d.scanned_at > again and not self.preview.isVisible():
            self.st.load(force=True)

    def place_overlays(self):
        if self.speed_box.isVisible() != (self.stack.currentIndex() == 0 and self.width() >= 900):
            self._bar_vis()
        top = self.stack.geometry().top()
        W, H = self.width(), self.height()
        pv = self.preview.isVisible()
        pw = min(330, max(260, int(W * 0.42)))
        for w in (self.map, self.tree):
            w.inset = pw + 20 if pv else 0.0
        self.preview.setFixedWidth(pw)
        self.preview.setGeometry(W - pw - 10, top + 10, pw, H - top - 20)
        # 좁은 화면에서 미리보기가 열리면 분류 목록은 접는다
        if self.legend.isVisible():
            self.legend.adjustSize()
            lh = min(self.legend.sizeHint().height(), H - top - 70)
            self.legend.setGeometry(10, top + 10, 250, lh)
            self.legend.raise_()
        if self.results.isVisible():
            sg = self.search.geometry()
            x = self.search.mapTo(self, sg.topLeft() - sg.topLeft()).x()
            w = max(self.search.width(), 340)
            rows = min(self.results.count(), 10)
            self.results.setGeometry(x, top + 4, min(w, W - x - 10), rows * 26 + 12)
            self.results.raise_()
        self.status.setGeometry(20, top + 20, W - 40, H - top - 80)
        self.status.raise_()
        if self.empty_btn.isVisible():
            self.empty_btn.adjustSize()
            self.empty_btn.move((W - self.empty_btn.width()) // 2, top + (H - top) // 2 + 34)
            self.empty_btn.raise_()
        if pv:
            self.preview.raise_()


# 분류 설정 ---------------------------------------------------------------------
class EffectsDialog(QDialog):
    """세컨드 브레인 효과 설정: 자동 회전 · 회전 속도, 네온 박동 켜기 · 박동 속도. 바꾸면 바로 지도에 보인다."""

    def __init__(self, guide, m: "MapCanvas"):
        super().__init__(guide)
        from PySide6.QtWidgets import QCheckBox, QSlider
        self.guide, self.m = guide, m
        self.setWindowTitle(T("효과 설정"))
        self.setMinimumWidth(420)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(8)
        def slider(lo, hi, val, tip):
            row = QHBoxLayout()
            row.setContentsMargins(22, 0, 0, 0)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(lo, hi)
            sl.setPageStep(1)
            sl.setValue(val)
            sl.setToolTip(tip)
            sl.mouseDoubleClickEvent = lambda e: sl.setValue(10)
            lb = QLabel()
            lb.setFixedWidth(40)
            row.addWidget(QLabel(T("속도")))
            row.addWidget(sl, 1)
            row.addWidget(lb)
            v.addLayout(row)
            return sl, lb

        self.spin = QCheckBox(T("자동 회전"))
        self.spin.setChecked(m.spin)
        self.spin.toggled.connect(self._spin)
        v.addWidget(self.spin)
        self.sp, self.sp_l = slider(1, 20, round(m.speed * 10), T("회전 속도 0.1 ~ 2.0배 (1.0 = 기본)  ·  두 번 누르면 1.0 으로"))
        self.sp.valueChanged.connect(self._speed)
        v.addSpacing(6)
        self.beat = QCheckBox(T("효과 적용"))
        self.beat.setChecked(m.beat_on)
        self.beat.toggled.connect(self._beat_on)
        v.addWidget(self.beat)
        self.bt, self.bt_l = slider(2, 20, round(m.beat * 10), T("박동 속도 0.2 ~ 2.0배 (1.0 = 2초에 한 번)  ·  두 번 누르면 1.0 으로"))
        self.bt.valueChanged.connect(self._beat)
        if m._gl is None:          # 예전 그리기(그래픽카드 없음)에서는 박동이 없다
            self.beat.setEnabled(False)
            self.bt.setEnabled(False)
        v.addSpacing(10)
        row = QHBoxLayout()
        rs = QPushButton(T("기본값으로"))
        rs.clicked.connect(self._reset)
        row.addWidget(rs)
        row.addStretch(1)
        ok = QPushButton(T("완료"))
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        v.addLayout(row)
        self._sync()

    def _sync(self):
        self.sp_l.setText(f"{self.sp.value() / 10:.1f}x")
        self.bt_l.setText(f"{self.bt.value() / 10:.1f}x")
        self.sp.setEnabled(self.spin.isChecked())
        self.bt.setEnabled(self.beat.isChecked() and self.beat.isEnabled())

    def _spin(self, on):
        if on != self.m.spin:
            self.m.set_spin(on)
            if hasattr(self.guide, "_spin_label"):
                self.guide._spin_label()
        self._sync()

    def _speed(self, v):
        if hasattr(self.guide, "speed") and hasattr(self.guide.speed, "setValue"):
            self.guide.speed.setValue(v)      # 도구 막대의 속도 막대도 함께 (거기서 지도에 적용)
        else:
            self.m.set_speed(v / 10)
        self._sync()

    def _beat_on(self, on):
        self.m.set_beat_on(on)
        self._sync()

    def _beat(self, v):
        self.m.set_beat(v / 10)
        self._sync()

    def _reset(self):
        self.spin.setChecked(True)
        self.sp.setValue(10)
        self.beat.setChecked(True)
        self.bt.setValue(10)


class SetupDialog(QDialog):
    """세컨드 브레인에 보여 줄 위치(폴더 · 드라이브)를 넣고 빼고, 그 안의 분류(바로 아래 폴더)를 켜고 끈다."""

    def __init__(self, st: Store, parent=None):
        super().__init__(parent)
        from PySide6.QtCore import QStorageInfo
        self.st = st
        self.roots = list(st.roots())
        self.excl = set(st.excluded())
        self.setWindowTitle(T("분류 설정"))
        self.resize(620, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        t = QLabel(T("분류 설정"))
        t.setStyleSheet("font-size:14pt; font-weight:bold;")
        v.addWidget(t)
        info = QLabel(T("보여 줄 폴더나 드라이브를 넣으면 그 바로 아래 폴더가 하나씩 '분류'(색 무리)가 됩니다. "
                      "필요 없는 분류는 체크를 끄면 지도 · 계층 · 목록 · 라이브러리 · 검색에서 모두 빠집니다."))
        info.setWordWrap(True)
        info.setStyleSheet("color:gray;")
        v.addWidget(info)
        row = QHBoxLayout()
        addf = QPushButton(T("폴더 추가…"))
        addf.clicked.connect(self._add_folder)
        row.addWidget(addf)
        addd = QPushButton(T("드라이브 추가"))
        dm = QMenu(addd)
        for vol in QStorageInfo.mountedVolumes():
            if not vol.isValid() or not vol.isReady():
                continue
            root = vol.rootPath()
            if not sys.platform.startswith("win") and root not in ("/",) and not root.startswith(("/Volumes", "/media", "/mnt")):
                continue
            label = f"{vol.displayName()} ({root})" if vol.displayName() and vol.displayName() != root else root
            dm.addAction(label, lambda r=root: self._add(r))
        addd.setMenu(dm)
        row.addWidget(addd)
        row.addStretch(1)
        allon = QPushButton(T("모두 켜기"))
        allon.clicked.connect(lambda: self._all(True))
        row.addWidget(allon)
        alloff = QPushButton(T("모두 끄기"))
        alloff.clicked.connect(lambda: self._all(False))
        row.addWidget(alloff)
        v.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setStretchLastSection(False)
        self.tree.setColumnWidth(1, 70)
        self.tree.itemClicked.connect(self._clicked)
        v.addWidget(self.tree, 1)
        self.note = QLabel("")
        self.note.setStyleSheet("color:gray;")
        v.addWidget(self.note)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton(T("취소"))
        cancel.clicked.connect(self.reject)
        ok = QPushButton(T("저장하고 다시 살펴보기"))
        ok.setDefault(True)
        ok.clicked.connect(self._save)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)
        self.fill()

    def fill(self):
        self.tree.clear()
        for r in self.roots:
            top = QTreeWidgetItem([r, T("빼기")])
            top.setData(0, Qt.UserRole, ("root", r))
            top.setIcon(0, icons.icon("folder", "#7a8394", 16))
            top.setForeground(1, QColor("#d23f50"))
            top.setToolTip(1, T("이 위치를 세컨드 브레인에서 뺍니다"))
            self.tree.addTopLevelItem(top)
            cats = fs.list_categories(r)
            for name, key in cats:
                it = QTreeWidgetItem([name, ""])
                it.setData(0, Qt.UserRole, ("cat", key))
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Unchecked if key in self.excl else Qt.Checked)
                top.addChild(it)
            if not cats:
                e = QTreeWidgetItem([T("(읽을 수 있는 폴더가 없습니다)"), ""])
                e.setFlags(Qt.NoItemFlags)
                top.addChild(e)
            top.setExpanded(True)
        if not self.roots:
            e = QTreeWidgetItem([T("'폴더 추가'나 '드라이브 추가'로 보여 줄 위치를 넣으세요."), ""])
            e.setFlags(Qt.NoItemFlags)
            self.tree.addTopLevelItem(e)
        self._count()

    def _count(self):
        on = off = 0
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                c = top.child(j)
                if c.flags() & Qt.ItemIsUserCheckable:
                    if c.checkState(0) == Qt.Checked:
                        on += 1
                    else:
                        off += 1
        self.note.setText(T("위치 {r}곳 · 켠 분류 {on}개 · 끈 분류 {off}개", r=len(self.roots), on=on, off=off)
                          + (T("  ·  드라이브 전체는 파일이 많으면 일부만 보입니다 (최대 5,000개)") if any(
                              len(os.path.normpath(r)) <= 3 for r in self.roots) else ""))

    def _clicked(self, it, col):
        kind = (it.data(0, Qt.UserRole) or ("", ""))[0]
        if kind == "root" and col == 1:
            self._sync()
            self.roots = [r for r in self.roots if r != it.data(0, Qt.UserRole)[1]]
            self.fill()
        else:
            self._count()

    def _sync(self):
        """체크 상태를 self.excl 에 반영 (보이는 위치의 분류만)."""
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                c = top.child(j)
                d = c.data(0, Qt.UserRole)
                if not d:
                    continue
                if c.checkState(0) == Qt.Checked:
                    self.excl.discard(d[1])
                else:
                    self.excl.add(d[1])

    def _all(self, on):
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                c = top.child(j)
                if c.flags() & Qt.ItemIsUserCheckable:
                    c.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
        self._count()

    def _add_folder(self):
        start = self.roots[0] if self.roots else os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, T("보여 줄 폴더 추가"), start)
        if path:
            self._add(path)

    def _add(self, path):
        self._sync()
        if fs.norm(path) not in [fs.norm(r) for r in self.roots]:
            self.roots.append(path)
        self.fill()

    def _save(self):
        self._sync()
        self.st.configure(self.roots, self.excl)
        self.accept()
