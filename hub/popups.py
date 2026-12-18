"""떠 있는 창들: 통합 검색 결과 · 활동(구름 아이콘) · 도움말.

모두 Creative Cloud 데스크탑처럼 흰 둥근 패널 + 옅은 테두리.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from app import theme
from app.products import APPS
from app.ui import icons
from app.ui.spectrum import AppTile, ThinBar

from .catalog import FAQ, INFO
from .widgets import Link, Spinner, clear, icon_label, pal, text
from .dashlang import T
from .dashlang import T, en as is_en


class PopPanel(QWidget):
    """둥근 흰 패널 (팝업)."""

    def __init__(self, parent=None, width=360, popup=True):
        flags = (Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint) if popup else Qt.Widget
        super().__init__(parent, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(width)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(1, 1, 1, 1)
        self.v.setSpacing(0)

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 12, 12)
        p.fillPath(path, QColor(k["card"]))
        p.setPen(QColor(k["line2"]))
        p.drawPath(path)

    def popup_under(self, anchor: QWidget, align="right"):
        self.adjustSize()
        if align == "right":
            g = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 8))
            x = g.x() - self.width()
        else:
            g = anchor.mapToGlobal(QPoint(0, anchor.height() + 8))
            x = g.x()
        scr = anchor.screen().availableGeometry() if anchor.screen() else None
        if scr is not None:
            x = max(scr.left() + 4, min(x, scr.right() - self.width() - 4))
        self.move(x, g.y())
        self.show()


# 통합 검색 -------------------------------------------------------------------
class _Row(QFrame):
    clicked = Signal()

    def __init__(self):
        super().__init__(objectName="srow")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(f"QFrame#srow{{background:transparent;border-radius:6px;}}"
                           f"QFrame#srow:hover{{background:{theme.t('hover')};}}")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


class SearchPopup(QWidget):
    """검색창 아래로 펼쳐지는 결과: 앱 및 서비스(실행 / 자세히 알아보기) + 빠른 작업 + 도움말."""

    def __init__(self, win, search):
        super().__init__(win)
        self.win, self.search = win, search
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(10, 8, 10, 12)
        self.v.setSpacing(2)
        sh = QGraphicsDropShadowEffect(self)
        sh.setBlurRadius(28)
        sh.setOffset(0, 6)
        sh.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(sh)
        self.hide()
        win.installEventFilter(self)

    # 바깥 클릭을 알아채는 앱 전체 필터는 결과 창이 떠 있을 때만 둔다.
    # (늘 걸어 두면 라이트 · 다크 전환처럼 이벤트가 십수만 개 생길 때 그만큼 느려짐)
    def showEvent(self, e):
        super().showEvent(e)
        from PySide6.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self)

    def hideEvent(self, e):
        super().hideEvent(e)
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app:
            app.removeEventFilter(self)

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 14, 14)
        p.fillPath(path, QColor(k["card"]))
        p.setPen(QColor(k["line"]))
        p.drawPath(path)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonPress and self.isVisible():
            gp = ev.globalPosition().toPoint()
            inside = self.rect().contains(self.mapFromGlobal(gp)) or \
                self.search.rect().contains(self.search.mapFromGlobal(gp))
            if not inside:
                self.hide()
        elif t in (QEvent.Resize, QEvent.Move) and obj is self.win and self.isVisible():
            self.place()
        elif t == QEvent.WindowDeactivate and obj is self.win:
            self.hide()
        return False

    def place(self):
        w = max(self.search.width() + 80, 560)
        g = self.search.mapTo(self.win, QPoint(0, 0))
        x = g.x() + self.search.width() // 2 - w // 2
        self.setFixedWidth(w)
        self.v.invalidate()
        self.v.activate()
        h = self.v.totalHeightForWidth(w) if self.v.hasHeightForWidth() else self.v.totalSizeHint().height()
        self.setFixedHeight(max(h, self.v.totalMinimumSize().height()))
        self.move(x, g.y() + self.search.height() + 6)
        self.raise_()

    def open(self):
        self.fill(self.search.text())
        self.show()
        self.place()

    def fill(self, q: str):
        k = pal()
        win, m = self.win, self.win.model
        clear(self.v)
        ql = q.strip().lower()
        apps = [p for p in APPS if not ql or ql in (p.name + p.desc + p.summary + " ".join(p.credits) + T(p.desc)
                                                    + " ".join(T(c) for c in p.credits)).lower()]
        self.v.addWidget(self._section(T("앱 및 서비스")))
        if not apps:
            self.v.addWidget(self._pad(text(T("'{q}' 와(과) 일치하는 앱이 없습니다.", q=q), "p")))
        for p in apps:
            row = _Row()
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 6, 10, 6)
            h.setSpacing(12)
            h.addWidget(AppTile(p, 26))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(text(p.name, "ink"))
            i = INFO.get(p.id)
            col.addWidget(text((i.en if is_en() else i.ko) if i and i.ko else T(p.desc), "sub"))
            h.addLayout(col, 1)
            can_run = bool(m.installed.get(p.id)) and m.can_use(p.id)
            h.addWidget(text(T("실행") if can_run else T("자세히 알아보기"), "small"), 0, Qt.AlignTop)
            row.clicked.connect(lambda pid=p.id, r=can_run: self._go(lambda: win.do(pid, "open" if r else "detail")))
            self.v.addWidget(row)
        faq = [f for f in FAQ if ql and ql in (f[0] + f[1] + T(f[0]) + T(f[1])).lower()][:3]
        if faq:
            self.v.addWidget(self._line())
            self.v.addWidget(self._section(T("도움말")))
            for qq, _ in faq:
                row = _Row()
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 6, 10, 6)
                h.setSpacing(12)
                h.addWidget(icon_label("help", 18, k["mut"]))
                h.addWidget(text(T(qq), "ink"), 1)
                row.clicked.connect(lambda qq=qq: self._go(lambda: win.show_help(qq)))
                self.v.addWidget(row)
        self.v.addWidget(self._line())
        head = QHBoxLayout()
        head.setContentsMargins(10, 4, 10, 2)
        head.addWidget(text(T("Readystart Hub 빠른 작업"), "sub"))
        head.addStretch(1)
        more = Link(T("모든 앱 보기"), bold=False, color=k["link"], size=8.5)
        more.clicked.connect(lambda: self._go(lambda: win.go("apps")))
        head.addWidget(more)
        self.v.addLayout(head)
        tiles = QHBoxLayout()
        tiles.setContentsMargins(10, 6, 10, 0)
        tiles.setSpacing(10)
        # 영어는 칸이 좁아 짧은 이름으로 (Check for updates → Updates, Downloads folder → Downloads)
        for ic, label, fn in (("update", "Updates" if is_en() else T("업데이트 확인"), win.check_updates),
                              ("folder", "Downloads" if is_en() else T("다운로드 폴더"), win.open_downloads),
                              ("download", T("앱 설치"), lambda: win.go("apps")),
                              ("help", T("도움말"), win.show_help)):
            b = QPushButton(label)
            b.setFocusPolicy(Qt.NoFocus)
            b.setIcon(icons.icon(ic, k["ink"], 22))
            b.setIconSize(QSize(22, 22))
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{k['card']};border:1px solid {k['line']};border-radius:8px;"
                            f"padding:14px 12px;text-align:left;font-weight:bold;color:{k['ink']};}}"
                            f"QPushButton:hover{{background:{k['hover']};}}")
            b.clicked.connect(lambda _=False, fn=fn: self._go(fn))
            tiles.addWidget(b, 1)
        self.v.addLayout(tiles)
        if self.isVisible():
            self.place()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self.isVisible() and self.place())   # 새 줄들이 보이고 난 뒤 높이 다시 맞춤

    def _go(self, fn):
        self.hide()
        self.search.clearFocus()
        fn()

    def _section(self, t):
        l = text(t, "sub")
        l.setContentsMargins(10, 6, 10, 4)
        return l

    def _pad(self, w):
        w.setContentsMargins(10, 4, 10, 8)
        return w

    def _line(self):
        f = QFrame(objectName="hline")
        f.setFixedHeight(1)
        f.setStyleSheet(f"background:{theme.t('line')};border:none;margin:6px 0;")
        return f


# 활동 (구름 아이콘) -------------------------------------------------------------
class ActivityPanel(PopPanel):
    """진행 중인 설치 · 업데이트와 최근 활동."""

    def __init__(self, win):
        super().__init__(win, 360)
        self.win = win
        self.body = QVBoxLayout()
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(10)
        self.v.addLayout(self.body)
        self.bars = {}
        self.fill()
        win.jobs_tick.connect(self.tick)
        win.jobs_changed.connect(self.fill)

    def fill(self):
        k = pal()
        clear(self.body)
        self.bars = {}
        m = self.win.model
        head = QHBoxLayout()
        head.addWidget(text(T("활동"), "h3"))
        head.addStretch(1)
        self.body.addLayout(head)
        if m.jobs:
            for pid, job in m.jobs.items():
                p = job.product
                r = QHBoxLayout()
                r.setSpacing(12)
                r.addWidget(AppTile(p, 32), 0, Qt.AlignTop)
                col = QVBoxLayout()
                col.setSpacing(5)
                t = QHBoxLayout()
                t.addWidget(text(p.name, "h3"), 1)
                if job.can_cancel():
                    c = Link(T("취소"), bold=False, size=8.5)
                    c.clicked.connect(lambda pid=pid: self.win.do(pid, "cancel"))
                    t.addWidget(c)
                col.addLayout(t)
                sr = QHBoxLayout()
                sr.setSpacing(6)
                sr.addWidget(Spinner(12))
                lab = text(job.label(), "small")
                sr.addWidget(lab, 1)
                col.addLayout(sr)
                bar = ThinBar(height=4)
                bar.setValue(job.overall)
                col.addWidget(bar)
                r.addLayout(col, 1)
                self.body.addLayout(r)
                self.bars[pid] = (lab, bar)
        else:
            e = QHBoxLayout()
            e.setSpacing(10)
            e.addWidget(icon_label("check_circle", 20, k["ok"]))
            e.addWidget(text(T("진행 중인 설치나 업데이트가 없습니다."), "p"), 1)
            self.body.addLayout(e)
        if m.history:
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background:{k['line']};border:none;")
            self.body.addWidget(line)
            self.body.addWidget(text(T("최근 활동"), "sub"))
            for ts, name, msg, ok in list(reversed(m.history))[:5]:
                r = QHBoxLayout()
                r.setSpacing(10)
                r.addWidget(icon_label("check_circle" if ok else "info", 16, k["ok"] if ok else k["neg"]))
                r.addWidget(text(msg, "ink", wrap=True), 1)
                r.addWidget(text(time.strftime("%H:%M", time.localtime(ts)), "sub"))
                self.body.addLayout(r)
        ups = len(m.updatable())
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{k['line']};border:none;")
        self.body.addWidget(line)
        f = QHBoxLayout()
        f.addWidget(text(T("업데이트 {n}개 사용 가능", n=ups) if ups else T("모든 앱이 최신 상태입니다"), "small"), 1)
        lk = Link(T("업데이트 관리"), bold=False, color=k["link"], size=8.5)
        lk.clicked.connect(lambda: (self.close(), self.win.go("updates")))
        f.addWidget(lk)
        self.body.addLayout(f)
        if self.isVisible():
            self.adjustSize()

    def tick(self, pid):
        job = self.win.model.jobs.get(pid)
        w = self.bars.get(pid)
        if job and w:
            w[0].setText(job.label())
            w[1].setValue(job.overall)


# 도움말 ---------------------------------------------------------------------
class HelpPanel(PopPanel):
    """오른쪽: 무엇을 도와 드릴까요? (질문 목록) / 왼쪽: 고른 질문의 답."""

    def __init__(self, win, select: str | None = None, extra=None):
        super().__init__(win, 600)
        self.win = win
        self.extra = extra or []       # [(이름, 함수)] 기타 리소스
        k = pal()
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.v.addLayout(h)
        left = QVBoxLayout()
        left.setContentsMargins(22, 22, 22, 22)
        left.setSpacing(10)
        self.q = text("", "h3", wrap=True)
        self.a = text("", "p", wrap=True)
        self.a.setTextFormat(Qt.PlainText)
        left.addWidget(self.q)
        left.addWidget(self.a)
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(280)
        h.addWidget(lw)
        sep = QFrame()
        sep.setFixedWidth(1)
        sep.setStyleSheet(f"background:{k['line']};border:none;")
        h.addWidget(sep)
        right = QVBoxLayout()
        right.setContentsMargins(18, 22, 18, 22)
        right.setSpacing(4)
        right.addWidget(text(T("무엇을 도와 드릴까요?"), "h3"))
        right.addSpacing(6)
        self.items = {}
        for qq, aa in FAQ:
            b = QPushButton(T(qq))
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{text-align:left;border:1px solid transparent;border-radius:6px;"
                            f"padding:6px 8px;font-weight:normal;color:{k['ink']};background:transparent;}}"
                            f"QPushButton:hover{{background:{k['hover']};}}"
                            f"QPushButton:checked{{border:1px solid {k['ink']};background:transparent;}}")
            b.clicked.connect(lambda _=False, qq=qq: self.select(qq))
            right.addWidget(b)
            self.items[qq] = (b, aa)
        if self.extra:
            right.addSpacing(12)
            right.addWidget(text(T("기타 리소스"), "h3"))
            for name, fn in self.extra:
                lk = Link(name, bold=False, color=k["link"], size=9.5)
                lk.clicked.connect(lambda fn=fn: (self.close(), fn()))
                lk.setContentsMargins(8, 4, 8, 4)
                right.addWidget(lk)
        right.addStretch(1)
        h.addLayout(right, 1)
        self.select(select if select in self.items else FAQ[0][0])

    def select(self, qq):
        for name, (b, _) in self.items.items():
            b.setChecked(name == qq)
        self.q.setText(T(qq))
        self.a.setText(T(self.items[qq][1]))
