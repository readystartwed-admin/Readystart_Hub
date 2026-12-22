"""홈 화면 '추천 항목' 배너: 대시보드 세컨드 브레인의 지구본만 (이름표 · 칩 · 도구 없이) 보여 준다.

- HomeGlobe: 이름표 없는 지구본. 왼쪽 버튼으로 잡아 끌면 돌고, 휠은 홈 화면 스크롤로 넘긴다.
  홈 화면은 자주 새로 만들어지지만(업데이트 확인 등) 이것은 하나만 두고 옮겨 담는다 (그래픽카드 판을 매번 새로 만들지 않게).
- GlobeHero: 둥근 배너 판. 위에 인사말 · 단추를 올린다.
"""
from __future__ import annotations

import random
from types import SimpleNamespace

from PySide6.QtCore import QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from app import theme

from . import folderscan as fs
from .foldermap import C, FolderGuide, MapCanvas, set_palette, store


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

    def __init__(self, parent=None):
        set_palette(theme.dark_mode)
        super().__init__(parent)
        self.setFocusPolicy(Qt.NoFocus)
        self._dark = theme.dark_mode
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
    def view_rect(self) -> QRectF:
        return QRectF(self.rect())

    def fit(self, animate=True):
        side = min(self.width(), self.height())
        if side < 60:
            return
        self._fit_scale = max(0.05, (side / 2 - self.MARGIN) / (self._radius * 1.04))
        self._user_moved = self._roam = False
        self.fly(0.0, 0.0, self._fit_scale, False)

    def anchor(self):
        return 0.0, 0.0

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def paint_bg(self, p, dots=False):
        p.fillRect(QRectF(self.rect()), QColor(C["bg2"]))      # 배너 판과 같은 한 가지 색 → 경계가 보이지 않는다

    # 보기만 하는 지구본: 별 고르기 · 옮기기 · 확대는 없고, 잡아 돌리기만
    def hit(self, pos):
        return None

    def wheelEvent(self, e):
        e.ignore()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.in_globe(e.position()):
            super().mousePressEvent(e)
        else:
            e.ignore()

    def mouseDoubleClickEvent(self, e):
        self.mousePressEvent(e)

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

    def resizeEvent(self, e):
        super().resizeEvent(e)
        h = max(200, round(self.width() * self.RATIO))
        if self.height() != h:
            self.setFixedHeight(h)
        self._place()

    def _place(self):
        W, H = self.width(), self.height()
        side = H - 2
        left = max([w.x() + w.sizeHint().width() for w in self.labels] + [0]) + 8
        x = max((W - side) // 2, min(left, W - side - self.radius))
        self.globe.setGeometry(x, 1, side, side)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(C["line"]), 1))
        p.setBrush(QColor(C["bg2"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.radius, self.radius)
