"""홈 화면 (Creative Cloud 데스크탑 홈 구성).

위: 설치된 앱 빠른 실행 줄 + ⋯ + '업데이트 관리'
가운데: 탭(추천 항목 / 앱별) 카드
  - 추천 항목: 가로 배너(인사말) · 빠른 작업 · 제안됨
  - 앱 탭: 버전 · 열기 / 새로운 기능 / 학습 카드
오른쪽: 최근 파일
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, QSettings, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from app import theme
from app.products import APPS, HUB
from app.ui import icons
from app.ui.spectrum import AppTile, paint_product

from . import recent
from .catalog import HOME_BANNER, INFO, desc_of
from .widgets import ArtThumb, Card, Link, chip, clear, icon_label, pal, pill, text


def product_icon(p, size=40) -> QIcon:
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    pp = QPainter(pm)
    paint_product(pp, QRectF(0, 0, size, size), p)
    pp.end()
    return QIcon(pm)


def _icon_btn(name: str, tip: str, size=30) -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(name, theme.t("ink"), 18))
    b.setToolTip(tip)
    b.setFixedSize(size, size)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(f"QToolButton{{border:none;border-radius:{size // 2}px;background:transparent;}}"
                    f"QToolButton:hover{{background:{theme.t('hover')};}}"
                    "QToolButton::menu-indicator{image:none;width:0;}")
    return b


class QuickBar(Card):
    """설치된 앱 아이콘 줄 (누르면 실행) + ⋯ + 업데이트 관리."""

    def __init__(self, win):
        super().__init__("card", 16, False)
        self.win = win
        self.setFixedHeight(76)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(14)
        self.apps_row = QHBoxLayout()
        self.apps_row.setSpacing(14)
        h.addLayout(self.apps_row)
        h.addStretch(1)
        more = _icon_btn("more", "더 보기")
        mm = QMenu(self)
        mm.addAction("업데이트 확인", win.check_updates)
        mm.addAction("다운로드 폴더 열기", win.open_downloads)
        mm.addAction("모든 앱 보기", lambda: win.go("apps"))
        home = getattr(win, "home", None)
        if home is not None and hasattr(home, "set_recent_visible"):
            shown = home.recent_visible()
            mm.addSeparator()
            mm.addAction("최근 파일 접기" if shown else "최근 파일 펼치기",
                         lambda: home.set_recent_visible(not shown))
        more.setMenu(mm)
        more.setPopupMode(QToolButton.InstantPopup)
        h.addWidget(more)
        self.upd = pill("업데이트 관리", "soft")
        self.upd.clicked.connect(lambda: win.go("updates"))
        h.addWidget(self.upd)
        self.refresh()

    def refresh(self):
        clear(self.apps_row)
        m = self.win.model
        inst = [p for p in APPS if m.installed.get(p.id)]
        for p in inst:
            b = QToolButton()
            b.setIcon(product_icon(p, 40))
            b.setIconSize(QSize(40, 40))
            b.setFixedSize(48, 48)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{p.name} 열기")
            b.setStyleSheet(f"QToolButton{{border:none;border-radius:10px;background:transparent;}}"
                            f"QToolButton:hover{{background:{theme.t('hover')};}}")
            b.clicked.connect(lambda _=False, pid=p.id: self.win.do(pid, "open"))
            self.apps_row.addWidget(b)
        if not inst:
            l = text("설치한 앱이 여기에 표시됩니다.", "p")
            self.apps_row.addWidget(l)
            lk = Link("앱 둘러보기", size=9.5)
            lk.clicked.connect(lambda: self.win.go("apps"))
            self.apps_row.addWidget(lk)
        n = len(m.updatable())
        self.upd.setText(f"업데이트 관리 ({n})" if n else "업데이트 관리")
        self.anchor = self.apps_row.itemAt(0).widget() if self.apps_row.count() else self


class HomePage(QWidget):
    def __init__(self, win):
        super().__init__(objectName="page")
        self.win = win
        self.tab = "추천 항목"
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 4, 12, 12)
        h.setSpacing(12)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        inner = QWidget(objectName="inner")
        sa.setWidget(inner)
        self.left = QVBoxLayout(inner)
        self.left.setContentsMargins(0, 0, 4, 0)
        self.left.setSpacing(12)
        h.addWidget(sa, 1)
        self.recent_dock = RecentDock(win, self.recent_visible())
        self.recent_dock.toggled.connect(self._recent_toggled)
        self.recent = self.recent_dock.panel
        h.addWidget(self.recent_dock)
        self.quick = None
        self.tabs_row = None

    def refresh(self):
        clear(self.left)
        self.quick = QuickBar(self.win)
        self.left.addWidget(self.quick)
        self.card = Card("grad", 16, False)
        self.card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        cv = QVBoxLayout(self.card)
        cv.setContentsMargins(24, 22, 24, 24)
        cv.setSpacing(18)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.tab_btns = {}
        for name in ["추천 항목"] + [p.name for p in APPS]:
            b = chip(name, name == self.tab)
            b.clicked.connect(lambda _=False, n=name: self.set_tab(n))
            row.addWidget(b)
            self.tab_btns[name] = b
        row.addStretch(1)
        cv.addLayout(row)
        if self.tab == "추천 항목":
            self._featured(cv)
        else:
            p = next((x for x in APPS if x.name == self.tab), None)
            if p:
                self._app_tab(cv, p)
        self.left.addWidget(self.card)
        self.left.addStretch(1)
        self.recent.refresh()

    # 최근 파일 패널 접기 / 펼치기 (오른쪽 손잡이 또는 위 ⋯ 메뉴, 접은 상태는 기억)
    def recent_visible(self) -> bool:
        return QSettings("WorkManager", "NexusHub").value("home/recent_visible", "1") != "0"

    def set_recent_visible(self, on: bool):
        self.recent_dock.set_open(on)

    def _recent_toggled(self, on: bool):
        QSettings("WorkManager", "NexusHub").setValue("home/recent_visible", "1" if on else "0")
        if self.quick is not None:      # ⋯ 메뉴 글자(접기/펼치기)를 맞추려고 위 빠른 실행 줄만 다시 만든다
            old = self.quick
            self.quick = QuickBar(self.win)
            self.left.replaceWidget(old, self.quick)
            old.deleteLater()

    def set_tab(self, name):
        self.tab = name
        self.refresh()

    # 추천 항목 ---------------------------------------------------------------
    def _featured(self, cv):
        k = pal()
        win = self.win
        # 가로 배너 한 장 (사용자 작품 W_Design_01, 잘리지 않게 비율 유지) 위에 인사말과 버튼
        hero = ArtThumb(HOME_BANNER, radius=12, fy=0.5, shade=200, ratio=350 / 1200)
        hero.setFixedHeight(240)
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(28, 24, 28, 48)   # 버튼이 그림 아래 끝에 붙지 않게
        hl.setSpacing(6)
        name = win.user.display or win.user.username
        t = QLabel(f"안녕하세요, {name}님")
        t.setStyleSheet("color:white;background:transparent;font-size:18pt;font-weight:bold;")
        hl.addWidget(t)
        d = QLabel("Readystart Hub 에서 앱을 설치하고, 항상 최신 상태로 유지하고,<br>바로 실행하세요.")
        d.setStyleSheet("color:white;background:transparent;font-size:10pt;")
        hl.addWidget(d)
        hl.addStretch(1)
        br = QHBoxLayout()
        br.setSpacing(8)
        b1 = pill("앱 둘러보기", "white", small=False)
        b1.clicked.connect(lambda: win.go("apps"))
        br.addWidget(b1)
        n = len(win.model.updatable())
        b2 = QPushButton(f"업데이트 {n}개 설치" if n else "업데이트 확인")
        b2.setCursor(Qt.PointingHandCursor)
        b2.setStyleSheet("QPushButton{background:transparent;color:white;border:2px solid white;border-radius:14px;"
                         "padding:4px 16px;font-weight:bold;} QPushButton:hover{background:rgba(255,255,255,40);}")
        b2.clicked.connect(win.update_all if n else win.check_updates)
        br.addWidget(b2)
        br.addStretch(1)
        hl.addLayout(br)
        wrap = Card("soft", 14, False)
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 14, 16, 16)
        wl.setSpacing(10)
        wl.addWidget(text("Readystart 로 무엇이든 시작해 보세요", "h3"))
        wl.addWidget(hero)
        cv.addWidget(wrap)

        quick = Card("soft", 14, False)
        ql = QVBoxLayout(quick)
        ql.setContentsMargins(16, 14, 16, 16)
        ql.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(text("빠른 작업", "h3"))
        head.addStretch(1)
        more = Link("앱 모두 보기", bold=False)
        more.clicked.connect(lambda: win.go("apps"))
        head.addWidget(more)
        ql.addLayout(head)
        g = QGridLayout()
        g.setSpacing(10)
        acts = [("download", "앱 설치하기", lambda: win.go("apps")),
                ("update", "업데이트 확인", win.check_updates),
                ("folder", "다운로드 폴더 열기", win.open_downloads),
                ("help", "도움말 보기", win.show_help),
                ("sun" if theme.dark_mode else "moon", "라이트 모드" if theme.dark_mode else "다크 모드",
                 win.toggle_theme),
                ("user", "계정 · 비밀번호", win.open_account)]
        for i, (ic, label, fn) in enumerate(acts):
            b = QPushButton(label)
            b.setIcon(icons.icon(ic, k["ink"], 18))
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{k['card']};border:none;border-radius:8px;padding:11px 14px;"
                            f"text-align:left;font-weight:normal;color:{k['ink']};}}"
                            f"QPushButton:hover{{background:{k['hover']};}}")
            b.clicked.connect(fn)
            g.addWidget(b, i // 3, i % 3)
        ql.addLayout(g)
        cv.addWidget(quick)
        self._suggested(cv)

    # 제안됨 (Creative Cloud 홈의 '제안됨': 3열 카드, 아이콘 · 굵은 제목 · 짧은 설명 · 오른쪽 아래 동작 버튼)
    def _suggestions(self):
        win, m = self.win, self.win.model
        out = [(HUB, "내 계정에서 사용할 수 있는 앱 보기",
                "관리자가 승인한 Readystart 앱을 한곳에서 설치하고 항상 최신 버전으로 유지하세요.",
                "앱 찾아보기", lambda: win.go("apps"))]
        ups = m.updatable()
        if ups:
            out.append((ups[0], f"업데이트 {len(ups)}개를 설치하세요",
                        ", ".join(p.name for p in ups) + " 의 새 버전을 사용할 수 있습니다.",
                        "업데이트", lambda: win.go("updates")))
        for p in APPS:
            info = INFO.get(p.id)
            st = m.state(p)
            if not m.can_use(p.id):
                req = m.requested(p.id)
                if req:
                    out.append((p, f"{p.name} 승인 기다리는 중",
                                "관리자에게 요청했습니다. 승인되면 다시 로그인하지 않아도 바로 쓸 수 있습니다.",
                                "자세히", lambda pid=p.id: win.show_detail(pid)))
                else:
                    out.append((p, f"{p.name} 사용 승인 요청하기",
                                f"관리자가 {p.name} 사용을 승인하면 바로 설치해서 쓸 수 있습니다.",
                                "자세히" if req is None else "승인 요청",
                                (lambda pid=p.id: win.show_detail(pid)) if req is None
                                else (lambda pid=p.id: win.do(pid, "request"))))
                continue
            if st in ("installed", "update"):
                out.append((p, f"{p.name} 에서 작업 이어서 하기", desc_of(p), f"{p.name} 열기",
                            lambda pid=p.id: win.do(pid, "open")))
            elif st != "busy":
                out.append((p, f"{p.name} 시작하기", desc_of(p), "설치", lambda pid=p.id: win.do(pid, "install")))
            if info and info.uses:
                t, d = info.uses[0]
                out.append((p, f"{p.name} 로 {t}", d, "자세히 알아보기", lambda pid=p.id: win.show_detail(pid)))
        out.append((HUB, "궁금한 점이 있으신가요?",
                    "설치 · 계정 · 업데이트에 대해 자주 묻는 질문과 답을 확인하세요.", "도움말 보기", win.show_help))
        return out[:9]

    def _suggested(self, cv):
        k = pal()
        box = Card("soft", 14, False)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(16, 14, 16, 16)
        bl.setSpacing(10)
        bl.addWidget(text("제안됨", "h3"))
        g = QGridLayout()
        g.setSpacing(12)
        for i, (p, title, desc, btn, fn) in enumerate(self._suggestions()):
            c = Card("card", 10, False)
            c.setMinimumHeight(150)
            v = QVBoxLayout(c)
            v.setContentsMargins(16, 14, 14, 12)
            v.setSpacing(6)
            v.addWidget(AppTile(p, 24), 0, Qt.AlignLeft)
            v.addSpacing(2)
            v.addWidget(text(title, "h3", wrap=True))
            d = text(desc, "p", wrap=True)
            d.setStyleSheet(d.styleSheet() + f"color:{k['mut']};")
            v.addWidget(d)
            v.addStretch(1)
            r = QHBoxLayout()
            r.addStretch(1)
            b = pill(btn, "chip")
            b.clicked.connect(fn)
            r.addWidget(b)
            v.addLayout(r)
            g.addWidget(c, i // 3, i % 3)
        for col in range(3):
            g.setColumnStretch(col, 1)
        bl.addLayout(g)
        cv.addWidget(box)


    # 앱 탭 -------------------------------------------------------------------
    def _app_tab(self, cv, p):
        k = pal()
        win, m = self.win, self.win.model
        body = QHBoxLayout()
        body.setSpacing(22)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addSpacing(8)
        left.addWidget(text(p.name, "h1"))
        st = m.state(p)
        inst = m.installed.get(p.id)
        rel = m.latest.get(p.id)
        r = QHBoxLayout()
        r.setSpacing(8)
        if inst:
            r.addWidget(icon_label("monitor_ok", 20, k["ink"]))
            r.addWidget(text(f"최근 설치됨 (v{inst['version']})", "ink"))
        else:
            r.addWidget(icon_label("desktop", 20, k["sub"]))
            r.addWidget(text("이 기기에 설치되지 않음", "p"))
        r.addStretch(1)
        left.addLayout(r)
        act = {"update": ("업데이트", "update"), "installed": ("열기", "open"), "none": ("설치", "install"),
               "busy": ("진행 상황 보기", "detail")}.get(st, ("자세히", "detail"))
        b = pill(act[0], "primary", small=False)
        b.clicked.connect(lambda: win.do(p.id, act[1]))
        left.addWidget(b, 0, Qt.AlignLeft)
        left.addSpacing(10)
        for ic, label, a in (("info", "제품 세부 정보 보기", "detail"), ("sparkle", "새로운 기능 보기", "notes"),
                             ("folder", "다운로드 폴더 열기", "downloads")):
            g = QPushButton(label)
            g.setProperty("kind", "ghost")
            g.setIcon(icons.icon(ic, k["ink"], 18))
            g.setCursor(Qt.PointingHandCursor)
            g.clicked.connect(lambda _=False, a=a: win.open_downloads() if a == "downloads" else win.do(p.id, a))
            left.addWidget(g, 0, Qt.AlignLeft)
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(220)
        body.addWidget(lw)
        right = QVBoxLayout()
        right.setSpacing(14)
        # 새로운 기능
        news = Card("soft", 14, False)
        nl = QVBoxLayout(news)
        nl.setContentsMargins(16, 14, 16, 16)
        nl.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(text("새로운 기능", "h3"))
        head.addStretch(1)
        more = Link("자세히 알아보기 ↗", bold=False)
        more.clicked.connect(lambda: win.do(p.id, "notes"))
        head.addWidget(more)
        nl.addLayout(head)
        row = QHBoxLayout()
        row.setSpacing(10)
        notes = [n.lstrip("-• ").strip() for n in (rel.notes.splitlines() if rel else []) if n.strip()][:3]
        if not notes:
            notes = [c for c in p.credits[:3]]
        for n in notes:
            c = Card("card", 10, False)
            c.setMinimumHeight(86)
            v = QVBoxLayout(c)
            v.setContentsMargins(12, 12, 12, 10)
            t = text(n, "ink", wrap=True)
            v.addWidget(t)
            v.addStretch(1)
            v.addWidget(text(f"{rel.date} · v{rel.version}" if rel else "Nexus 기능", "sub"))
            row.addWidget(c, 1)
        nl.addLayout(row)
        right.addWidget(news)
        body.addLayout(right, 1)
        cv.addLayout(body)


class _FoldHandle(QWidget):
    """접힌 최근 파일 패널 자리의 세로 손잡이: '<' + 세로 글씨 '최근 파일' (누르면 펼침).
    펼친 상태에서는 숨기고, 접기는 패널 머리글의 '>' 버튼이 맡는다."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.open = True
        self.hover = False
        self.setFixedWidth(22)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._tip()

    def set_open(self, on: bool):
        self.open = on
        self._tip()
        self.update()

    def _tip(self):
        self.setToolTip("최근 파일 접기" if self.open else "최근 파일 펼치기")

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 0, -1, 0)
        path = QPainterPath()
        path.addRoundedRect(r, 11, 11)
        p.fillPath(path, QColor(k["line2"] if self.hover else (k["card"] if not self.open else k["chip"])))
        if not self.open:
            p.setPen(QPen(QColor(k["line"]), 1))
            p.drawPath(path)
        # 화살표: 펼친 상태는 '>' (오른쪽으로 밀어 넣기), 접힌 상태는 '<' (꺼내기)
        cx, cy = r.center().x(), 40.0
        pen = QPen(QColor(k["ink"]), 1.8)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        d = 3.5 if self.open else -3.5
        ch = QPainterPath()
        ch.moveTo(cx - d, cy - 6)
        ch.lineTo(cx + d, cy)
        ch.lineTo(cx - d, cy + 6)
        p.drawPath(ch)
        if not self.open:
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(k["ink"]))
            y = cy + 18          # 한글은 눕히지 않고 한 글자씩 세로로 쌓는다
            for ch_ in "최근파일":
                p.drawText(QRectF(r.left(), y, r.width(), 18), Qt.AlignCenter, ch_)
                y += 18


class RecentDock(QWidget):
    """오른쪽 '최근 파일' 영역: 세로 손잡이 + 옆으로 미끄러지며 접히고 펼쳐지는 패널."""

    toggled = Signal(bool)
    WIDTH = 292

    def __init__(self, win, open_=True):
        super().__init__()
        self.open = open_
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.handle = _FoldHandle()
        self.handle.clicked.connect(lambda: self.set_open(not self.open))
        h.addWidget(self.handle)
        self.clip = QWidget()               # 패널을 잘라 보여 주는 창: 이 폭만 0 ↔ 292 로 움직인다
        self.clip.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        h.addWidget(self.clip)
        self.panel = RecentPanel(win)
        self.panel.fold = lambda: self.set_open(False)   # 패널 머리글의 '>' 버튼으로 접는다
        self.panel.setParent(self.clip)
        self.clip.resizeEvent = lambda e: self._place()
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(220)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_w)
        self.anim.finished.connect(self._done)
        self.handle.set_open(open_)
        self.handle.setVisible(not open_)    # 손잡이는 접혔을 때만 보인다 (펼치기 전용)
        self._set_w(self.WIDTH if open_ else 0)
        self.panel.setVisible(open_)

    def _set_w(self, w):
        self.clip.setFixedWidth(int(w))
        self._place()

    def _place(self):
        # 패널은 늘 같은 폭: 접을 때 내용이 찌그러지지 않고 오른쪽으로 밀려 나간다
        self.panel.setGeometry(0, 0, self.WIDTH, self.clip.height())

    def _done(self):
        self.panel.setVisible(self.open)

    def set_open(self, on: bool):
        if on == self.open and self.anim.state() != QVariantAnimation.Running:
            return
        self.open = on
        self.handle.set_open(on)
        self.handle.setVisible(not on)
        self.panel.setVisible(True)
        self.anim.stop()
        self.anim.setStartValue(self.clip.width())
        self.anim.setEndValue(self.WIDTH if on else 0)
        self.anim.start()
        self.toggled.emit(on)


class RecentPanel(Card):
    """오른쪽 '최근 파일' 카드: 분류 선택 · 목록/격자 보기 · 폴더 열기."""

    def __init__(self, win):
        super().__init__("card", 16, False)
        self.win = win
        self.filter = "모두"
        self.as_list = False
        self.fold = None                    # RecentDock 이 넣어 주는 접기 함수
        self.setFixedWidth(292)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(20, 18, 16, 16)
        self.v.setSpacing(12)

    def refresh(self):
        k = pal()
        clear(self.v)
        head = QHBoxLayout()
        head.addWidget(text("최근 파일", "h2"))
        head.addStretch(1)
        fold = _icon_btn("chevron_r", "최근 파일 접기")
        fold.clicked.connect(lambda: self.fold and self.fold())
        head.addWidget(fold)
        view = _icon_btn("eye", "파일 열어 보기")
        view.clicked.connect(self._open_file)
        head.addWidget(view)
        self.v.addLayout(head)
        tools = QHBoxLayout()
        tools.setSpacing(4)
        # 분류 고르기: 9점 아이콘 + 이름 + 아래 화살표가 든 둥근 상자 (누르면 목록)
        cb = QPushButton(self.filter)
        cb.setIcon(icons.icon("dots9", k["ink"], 18))
        cb.setIconSize(QSize(18, 18))
        cb.setFixedSize(160, 32)
        cb.setCursor(Qt.PointingHandCursor)
        cb.setStyleSheet(f"QPushButton{{background:{k['chip']};border:none;border-radius:8px;padding:0 10px;"
                         f"text-align:left;color:{k['ink']};font-weight:normal;}}"
                         f"QPushButton:hover{{background:{k['line2']};}}")
        arrow = QLabel(cb)
        arrow.setPixmap(icons.pixmap("chevron_d", k["ink"], 16))
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
        arrow.setStyleSheet("background:transparent;")
        arrow.move(160 - 26, 8)
        menu = QMenu(cb)
        for f in recent.FILTERS:
            act = menu.addAction(f)
            act.setCheckable(True)
            act.setChecked(f == self.filter)
            act.triggered.connect(lambda _=False, f=f: self._set_filter(f))
        cb.clicked.connect(lambda: menu.exec(cb.mapToGlobal(cb.rect().bottomLeft())))
        tools.addWidget(cb)
        tools.addStretch(1)
        lb = _icon_btn("grid" if self.as_list else "list", "격자로 보기" if self.as_list else "목록으로 보기")
        lb.clicked.connect(self._toggle_view)
        tools.addWidget(lb)
        fb = _icon_btn("folder", "문서 폴더 열기")
        fb.clicked.connect(lambda: self.win.open_path(recent.documents_dir()))
        tools.addWidget(fb)
        self.v.addLayout(tools)
        files = [f for f in recent.recent_files(24) if self.filter == "모두" or f.kind == self.filter][:12]
        if not files:
            self.v.addStretch(1)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("doc", k["sub"], 40))
            ic.setAlignment(Qt.AlignCenter)
            self.v.addWidget(ic)
            e = text("최근에 연 엑셀 · PDF · 도면 파일이 여기에 표시됩니다.", "p", wrap=True)
            e.setAlignment(Qt.AlignCenter)
            self.v.addWidget(e)
            self.v.addStretch(2)
            return
        if self.as_list:
            for f in files:
                self.v.addWidget(FileRow(f, self.win))
        else:
            g = QGridLayout()
            g.setHorizontalSpacing(12)
            g.setVerticalSpacing(14)
            for i, f in enumerate(files[:8]):
                g.addWidget(FileTile(f, self.win), i // 2, i % 2)
            self.v.addLayout(g)
        self.v.addStretch(1)

    def _set_filter(self, t):
        self.filter = t
        self.refresh()

    def _toggle_view(self):
        self.as_list = not self.as_list
        self.refresh()

    def _open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "파일 열기", recent.documents_dir(),
                                              "업무 파일 (*.xlsx *.xls *.csv *.pdf *.dwg *.dxf *.docx *.hwp);;모든 파일 (*)")
        if path:
            self.win.open_path(path)


def _paint_badge(p: QPainter, r: QRectF, f):
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(f.color))
    p.drawRoundedRect(r, 5, 5)
    ft = QFont(theme.BRAND_FONT)
    ft.setPixelSize(int(r.height() * 0.36))
    ft.setBold(True)
    p.setFont(ft)
    p.setPen(QColor("white"))
    p.drawText(r, Qt.AlignCenter, f.badge)


class _FileThumb(QWidget):
    def __init__(self, f):
        super().__init__()
        self.f = f

    def paintEvent(self, e):
        k = pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.fillPath(path, QColor(k["card2"]))
        p.setPen(QColor(k["line"]))
        p.drawPath(path)
        # 문서 모양 + 배지
        d = QRectF(r.center().x() - 22, r.center().y() - 28, 44, 56)
        p.setPen(QColor(k["line2"]))
        p.setBrush(QColor(k["card"]))
        p.drawRoundedRect(d, 4, 4)
        for i in range(4):
            y = d.top() + 12 + i * 8
            p.drawLine(int(d.left() + 8), int(y), int(d.right() - 8 - (10 if i == 3 else 0)), int(y))
        _paint_badge(p, QRectF(r.left() + 8, r.bottom() - 30, 34, 22), self.f)


class FileTile(QWidget):
    def __init__(self, f, win):
        super().__init__()
        self.f, self.win = f, win
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f.name)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        t = _FileThumb(f)
        t.setFixedHeight(118)
        v.addWidget(t)
        n = text(_elide(f.name, 15), "ink")
        n.setStyleSheet("font-weight:bold;")
        v.addWidget(n)
        v.addWidget(text(f"{f.kind.upper()} · {f.when()}", "sub"))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.f.path:
            self.win.open_path(self.f.path)


class FileRow(QFrame):
    def __init__(self, f, win):
        super().__init__(objectName="frow")
        self.f, self.win = f, win
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f.name)
        self.setStyleSheet(f"QFrame#frow{{border-radius:8px;background:transparent;}}"
                           f"QFrame#frow:hover{{background:{theme.t('hover')};}}")
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 5, 6, 5)
        h.setSpacing(10)
        b = _Badge(f)
        h.addWidget(b)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(text(_elide(f.name, 22), "ink"))
        col.addWidget(text(f"{f.kind} · {f.when()}", "sub"))
        h.addLayout(col, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.f.path:
            self.win.open_path(self.f.path)


class _Badge(QWidget):
    def __init__(self, f):
        super().__init__()
        self.f = f
        self.setFixedSize(34, 34)

    def paintEvent(self, e):
        p = QPainter(self)
        _paint_badge(p, QRectF(self.rect()).adjusted(1, 6, -1, -6), self.f)


def _elide(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"
