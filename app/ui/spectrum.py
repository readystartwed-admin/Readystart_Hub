"""Spectrum(Adobe 디자인 시스템) 느낌의 공통 위젯.

AppTile: 두 글자 앱 타일 / Avatar: 이름 첫 글자 원 / ThinBar: 얇은 진행 막대
ArtView: 그림을 꽉 채워 그리기 / NavRail: 왼쪽 아이콘 메뉴 / IconButton: 아이콘만 있는 버튼
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from .. import theme
from . import icons
from .brand import asset

_ART_CACHE: dict[str, QPixmap] = {}


def art(name: str) -> QPixmap:
    if name not in _ART_CACHE:
        _ART_CACHE[name] = QPixmap(asset(name))
    return _ART_CACHE[name]


def paint_cover(p: QPainter, pm: QPixmap, r: QRectF, fx=0.5, fy=0.5):
    """그림을 비율 유지하며 r 을 꽉 채우게(넘치는 부분은 잘라서) 그린다."""
    if pm.isNull():
        p.fillRect(r, QColor("#0a1a22"))
        return
    sw, sh = pm.width(), pm.height()
    scale = max(r.width() / sw, r.height() / sh)
    cw, ch = r.width() / scale, r.height() / scale
    src = QRectF((sw - cw) * fx, (sh - ch) * fy, cw, ch)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(r, pm, src)


def tile_path(r: QRectF) -> QPainterPath:
    path = QPainterPath()
    rad = r.width() * 0.18
    path.addRoundedRect(r, rad, rad)
    return path


def paint_tile(p: QPainter, r: QRectF, code: str, bg: str, fg: str, outline=False):
    """Adobe 앱 아이콘 구성: 짙은 남색 둥근 사각형 + 밝은 두 글자 (Source Sans 3 ExtraBold)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    path = tile_path(r)
    p.fillPath(path, QColor(bg))
    if outline:
        w = max(1.0, r.width() * 0.03)
        p.setPen(QPen(QColor(fg), w))
        p.drawPath(tile_path(r.adjusted(w / 2, w / 2, -w / 2, -w / 2)))
    f = QFont(theme.BRAND_FONT)
    f.setPixelSize(max(6, int(r.height() * 0.66)))
    f.setWeight(QFont.ExtraBold)
    f.setLetterSpacing(QFont.PercentageSpacing, 100)
    f.setHintingPreference(QFont.PreferNoHinting)
    # 글자를 글리프 외곽선으로 그려서 가운데에 정확히 놓는다
    tp = QPainterPath()
    tp.addText(0, 0, f, code)
    br = tp.boundingRect()
    tp.translate(r.center().x() - br.center().x(), r.center().y() - br.center().y() + r.height() * 0.005)
    p.fillPath(tp, QColor(fg))
    p.restore()


_ICON_PX: dict = {}


def _icon_px(name: str, px: int):
    """앱 로고를 그릴 크기로 미리 곱게 줄인 그림 (큰 그림을 한 번에 줄여 그리면 글자 가장자리가 거칠다)."""
    pm = art(name)
    if px <= 0 or px >= pm.width():
        return pm
    if (name, px) not in _ICON_PX:
        _ICON_PX[name, px] = pm.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return _ICON_PX[name, px]


def paint_product(p: QPainter, r: QRectF, product, outline=False):
    """앱 아이콘: 그림 아이콘이 있으면 그림, 없으면 두 글자 타일."""
    if getattr(product, "icon", ""):
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        pm = _icon_px(product.icon, round(r.width() * p.device().devicePixelRatioF()))
        p.drawPixmap(r, pm, QRectF(pm.rect()))
        p.restore()
        return
    paint_tile(p, r, product.code, product.tile_bg, product.tile_fg, outline)


class AppTile(QWidget):
    def __init__(self, product, size=40, outline=False, parent=None):
        super().__init__(parent)
        self.product, self.outline = product, outline
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        paint_product(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.product, self.outline)


def avatar_path(username: str) -> str:
    """사용자가 고른 프로필 사진 파일 위치 (이 PC 의 사용자 폴더, 설치 폴더와 별개)."""
    import os
    import re
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    safe = re.sub(r"[^\w.-]", "_", username or "user")
    return os.path.join(base, "Readystart", "avatars", f"{safe}.png")


class Avatar(QToolButton):
    """사용자 원 (오른쪽 위). 프로필 사진이 있으면 사진을, 없으면 이름 첫 글자를 그린다."""

    def __init__(self, name: str, size=30, parent=None, username: str = ""):
        super().__init__(parent)
        self.letter = (name or "?").strip()[:1].upper() or "?"
        self.username = username
        self.badge = False          # 오른쪽 아래 연필 표시 (사진 바꾸기)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QToolButton{border:none;background:transparent;}"
                           "QToolButton::menu-indicator{image:none;width:0;}")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#5fd4ff"))
        g.setColorAt(1, QColor("#3b63fb"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(r)
        photo = QPixmap(avatar_path(self.username)) if self.username else QPixmap()
        if not photo.isNull():
            p.save()
            clip = QPainterPath()
            clip.addEllipse(r)
            p.setClipPath(clip)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(r, photo, QRectF(photo.rect()))
            p.restore()
        if self.underMouse():
            p.setPen(QPen(QColor(theme.t("outline")), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(-0.5, -0.5, 0.5, 0.5))
        f = QFont(theme.UI_FONT)
        f.setPixelSize(int(self.height() * 0.44))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("white"))
        if photo.isNull():
            p.drawText(r, Qt.AlignCenter, self.letter)
        if self.badge:
            d = max(18.0, r.width() * 0.34)
            b = QRectF(r.right() - d + 2, r.bottom() - d + 2, d, d)
            p.setPen(QPen(QColor("white"), 2))
            p.setBrush(QColor("#3b63fb"))
            p.drawEllipse(b)
            ic = icons.icon("edit", "white", int(d * 0.6)).pixmap(int(d * 0.6), int(d * 0.6))
            p.drawPixmap(int(b.center().x() - ic.width() / 2), int(b.center().y() - ic.height() / 2), ic)


class ThinBar(QWidget):
    """Spectrum 진행 막대: 4px 트랙 + 채움. value 가 None 이면 움직이는 막대(진행률 모름)."""

    def __init__(self, width=None, height=4, color=None, track=None, parent=None):
        super().__init__(parent)
        self._v: float | None = 0.0
        self.color, self.track = color, track
        self.setFixedHeight(height)
        if width:
            self.setFixedWidth(width)
        else:
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._phase = 0.0
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=1400, loopCount=-1)
        self._anim.setEasingCurve(QEasingCurve.InOutSine)
        self._anim.valueChanged.connect(self._tick)

    def _tick(self, v):
        self._phase = v
        self.update()

    def setValue(self, v: float | None):
        self._v = None if v is None else max(0.0, min(1.0, v))
        if self._v is None and self._anim.state() != QVariantAnimation.Running:
            self._anim.start()
        elif self._v is not None:
            self._anim.stop()
        self.update()

    def value(self):
        return self._v

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setBrush(QColor(self.track or (QColor(255, 255, 255, 40) if theme.dark_mode else QColor(0, 0, 0, 30))))
        p.drawRoundedRect(r, rad, rad)
        col = QColor(self.color or theme.t("acc"))
        p.setBrush(col)
        if self._v is None:
            w = r.width() * 0.3
            x = -w + (r.width() + w) * self._phase
            p.setClipRect(r)
            p.drawRoundedRect(QRectF(x, 0, w, r.height()), rad, rad)
        elif self._v > 0:
            p.drawRoundedRect(QRectF(0, 0, max(r.height(), r.width() * self._v), r.height()), rad, rad)


class ArtView(QWidget):
    """그림을 꽉 채워 보여 주는 영역 (모서리 둥글게 가능)."""

    def __init__(self, name: str, radius=0, fx=0.5, fy=0.5, shade=0, parent=None):
        super().__init__(parent)
        self.name, self.radius, self.fx, self.fy, self.shade = name, radius, fx, fy, shade

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if self.radius:
            path = QPainterPath()
            path.addRoundedRect(r, self.radius, self.radius)
            p.setClipPath(path)
        paint_cover(p, art(self.name), r, self.fx, self.fy)
        if self.shade:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(0, 0, 0, self.shade))
            g.setColorAt(0.7, QColor(0, 0, 0, 0))
            p.fillRect(r, g)


class IconButton(QToolButton):
    """아이콘만 있는 둥근 버튼 (머리글의 도움말/알림 등)."""

    def __init__(self, icon_name: str, tip="", size=32, parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.setToolTip(tip)
        self.setFixedSize(size, size)
        self.setIconSize(QSize(20, 20))
        self.setCursor(Qt.PointingHandCursor)
        self.restyle()

    def restyle(self):
        k = theme.tokens
        self.setIcon(icons.icon(self.icon_name, k["mut"], 20))
        self.setStyleSheet(f"QToolButton{{border:none;border-radius:{self.width() // 2}px;background:transparent;}}"
                           f"QToolButton:hover{{background:{k['hover']};}}"
                           "QToolButton::menu-indicator{image:none;width:0;}")


class NavRail(QFrame):
    """Creative Cloud 왼쪽 메뉴: 아이콘 + 작은 이름, 선택된 항목은 둥근 배경."""
    changed = Signal(int)

    def __init__(self, width=76, parent=None, compact=False):
        super().__init__(parent)
        self.setObjectName("rail")
        self.compact = compact       # True: 포토샵 도구 막대처럼 아이콘만
        self.setFixedWidth(width)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(5, 8, 5, 8) if compact else self.lay.setContentsMargins(6, 10, 6, 10)
        self.lay.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.group.idClicked.connect(self.changed.emit)
        self.items: list[QToolButton] = []
        self._ntop = 0
        self.lay.addStretch(1)

    def add(self, icon_name: str, text: str, bottom=False) -> QToolButton:
        b = QToolButton(objectName="railbtn")
        b.setText(text)
        b.setProperty("icon_name", icon_name)
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        if self.compact:
            b.setToolButtonStyle(Qt.ToolButtonIconOnly)
            b.setIconSize(QSize(20, 20))
            b.setFixedSize(self.width() - 10, 36)
            b.setToolTip(text)
        else:
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(22, 22))
            b.setFixedWidth(self.width() - 12)
            b.setMinimumHeight(56)
        self.group.addButton(b, len(self.items))
        self.items.append(b)
        if bottom:
            self.lay.addWidget(b)
        else:
            self.lay.insertWidget(self._ntop, b)   # 가운데 빈 공간(stretch) 앞
            self._ntop += 1
        self.restyle()
        return b

    def select(self, i: int):
        self.items[i].setChecked(True)

    def set_badge(self, b: QToolButton, on: bool):
        b.setProperty("badge", on)
        self.restyle()

    def add_separator(self):
        f = QFrame(objectName="railsep")
        f.setFixedHeight(1)
        self.lay.insertWidget(self._ntop, f)
        self._ntop += 1

    def restyle(self):
        k = theme.tokens
        self.setStyleSheet(f"""
        QFrame#rail {{ background:{k['base']}; border:none; border-right:1px solid {k['line']}; }}
        QToolButton#railbtn {{ border:none; border-radius:10px; background:transparent; color:{k['mut']};
                               font-size:8pt; padding:6px 2px 5px 2px; }}
        QToolButton#railbtn:hover {{ background:{k['hover']}; color:{k['ink']}; }}
        QToolButton#railbtn:checked {{ background:{k['tagbg']}; color:{k['ink']}; font-weight:bold; }}
        QFrame#railsep {{ background:{k['line']}; border:none; margin:4px 6px; }}
        """ + (f"""
        QFrame#rail {{ background:{k['panel']}; border-right:1px solid {k['line']}; }}
        QToolButton#railbtn {{ border-radius:6px; padding:0; }}
        QToolButton#railbtn:checked {{ background:{k['hover']}; }}
        """ if self.compact else ""))
        sz = 20 if self.compact else 22
        for b in self.items:
            n = b.property("icon_name")
            if b.property("badge"):
                b.setIcon(icons.badge_icon(k["mut"], n, sz))
            else:
                b.setIcon(icons.icon(n, k["mut"], sz, checked_col=k["ink"]))
