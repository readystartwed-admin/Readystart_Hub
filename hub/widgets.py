"""Readystart Hub 화면 공통 부품 (Creative Cloud 데스크탑 느낌).

Card: 흰 둥근 카드 / Spinner: 도는 원(설치 중) / Link: 밑줄 링크 / Pill: 알약 버튼
BannerCard: 왼쪽 검은 글 영역 + 오른쪽 그림 (추천 배너) / AppCard: 앱 카드 (설치 상태 · 버튼 · ⋯ 메뉴)
"""
from __future__ import annotations

import os

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QMovie, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLayout, QMenu, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from app import theme, updates
from app.ui import icons
from app.ui.brand import asset
from app.ui.spectrum import AppTile, art, paint_cover

from .catalog import INFO
from .dashlang import T, en as is_en


class MovingArt:
    """움직이는 그림. name 이 .webp / .gif 이름이면 그 파일을, (그림 띠 jpg, 장 수, 초당 장 수) 이면 띠를 잘라 재생한다.
    화면에 보일 때만 재생(play)하고, 못 읽으면 보통 그림(art)을 그대로 쓴다."""

    def __init__(self, widget, name):
        self.movie = None
        self.frames, self.frame_i, self.timer = [], 0, None
        if isinstance(name, tuple):                 # 그림 띠
            strip, count, fps = name
            self.name = strip
            self.frames = anim_frames(strip, count)
            if self.frames:
                self.timer = QTimer(widget)
                self.timer.setInterval(max(16, round(1000 / max(1, fps))))
                self.timer.timeout.connect(lambda: self._next(widget))
            return
        self.name = name
        if name.lower().endswith((".webp", ".gif")):
            m = QMovie(asset(name), parent=widget)
            if m.isValid() and m.frameCount() != 1:
                m.setCacheMode(QMovie.CacheAll)
                m.frameChanged.connect(lambda _i: widget.update())
                self.movie = m

    @property
    def animated(self) -> bool:
        return self.movie is not None or bool(self.frames)

    def _next(self, widget):
        self.frame_i = (self.frame_i + 1) % len(self.frames)
        widget.update()

    def pixmap(self):
        if self.frames:
            return self.frames[self.frame_i]
        if self.movie is not None:
            pm = self.movie.currentPixmap()
            if not pm.isNull():
                return pm
        pm = art(self.name)
        if pm.isNull() and self.movie is None and "." in self.name:
            # WebP 를 못 읽는 환경이면 같은 이름의 정지 그림(.jpg)으로
            pm = art(self.name.rsplit(".", 1)[0] + ".jpg")
        return pm

    def play(self, on: bool):
        if self.timer is not None:
            self.timer.start() if on else self.timer.stop()
            return
        if self.movie is None:
            return
        if on and self.movie.state() != QMovie.Running:
            self.movie.start()
        elif not on and self.movie.state() == QMovie.Running:
            self.movie.setPaused(True)


class AnimView(QWidget):
    """설명 애니메이션 상자: 그림 전체가 보이게(잘리지 않게) 가운데 놓고, 남는 곳은 그림 가장자리 색으로 채운다.
    화면에 보일 때만 재생한다 (제품 세부 정보 큰 그림 · 설치 중 화면)."""

    def __init__(self, name, radius=12, parent=None):
        super().__init__(parent)
        self.radius = radius
        self.moving = MovingArt(self, name)
        pm = self.moving.pixmap()
        img = pm.toImage() if not pm.isNull() else None
        self.bg = QColor(img.pixelColor(2, 2)) if img is not None and img.width() > 2 else QColor("#000000")

    def showEvent(self, e):
        super().showEvent(e)
        self.moving.play(True)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.moving.play(False)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        p.setClipPath(path)
        p.fillRect(r, self.bg)
        pm = self.moving.pixmap()
        if pm.isNull():
            return
        s = min(r.width() / pm.width(), r.height() / pm.height())
        w, h = pm.width() * s, pm.height() * s
        p.drawPixmap(QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))


def clear(layout: QLayout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().hide()
            it.widget().deleteLater()
        elif it.layout():
            clear(it.layout())


def pal() -> dict:
    """Hub 전용 색 (테마 토큰 + 화면 바탕 · 카드 · 그라데이션)."""
    k = dict(theme.tokens)
    if theme.dark_mode:
        k.update(stage="#121212", card="#1e1e1e", card2="#262626", chip="#2e2e2e", chip_on="#f2f2f2",
                 chip_on_ink="#131313", g1="#2a1f2b", g2="#1f2333", hero_bg="#0b0b0b", link="#7aa2ff",
                 shadow=QColor(0, 0, 0, 120))
    else:
        # 라이트: 흰 카드 · 단추가 회색 바탕 위에서 또렷이 구분되게 (다크 모드처럼 명암 차이를 둔다)
        k.update(stage="#f1f1f3", card="#ffffff", card2="#e9e9ec", chip="#e1e1e5", chip_on="#222222",
                 line="#d9d9de", line2="#bdbdc4", hover="#dedee3",
                 chip_on_ink="#ffffff", g1="#fbeef0", g2="#eef1fb", hero_bg="#000000", link="#1d5bd8",
                 shadow=QColor(0, 0, 0, 28))
    # 홈 구역 상자(group): 회색 바탕 위에 흰 기능 카드 · 버튼을 올린다
    gray = "#161616" if theme.dark_mode else "#e4e4e8"
    k["group"] = gray if GROUP_STYLE == "gray" else "transparent"
    k["page_bg"] = {"flat": gray, "apps": k["stage"]}.get(GROUP_STYLE)   # flat/apps: 홈 큰 바탕을 회색으로
    k["group_item"] = k["card"] if GROUP_STYLE == "apps" else (k["card2"] if theme.dark_mode else "#ffffff")
    k["item_border"] = k["line"] if GROUP_STYLE == "apps" else None    # apps: 앱 화면 카드처럼 얇은 테두리
    k["card_shadow"] = False
    if GROUP_STYLE == "white_line" and not theme.dark_mode:     # 흰 바탕 + 진한 테두리 + 옅은 그림자
        k.update(stage="#ffffff", page_bg="#ffffff", line="#d2d2d8", group_item="#ffffff", card_shadow=True)
        k["item_border"] = k["line"]
    elif GROUP_STYLE == "white_soft" and not theme.dark_mode:   # 흰 바탕 + 옅은 회색 카드 (테두리 없음)
        k.update(stage="#ffffff", page_bg="#ffffff", card="#f4f4f6", group_item="#f4f4f6", line="#f4f4f6",
                 card2="#e9e9ec", hover="#e9e9ec")
    return k


# apps = 앱 화면과 같게 (회색 바탕 + 테두리 있는 흰 카드) / gray = 회색 상자 / flat = 회색 바탕 + 흰 카드(테두리 없음)
GROUP_STYLE = os.environ.get("HUB_GROUP_STYLE", "apps")


ACCENT_LIGHT, ACCENT_DARK = "#2b5ea7", "#5b8ee0"     # 대시보드 칸 위쪽 강조선과 같은 파랑


class Card(QFrame):
    """둥근 카드. kind='card'(흰색) / 'soft'(옅은 회색) / 'grad'(옅은 분홍→파랑 그라데이션)
    / 'section'(흰색 + 테두리 + 위쪽 파란 강조선: 대시보드 칸과 같은 모양, 홈 · 앱 · 업데이트 구역에 씀)."""

    def __init__(self, kind="card", radius=14, border=True, parent=None):
        super().__init__(parent)
        self.kind, self.radius, self.border = kind, radius, border
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if k.get("card_shadow") and self.kind in ("card", "section", "item"):
            r = r.adjusted(1, 0, -1, -3)
            for i, a in ((3, 10), (2, 14), (1, 18)):
                sp = QPainterPath()
                sp.addRoundedRect(r.translated(0, i), self.radius, self.radius)
                p.fillPath(sp, QColor(0, 0, 0, a))
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        if self.kind == "grad" and k.get("page_bg"):
            p.fillPath(path, QColor(k["page_bg"]))
        elif self.kind == "grad":
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(k["g1"]))
            g.setColorAt(0.55, QColor(k["card"]))
            g.setColorAt(1, QColor(k["g2"]))
            p.fillPath(path, g)
        else:
            fill = {"soft": k["card2"], "group": k["group"], "item": k["group_item"]}.get(self.kind, k["card"])
            if fill != "transparent":
                p.fillPath(path, QColor(fill))
        if self.border and self.kind not in ("group", "item"):
            p.setPen(QPen(QColor(k["line"]), 1))
            p.drawPath(path)
        elif self.kind == "item" and k.get("item_border"):
            p.setPen(QPen(QColor(k["item_border"]), 1))
            p.drawPath(path)


class Spinner(QWidget):
    """설치 중 표시: 파란 호가 도는 작은 원."""

    def __init__(self, size=14, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._a = 0
        self._t = QTimer(self, interval=40, timeout=self._tick)
        self._t.start()

    def _tick(self):
        self._a = (self._a + 12) % 360
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        p.setPen(QPen(QColor(theme.t("line2")), 2))
        p.drawEllipse(r)
        pen = QPen(QColor(theme.t("acc")), 2)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, -self._a * 16, 100 * 16)


class Link(QLabel):
    """밑줄 링크 ('제품 세부 정보 보기')."""
    clicked = Signal()

    def __init__(self, text: str, bold=True, color: str | None = None, size=9.0, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        col = color or theme.t("ink")
        self.setStyleSheet(f"QLabel{{color:{col};background:transparent;text-decoration:underline;"
                           f"font-weight:{'bold' if bold else 'normal'};font-size:{size}pt;}}")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


def pill(text: str, kind="outline", small=True) -> QPushButton:
    """알약 버튼. kind = outline(테두리) / primary(파랑) / dark(검정) / white(흰색) / chip."""
    b = QPushButton(text)
    b.setProperty("kind", kind)
    b.setProperty("small", small)
    b.setCursor(Qt.PointingHandCursor)
    return b


def repolish(w: QWidget):
    w.style().unpolish(w)
    w.style().polish(w)


def icon_label(name: str, size=16, color: str | None = None) -> QLabel:
    l = QLabel()
    l.setPixmap(icons.pixmap(name, color or theme.t("mut"), size))
    l.setFixedSize(size, size)
    l.setStyleSheet("background:transparent;")
    return l


def text(t: str, role="p", wrap=False) -> QLabel:
    l = QLabel(t)
    l.setProperty("role", role)
    l.setWordWrap(wrap)
    return l


class ArtThumb(QWidget):
    """그림 썸네일 (모서리 둥글게, 비율 유지하며 꽉 채움)."""
    clicked = Signal()

    def __init__(self, name: str, radius=10, fx=0.5, fy=0.25, corners="all", shade=0, ratio=0.0, parent=None):
        super().__init__(parent)
        self.name, self.radius, self.fx, self.fy, self.corners = name, radius, fx, fy, corners
        self.moving = MovingArt(self, name)
        self.shade = shade      # 왼쪽에서 오른쪽으로 옅어지는 검은 그늘 (글자를 올릴 때)
        self.ratio = ratio      # 높이/너비. 주면 그림 전체가 보이도록 높이를 너비에 맞춘다
        if ratio:
            sp = self.sizePolicy()
            sp.setHeightForWidth(True)
            self.setSizePolicy(sp)

    def hasHeightForWidth(self):
        return bool(self.ratio)

    def heightForWidth(self, w):
        return round(w * self.ratio) if self.ratio else super().heightForWidth(w)

    def resizeEvent(self, e):
        if self.ratio:
            h = round(self.width() * self.ratio)
            if self.height() != h:
                self.setFixedHeight(h)
        super().resizeEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        if self.corners == "left":           # 오른쪽 모서리는 각지게 (카드 안 왼쪽 그림)
            path.addRect(r.adjusted(r.width() / 2, 0, 0, 0))
        elif self.corners == "right":
            path.addRect(r.adjusted(0, 0, -r.width() / 2, 0))
        elif self.corners == "top":
            path.addRect(r.adjusted(0, r.height() / 2, 0, 0))
        path.setFillRule(Qt.WindingFill)
        p.setClipPath(path.simplified())
        paint_cover(p, self.moving.pixmap(), r, self.fx, self.fy)
        if self.shade:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(0, 0, 0, self.shade))
            g.setColorAt(0.6, QColor(0, 0, 0, 0))
            p.fillRect(r, g)


_ANIM_CACHE: dict[str, list] = {}


def anim_frames(name: str, count: int) -> list:
    """그림 띠(장면을 세로로 이어 붙인 그림)를 count 장의 QPixmap 으로 나눈다. 못 읽으면 빈 목록."""
    if name not in _ANIM_CACHE:
        strip = art(name)
        frames = []
        if not strip.isNull() and count > 0 and strip.height() >= count:
            h = strip.height() // count
            frames = [strip.copy(0, i * h, strip.width(), h) for i in range(count)]
        _ANIM_CACHE[name] = frames
    return _ANIM_CACHE[name]


class BannerCard(QFrame):
    """추천 배너: 왼쪽 검은 영역(아이콘 · 문구 · 버튼) + 오른쪽 그림.
    anim = (그림 띠, 장 수, 초당 장 수) 이면 오른쪽 그림이 움직인다 (화면에 보일 때만)."""
    clicked = Signal()

    def __init__(self, product, title: str, button: str, art_name: str, fy=0.2, anim=None, parent=None):
        super().__init__(parent)
        self.art_name, self.fy = art_name, fy
        # .webp 면 영상처럼, anim(그림 띠)이 있으면 그 띠로 움직임
        self.moving = MovingArt(self, anim) if anim else MovingArt(self, art_name)
        if anim and not self.moving.animated:
            self.moving = MovingArt(self, art_name)
        self.setMinimumHeight(200)
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 18, 0, 16)
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(AppTile(product, 22))
        t = QLabel(T(title))
        t.setWordWrap(True)
        t.setStyleSheet("color:white;background:transparent;font-size:10.5pt;font-weight:bold;")
        left.addWidget(t)
        left.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn = pill(T(button), "primary")
        self.btn.clicked.connect(self.clicked.emit)
        row.addWidget(self.btn)
        left.addLayout(row)
        w = QWidget(objectName="bleft")
        w.setLayout(left)
        w.setStyleSheet("QWidget#bleft{background:transparent;}")
        h.addWidget(w, 56)
        h.addSpacing(16)
        h.addStretch(44)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def showEvent(self, e):
        self.moving.play(True)
        super().showEvent(e)

    def hideEvent(self, e):
        self.moving.play(False)
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.setClipPath(path)
        p.fillRect(r, QColor("#000000"))
        ar = QRectF(r.width() * 0.56, 0, r.width() * 0.44, r.height())
        paint_cover(p, self.moving.pixmap(), ar, 0.5, 0.5 if self.moving.frames else self.fy)
        g = QLinearGradient(ar.left() - 1, 0, ar.left() + 48, 0)
        g.setColorAt(0, QColor(0, 0, 0, 255))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(ar.left() - 1, 0, 49, r.height()), g)


class AppCard(Card):
    """앱 카드: 아이콘 · 이름 · ⋯ / 상태 줄(설치 중 78%) / 설명 / '제품 세부 정보 보기' / 버튼."""
    action = Signal(str, str)      # product id, 동작

    def __init__(self, p, model, installed_view=False, parent=None):
        super().__init__("section", 14, True, parent)
        self.p, self.model, self.installed_view = p, model, installed_view
        self.setMinimumHeight(270)          # 이름 · 한글 · 영문 분류 + 호환 · 설치 여부 + 설명 3~4줄
        self.setMinimumWidth(230)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 14, 14)
        v.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(AppTile(p, 34), 0, Qt.AlignTop)
        info = INFO.get(p.id)
        # 이름 / 한글 분류 / 영문 분류 (사용자 정한 순서)
        name = QLabel(p.name)
        name.setStyleSheet(f"color:{theme.t('ink')};background:transparent;font-size:10.5pt;font-weight:bold;")
        nc = QVBoxLayout()
        nc.setSpacing(1)
        nc.addWidget(name)
        if info and info.ko and not is_en():              # 영어로 볼 때는 영문 분류 한 줄만
            ko = QLabel(info.ko)
            ko.setWordWrap(True)
            ko.setStyleSheet(f"color:{theme.t('ink')};background:transparent;font-size:9pt;")
            nc.addWidget(ko)
        if info and info.en:
            en = QLabel(info.en)
            en.setWordWrap(True)
            en.setStyleSheet(f"color:{theme.t('sub')};background:transparent;font-size:8pt;")
            nc.addWidget(en)
        top.addLayout(nc, 1)
        self.more = QToolButton()
        self.more.setPopupMode(QToolButton.InstantPopup)
        self.more.setCursor(Qt.PointingHandCursor)
        self.more.setFixedSize(30, 26)
        self.more.setIcon(icons.icon("more", theme.t("ink"), 18))
        self.more.setStyleSheet(f"QToolButton{{border:none;border-radius:13px;background:transparent;}}"
                                f"QToolButton:hover{{background:{theme.t('hover')};}}"
                                "QToolButton::menu-indicator{image:none;width:0;}")
        self.menu = QMenu(self)
        self.more.setMenu(self.menu)
        top.addWidget(self.more)
        v.addLayout(top)
        # 호환 운영체제 (Windows · Mac) + 설치 여부
        self.oses = model.os_list(p) if hasattr(model, "os_list") else []
        self.compat = QLabel()
        self.compat.setToolTip(T("{os} 데스크톱에서 사용할 수 있습니다.", os=" · ".join(self.oses)) if self.oses else "")
        v.addWidget(self.compat)
        st = QHBoxLayout()
        st.setSpacing(6)
        self.spin = Spinner(14)
        st.addWidget(self.spin)
        self.status = QLabel()
        st.addWidget(self.status, 1)
        self.status_row = QWidget()
        self.status_row.setLayout(st)
        st.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.status_row)
        self.desc = QLabel(T(info.short) if info and info.short else T(p.desc))
        self.desc.setWordWrap(True)
        self.desc.setStyleSheet(f"color:{theme.t('ink')};background:transparent;font-size:9pt;")
        v.addWidget(self.desc)
        # 설치 · 업데이트 중에는 설명 대신 설명 애니메이션
        self.anim = None
        if info and info.anim:
            self.anim = AnimView(info.anim, radius=8)
            self.anim.setFixedHeight(120)
            self.anim.hide()
            v.addWidget(self.anim)
        self.detail = Link(T("제품 세부 정보 보기"))
        self.detail.clicked.connect(lambda: self.action.emit(p.id, "detail"))
        v.addWidget(self.detail, 0, Qt.AlignLeft)
        v.addStretch(1)
        bot = QHBoxLayout()
        bot.addStretch(1)
        self.btn = pill(T("설치"))
        self.btn.clicked.connect(lambda: self.btn.property("act") and self.action.emit(p.id, self.btn.property("act")))
        bot.addWidget(self.btn)
        v.addLayout(bot)
        self.refresh()

    def refresh(self, *_):
        k = pal()
        m, p = self.model, self.p
        st = m.state(p)
        inst = m.installed.get(p.id)
        rel = m.latest.get(p.id)
        job = m.jobs.get(p.id)
        allowed = m.can_use(p.id)
        status, color, spin = "", k["sub"], False
        kind = "outline"
        req = m.requested(p.id) if not allowed else None
        if not allowed and st != "busy":
            if req:
                status, color = T("승인 요청됨 · 관리자 확인 중"), k["acc"]
                text_, act = T("요청됨"), ""
            elif req is False:
                status, color = T("관리자 승인 필요"), k["neg"]
                text_, act = T("승인 요청"), "request"
            else:
                status, color = T("관리자 승인 필요"), k["neg"]
                text_, act = T("승인 필요"), ""
        elif st == "busy":
            status, color, spin = job.label(), k["ink"], True
            text_, act = (T("취소"), "cancel") if job.can_cancel() else (T(job.verb + " 중"), "")
        elif st == "update":
            status, color = T("업데이트 사용 가능 · v{v}", v=rel.version), k["acc"]
            text_, act, kind = T("업데이트"), "update", "primary"
        elif st == "installed":
            text_, act = T("열기"), "open"
        elif st == "none":
            text_, act = T("설치"), "install"
        elif st == "nomac":
            status = T("Mac 버전 준비 중")
            text_, act = T("준비 중"), ""
        else:
            status = T("서버에 연결할 수 없음")
            text_, act = T("설치"), ""
        os_txt = " · ".join(self.oses)
        if inst:
            inst_txt = T("설치됨 · v{v}", v=inst["version"])
            icol = k["ok"]
        else:
            inst_txt, icol = T("설치 안 됨"), k["sub"]
        self.compat.setText(f"<span style='color:{k['sub']}'>{os_txt}</span>"
                            + (f"<span style='color:{k['line2']}'>  |  </span>" if os_txt else "")
                            + f"<span style='color:{icol}'>{inst_txt}</span>")
        self.compat.setStyleSheet("background:transparent;font-size:8.5pt;")
        busy = st == "busy"
        if self.anim is not None:
            self.anim.setVisible(busy)
            self.desc.setVisible(not busy)
        self.status_row.setVisible(bool(status))
        self.spin.setVisible(spin)
        self.status.setText(status)
        self.status.setStyleSheet(f"color:{color};background:transparent;font-size:9pt;")
        self.btn.setText(text_)
        self.btn.setProperty("act", act)
        self.btn.setProperty("kind", kind)
        self.btn.setEnabled(bool(act))
        repolish(self.btn)
        self.menu.clear()
        if inst and allowed:
            self.menu.addAction(T("열기"), lambda: self.action.emit(p.id, "open"))
            if st == "update":
                self.menu.addAction(T("업데이트"), lambda: self.action.emit(p.id, "update"))
        if req is False:
            self.menu.addAction(T("승인 요청"), lambda: self.action.emit(p.id, "request"))
        self.menu.addAction(T("제품 세부 정보 보기"), lambda: self.action.emit(p.id, "detail"))
        if rel:
            self.menu.addAction(T("새로운 기능 보기"), lambda: self.action.emit(p.id, "notes"))
        if inst and st != "busy":
            self.menu.addSeparator()
            self.menu.addAction(T("제거…"), lambda: self.action.emit(p.id, "remove"))


class SoonCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        k = pal()
        self.setObjectName("soon")
        self.setMinimumHeight(200)
        self.setStyleSheet(f"QFrame#soon{{border:2px dashed {k['line2']};border-radius:14px;background:transparent;}}"
                           f"QLabel{{color:{k['sub']};background:transparent;border:none;}}")
        v = QVBoxLayout(self)
        v.addStretch(1)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("apps", k["sub"], 30))
        ic.setAlignment(Qt.AlignCenter)
        v.addWidget(ic)
        l = QLabel(T("새 앱이 출시되면 여기에 표시됩니다"))
        l.setAlignment(Qt.AlignCenter)
        v.addWidget(l)
        v.addStretch(1)


def chip(text_: str, checked=False, icon: str | None = None) -> QPushButton:
    """분류 칩 (내 앱 / 모든 앱 / 업무 …)."""
    k = pal()
    b = QPushButton(text_)
    b.setCheckable(True)
    b.setChecked(checked)
    b.setCursor(Qt.PointingHandCursor)
    b.setProperty("kind", "chip")
    if icon:
        b.setIcon(icons.icon(icon, k["chip_on_ink"] if checked else k["ink"], 16))
        b.setIconSize(QSize(16, 16))
    return b


def job_text(job) -> str:
    """활동 창 · 세부 정보에 쓰는 진행 문구."""
    if job is None:
        return ""
    return job.label()


def size_text(rel) -> str:
    return updates.mb(rel.size) if rel and rel.size else ""
