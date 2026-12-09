"""Readystart Hub 메인 창 (Creative Cloud 데스크탑 구성).

위: 메뉴 · 검색 · 도움말 · 테마 · 사용자
왼쪽: 홈 / 앱 / 업데이트 / 설정
앱 화면: 분류 칩 + 앱 카드 격자 + 오른쪽 '설치된 앱' 패널
"""
from __future__ import annotations

import os
import subprocess
import sys
import webbrowser

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from app import theme, updates
from app.products import APPS, HUB, REPO, Product
from app.ui import icons
from app.ui.brand import asset
from app.ui import account
from app.ui.spectrum import AppTile, ArtView, Avatar, IconButton, NavRail, ThinBar

from .jobs import Job
from .version import VERSION


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().hide()
            it.widget().deleteLater()
        elif it.layout():
            _clear(it.layout())


class Model:
    """앱별 최신 Release · 설치 정보 · 진행 중 작업."""

    def __init__(self):
        self.latest: dict[str, updates.Release | None] = {}
        self.installed: dict[str, dict | None] = {}
        self.jobs: dict[str, Job] = {}
        self.error = ""
        self.can_use = lambda app_id: True     # 로그인 후 계정의 앱 권한으로 바뀜

    def refresh(self, online=True):
        if online:
            try:
                updates.releases(refresh=True)
                self.error = ""
                for p in APPS + [HUB]:
                    self.latest[p.id] = updates.latest(p, refresh=False)
            except updates.UpdateError as e:
                self.error = str(e)
        for p in APPS:
            self.installed[p.id] = updates.installed(p)

    def state(self, p: Product) -> str:
        """none / installed / update / busy / offline"""
        if p.id in self.jobs:
            return "busy"
        inst = self.installed.get(p.id)
        rel = self.latest.get(p.id)
        if inst:
            return "update" if rel and updates.is_newer(rel.version, inst["version"]) else "installed"
        return "none" if rel else "offline"

    def updatable(self) -> list[Product]:
        return [p for p in APPS if self.state(p) == "update"]

    def hub_update(self) -> updates.Release | None:
        rel = self.latest.get("hub")
        return rel if rel and updates.is_newer(rel.version, VERSION) else None


# 앱 목록 아래를 채우는 그림 (나중에 실제 콘텐츠로 바꿀 자리). (그림 이름, 세로 기준 위치)
GALLERY = [("art_hub_login.jpg", 0.25), ("art_hub_hero.jpg", 0.3), ("art_hub_4.jpg", 0.3)]


# 카드 -----------------------------------------------------------------------
class AppCard(QFrame):
    action = Signal(str, str)      # product id, 동작(install/update/open/cancel/remove/notes)

    def __init__(self, p: Product, model: Model):
        super().__init__()
        self.p, self.model = p, model
        self.setObjectName("card")
        self.setFixedHeight(184)
        self.setMinimumWidth(230)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 16, 14)
        v.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(AppTile(p, 38), 0, Qt.AlignTop)
        names = QVBoxLayout()
        names.setSpacing(1)
        self.name = QLabel(p.name, objectName="cname")
        names.addWidget(self.name)
        self.status = QLabel(objectName="cstat")
        names.addWidget(self.status)
        top.addLayout(names, 1)
        self.plat = QLabel()
        self.plat.setToolTip("Windows 데스크탑 앱")
        top.addWidget(self.plat, 0, Qt.AlignTop)
        v.addLayout(top)
        self.bar = ThinBar(height=3)
        self.bar.hide()
        v.addWidget(self.bar)
        self.desc = QLabel(p.desc, objectName="cdesc")
        self.desc.setWordWrap(True)
        self.desc.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        v.addWidget(self.desc, 1)
        bot = QHBoxLayout()
        self.more = QToolButton(objectName="more")
        self.more.setPopupMode(QToolButton.InstantPopup)
        self.more.setCursor(Qt.PointingHandCursor)
        self.more.setFixedSize(30, 26)
        self.menu = QMenu(self)
        self.more.setMenu(self.menu)
        bot.addWidget(self.more)
        bot.addStretch(1)
        self.btn = QPushButton()
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self._click)
        bot.addWidget(self.btn)
        v.addLayout(bot)
        self.refresh()

    def _click(self):
        self.action.emit(self.p.id, self.btn.property("act"))

    def refresh(self):
        k = theme.tokens
        st = self.model.state(self.p)
        inst = self.model.installed.get(self.p.id)
        rel = self.model.latest.get(self.p.id)
        job = self.model.jobs.get(self.p.id)
        allowed = self.model.can_use(self.p.id)
        self.bar.setVisible(st == "busy")
        primary = False
        if not allowed and st != "busy":       # 관리자가 이 앱 사용을 허용하지 않음
            self.status.setText("관리자 승인 필요")
            text, act = "승인 필요", ""
            self.btn.setToolTip(f"관리자에게 {self.p.name} 사용 권한을 요청하세요.")
        elif st == "busy":
            self.status.setText(job.label())
            self.bar.setValue(job.percent / 100 if job.percent is not None else None)
            text, act = ("취소", "cancel") if job.can_cancel() else ("설치 중", "")
        elif st == "update":
            self.status.setText(f"업데이트 사용 가능 · v{rel.version}")
            text, act, primary = "업데이트", "update", True
        elif st == "installed":
            self.status.setText(f"설치됨 · v{inst['version']}")
            text, act = "열기", "open"
        elif st == "none":
            self.status.setText(f"v{rel.version} · {updates.mb(rel.size)}")
            text, act = "설치", "install"
        else:
            self.status.setText("서버에 연결할 수 없음")
            text, act = "설치", ""
        self.btn.setText(text)
        self.btn.setProperty("act", act)
        self.btn.setProperty("primary", primary)
        self.btn.setEnabled(bool(act))
        self.btn.style().unpolish(self.btn)
        self.btn.style().polish(self.btn)
        self.menu.clear()
        if inst and allowed:
            self.menu.addAction("열기", lambda: self.action.emit(self.p.id, "open"))
            if st == "update":
                self.menu.addAction("업데이트", lambda: self.action.emit(self.p.id, "update"))
        if rel:
            self.menu.addAction("새로운 기능 보기", lambda: self.action.emit(self.p.id, "notes"))
        if inst and st != "busy":
            self.menu.addSeparator()
            self.menu.addAction("제거…", lambda: self.action.emit(self.p.id, "remove"))
        self.more.setVisible(bool(self.menu.actions()))
        self.more.setIcon(icons.icon("more", k["mut"], 18))
        self.plat.setPixmap(icons.pixmap("desktop", k["sub"], 16))
        self.setStyleSheet(f"""
        QFrame#card {{ background:{k['panel']}; border:1px solid {k['line']}; border-radius:10px; }}
        QFrame#card:hover {{ border-color:{k['line2']}; }}
        QLabel#cname {{ color:{k['ink']}; font-weight:bold; font-size:10.5pt; background:transparent; }}
        QLabel#cstat {{ color:{k['acc'] if st in ('busy', 'update') else (k['neg'] if not allowed else k['sub'])};
                        font-size:8.5pt;
                        background:transparent; }}
        QLabel#cdesc {{ color:{k['mut']}; font-size:9pt; background:transparent; }}
        QToolButton#more {{ border:none; border-radius:13px; background:transparent; }}
        QToolButton#more:hover {{ background:{k['hover']}; }}
        QToolButton#more::menu-indicator {{ image:none; width:0; }}
        """)


class PromoCard(QFrame):
    """Express 배너 자리: 최신 Nexus 소식 (아트워크 + 버튼)."""
    clicked = Signal()

    def __init__(self, p: Product, rel: updates.Release | None, state: str):
        super().__init__()
        self.setFixedHeight(184)
        self.setMinimumWidth(230)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        art = ArtView(p.art, radius=10, fx=0.5, fy=0.3, shade=200)
        lay.addWidget(art)
        v = QVBoxLayout(art)
        v.setContentsMargins(20, 18, 20, 16)
        v.addWidget(AppTile(p, 30, outline=True))
        v.addSpacing(4)
        ver = f" v{rel.version}" if rel else ""
        t = QLabel(f"<b style='font-size:12pt'>{p.name}{ver}</b><br>"
                   f"<span style='font-size:9pt'>{p.summary}. 새로운 디자인과 기능을 만나 보세요.</span>")
        t.setWordWrap(True)
        t.setStyleSheet("color:white;background:transparent;")
        v.addWidget(t)
        v.addStretch(1)
        b = QPushButton({"update": "지금 업데이트", "installed": "열기", "none": "시작하기"}.get(state, "자세히"))
        b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet("QPushButton{background:white;color:#131313;border:none;border-radius:14px;padding:5px 16px;"
                        "font-weight:bold;} QPushButton:hover{background:#e9e9e9;}")
        b.clicked.connect(self.clicked.emit)
        v.addWidget(b, 0, Qt.AlignLeft)


# 오른쪽 패널 -------------------------------------------------------------------
class InstalledPanel(QFrame):
    open_app = Signal(str)
    update_all = Signal()
    show_updates = Signal()

    def __init__(self, model: Model):
        super().__init__()
        self.model = model
        self.setObjectName("side")
        self.setFixedWidth(290)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(20, 22, 20, 20)
        self.v.setSpacing(10)

    def refresh(self):
        k = theme.tokens
        _clear(self.v)
        t = QLabel("설치된 앱", objectName="stitle")
        self.v.addWidget(t)
        row = QHBoxLayout()
        b1 = QPushButton("업데이트 보기")
        b1.clicked.connect(self.show_updates.emit)
        b2 = QPushButton("모두 업데이트")
        b2.clicked.connect(self.update_all.emit)
        n = len(self.model.updatable())
        b2.setEnabled(n > 0)
        b1.setEnabled(any(self.model.installed.values()))
        for b in (b1, b2):
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b)
        self.v.addLayout(row)
        self.v.addSpacing(6)
        apps = [p for p in APPS if self.model.installed.get(p.id)]
        if not apps:
            self.v.addStretch(1)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("desktop", k["sub"], 44))
            ic.setAlignment(Qt.AlignCenter)
            self.v.addWidget(ic)
            e = QLabel("설치된 데스크탑 앱이 여기에 표시됩니다.", objectName="sempty")
            e.setWordWrap(True)
            e.setAlignment(Qt.AlignCenter)
            self.v.addWidget(e)
            self.v.addStretch(2)
        for p in apps:
            r = QHBoxLayout()
            r.setSpacing(10)
            r.addWidget(AppTile(p, 30))
            inst = self.model.installed[p.id]
            st = self.model.state(p)
            sub = "업데이트 사용 가능" if st == "update" else f"v{inst['version']}"
            lab = QLabel(f"<b>{p.name}</b><br><span style='color:{k['acc'] if st == 'update' else k['sub']};"
                         f"font-size:8.5pt'>{sub}</span>")
            r.addWidget(lab, 1)
            ob = QToolButton(objectName="openb")
            ob.setIcon(icons.icon("external", k["mut"], 16))
            ob.setToolTip("열기")
            ob.setCursor(Qt.PointingHandCursor)
            ob.clicked.connect(lambda _=False, pid=p.id: self.open_app.emit(pid))
            r.addWidget(ob)
            self.v.addLayout(r)
        if apps:
            self.v.addStretch(1)
        self.setStyleSheet(f"""
        QFrame#side {{ background:{k['base']}; border:none; border-left:1px solid {k['line']}; }}
        QLabel {{ color:{k['ink']}; background:transparent; }}
        QLabel#stitle {{ font-size:11.5pt; font-weight:bold; }}
        QLabel#sempty {{ color:{k['sub']}; }}
        QToolButton#openb {{ border:none; border-radius:14px; padding:5px; background:transparent; }}
        QToolButton#openb:hover {{ background:{k['hover']}; }}
        """)


# 메인 창 ---------------------------------------------------------------------
class HubWindow(QMainWindow):
    logout_requested = Signal()

    def __init__(self, user, accounts, model: Model, auto_install: str | None = None):
        super().__init__()
        self.user, self.accounts, self.model = user, accounts, model
        model.can_use = accounts.can_use       # 앱별 사용 승인 (관리자가 회원 관리에서 부여)
        self.settings = QSettings("WorkManager", "NexusHub")
        self.setWindowTitle("Readystart Hub")
        self.setWindowIcon(QIcon(asset("hub.png")))
        self.resize(1240, 800)
        self.setMinimumSize(980, 640)
        self._logging_out = False
        self.filter = "모든 앱"
        self.cards: dict[str, AppCard] = {}

        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._make_top())
        self.banner = QFrame(objectName="banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(18, 8, 12, 8)
        self.banner_lbl = QLabel()
        bl.addWidget(self.banner_lbl, 1)
        self.banner_btn = QPushButton("지금 업데이트")
        self.banner_btn.setCursor(Qt.PointingHandCursor)
        self.banner_btn.setStyleSheet("QPushButton{background:white;color:#131313;border:none;border-radius:14px;"
                                      "padding:4px 16px;font-weight:bold;} QPushButton:hover{background:#e9e9e9;}")
        self.banner_btn.clicked.connect(self.update_hub)
        bl.addWidget(self.banner_btn)
        self.banner.hide()
        v.addWidget(self.banner)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.rail = NavRail(72)
        self.rail.add("home", "홈")
        self.rail.add("apps", "앱")
        self.upd_btn = self.rail.add("update", "업데이트")
        self.rail.add("gear", "설정", bottom=True)
        self.members = None
        if getattr(user, "is_admin", False):    # 관리자: 회원 승인 · 앱별 사용 권한
            from app.ui.members import MembersTab
            self.members = MembersTab(accounts, user)
            self.members_btn = self.rail.add("people", "회원", bottom=True)
            self.members.pending_changed.connect(lambda n: self.rail.set_badge(self.members_btn, n > 0))
        body.addWidget(self.rail)
        self.stack = QStackedWidget(objectName="stage")
        self.home = QWidget()
        self.apps = QWidget()
        self.upd = QWidget()
        self.setp = QWidget()
        for w in (self.home, self.apps, self.upd, self.setp):
            self.stack.addWidget(w)
        if self.members:
            self.stack.addWidget(self.members)
        body.addWidget(self.stack, 1)
        v.addLayout(body, 1)
        self.setCentralWidget(central)
        self.rail.changed.connect(self.stack.setCurrentIndex)
        self._build_apps()
        self.rebuild()
        self.rail.select(1)
        self.stack.setCurrentIndex(1)
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        self.statusBar().hide()
        if model.error:
            QTimer.singleShot(400, lambda: self.toast(model.error, error=True))
        if auto_install:
            QTimer.singleShot(600, lambda: self._auto(auto_install))
        self._timer = QTimer(self, interval=30 * 60 * 1000, timeout=self.check_updates)   # 30분마다 확인
        self._timer.start()

    # 머리글 ---------------------------------------------------------------
    def _make_top(self):
        top = QFrame(objectName="top")
        top.setFixedHeight(56)
        h = QHBoxLayout(top)
        h.setContentsMargins(14, 0, 14, 0)
        h.setSpacing(6)
        self.b_menu = IconButton("menu", "메뉴")
        mm = QMenu(self)
        mm.addAction("업데이트 확인", self.check_updates)
        mm.addAction("다운로드 폴더 열기", lambda: _open_path(updates.download_dir()))
        mm.addSeparator()
        mm.addAction("Readystart Hub 정보", self.about)
        mm.addAction("종료", self.close)
        self.b_menu.setMenu(mm)
        self.b_menu.setPopupMode(QToolButton.InstantPopup)
        h.addWidget(self.b_menu)
        h.addSpacing(4)
        h.addWidget(AppTile(HUB, 26))
        self.title = QLabel("Readystart Hub", objectName="apptitle")
        h.addWidget(self.title)
        h.addStretch(1)
        self.search = QLineEdit(objectName="search")
        self.search.setPlaceholderText("Readystart Hub 검색")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(440)
        self.search.setFocusPolicy(Qt.ClickFocus)
        self.search_act = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self._on_search)
        h.addWidget(self.search)
        h.addStretch(1)
        self.b_theme = IconButton("moon", "라이트 / 다크 모드")
        self.b_theme.clicked.connect(self.toggle_theme)
        self.b_help = IconButton("help", "도움말")
        self.b_help.clicked.connect(self.help)
        self.b_bell = IconButton("bell", "업데이트")
        self.b_bell.clicked.connect(lambda: self.go(2))
        for b in (self.b_theme, self.b_help, self.b_bell):
            h.addWidget(b)
        h.addSpacing(4)
        self.avatar = Avatar(self.user.display or self.user.username, 32)
        account.attach(self.avatar, self._account_panel)
        h.addWidget(self.avatar)
        self.top = top
        return top

    # 화면 구성 -------------------------------------------------------------
    def _scroll(self, page: QWidget) -> QVBoxLayout:
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        inner = QWidget(objectName="inner")
        sa.setWidget(inner)
        outer.addWidget(sa)
        v = QVBoxLayout(inner)
        v.setContentsMargins(32, 26, 32, 28)
        v.setSpacing(14)
        return v

    def _build_apps(self):
        h = QHBoxLayout(self.apps)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        left = QWidget()
        h.addWidget(left, 1)
        self.apps_v = self._scroll(left)
        self.side = InstalledPanel(self.model)
        self.side.open_app.connect(lambda pid: self.do(pid, "open"))
        self.side.update_all.connect(self.update_all)
        self.side.show_updates.connect(lambda: self.go(2))
        h.addWidget(self.side)
        self.home_v = self._scroll(self.home)
        self.upd_v = self._scroll(self.upd)
        self.set_v = self._scroll(self.setp)

    def rebuild(self):
        """모든 화면을 현재 상태로 다시 그린다."""
        k = theme.tokens
        self.setStyleSheet(f"""
        QFrame#top {{ background:{k['base']}; border:none; border-bottom:1px solid {k['line']}; }}
        QLabel#apptitle {{ color:{k['ink']}; font-size:11.5pt; font-weight:bold; }}
        QLineEdit#search {{ background:{k['raised']}; border:1px solid {k['line']}; border-radius:16px;
                            padding:6px 12px; color:{k['ink']}; }}
        QLineEdit#search:focus {{ border:2px solid {k['acc']}; padding:5px 11px; }}
        QStackedWidget#stage, QWidget#inner, QScrollArea {{ background:{k['bg']}; }}
        QLabel#h1 {{ color:{k['ink']}; font-size:17pt; font-weight:bold; background:transparent; }}
        QLabel#h2 {{ color:{k['ink']}; font-size:12pt; font-weight:bold; background:transparent; }}
        QLabel#p {{ color:{k['mut']}; background:transparent; }}
        QPushButton#chip {{ border:1px solid {k['line2']}; border-radius:8px; padding:5px 14px; font-weight:normal;
                            color:{k['ink']}; background:transparent; }}
        QPushButton#chip:checked {{ background:{k['ink']}; color:{k['bg']}; border-color:{k['ink']};
                                    font-weight:bold; }}
        QFrame#banner {{ background:{k['acc']}; }}
        QFrame#banner QLabel {{ color:white; font-weight:bold; }}
        """)
        self.search_act.setIcon(icons.icon("search", k["sub"], 16))
        self.b_theme.icon_name = "sun" if theme.dark_mode else "moon"
        for b in (self.b_menu, self.b_theme, self.b_help, self.b_bell):
            b.restyle()
        self.rail.restyle()
        if self.members:
            self.members.apply_theme()
        n = len(self.model.updatable())
        if n:
            from app.ui.icons import badge_icon as _badge_icon
            self.b_bell.setIcon(_badge_icon(k["mut"]))
            ic = _badge_icon(k["mut"], "update", 22)
            ic.addPixmap(_badge_icon(k["ink"], "update", 22).pixmap(22, 22), QIcon.Normal, QIcon.On)
            self.upd_btn.setIcon(ic)
        hub_rel = self.model.hub_update()
        self.banner.setVisible(bool(hub_rel))
        if hub_rel:
            self.banner_lbl.setText(f"새 버전의 Readystart Hub (v{hub_rel.version})를 사용할 수 있습니다.")
        self._fill_apps()
        self._fill_home()
        self._fill_updates()
        self._fill_settings()
        self.side.refresh()

    def _chips(self, v):
        row = QHBoxLayout()
        row.setSpacing(8)
        grp = QButtonGroup(self)
        cats = ["모든 앱"] + sorted({p.category for p in APPS})
        for c in cats:
            b = QPushButton(c, objectName="chip")
            b.setCheckable(True)
            b.setChecked(c == self.filter)
            b.setCursor(Qt.PointingHandCursor)
            if c == "모든 앱":
                b.setIcon(icons.icon("apps", theme.t("bg") if c == self.filter else theme.t("ink"), 14))
            b.clicked.connect(lambda _=False, c=c: self._set_filter(c))
            grp.addButton(b)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

    def _set_filter(self, c):
        self.filter = c
        self._fill_apps()

    def _on_search(self, text):
        if self.stack.currentIndex() != 1:
            self.go(1)
        self._fill_apps()

    def _visible_apps(self):
        q = self.search.text().strip().lower()
        out = []
        for p in APPS:
            if self.filter != "모든 앱" and p.category != self.filter:
                continue
            if q and q not in (p.name + p.desc + p.summary).lower():
                continue
            out.append(p)
        return out

    def _fill_apps(self):
        v = self.apps_v
        _clear(v)
        self.cards.clear()
        self._chips(v)
        v.addSpacing(6)
        t = QLabel("내 Nexus 앱", objectName="h2")
        v.addWidget(t)
        grid = QGridLayout()
        grid.setSpacing(16)
        cols = 3
        items = []
        for p in self._visible_apps():
            c = AppCard(p, self.model)
            c.action.connect(self.do)
            self.cards[p.id] = c
            items.append(c)
        if APPS and not self.search.text():
            promo = PromoCard(APPS[0], self.model.latest.get(APPS[0].id), self.model.state(APPS[0]))
            promo.clicked.connect(lambda: self._promo(APPS[0]))
            items.insert(min(1, len(items)), promo)
        items.append(self._soon_card())
        for i, w in enumerate(items):
            grid.addWidget(w, i // cols, i % cols)
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        v.addLayout(grid)
        if not self._visible_apps():
            e = QLabel(f"'{self.search.text()}' 에 해당하는 앱이 없습니다.", objectName="p")
            v.addWidget(e)
        if not self.search.text():
            v.addSpacing(18)
            v.addWidget(QLabel("Readystart 갤러리", objectName="h2"))
            v.addWidget(QLabel("Readystart 의 작품을 둘러보세요.", objectName="p"))
            row = QHBoxLayout()
            row.setSpacing(16)
            for name, fy in GALLERY:
                a = ArtView(name, radius=10, fx=0.5, fy=fy)
                a.setMinimumHeight(300)
                a.setMinimumWidth(180)
                row.addWidget(a, 1)
            v.addLayout(row)
        v.addStretch(1)

    def _soon_card(self):
        k = theme.tokens
        f = QFrame(objectName="soon")
        f.setFixedHeight(184)
        f.setMinimumWidth(270)
        f.setStyleSheet(f"QFrame#soon{{border:2px dashed {k['line2']};border-radius:10px;background:transparent;}}"
                        f"QLabel{{color:{k['sub']};background:transparent;border:none;}}")
        v = QVBoxLayout(f)
        v.addStretch(1)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("apps", k["sub"], 30))
        ic.setAlignment(Qt.AlignCenter)
        v.addWidget(ic)
        l = QLabel("새 앱이 출시되면 여기에 표시됩니다")
        l.setAlignment(Qt.AlignCenter)
        v.addWidget(l)
        v.addStretch(1)
        return f

    def _fill_home(self):
        k = theme.tokens
        v = self.home_v
        _clear(v)
        hero = ArtView(HUB.hero_art or HUB.art, radius=12, fx=0.5, fy=0.25, shade=170)
        hero.setFixedHeight(230)
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(34, 30, 34, 28)
        hl.addStretch(1)
        name = self.user.display or self.user.username
        t = QLabel(f"<span style='font-size:22pt;font-weight:bold'>안녕하세요, {name}님</span><br>"
                   f"<span style='font-size:10.5pt'>Readystart Hub 에서 앱을 설치하고 항상 최신 상태로 유지하세요.</span>")
        t.setStyleSheet("color:white;background:transparent;")
        hl.addWidget(t)
        hl.addSpacing(8)
        b = QPushButton("앱 둘러보기")
        b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet("QPushButton{background:white;color:#131313;border:none;border-radius:15px;padding:6px 18px;"
                        "font-weight:bold;} QPushButton:hover{background:#e9e9e9;}")
        b.clicked.connect(lambda: self.go(1))
        hl.addWidget(b, 0, Qt.AlignLeft)
        v.addWidget(hero)
        v.addSpacing(8)
        v.addWidget(QLabel("빠른 실행", objectName="h2"))
        row = QHBoxLayout()
        row.setSpacing(12)
        inst = [p for p in APPS if self.model.installed.get(p.id)]
        for p in inst:
            q = QToolButton(objectName="quick")
            q.setText(p.name)
            q.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            from app.ui.spectrum import paint_product
            from PySide6.QtGui import QPainter, QPixmap
            from PySide6.QtCore import QRectF
            pm = QPixmap(96, 96)
            pm.setDevicePixelRatio(2)
            pm.fill(Qt.transparent)
            pp = QPainter(pm)
            paint_product(pp, QRectF(0, 0, 48, 48), p)
            pp.end()
            q.setIcon(QIcon(pm))
            q.setIconSize(QSize(48, 48))
            q.setFixedSize(96, 92)
            q.setCursor(Qt.PointingHandCursor)
            q.clicked.connect(lambda _=False, pid=p.id: self.do(pid, "open"))
            q.setStyleSheet(f"QToolButton#quick{{border:1px solid {k['line']};border-radius:10px;"
                            f"background:{k['panel']};color:{k['ink']};padding:8px;}}"
                            f"QToolButton#quick:hover{{border-color:{k['line2']};background:{k['hover']};}}")
            row.addWidget(q)
        if not inst:
            row.addWidget(QLabel("아직 설치된 앱이 없습니다. '앱' 화면에서 Nexus 를 설치해 보세요.", objectName="p"))
        row.addStretch(1)
        v.addLayout(row)
        v.addSpacing(8)
        v.addWidget(QLabel("새로운 소식", objectName="h2"))
        for p in APPS:
            rel = self.model.latest.get(p.id)
            if not rel:
                continue
            card = QFrame(objectName="news")
            card.setStyleSheet(f"QFrame#news{{background:{k['panel']};border:1px solid {k['line']};"
                               f"border-radius:10px;}} QLabel{{background:transparent;border:none;}}")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(18, 16, 18, 16)
            cl.setSpacing(14)
            cl.addWidget(AppTile(p, 40), 0, Qt.AlignTop)
            items = "".join(f"<li>{n.lstrip('-• ').strip()}</li>" for n in rel.notes.splitlines()[:6] if n.strip())
            lab = QLabel(f"<b style='font-size:11pt'>{p.name} v{rel.version}</b>"
                         f"&nbsp;&nbsp;<span style='color:{k['sub']}'>{rel.date}</span>"
                         f"<ul style='margin-left:-20px;color:{k['mut']}'>{items}</ul>")
            lab.setWordWrap(True)
            cl.addWidget(lab, 1)
            v.addWidget(card)
        v.addStretch(1)

    def _fill_updates(self):
        k = theme.tokens
        v = self.upd_v
        _clear(v)
        head = QHBoxLayout()
        head.addWidget(QLabel("업데이트", objectName="h1"))
        head.addStretch(1)
        chk = QPushButton("업데이트 확인")
        chk.setCursor(Qt.PointingHandCursor)
        chk.clicked.connect(self.check_updates)
        head.addWidget(chk)
        ups = self.model.updatable()
        allb = QPushButton("모두 업데이트")
        allb.setProperty("primary", True)
        allb.setEnabled(bool(ups))
        allb.setCursor(Qt.PointingHandCursor)
        allb.clicked.connect(self.update_all)
        head.addWidget(allb)
        v.addLayout(head)
        if not ups:
            v.addStretch(1)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("check", k["ok"], 56))
            ic.setAlignment(Qt.AlignCenter)
            v.addWidget(ic)
            l1 = QLabel("모든 앱이 최신 상태입니다", objectName="h2")
            l1.setAlignment(Qt.AlignCenter)
            v.addWidget(l1)
            l2 = QLabel("새 버전이 나오면 여기와 알림 아이콘에 표시됩니다.", objectName="p")
            l2.setAlignment(Qt.AlignCenter)
            v.addWidget(l2)
            v.addStretch(2)
            return
        v.addWidget(QLabel(f"{len(ups)}개 앱의 새 버전을 사용할 수 있습니다.", objectName="p"))
        for p in ups:
            rel, inst = self.model.latest[p.id], self.model.installed[p.id]
            card = QFrame(objectName="ucard")
            card.setStyleSheet(f"QFrame#ucard{{background:{k['panel']};border:1px solid {k['line']};"
                               f"border-radius:10px;}} QLabel{{background:transparent;border:none;}}")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(18, 16, 18, 16)
            cl.setSpacing(14)
            cl.addWidget(AppTile(p, 40), 0, Qt.AlignTop)
            items = "".join(f"<li>{n.lstrip('-• ').strip()}</li>" for n in rel.notes.splitlines()[:8] if n.strip())
            lab = QLabel(f"<b style='font-size:11pt'>{p.name}</b>&nbsp;&nbsp;"
                         f"<span style='color:{k['sub']}'>v{inst['version']} → </span>"
                         f"<b style='color:{k['acc']}'>v{rel.version}</b>"
                         f"<ul style='margin-left:-20px;color:{k['mut']}'>{items}</ul>")
            lab.setWordWrap(True)
            cl.addWidget(lab, 1)
            job = self.model.jobs.get(p.id)
            b = QPushButton(job.label() if job else "업데이트")
            b.setProperty("primary", not job)
            b.setEnabled(not job)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, pid=p.id: self.do(pid, "update"))
            cl.addWidget(b, 0, Qt.AlignTop)
            v.addWidget(card)
        v.addStretch(1)

    def _fill_settings(self):
        k = theme.tokens
        v = self.set_v
        _clear(v)
        v.addWidget(QLabel("설정", objectName="h1"))
        v.addSpacing(6)
        v.addWidget(QLabel("모양", objectName="h2"))
        row = QHBoxLayout()
        for text, dark in (("라이트", False), ("다크", True)):
            b = QPushButton(text, objectName="chip")
            b.setCheckable(True)
            b.setChecked(theme.dark_mode == dark)
            b.setIcon(icons.icon("moon" if dark else "sun",
                                 theme.t("bg") if theme.dark_mode == dark else theme.t("ink"), 14))
            b.clicked.connect(lambda _=False, d=dark: self.set_dark(d))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        v.addSpacing(10)
        v.addWidget(QLabel("Readystart Hub", objectName="h2"))
        rel = self.model.hub_update()
        info = QLabel(f"버전 v{VERSION}" + (f"   ·   새 버전 v{rel.version} 사용 가능" if rel else "   ·   최신 버전"),
                      objectName="p")
        v.addWidget(info)
        row = QHBoxLayout()
        b = QPushButton("Hub 업데이트" if rel else "업데이트 확인")
        b.setProperty("primary", bool(rel))
        b.clicked.connect(self.update_hub if rel else self.check_updates)
        row.addWidget(b)
        b2 = QPushButton("다운로드 폴더 열기")
        b2.clicked.connect(lambda: _open_path(updates.download_dir()))
        row.addWidget(b2)
        b3 = QPushButton("릴리스 페이지")
        b3.clicked.connect(lambda: webbrowser.open(f"https://github.com/{REPO}/releases"))
        row.addWidget(b3)
        row.addStretch(1)
        v.addLayout(row)
        v.addSpacing(10)
        v.addWidget(QLabel("계정", objectName="h2"))
        role = "관리자" if self.user.role == "admin" else "회원"
        v.addWidget(QLabel(f"{self.user.display} ({self.user.username}) · {role}"
                           f"   ·   Nexus 와 같은 계정을 사용합니다.", objectName="p"))
        lo = QPushButton("로그아웃")
        lo.clicked.connect(self.request_logout)
        v.addWidget(lo, 0, Qt.AlignLeft)
        v.addStretch(1)

    # 동작 -----------------------------------------------------------------
    def go(self, i):
        self.rail.select(i)
        self.stack.setCurrentIndex(i)

    def _auto(self, pid):
        p = next((x for x in APPS if x.id == pid), None)
        if not p:
            return
        st = self.model.state(p)
        self.go(1)
        if st in ("none", "update"):
            self.do(pid, "install" if st == "none" else "update")

    def _promo(self, p):
        st = self.model.state(p)
        self.do(p.id, {"update": "update", "installed": "open", "none": "install"}.get(st, "notes"))

    def do(self, pid: str, act: str):
        p = next(x for x in APPS if x.id == pid)
        if act in ("open", "install", "update") and not self.model.can_use(pid):
            self.toast(f"{p.name} 사용 승인이 필요합니다. 관리자에게 요청하세요.", error=True)
            return
        if act == "open":
            if not updates.launch(p):
                self.toast(f"{p.name} 을(를) 실행할 수 없습니다. 다시 설치해 보세요.", error=True)
            return
        if act == "notes":
            rel = self.model.latest.get(pid)
            url = f"https://github.com/{REPO}/releases/tag/{rel.tag}" if rel else f"https://github.com/{REPO}/releases"
            webbrowser.open(url)
            return
        if act == "cancel":
            job = self.model.jobs.get(pid)
            if job:
                job.cancel()
            return
        if pid in self.model.jobs:
            return
        if act in ("install", "update", "remove") and updates.is_running(p):
            if QMessageBox.question(self, p.name, f"{p.name} 이(가) 실행 중입니다.\n"
                                    f"계속하면 {p.name} 을(를) 닫고 진행합니다. (작업 내용은 자동 저장되어 있습니다)\n\n"
                                    "계속할까요?") != QMessageBox.Yes:
                return
        if act == "remove":
            if QMessageBox.question(self, "앱 제거", f"{p.name} 을(를) 제거할까요?\n작업 데이터(BOM 등)는 지워지지 않습니다.") \
                    != QMessageBox.Yes:
                return
            job = Job(p, uninstall=True, parent=self)
        else:
            rel = self.model.latest.get(pid)
            if not rel:
                self.toast("설치 파일 정보를 가져오지 못했습니다. 인터넷 연결을 확인하세요.", error=True)
                return
            job = Job(p, rel, parent=self)
        self.model.jobs[pid] = job
        job.changed.connect(lambda pid=pid: self._job_changed(pid))
        job.finished.connect(lambda ok, msg, pid=pid: self._job_done(pid, ok, msg))
        job.start()
        self.rebuild()

    def _job_changed(self, pid):
        c = self.cards.get(pid)
        if c:
            c.refresh()

    def _job_done(self, pid, ok, msg):
        self.model.jobs.pop(pid, None)
        self.model.installed[pid] = updates.installed(next(x for x in APPS if x.id == pid))
        self.rebuild()
        if msg:
            self.toast(msg, error=not ok)

    def update_all(self):
        for p in self.model.updatable():
            self.do(p.id, "update")

    def check_updates(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.model.refresh()
        finally:
            QApplication.restoreOverrideCursor()
        self.rebuild()
        if self.model.error:
            self.toast(self.model.error, error=True)
        else:
            n = len(self.model.updatable())
            self.toast(f"{n}개 앱을 업데이트할 수 있습니다." if n else "모든 앱이 최신 상태입니다.")

    def update_hub(self):
        rel = self.model.hub_update()
        if not rel:
            return
        from app.ui.updater import UpdateDialog
        UpdateDialog(rel, VERSION, self).exec()

    def toast(self, msg, error=False):
        """화면 아래쪽에 잠깐 나타나는 알림 (Spectrum Toast)."""
        k = theme.tokens
        t = QLabel(msg, self)
        bg = k["neg"] if error else ("#2c2c2c" if not theme.dark_mode else "#f2f2f2")
        fg = "white" if error or not theme.dark_mode else "#131313"
        t.setStyleSheet(f"background:{bg};color:{fg};border-radius:8px;padding:10px 18px;font-weight:bold;")
        t.adjustSize()
        t.move((self.width() - t.width()) // 2, self.height() - t.height() - 26)
        t.show()
        t.raise_()
        QTimer.singleShot(3800, t.deleteLater)

    def toggle_theme(self):
        self.set_dark(not theme.dark_mode)

    def set_dark(self, on):
        theme.apply(QApplication.instance(), on)
        self.settings.setValue("theme", "dark" if on else "light")
        self.rebuild()

    def help(self):
        QMessageBox.information(self, "Readystart Hub 도움말", (
            "• 앱: Nexus 앱을 설치하거나 열 수 있습니다.\n"
            "• 업데이트: 새 버전이 나오면 알림 아이콘에 파란 점이 표시됩니다. '모두 업데이트'로 한 번에 설치합니다.\n"
            "• 앱 카드의 ⋯ 버튼: 새로운 기능 보기, 제거\n"
            "• 앱을 업데이트해도 BOM 등 작업 데이터는 그대로 유지됩니다.\n"
            "• 로그인 계정은 Nexus 와 같습니다. 새 회원은 관리자 승인 후 사용할 수 있습니다."))

    def about(self):
        QMessageBox.about(self, "Readystart Hub", f"Readystart Hub v{VERSION}\n\nNexus 앱을 설치 · 업데이트 · 실행하는 런처")

    def _account_panel(self):
        """계정 창 (Creative Cloud 계정 메뉴 구성)."""
        pnl = account.AccountPanel(self.user, self)
        if hasattr(self.accounts, "change_own_password"):
            pnl.head_link("비밀번호 변경", lambda: account.change_password(self, self.accounts, self.user))
        pnl.sep(0, 4)
        pnl.section("계정")
        ok = [p.name for p in APPS if self.model.can_use(p.id)]
        pnl.row("내 앱", lambda: self.go(1), arrow=True, sub=f"사용 가능 {len(ok)}개")
        if self.members is not None:
            pnl.row("회원 관리", lambda: self.go(self.stack.indexOf(self.members)), arrow=True)
        pnl.section("Readystart Hub")
        new = self.model.hub_update()
        pnl.card("apps", f"Readystart Hub {VERSION}",
                 [("지금 업데이트" if new else "업데이트 확인", self.update_hub if new else self.check_updates),
                  ("한 번 로그인하면 승인된 모든 앱을 로그인 없이 사용할 수 있습니다.", None)],
                 ext=lambda: self.go(2))
        pnl.sep()
        pnl.row("환경 설정", lambda: self.go(3))
        pnl.row("라이트 모드" if theme.dark_mode else "다크 모드", self.toggle_theme)
        pnl.row("도움말", self.help)
        pnl.sep()
        pnl.row("로그아웃", self.request_logout, danger=True)
        return pnl

    def request_logout(self):
        if QMessageBox.question(self, "로그아웃", "로그아웃할까요?") != QMessageBox.Yes:
            return
        self._logging_out = True
        self.close()

    def closeEvent(self, e):
        busy = [j for j in self.model.jobs.values() if j.phase in ("download", "install", "remove")]
        if busy and QMessageBox.question(self, "Readystart Hub", "설치가 진행 중입니다. 그래도 닫을까요?") != QMessageBox.Yes:
            e.ignore()
            self._logging_out = False
            return
        for j in busy:
            j.cancel()
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(e)
        if self._logging_out:
            self.logout_requested.emit()


def _open_path(p):
    if sys.platform.startswith("win"):
        os.startfile(p)
    else:
        subprocess.Popen(["xdg-open", p])
