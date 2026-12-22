"""홈 화면 '추천 항목' 배너: 대시보드 세컨드 브레인의 지구본만 (이름표 · 칩 · 도구 없이) 보여 준다.

- HomeGlobe: 이름표 없는 지구본. 왼쪽 버튼으로 잡아 끌면 돌고, 구체 위에서 휠을 굴리면 확대 · 축소.
  구체 밖이거나 이미 전체 모습일 때의 축소 휠은 홈 화면 스크롤로 넘긴다.
  홈 화면은 자주 새로 만들어지지만(업데이트 확인 등) 이것은 하나만 두고 옮겨 담는다 (그래픽카드 판을 매번 새로 만들지 않게).
- GlobeHero: 둥근 배너 판. 위에 인사말 · 단추를 올린다.
"""
from __future__ import annotations

import math
import random
from types import SimpleNamespace

from PySide6.QtCore import QRectF, QSettings, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QWidget

from app import theme

from . import folderscan as fs
from .foldermap import C, FolderGuide, MapCanvas, _btn, qc, set_palette, store
from .dashlang import T


def _sample() -> fs.FolderData:
    """업무 폴더를 아직 못 읽었거나 비어 있을 때 보일 장식용 별들 (이름표가 없으니 내용은 뜻이 없다)."""
    from .braincards import globe_data
    rnd = random.Random(7)
    groups = [(str(c), [SimpleNamespace(key=f"{c}-{i}", title="", path="", size=0, ts=0.0)
                        for i in range(rnd.randint(40, 260))]) for c in range(9)]
    return globe_data(groups, lambda _name: "")[0]


class HomeGlobe(MapCanvas):
    LABELS = False
    MARGIN = 16                                  # 가장자리 별빛이 잘리지 않게
    ZOOM_IN = 8.0                                # 전체 모습의 몇 배까지 확대하는지
    FADE = 36                                    # 확대했을 때 판 가장자리에서 옅어지는 너비

    def __init__(self, parent=None):
        set_palette(theme.dark_mode)
        super().__init__(parent)
        self.setFocusPolicy(Qt.NoFocus)
        self._dark = theme.dark_mode
        self._mid, self._text_w = 0.0, 0.0       # 구체 가운데의 x, 왼쪽 글자가 차지하는 너비 (GlobeHero 가 정한다)
        store().loaded.connect(self._loaded)     # 다른 스레드에서 옴: 메서드로 이어야 화면 스레드에서 실행된다
        self._loaded(store().data)

    def _loaded(self, d):
        self.set_data(d if d is not None and d.cats else _sample())
        self._sync()

    def _sync(self):
        """대시보드에서 바꾼 것(숨긴 분류 · 회전 · 박동)과 라이트 · 다크를 따라간다."""
        st = QSettings("WorkManager", "NexusHub")
        self.spin = st.value("dashboard/brain_spin", "1") != "0"
        self.beat_on = st.value("dashboard/brain_beat_on", "1") != "0"
        for key, lo, hi in (("speed", self.SPEED_MIN, self.SPEED_MAX), ("beat", self.BEAT_MIN, self.BEAT_MAX)):
            try:
                setattr(self, key, min(hi, max(lo, float(st.value(f"dashboard/brain_{key}", 1.0)))))
            except (TypeError, ValueError):
                pass
        off = set(FolderGuide._hidden_names())
        hidden = {i for i, c in enumerate(self.data.cats) if c.name in off}
        if len(hidden) == len(self.data.cats):   # 모두 숨겼어도 배너는 비우지 않는다
            hidden = set()
        if hidden != self.hidden or self._dark != theme.dark_mode:
            self.hidden, self._dark = hidden, theme.dark_mode
            self.invalidate()

    def showEvent(self, e):
        self._sync()
        super().showEvent(e)

    # 늘 지구본 전체가 칸에 꽉 차게 (홈을 스크롤해 일부가 가려져도 크기는 그대로)
    def place(self, mid: float, text_w: float):
        if (mid, text_w) != (self._mid, self._text_w):
            self._mid, self._text_w = mid, text_w
            self._backdrop = None
            self.project()
            self.fit(False)

    def mid(self) -> float:
        return self._mid or self.width() / 2

    def view_rect(self) -> QRectF:
        h = self.height()
        return QRectF(self.mid() - h / 2, 0, h, h)

    def fit(self, animate=True):
        side = self.height()
        if side < 60 or not self.data:
            return
        self._fit_scale = max(0.05, (side / 2 - self.MARGIN) / (self._radius * 1.04))
        self._user_moved = self._roam = False
        self.fly(0.0, 0.0, self._fit_scale, animate)

    def anchor(self):
        return 0.0, 0.0

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit(False)

    # 확대 -----------------------------------------------------------------
    def zoomed(self) -> bool:
        return self.scale > self._fit_scale * 1.01

    def zoom(self, f, at=None):
        """마우스 자리를 중심으로 확대 · 축소. 다 줄이면 처음의 전체 모습으로 돌아간다."""
        s = self.scale * f
        if s <= self._fit_scale * 1.01:
            self.fit(False)
        else:
            super().zoom(min(s, self._fit_scale * self.ZOOM_IN) / self.scale, at)

    def step(self, f):
        """단추: 보이는 곳 가운데를 중심으로 부드럽게."""
        x, y, s = self._to if self._anim.state() == QVariantAnimation.Running else (self.cx, self.cy, self.scale)
        s = min(s * f, self._fit_scale * self.ZOOM_IN)
        if s <= self._fit_scale * 1.01:
            self.fit()
        else:
            self._user_moved = True
            self.fly(x, y, s)

    def _paint_overlay(self, p):
        super()._paint_overlay(p)
        if not self.zoomed():
            return
        # 확대한 구체가 판 끝에서 뚝 잘리지 않고 옅어지게, 왼쪽 글자 뒤는 더 넓게 (글자가 별에 묻히지 않게)
        W, H, f, bg = self.width(), self.height(), self.FADE, C["bg2"]
        tw = max(f, self._text_w)
        g = QLinearGradient(0, 0, tw * 1.25, 0)
        g.setColorAt(0, qc(bg, 255))
        g.setColorAt(0.6 if tw > f else 0.0, qc(bg, 225 if tw > f else 255))
        g.setColorAt(1, qc(bg, 0))
        p.fillRect(QRectF(0, 0, tw * 1.25, H), g)
        for r, a, b in ((QRectF(W - f, 0, f, H), (W, 0), (W - f, 0)), (QRectF(0, 0, W, f), (0, 0), (0, f)),
                        (QRectF(0, H - f, W, f), (0, H), (0, H - f))):
            g = QLinearGradient(*a, *b)
            g.setColorAt(0, qc(bg, 255))
            g.setColorAt(1, qc(bg, 0))
            p.fillRect(r, g)

    def paint_bg(self, p, dots=False):
        p.fillRect(QRectF(self.rect()), QColor(C["bg2"]))      # 배너 판과 같은 한 가지 색 → 경계가 보이지 않는다

    # 보기만 하는 지구본: 별 고르기 · 옮기기는 없고, 잡아 돌리기와 확대만
    def hit(self, pos):
        return None

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if not d or not self.in_globe(e.position()) or (d < 0 and not self.zoomed()):
            e.ignore()                           # 홈 화면 스크롤
            return
        super().wheelEvent(e)
        self._user_moved = self.zoomed()
        e.accept()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.in_globe(e.position()):
            super().mousePressEvent(e)
        else:
            e.ignore()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and self.in_globe(e.position()):
            self.fit() if self.zoomed() else self.step(2.0)
        else:
            e.ignore()

    def contextMenuEvent(self, e):
        e.ignore()


class GlobeHero(QWidget):
    """홈 배너 판 (높이는 너비의 350/1200). 지구본은 가운데, 글자와 겹치면 오른쪽으로 비켜난다."""
    RATIO = 350 / 1200

    def __init__(self, globe: HomeGlobe, radius=12, parent=None):
        super().__init__(parent)
        set_palette(theme.dark_mode)
        self.globe, self.radius = globe, radius
        self.labels: list[QWidget] = []          # 지구본이 비켜날 글자들
        globe.setParent(self)
        globe.lower()
        globe.show()
        self.setMinimumHeight(200)
        self.bar = QWidget(self)                 # 오른쪽 아래 확대 단추
        h = QHBoxLayout(self.bar)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(2)
        self.bar.setObjectName("zoombar")
        self.bar.setAttribute(Qt.WA_StyledBackground, True)
        self.bar.setStyleSheet(f"QWidget#zoombar {{ background:{C['panel']}; border:1px solid {C['line']}; border-radius:10px; }}")
        for txt, tip, fn in (("−", T("축소 (구체 위에서 휠 아래)"), lambda: globe.step(1 / 1.6)),
                             ("+", T("확대 (구체 위에서 휠 위 · 두 번 누르기)"), lambda: globe.step(1.6)),
                             (T("맞춤"), T("구체 전체 보기"), globe.fit)):
            b = _btn(txt, tip)
            b.setStyleSheet(b.styleSheet() + f"QToolButton {{ color:{C['ink']}; }}"
                            + ("QToolButton { font-size:11pt; padding:0 8px; }" if len(txt) == 1 else ""))
            b.clicked.connect(lambda _=False, fn=fn: fn())
            h.addWidget(b)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        h = max(200, round(self.width() * self.RATIO))
        if self.height() != h:
            self.setFixedHeight(h)
        self._place()

    def _place(self):
        W, H = self.width(), self.height()
        r = math.ceil(self.radius * 0.3)         # 네모난 구체 판이 둥근 모서리를 덮지 않을 만큼만 띄운다
        side = H - 2 * r
        left = max([w.x() + w.sizeHint().width() for w in self.labels] + [0]) + 8
        x = max((W - side) // 2, min(left, W - side - self.radius))
        self.globe.setGeometry(r, r, W - 2 * r, side)
        self.globe.place(x + side / 2 - r, left)
        self.bar.adjustSize()
        self.bar.move(W - self.bar.width() - 20, H - self.bar.height() - 18)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(C["line"]), 1))
        p.setBrush(QColor(C["bg2"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.radius, self.radius)
