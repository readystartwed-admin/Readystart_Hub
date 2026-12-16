"""실행 시 로딩 화면 (Adobe 앱 스플래시 구성).

왼쪽: 진한 패널(앱 타일, 앱 이름, 저작권, 제작자, 진행 상태, 크레딧, 아래쪽 Hub 표시)
오른쪽: 큰 아트워크
"""
from __future__ import annotations

from datetime import date
from typing import Callable

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QPixmap, QTextOption
from PySide6.QtWidgets import QWidget

from .. import theme
from .spectrum import art, paint_cover, paint_product
from hub.dashlang import T

W, H = 780, 480   # W 는 그림 비율에 맞춰 다시 정한다 (그림 전체가 보이게)
PANEL = 318


def _panel_color(tile_bg: str) -> QColor:
    c = QColor(tile_bg)
    return c.lighter(118) if c.lightness() < 40 else c


def _hub_logo(size: int) -> QPixmap:
    """아래쪽 'Readystart Hub' 표시용 작은 로고 (assets/hub.png)."""
    pm = art("hub.png")
    dpr = 2.0
    pm = pm.scaled(int(size * dpr), int(size * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm.setDevicePixelRatio(dpr)
    return pm


class Splash(QWidget):
    def __init__(self, version: str = "", product=None):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        if product is None:
            from ..products import NEXUS as product
        self.product, self.version = product, version
        self.status = T("시작하는 중…")
        self.progress = 0.0
        pm = art(product.art)
        aw = round(H * pm.width() / pm.height()) if not pm.isNull() else W - PANEL
        self._w = PANEL + aw
        self.setFixedSize(self._w, H)
        self.setWindowTitle(product.name)
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.center() - self.rect().center())
        self._logo = _hub_logo(18)
        self.setWindowOpacity(0.0)
        self._fade = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=260)
        self._fade.valueChanged.connect(self.setWindowOpacity)

    def showEvent(self, e):
        super().showEvent(e)
        self._fade.start()

    # 그리기 ---------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        pr = self.product
        fg = QColor(pr.tile_fg)
        # 오른쪽 아트워크 + 왼쪽 패널
        paint_cover(p, art(pr.art), QRectF(PANEL, 0, self._w - PANEL, H), fx=0.5, fy=0.5)
        p.fillRect(QRectF(0, 0, PANEL, H), _panel_color(pr.tile_bg))
        x, wtxt = 30, PANEL - 56
        # 앱 타일 + 이름
        paint_product(p, QRectF(x, 30, 56, 56), pr, outline=True)
        p.setFont(theme.brand_font(25, bold=False))
        p.setPen(fg)
        p.drawText(QRectF(x, 98, wtxt, 34), Qt.AlignLeft | Qt.AlignVCenter, pr.name)
        # 저작권 / 제작자
        small = QFont(theme.UI_FONT)
        small.setFamilies([theme.LATIN_FONT, theme.UI_FONT])
        small.setPixelSize(10)
        p.setFont(small)
        soft = QColor(255, 255, 255, 200)
        dim = QColor(255, 255, 255, 150)
        y = 142
        p.setPen(soft)
        p.drawText(QRectF(x, y, wtxt, 14), Qt.AlignLeft, f"© 2026-{date.today().year} Readystart. All rights reserved."
                   if date.today().year > 2026 else "© 2026 Readystart. All rights reserved.")
        y += 26
        bold = QFont(small)
        bold.setBold(True)
        p.setFont(bold)
        p.drawText(QRectF(x, y, wtxt, 14), Qt.AlignLeft, T("제작: Readystart"))
        y += 15
        p.setFont(small)
        p.setPen(dim)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WordWrap)
        p.drawText(QRectF(x, y, wtxt, 30), T("자세한 내용 및 고지 사항은 {name} 정보 화면에서 확인하십시오.", name=pr.name), opt)
        # 진행 상태
        y += 42
        p.setPen(soft)
        p.drawText(QRectF(x, y, wtxt, 14), Qt.AlignLeft, self.status)
        # 크레딧
        y += 26
        p.setPen(dim)
        p.drawText(QRectF(x, y, wtxt, H - y - 60), ", ".join(T(c) for c in pr.credits) + " …", opt)
        # 아래쪽: Readystart Hub 표시 + 버전
        p.drawPixmap(x, H - 40, self._logo)
        f = QFont(theme.LATIN_FONT)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(soft)
        p.drawText(QRectF(x + 26, H - 42, 160, 22), Qt.AlignLeft | Qt.AlignVCenter, "Readystart Hub")
        if self.version:
            p.setPen(dim)
            p.drawText(QRectF(PANEL - 120, H - 42, 94, 22), Qt.AlignRight | Qt.AlignVCenter, f"v{self.version}")
        # 진행 막대 (패널 아래쪽 가장자리의 얇은 선)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 25))
        p.drawRect(QRectF(0, H - 3, PANEL, 3))
        p.setBrush(fg)
        p.drawRect(QRectF(0, H - 3, PANEL * self.progress, 3))
        # 테두리
        p.setPen(QPen(QColor(0, 0, 0, 120), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5))

    def set_status(self, text: str):
        self.status = text
        self.repaint()

    # 진행 ---------------------------------------------------------------
    def run(self, steps: list[tuple[str, Callable]], done: Callable, min_ms=2000):
        """steps 를 차례로 실행하면서 진행 막대를 채운다. 모두 끝나면 done(err) 호출."""
        self._steps, self._done, self._i = list(steps), done, 0
        self._anim_done = False
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=min_ms)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)
        self._anim.valueChanged.connect(self._on_value)
        self._anim.finished.connect(self._on_anim_done)
        self._anim.start()
        QTimer.singleShot(200, self._next)

    def _on_value(self, v):
        n = max(1, len(self._steps))
        cap = (self._i + 1) / n       # 아직 끝나지 않은 단계 이상으로는 채우지 않음
        self.progress = min(v, cap)
        self.update()

    def _next(self):
        if self._i >= len(self._steps):
            self._finish()
            return
        text, fn = self._steps[self._i]
        self.set_status(T(text))
        try:
            fn()
        except Exception as ex:      # 오류는 done 쪽에서 처리하도록 넘긴다
            self._error = ex
            self._i = len(self._steps)
            self._finish()
            return
        self._i += 1
        delay = int(self._anim.duration() / max(1, len(self._steps)) * 0.85)
        QTimer.singleShot(delay, self._next)

    def _on_anim_done(self):
        self._anim_done = True
        self._finish()

    def _finish(self):
        if getattr(self, "_fired", False):
            return
        err = getattr(self, "_error", None)
        if err is None and (self._i < len(self._steps) or not self._anim_done):
            return
        self._fired = True
        self._anim.stop()
        self.progress = 1.0
        self.set_status(T("준비 완료") if err is None else T("오류가 발생했습니다"))
        QTimer.singleShot(250, lambda: self._done(err))
