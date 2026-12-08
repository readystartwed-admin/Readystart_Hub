"""Nexus 브랜드 요소: 로고, 네온 글자, 그라데이션 배경, 진행 막대."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap, QRadialGradient
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QWidget

from .. import theme

APP_NAME = "Nexus"
TAGLINE = "모든 업무 데이터의 중심지"
GATE_TEXT = "#eaf6fb"
CYAN = "#5fd4ff"


def asset(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base, "assets", rel)


def logo_pixmap(size: int) -> QPixmap:
    pm = QPixmap(asset("logo.png"))
    if pm.isNull():
        pm = QPixmap(asset("app.png"))
    dpr = 2.0
    pm = pm.scaled(int(size * dpr), int(size * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm.setDevicePixelRatio(dpr)
    return pm


class GlowLogo(QLabel):
    """로고 + 은은하게 맥동하는 하늘색 빛."""

    def __init__(self, size: int, pulse=True, glow=True, parent=None):
        super().__init__(parent)
        self.setPixmap(logo_pixmap(size))
        self.setFixedSize(size + 2, size + 2)
        self.setAlignment(Qt.AlignCenter)
        if not glow:
            return
        eff = QGraphicsDropShadowEffect(self)
        eff.setOffset(0, 0)
        eff.setColor(QColor(64, 196, 255, 150))
        eff.setBlurRadius(size * 0.45)
        self.setGraphicsEffect(eff)
        if pulse:
            self._anim = QVariantAnimation(self, startValue=size * 0.3, endValue=size * 0.8, duration=1300)
            self._anim.setEasingCurve(QEasingCurve.InOutSine)
            self._anim.valueChanged.connect(lambda v: eff.setBlurRadius(v))
            self._anim.finished.connect(self._flip)
            self._anim.start()

    def _flip(self):
        a = self._anim
        a.setDirection(QVariantAnimation.Backward if a.direction() == QVariantAnimation.Forward
                       else QVariantAnimation.Forward)
        a.start()


class Wordmark(QWidget):
    """'N' + 'exus'(네온) 글자."""

    def __init__(self, px: int, on_gate=True, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.a, self.b = QLabel("N"), QLabel("exus")
        for l in (self.a, self.b):
            l.setFont(theme.brand_font(px))
            lay.addWidget(l)
        self.on_gate = on_gate
        self.restyle()

    def restyle(self):
        if self.on_gate or theme.dark_mode:
            ink, neon, glow = (GATE_TEXT if self.on_gate else theme.t("ink")), CYAN, True
        else:
            ink, neon, glow = theme.t("ink"), theme.t("brand"), False
        self.a.setStyleSheet(f"color:{ink}; background:transparent;")
        self.b.setStyleSheet(f"color:{neon}; background:transparent;")
        if glow:
            eff = QGraphicsDropShadowEffect(self.b)
            eff.setOffset(0, 0)
            eff.setBlurRadius(18)
            eff.setColor(QColor(95, 212, 255, 170))
            self.b.setGraphicsEffect(eff)
        else:
            self.b.setGraphicsEffect(None)


def paint_gate_background(widget: QWidget, painter: QPainter, rect: QRectF | None = None, radius=0.0):
    r = rect or QRectF(widget.rect())
    g = QRadialGradient(QPointF(r.center().x(), r.top() + r.height() * 0.42), max(r.width(), r.height()) * 0.62)
    g.setColorAt(0.0, QColor("#0f2a36"))
    g.setColorAt(0.7, QColor("#07090b"))
    g.setColorAt(1.0, QColor("#07090b"))
    painter.setRenderHint(QPainter.Antialiasing)
    if radius:
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        painter.fillPath(path, g)
        painter.setPen(QColor(95, 212, 255, 50))
        painter.drawPath(path)
    else:
        painter.fillRect(r, g)


class GateBackground(QWidget):
    def paintEvent(self, e):
        p = QPainter(self)
        paint_gate_background(self, p)


class ProgressLine(QWidget):
    """280 × 4 px 진행 막대 (하늘색 그라데이션 + 빛)."""

    def __init__(self, width=280, parent=None):
        super().__init__(parent)
        self.setFixedSize(width + 16, 16)
        self._v = 0.0

    def setValue(self, v: float):
        self._v = max(0.0, min(1.0, v))
        self.update()

    def value(self):
        return self._v

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        track = QRectF(8, 6, self.width() - 16, 4)
        p.setBrush(QColor(255, 255, 255, 31))
        p.drawRoundedRect(track, 2, 2)
        if self._v <= 0:
            return
        fill = QRectF(track.left(), track.top(), track.width() * self._v, track.height())
        for grow, alpha in ((6, 18), (4, 30), (2, 55)):   # 빛 번짐
            p.setBrush(QColor(64, 196, 255, alpha))
            p.drawRoundedRect(fill.adjusted(-grow / 2, -grow, grow / 2, grow), 4 + grow, 4 + grow)
        lg = QLinearGradient(fill.topLeft(), fill.topRight())
        lg.setColorAt(0, QColor("#2bb8ff"))
        lg.setColorAt(1, QColor("#7fe3ff"))
        p.setBrush(lg)
        p.drawRoundedRect(fill, 2, 2)
