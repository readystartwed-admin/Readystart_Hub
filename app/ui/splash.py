"""실행 시 로딩 화면."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .brand import GATE_TEXT, TAGLINE, GlowLogo, ProgressLine, Wordmark, paint_gate_background


class Splash(QWidget):
    def __init__(self, version: str = ""):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(600, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 48, 40, 34)
        lay.setSpacing(0)
        lay.addStretch(1)
        logo = GlowLogo(104)
        lay.addWidget(logo, 0, Qt.AlignHCenter)
        lay.addSpacing(22)
        lay.addWidget(Wordmark(46), 0, Qt.AlignHCenter)
        lay.addSpacing(6)
        tag = QLabel(TAGLINE)
        tag.setStyleSheet("color:#bcd3dc; font-size:10.5pt; background:transparent; letter-spacing:1px;")
        lay.addWidget(tag, 0, Qt.AlignHCenter)
        lay.addSpacing(34)
        self.bar = ProgressLine(280)
        lay.addWidget(self.bar, 0, Qt.AlignHCenter)
        lay.addSpacing(10)
        self.msg = QLabel("불러오는 중…")
        self.msg.setStyleSheet(f"color:{GATE_TEXT}; font-size:9pt; background:transparent;")
        lay.addWidget(self.msg, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        self.ver = QLabel(f"v{version}" if version else "")
        self.ver.setStyleSheet("color:rgba(234,246,251,.45); font-size:8pt; background:transparent;")
        lay.addWidget(self.ver, 0, Qt.AlignRight)
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.center() - self.rect().center())

    def paintEvent(self, e):
        p = QPainter(self)
        paint_gate_background(self, p, QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius=20)

    def run(self, steps: list[tuple[str, Callable]], done: Callable, min_ms=2000):
        """steps 를 차례로 실행하면서 진행 막대를 채운다. 모두 끝나면 done() 호출."""
        self._steps, self._done, self._i = list(steps), done, 0
        self._anim_done = False
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=min_ms)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)
        self._anim.valueChanged.connect(self._on_value)
        self._anim.finished.connect(self._on_anim_done)
        self._limit = 0.0
        self._anim.start()
        QTimer.singleShot(150, self._next)

    def _on_value(self, v):
        n = max(1, len(self._steps))
        cap = (self._i + 1) / n       # 아직 끝나지 않은 단계 이상으로는 채우지 않음
        self.bar.setValue(min(v, cap))

    def _next(self):
        if self._i >= len(self._steps):
            self._finish()
            return
        text, fn = self._steps[self._i]
        self.msg.setText(text)
        self.repaint()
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
        self.bar.setValue(1.0)
        self.msg.setText("완료" if err is None else "오류가 발생했습니다")
        QTimer.singleShot(250, lambda: self._done(err))
