"""처음 실행 안내: 'Readystart Hub 시작' 환영 창 → 안내 말풍선(앱 실행하기 1/2, 앱 탐색하기 2/2)."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from app import theme

from .widgets import pal, pill, text
from .dashlang import T


class _Illust(QWidget):
    """선 그림: 'apps' = 앱 타일 네 개(하나는 +) / 'files' = 폴더와 문서."""

    def __init__(self, kind: str):
        super().__init__()
        self.kind = kind
        self.setFixedSize(150, 140)

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        grey = QColor(k["sub"])
        blue = QColor(k["acc"])
        p.setBrush(Qt.NoBrush)
        if self.kind == "apps":
            boxes = [(15, 10), (80, 10), (15, 75), (80, 75)]
            for i, (x, y) in enumerate(boxes):
                r = QRectF(x, y, 56, 56)
                p.setPen(QPen(blue if i == 1 else grey, 2.2 if i == 1 else 1.8))
                p.drawRoundedRect(r, 10, 10)
                c = r.center()
                if i == 0:      # 정육면체
                    path = QPainterPath()
                    path.moveTo(c.x(), c.y() - 15); path.lineTo(c.x() + 14, c.y() - 7); path.lineTo(c.x() + 14, c.y() + 9)
                    path.lineTo(c.x(), c.y() + 17); path.lineTo(c.x() - 14, c.y() + 9); path.lineTo(c.x() - 14, c.y() - 7)
                    path.closeSubpath()
                    p.drawPath(path)
                    p.drawLine(QPointF(c.x() - 14, c.y() - 7), QPointF(c.x(), c.y() + 1))
                    p.drawLine(QPointF(c.x() + 14, c.y() - 7), QPointF(c.x(), c.y() + 1))
                    p.drawLine(QPointF(c.x(), c.y() + 1), QPointF(c.x(), c.y() + 17))
                elif i == 1:    # +
                    p.drawLine(QPointF(c.x() - 15, c.y()), QPointF(c.x() + 15, c.y()))
                    p.drawLine(QPointF(c.x(), c.y() - 15), QPointF(c.x(), c.y() + 15))
                elif i == 2:    # 재생
                    p.drawEllipse(c, 16, 16)
                    path = QPainterPath()
                    path.moveTo(c.x() - 5, c.y() - 8); path.lineTo(c.x() + 8, c.y()); path.lineTo(c.x() - 5, c.y() + 8)
                    path.closeSubpath()
                    p.drawPath(path)
                else:           # 겹친 사각형
                    p.drawRoundedRect(QRectF(c.x() - 14, c.y() - 14, 20, 20), 3, 3)
                    p.drawRoundedRect(QRectF(c.x() - 6, c.y() - 6, 20, 20), 3, 3)
        else:
            p.setPen(QPen(grey, 1.8))
            p.drawEllipse(QPointF(26, 52), 10, 10)
            p.setPen(QPen(blue, 2.2))
            p.drawRoundedRect(QRectF(58, 8, 46, 58), 5, 5)
            p.setPen(QPen(grey, 1.8))
            p.save()
            p.translate(52, 30)
            p.rotate(-14)
            p.drawRoundedRect(QRectF(0, 0, 40, 52), 5, 5)
            p.restore()
            path = QPainterPath()
            path.moveTo(30, 132); path.lineTo(30, 78); path.lineTo(58, 78); path.lineTo(66, 88); path.lineTo(122, 88)
            path.lineTo(122, 132); path.closeSubpath()
            p.drawPath(path)
            path = QPainterPath()
            path.moveTo(30, 132); path.lineTo(44, 98); path.lineTo(136, 98); path.lineTo(122, 132)
            p.drawPath(path)
            star = QPainterPath()
            import math
            cx, cy = 124, 58
            for i in range(10):
                rr = 12 if i % 2 == 0 else 5
                a = -math.pi / 2 + i * math.pi / 5
                pt = QPointF(cx + rr * math.cos(a), cy + rr * math.sin(a))
                star.moveTo(pt) if i == 0 else star.lineTo(pt)
            star.closeSubpath()
            p.drawPath(star)
            p.drawArc(QRectF(108, 12, 30, 30), 30 * 16, 200 * 16)


class Overlay(QWidget):
    """창 전체를 어둡게 덮는 막 (가운데에 창 하나)."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setGeometry(host.rect())
        host.installEventFilter(self)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))


class WelcomeDialog(Overlay):
    finished = Signal()

    def __init__(self, host: QWidget):
        super().__init__(host)
        k = pal()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        card = QFrame(objectName="wcard")
        card.setFixedWidth(560)
        card.setStyleSheet(f"QFrame#wcard{{background:{k['card'] if theme.dark_mode else '#f6f6f6'};"
                           f"border-radius:6px;}}")
        lay.addWidget(card)
        v = QVBoxLayout(card)
        v.setContentsMargins(40, 34, 40, 34)
        v.setSpacing(14)
        v.addWidget(text(T("Readystart Hub 시작"), "h2"))
        v.addWidget(self._line())
        row = QHBoxLayout()
        row.setSpacing(40)
        row.addStretch(1)
        for kind, label in (("apps", T("내 앱 관리")), ("files", T("파일 액세스"))):
            col = QVBoxLayout()
            col.setSpacing(10)
            col.addWidget(_Illust(kind), 0, Qt.AlignHCenter)
            l = text(label, "small")
            l.setAlignment(Qt.AlignCenter)
            col.addWidget(l)
            row.addLayout(col)
        row.addStretch(1)
        v.addSpacing(6)
        v.addLayout(row)
        v.addSpacing(6)
        v.addWidget(self._line())
        v.addWidget(text(T("이는 데스크탑에서 실행 중인 Readystart Hub 입니다. 여기에서 Readystart 앱과 최근 파일, "
                         "새로운 기능과 소식을 찾고 관리할 수 있습니다."), "ink", wrap=True))
        v.addWidget(text(T("Readystart Hub 가 설치된 앱을 최신 상태로 유지하도록 새 버전을 알려 드립니다. "
                         "'업데이트 관리'에서 언제든 확인할 수 있습니다."), "ink", wrap=True))
        b = pill(T("완료"), "primary", small=False)
        b.clicked.connect(self._done)
        r = QHBoxLayout()
        r.addStretch(1)
        r.addWidget(b)
        v.addSpacing(6)
        v.addLayout(r)
        self.show()
        self.raise_()

    def _line(self):
        f = QFrame()
        f.setFixedHeight(1)
        f.setStyleSheet(f"background:{theme.t('line2')};border:none;")
        return f

    def _done(self):
        self.hide()
        self.deleteLater()
        self.finished.emit()


class CoachMark(QWidget):
    """대상 위젯 아래에 나타나는 안내 말풍선 + 대상 위의 파란 원."""
    next = Signal()

    W = 300

    def __init__(self, host: QWidget, target: QWidget, title: str, step: str, body: str, button: str):
        super().__init__(host)
        self.host, self.target = host, target
        self.setFixedWidth(self.W)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 30, 24, 20)
        v.setSpacing(12)
        h = QHBoxLayout()
        h.addWidget(text(title, "h3"), 1)
        h.addWidget(text(step, "small"))
        v.addLayout(h)
        v.addWidget(text(body, "ink", wrap=True))
        r = QHBoxLayout()
        r.addStretch(1)
        b = pill(button, "outline")
        b.setStyleSheet("padding:4px 22px;")
        b.clicked.connect(self._next)
        r.addWidget(b)
        v.addLayout(r)
        self.ring = _Ring(host)
        self.adjustSize()
        hh = v.heightForWidth(self.W)       # 여러 줄 설명이 잘리지 않게 폭에 맞춘 높이
        if hh > 0:
            self.setFixedHeight(hh)
        self.place()
        self.ring.show()
        self.show()
        self.raise_()
        host.installEventFilter(self)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.Resize:
            self.place()
        return False

    def place(self):
        tr = self.target.rect()
        c = self.target.mapTo(self.host, tr.center())
        self.ring.move(c.x() - self.ring.width() // 2, c.y() - self.ring.height() // 2)
        bottom = self.target.mapTo(self.host, tr.bottomLeft()).y()
        x = max(8, min(c.x() - 34, self.host.width() - self.W - 8))
        self.arrow_x = c.x() - x
        self.move(x, bottom + 14)

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 11, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        ax = max(16, min(self.arrow_x, r.width() - 16))
        tri = QPainterPath()
        tri.moveTo(ax - 10, 12); tri.lineTo(ax, 1); tri.lineTo(ax + 10, 12); tri.closeSubpath()
        path = path.united(tri)
        p.fillPath(path, QColor(k["card"]))
        p.setPen(QPen(QColor(k["line2"]), 1))
        p.drawPath(path)

    def _next(self):
        self.ring.deleteLater()
        self.deleteLater()
        self.next.emit()


class _Ring(QWidget):
    """대상 위의 파란 원 (천천히 커졌다 작아짐)."""

    def __init__(self, host):
        super().__init__(host)
        self.setFixedSize(40, 40)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._r = 9.0
        a = QVariantAnimation(self, startValue=8.0, endValue=12.0, duration=900, loopCount=-1)
        a.setEasingCurve(QEasingCurve.InOutSine)
        a.valueChanged.connect(self._set)
        a.start()
        self._a = a

    def _set(self, v):
        self._r = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(20, 20)
        p.setPen(QPen(QColor(theme.t("acc")), 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, self._r, self._r)


class _Shield(QWidget):
    """안내 말풍선 동안 창 전체를 어둡게 덮는 막. 말풍선이 가리키는 곳만 밝게 뚫어 둔다."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self.target: QWidget | None = None
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        self.show()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def set_target(self, t: QWidget | None):
        self.target = t
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        t = self.target
        try:
            if t is not None and t.isVisible():
                tl = t.mapTo(self.host, t.rect().topLeft())
                hole = QRectF(tl.x(), tl.y(), t.width(), t.height()).adjusted(-6, -6, 6, 6)
                cut = QPainterPath()
                cut.addRoundedRect(hole, 8, 8)
                path = path.subtracted(cut)
        except RuntimeError:        # 대상 위젯이 이미 지워짐
            pass
        p.fillPath(path, QColor(0, 0, 0, 110))


class _Lock(QObject):
    """안내가 끝날 때까지 Hub 창의 다른 곳을 누르거나 키보드로 움직이지 못하게 막는다.
    말풍선 · 환영 창 안에서의 클릭과 키 입력만 통과시킨다."""

    def __init__(self, win: QWidget):
        super().__init__(win)
        self.win = win
        self.allowed: list[QWidget] = []
        QApplication.instance().installEventFilter(self)

    def release(self):
        app = QApplication.instance()
        if app:
            app.removeEventFilter(self)

    def _inside(self, w: QWidget) -> bool:
        for a in self.allowed:
            try:
                if a is w or a.isAncestorOf(w):
                    return True
            except RuntimeError:
                pass
        return False

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        t = ev.type()
        if t not in _BLOCK:
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.win:
            return False            # 다른 창(또는 위젯이 아닌 것)은 건드리지 않음
        if self._inside(obj):
            return False
        if t == QEvent.ShortcutOverride:
            ev.accept()             # 단축키도 막는다 (이어서 오는 KeyPress 도 여기서 막힘)
        return True


def _block_types():
    from PySide6.QtCore import QEvent
    return {QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick,
            QEvent.Wheel, QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride,
            QEvent.ContextMenu, QEvent.TouchBegin, QEvent.DragEnter, QEvent.Drop}


_BLOCK = _block_types()


class Tour:
    """환영 창 → 안내 말풍선 순서대로 보여 준다.
    안내가 열려 있는 동안은 다른 메뉴 · 탭으로 옮겨 갈 수 없고, 마지막 '확인'을 누르면 풀린다."""

    def __init__(self, win, done):
        self.win, self.done = win, done
        self.shield = None
        self.lock = _Lock(win)
        self.w = WelcomeDialog(win.centralWidget())
        self.lock.allowed = [self.w]
        self.w.finished.connect(self.step1)

    def _show(self, target, title, step, body, button, after):
        host = self.win.centralWidget()
        if self.shield is None:
            self.shield = _Shield(host)
        self.shield.set_target(target)
        self.shield.raise_()
        self.c = CoachMark(host, target, title, step, body, button)
        self.c.ring.raise_()
        self.c.raise_()
        self.lock.allowed = [self.c]
        self.c.next.connect(after)

    def step1(self):
        win = self.win
        win.go("home")
        q = win.home.quick
        t = q.anchor if q else win.home
        self._show(t, T("앱 실행하기"), "1/2",
                   T("설치한 앱을 여기에서 바로 실행하세요. 앱을 설치하면 이 줄에 아이콘이 추가됩니다."), T("다음"),
                   self.step2)

    def step2(self):
        win = self.win
        btns = getattr(win.home, "tab_btns", {})
        t = next((b for n, b in btns.items() if n != "추천 항목"), None) or win.home
        self._show(t, T("앱 탐색하기"), "2/2",
                   T("앱을 선택하여 최신 기능을 살펴보고, 기능 소개를 보고, 바로 실행하세요."), T("확인"),
                   self.finish)

    @property
    def active(self) -> bool:
        return self.lock is not None

    def finish(self):
        """마지막 '확인': 막을 걷고 잠금을 풀어 Hub 를 자유롭게 쓸 수 있게 한다."""
        if self.lock is not None:
            self.lock.release()
            self.lock.deleteLater()
            self.lock = None
        if self.shield is not None:
            self.shield.deleteLater()
            self.shield = None
        self.done()
