"""작은 공용 위젯과 백그라운드 작업."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app import theme


class Task(QThread):
    """오래 걸리는 계산을 화면이 멈추지 않게 따로 돌린다."""
    progress = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent: QObject | None = None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            out = self.fn(lambda msg: self.progress.emit(str(msg)))
        except Exception as e:     # 사용자에게는 쉬운 메시지, 개발용으로 자세한 내용은 콘솔
            from ..fem.elastic import SolveError
            from ..geometry import GeometryError
            if not isinstance(e, (SolveError, GeometryError)):
                traceback.print_exc()
                self.failed.emit(f"예상하지 못한 오류가 났어요: {e}")
            else:
                self.failed.emit(str(e))
            return
        self.done.emit(out)


def heading(text: str, size=15) -> QLabel:
    lb = QLabel(text)
    f = lb.font()
    f.setPixelSize(size)
    f.setBold(True)
    lb.setFont(f)
    return lb


def note(text: str, muted=True) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if muted:
        lb.setStyleSheet(f"color:{theme.t('sub')};")
    return lb


def number(value=0.0, lo=-1e12, hi=1e12, decimals=3, suffix="") -> QDoubleSpinBox:
    sb = QDoubleSpinBox()
    sb.setRange(lo, hi)
    sb.setDecimals(decimals)
    sb.setValue(value)
    sb.setKeyboardTracking(False)
    sb.setButtonSymbols(QDoubleSpinBox.NoButtons)
    if suffix:
        sb.setSuffix(f"  {suffix}")
    sb.setMinimumWidth(120)
    return sb


def card(*widgets, spacing=8) -> QFrame:
    f = QFrame()
    f.setObjectName("vfCard")
    f.setStyleSheet(f"#vfCard{{background:{theme.t('panel')};border:1px solid {theme.t('line')};border-radius:10px;}}")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 12, 14, 12)
    v.setSpacing(spacing)
    for w in widgets:
        v.addWidget(w)
    return f


def rgba(hex_: str, alpha: float) -> str:
    """'#rrggbb' + 투명도 → Qt 스타일시트용 rgba() (Qt 는 #AARRGGBB 순서라서 8자리 hex 를 쓰면 색이 틀어짐)"""
    h = hex_.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{int(alpha * 255)})"


LEVEL_COLORS = {"ok": "#16a34a", "warn": "#d97706", "bad": "#dc2626", "info": "#3b82f6"}


class Verdict(QFrame):
    """결과 한 줄 판정 (색 띠 + 굵은 글씨)"""

    def __init__(self, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        self.lb = QLabel()
        self.lb.setWordWrap(True)
        f = self.lb.font()
        f.setPixelSize(16)
        f.setBold(True)
        self.lb.setFont(f)
        h.addWidget(self.lb)

    def set(self, text: str, level: str):
        c = LEVEL_COLORS.get(level, "#3b82f6")
        self.setStyleSheet(f"Verdict{{background:{rgba(c, 0.13)};border-left:5px solid {c};border-radius:6px;}}")
        self.lb.setStyleSheet(f"color:{c};")
        self.lb.setText(text)


def hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color:{theme.t('line')};")
    return f


class Steps(QWidget):
    """단계 표시 (형상 → 재질 → … → 결과). 완료 ✓ / 지금 ● / 남음 ○"""
    clicked = Signal(int)

    def __init__(self, names, color, parent=None):
        super().__init__(parent)
        self.names, self.color = names, color
        self.h = QHBoxLayout(self)
        self.h.setContentsMargins(0, 0, 0, 0)
        self.h.setSpacing(4)
        self.labels = []
        for i, n in enumerate(names):
            lb = QLabel()
            lb.setCursor(Qt.PointingHandCursor)
            lb.mousePressEvent = lambda e, i=i: self.clicked.emit(i)
            self.labels.append(lb)
            self.h.addWidget(lb)
            if i < len(names) - 1:
                arr = QLabel("›")
                arr.setStyleSheet(f"color:{theme.t('sub')};")
                self.h.addWidget(arr)
        self.h.addStretch(1)
        self.set_state([False] * len(names))

    def set_state(self, done: list):
        cur = next((i for i, d in enumerate(done) if not d), len(done))
        for i, (lb, n) in enumerate(zip(self.labels, self.names)):
            if done[i]:
                lb.setText(f"✓ {n}")
                lb.setStyleSheet(f"color:{self.color};padding:3px 8px;border-radius:10px;background:{rgba(self.color, 0.14)};")
            elif i == cur:
                lb.setText(f"● {n}")
                lb.setStyleSheet(f"color:white;padding:3px 8px;border-radius:10px;background:{self.color};font-weight:bold;")
            else:
                lb.setText(f"○ {n}")
                lb.setStyleSheet(f"color:{theme.t('sub')};padding:3px 8px;")
