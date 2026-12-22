"""Readystart Hub 메인 창 (Creative Cloud 데스크탑 구성).

위: 메뉴 · 통합 검색 · 도움말 · 알림 · 사용자
왼쪽: 홈 / 앱 / 대시보드 / 업데이트 / 설계사무소(빨간색, 3D 사무소를 별도 창으로) / (회원) / 설정
홈: 빠른 실행 줄 + 탭(추천 항목 / 앱별) + 최근 파일
앱: 이 기기에 설치됨 / 추천 앱 → 제품 세부 정보
처음 실행하면 환영 창과 안내 말풍선이 나온다.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import webbrowser

from PySide6.QtCore import QEvent, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
                               QMessageBox, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from app import theme, updates
from app.products import APPS, HUB, REPO, Product
from app.ui import account, icons
from app.ui.brand import asset
from app.ui.spectrum import AppTile, Avatar, IconButton, NavRail

from . import style
from .apps import AppsPage, DetailPage, _scroll
from . import dashlang
from .dashboard import DashboardPage
from .dashlang import T
from .home import HomePage
from .jobs import Job
from .popups import HelpPanel, SearchPopup
from .version import VERSION
from .widgets import Card, clear, pal, pill, text

ONBOARD_KEY = "onboarded_v2"


class Model:
    """앱별 최신 Release · 설치 정보 · 진행 중 작업 · 최근 활동."""

    def __init__(self):
        self.latest: dict[str, updates.Release | None] = {}
        self.installed: dict[str, dict | None] = {}
        self.platforms: dict[str, list[str]] = {}    # 앱별 지원 운영체제 (Release 설치 파일 기준)
        self.jobs: dict[str, Job] = {}
        self.history: list[tuple[float, str, str, bool]] = []    # (시각, 앱 이름, 문구, 성공)
        self.error = ""
        self.can_use = lambda app_id: True     # 로그인 후 계정의 앱 권한으로 바뀜
        self.requested = lambda app_id: None   # 승인 요청 상태: None(기능 없음) / True(요청함) / False

    def refresh(self, online=True):
        if online:
            try:
                updates.releases(refresh=True)
                self.error = ""
                for p in APPS + [HUB]:
                    self.latest[p.id] = updates.latest(p, refresh=False)
                    self.platforms[p.id] = updates.platforms(p, refresh=False)
            except updates.UpdateError as e:
                self.error = str(e)
        for p in APPS:
            self.installed[p.id] = updates.installed(p)

    def state(self, p: Product) -> str:
        """none / installed / update / busy / offline / nomac"""
        if p.id in self.jobs:
            return "busy"
        inst = self.installed.get(p.id)
        rel = self.latest.get(p.id)
        if inst:
            return "update" if rel and updates.is_newer(rel.version, inst["version"]) else "installed"
        if rel:
            return "none"
        # Mac: 서버는 연결됐는데 Mac 설치 파일(dmg)이 아직 없는 앱
        return "nomac" if updates.IS_MAC and not self.error and p.id in self.latest else "offline"

    def os_list(self, p: Product) -> list[str]:
        """지원 운영체제. 서버 정보가 없으면 지금 PC 의 운영체제만."""
        return self.platforms.get(p.id) or ["Mac" if updates.IS_MAC else "Windows"]

    def updatable(self) -> list[Product]:
        return [p for p in APPS if self.state(p) == "update"]

    def hub_update(self) -> updates.Release | None:
        rel = self.latest.get("hub")
        return rel if rel and updates.is_newer(rel.version, VERSION) else None


PAGES = ["home", "apps", "dashboard", "updates", "settings", "members", "detail"]
# 왼쪽 메뉴 이름이 다른 곳의 같은 한국어 낱말과 영어가 다를 때 (업데이트 단추 = Update, 메뉴 = Updates)
RAIL_EN = {"업데이트": "Updates", "회원": "Members", "디자인랩": "Design\nLab"}


def rail_t(ko: str) -> str:
    return RAIL_EN.get(ko) or T(ko) if dashlang.en() else ko


RAIL = {"home": 0, "apps": 1, "updates": 2, "settings": 3, "members": 4, "detail": 1}   # dashboard 는 따로 (아래)


class HubRail(NavRail):
    """Hub 왼쪽 메뉴. '설계사무소' 버튼은 빨간색으로 그린다 (누르면 Hub 창 안에 사무소 화면)."""
    red: QToolButton | None = None

    TILE = 34          # 선택된 메뉴: 아이콘 뒤 검정 둥근 사각형 (다크 모드는 밝은색)

    def restyle(self):
        super().restyle()
        k = theme.tokens
        tile, on_tile = ("#dbdbdb", "#111111") if theme.dark_mode else (k["ink"], pal()["stage"])
        for b in self.items:
            n = b.property("icon_name")
            col = k["neg"] if b is self.red else k["mut"]
            ic = QIcon(self._pm(n, col, None, b.property("badge")))
            ic.addPixmap(self._pm(n, on_tile, tile, b.property("badge")), QIcon.Normal, QIcon.On)
            b.setIcon(ic)
            b.setIconSize(QSize(self.TILE, self.TILE))
            b.setMinimumHeight(60)
        self.setStyleSheet(self.styleSheet() + f"""
            QToolButton#railbtn {{ padding:3px 2px 5px 2px; }}
            QToolButton#railbtn:hover {{ background:transparent; color:{k['ink']}; }}
            QToolButton#railbtn:checked {{ background:transparent; color:{k['ink']}; font-weight:bold; }}""")
        if self.red is not None:
            col = k["neg"]
            self.red.setStyleSheet(f"QToolButton#railbtn {{ color:{col}; font-weight:bold; }}"
                                   f"QToolButton#railbtn:hover {{ color:{col}; }}")

    def _pm(self, name, col, tile, badge=False, dpr=2.0):
        """아이콘 그림 (TILE 칸 가운데 22px). tile 색이 있으면 뒤에 둥근 사각형을 깐다."""
        t = self.TILE
        pm = QPixmap(int(t * dpr), int(t * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        if tile:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tile))
            p.drawRoundedRect(QRectF(0, 0, t, t), 10, 10)
        icons.draw(p, name, QRectF((t - 22) / 2, (t - 22) / 2, 22, 22), col)
        if badge:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#3b63fb"))
            p.drawEllipse(QRectF(t - 11, 1, 8, 8))
        p.end()
        return pm


class HubWindow(QMainWindow):
    logout_requested = Signal()
    jobs_tick = Signal(str)        # 진행률이 바뀜 (product id)
    jobs_changed = Signal()        # 작업이 시작 / 끝남
    access_fetched = Signal(object)   # 백그라운드에서 읽은 앱 권한 (승인 즉시 반영)
    avatar_synced = Signal()          # 계정에서 프로필 사진을 받아 옴

    BEAT_MS = 60 * 1000               # 회원 관리의 '사용 중' 표시용 실행 중 신호 (서버는 150초 동안 유효)
    ACCESS_POLL_MS = 20 * 1000        # 관리자가 승인하면 로그아웃 없이 몇십 초 안에 반영

    def __init__(self, user, accounts, model: Model, auto_install: str | None = None):
        super().__init__()
        self.user, self.accounts, self.model = user, accounts, model
        model.can_use = accounts.can_use       # 앱별 사용 승인 (관리자가 회원 관리에서 부여)
        if hasattr(accounts, "is_requested"):
            model.requested = accounts.is_requested
        self.settings = QSettings("WorkManager", "NexusHub")
        self.setWindowTitle("Readystart Hub")
        self.setWindowIcon(QIcon(asset("hub.png")))
        self.resize(1320, 840)
        self.setMinimumSize(1060, 680)
        self._logging_out = False
        self.page = "home"
        self.prev = "apps"

        central = QWidget(objectName="central")
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._make_top())
        self.banner = QFrame(objectName="banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(18, 8, 12, 8)
        self.banner_lbl = QLabel()
        bl.addWidget(self.banner_lbl, 1)
        self.banner_btn = pill(T("지금 업데이트"), "white")
        self.banner_btn.clicked.connect(self.update_hub)
        bl.addWidget(self.banner_btn)
        self.banner.hide()
        v.addWidget(self.banner)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.rail = HubRail(72)
        self.rail.setObjectName("hubrail")
        self._rail_ko = []                       # (버튼, 한국어 이름): 언어를 바꾸면 이름을 다시 씀
        self._rail_ko.append((self.rail.add("home", rail_t("홈")), "홈"))
        self._rail_ko.append((self.rail.add("apps", rail_t("앱")), "앱"))
        self.upd_btn = self.rail.add("update", rail_t("업데이트"))
        self._rail_ko.append((self.upd_btn, "업데이트"))
        self._rail_ko.append((self.rail.add("gear", rail_t("설정"), bottom=True), "설정"))
        self.members = None
        self.office_btn = None
        if getattr(user, "is_admin", False):    # 관리자: 회원 승인 · 앱별 사용 권한
            from hub.workshare_ui import ShareMembersTab     # 회원 관리 + 'Nexus 최종본 공유' 칸
            self.members = ShareMembersTab(accounts, user)
            self.members_btn = self.rail.add("people", rail_t("회원"), bottom=True)
            self._rail_ko.append((self.members_btn, "회원"))
            self.members.pending_changed.connect(lambda n: self.rail.set_badge(self.members_btn, n > 0))
        # 업데이트 바로 아래. 버튼 번호(RAIL)가 바뀌지 않게 맨 나중에 추가한다 (위쪽 버튼은 추가한 순서대로 쌓임).
        self.office_btn = self.rail.add("building", rail_t("레디\n스타트"))   # 두 줄로 써서 좁은 메뉴에서도 글자가 다 보이게
        # 대시보드: 버튼 번호가 바뀌지 않게 맨 나중에 추가하고, 보이는 자리만 '앱' 바로 아래로 옮긴다
        self.dash_btn = self.rail.add("dashboard", rail_t("대시보드"))
        self._rail_ko += [(self.office_btn, "레디\n스타트"), (self.dash_btn, "대시보드")]
        self.rail.lay.removeWidget(self.dash_btn)
        self.rail.lay.insertWidget(2, self.dash_btn)
        # 디자인랩: 대시보드 바로 아래. 같은 방식으로 맨 나중에 추가하고 보이는 자리만 옮긴다.
        # 누르면 기구설계 실사 랩(웹 앱)을 Hub 창 안에서 연다 (레디스타트와 같은 WebView2).
        # WebView2 를 못 쓰면(Mac 등) 예전처럼 기본 브라우저로 연다.
        self.design_btn = self.rail.add("drawing", rail_t("디자인랩"))
        self.design_btn.setToolTip("DesignLab")
        self._rail_ko.append((self.design_btn, "디자인랩"))
        self.rail.lay.removeWidget(self.design_btn)
        self.rail.lay.insertWidget(3, self.design_btn)
        from .office import log_exc, make_page
        try:
            self.office = make_page()           # Windows WebView2 를 못 쓰면 None → 예전처럼 별도 창
        except Exception:
            log_exc("office: make_page")
            self.office = None
        if self.office is None:
            self.office_btn.setCheckable(False)
            self.office_btn.setToolTip("READYSTART")
            self.office_btn.clicked.connect(self.open_office)
        else:
            self.office_btn.setToolTip("READYSTART")
        from . import designlink
        try:
            self.design = designlink.make_page()
        except Exception:
            log_exc("designlink: make_page")
            self.design = None
        if self.design is None:
            self.design_btn.setCheckable(False)
        self.rail.red = self.office_btn
        self._office_access()
        self.rail.restyle()
        body.addWidget(self.rail)
        self.stack = QStackedWidget(objectName="stage")
        self.home = HomePage(self)
        self.apps = AppsPage(self)
        self.upd = QWidget(objectName="page")
        self.setp = QWidget(objectName="page")
        self.detail = DetailPage(self)
        self.dash = DashboardPage(self)
        self.pages = {"home": self.home, "apps": self.apps, "dashboard": self.dash, "updates": self.upd,
                      "settings": self.setp, "detail": self.detail}
        if self.members:
            self.pages["members"] = self.members
        if self.office is not None:
            self.pages["office"] = self.office
        if self.design is not None:
            self.pages["designlink"] = self.design
        for w in self.pages.values():
            self.stack.addWidget(w)
        body.addWidget(self.stack, 1)
        v.addLayout(body, 1)
        self.setCentralWidget(central)
        self.rail.changed.connect(self._rail_clicked)
        self.upd_v = _scroll(self.upd, (40, 24, 40, 30))
        self.set_v = _scroll(self.setp, (40, 24, 40, 30))
        self.search_pop = SearchPopup(self, self.search)
        self.jobs_tick.connect(self._tick)
        self.rebuild()
        self.go("home")
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        if model.error:
            QTimer.singleShot(400, lambda: self.toast(model.error, error=True))
        if auto_install:
            QTimer.singleShot(600, lambda: self._auto(auto_install))
        elif self.settings.value(ONBOARD_KEY, "") != "1":
            QTimer.singleShot(500, self.start_tour)
        self._timer = QTimer(self, interval=30 * 60 * 1000, timeout=lambda: self.check_updates(quiet=True))
        self._timer.start()
        # 앱 사용 승인 즉시 반영: 주기적으로 + 창이 다시 활성화될 때 서버의 권한을 다시 읽는다
        self._access_busy = False
        self._access_last = 0.0
        self.access_fetched.connect(self._apply_access)
        if hasattr(accounts, "fetch_access"):
            self._access_timer = QTimer(self, interval=self.ACCESS_POLL_MS, timeout=self.refresh_access)
            self._access_timer.start()
        if hasattr(accounts, "beat") and not getattr(accounts, "offline_user", None):
            accounts.start_beat()
            self._beat_timer = QTimer(self, interval=self.BEAT_MS, timeout=self._beat)
            self._beat_timer.start()
            self._beat()
        # 작업 내용을 계정에 저장 (v2.6.0): 설계사무소 페이지(office/sync.js) · 프로필 사진
        from . import usersync
        usersync.set_cloud(getattr(accounts, "sb", None))
        self.avatar_synced.connect(self.avatar.update)
        threading.Thread(target=self._sync_avatar, args=(False,), daemon=True).start()

    # 머리글 ---------------------------------------------------------------
    def _make_top(self):
        top = QFrame(objectName="top")
        top.setFixedHeight(64)
        h = QHBoxLayout(top)
        h.setContentsMargins(20, 0, 18, 0)     # 메뉴(≡) 버튼 가운데 = 왼쪽 메뉴 가운데 (72/2 - 32/2)
        h.setSpacing(6)
        self.b_menu = IconButton("menu", T("메뉴"))
        self.b_menu.setMenu(self._make_menu())
        self.b_menu.setPopupMode(QToolButton.InstantPopup)
        h.addWidget(self.b_menu)
        h.addStretch(1)
        self.search = QLineEdit(objectName="search")
        self.search.setPlaceholderText(T("Readystart Hub 검색"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(480)
        self.search.setFocusPolicy(Qt.ClickFocus)
        self.search_act = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search.textEdited.connect(self._on_search)
        self.search.returnPressed.connect(self._search_enter)
        self.search.installEventFilter(self)
        h.addWidget(self.search)
        h.addStretch(1)
        self.b_theme = IconButton("sun" if theme.dark_mode else "moon", "")   # 라이트 ↔ 다크 (도움말 왼쪽)
        self.b_theme.clicked.connect(self.toggle_theme)
        h.addWidget(self.b_theme)
        self.b_help = IconButton("help", T("도움말"))
        self.b_help.clicked.connect(lambda: self.show_help())
        self.b_bell = IconButton("bell", T("알림 · 업데이트"))
        self.b_bell.clicked.connect(lambda: self.go("updates"))
        for b in (self.b_help, self.b_bell):
            h.addWidget(b)
        h.addSpacing(6)
        self.avatar = Avatar(self.user.display or self.user.username, 32, username=self.user.username)
        account.attach(self.avatar, self._account_panel)
        h.addWidget(self.avatar)
        self.top = top
        return top

    def _make_menu(self):
        mm = QMenu(self)
        mm.addAction(T("업데이트 확인"), self.check_updates)
        mm.addAction(T("다운로드 폴더 열기"), self.open_downloads)
        mm.addAction(T("라이트 / 다크 모드"), self.toggle_theme)
        mm.addAction(T("시작 안내 다시 보기"), self.start_tour)
        mm.addSeparator()
        mm.addAction(T("Readystart Hub 정보"), self.about)
        mm.addAction(T("종료"), self.close)
        return mm

    def retranslate(self):
        """언어를 바꾸면 머리글 · 왼쪽 메뉴 글자를 새 언어로 쓰고 모든 화면을 다시 그린다."""
        for b, ko in self._rail_ko:
            b.setText(rail_t(ko))
        self.office_btn.setToolTip("READYSTART")
        old = self.b_menu.menu()
        self.b_menu.setMenu(self._make_menu())
        if old is not None:
            old.deleteLater()
        self.b_menu.setToolTip(T("메뉴"))
        self.search.setPlaceholderText(T("Readystart Hub 검색"))
        self.b_help.setToolTip(T("도움말"))
        self.b_theme.setToolTip(T("라이트 모드로 바꾸기") if theme.dark_mode else T("다크 모드로 바꾸기"))
        self.b_bell.setToolTip(T("알림 · 업데이트"))
        self.banner_btn.setText(T("지금 업데이트"))
        self.search_pop.hide()
        if self.members is not None:            # 회원 관리 탭은 새 언어로 새로 만든다
            from hub.workshare_ui import ShareMembersTab
            old_m = self.members
            self.members = ShareMembersTab(self.accounts, self.user)
            self.members.pending_changed.connect(lambda n: self.rail.set_badge(self.members_btn, n > 0))
            i = self.stack.indexOf(old_m)
            self.stack.insertWidget(i, self.members)
            self.pages["members"] = self.members
            if self.stack.currentWidget() is old_m:
                self.stack.setCurrentWidget(self.members)
                self.members.refresh()
            self.stack.removeWidget(old_m)
            old_m.deleteLater()
        if self.office is not None and hasattr(self.office, "set_lang"):
            self.office.set_lang(dashlang.lang())
        self.rebuild()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is self.search:
            if ev.type() == QEvent.FocusIn:
                QTimer.singleShot(0, self.search_pop.open)
            elif ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
                self.search_pop.hide()
                self.search.clearFocus()
        return super().eventFilter(obj, ev)

    def _on_search(self, t):
        if not self.search_pop.isVisible():
            self.search_pop.open()
        else:
            self.search_pop.fill(t)

    def _search_enter(self):
        self.search_pop.hide()
        self.apps.search(self.search.text())
        self.go("apps", refresh=False)

    # 화면 -----------------------------------------------------------------
    def office_allowed(self) -> bool:
        """'레디스타트' 탭: 관리자가 회원 관리에서 승인한 회원만 (관리자는 늘 보임)."""
        try:
            return bool(self.model.can_use("office"))
        except Exception:
            return False

    def _office_access(self):
        ok = self.office_allowed()
        if self.office_btn is not None:
            self.office_btn.setVisible(ok)
        if not ok and getattr(self, "page", "") == "office":
            self.go("home")

    def rebuild(self):
        """모든 화면을 현재 상태로 다시 그린다."""
        self._office_access()               # 승인이 바뀌면(관리자가 체크 · 해제) 바로 보이거나 숨음
        k = pal()
        self.setStyleSheet(style.sheet())
        if not getattr(self, "_hold_title", False):   # 라이트 · 다크 전환 중에는 set_dark 가 마지막에 함께 바꾼다
            from .formeditor import color_title_bar      # Windows 제목 표시줄도 Hub 머리글 색 (다크 = 검정)
            color_title_bar(self)
        self.search_act.setIcon(icons.icon("search", k["mut"], 18))
        self.b_theme.icon_name = "sun" if theme.dark_mode else "moon"
        self.b_theme.setToolTip(T("라이트 모드로 바꾸기") if theme.dark_mode else T("다크 모드로 바꾸기"))
        for b in (self.b_menu, self.b_theme, self.b_help, self.b_bell):
            b.restyle()
        self.rail.restyle()
        self.rail.setStyleSheet(self.rail.styleSheet() +
                                f"QFrame#rail, QFrame#hubrail {{ background:{k['stage']}; border:none; }}")
        if self.members:
            self.members.apply_theme()
        if self.model.updatable():
            self.b_bell.setIcon(icons.badge_icon(k["mut"]))
            ic = icons.badge_icon(k["mut"], "update", 22)
            ic.addPixmap(icons.badge_icon(k["ink"], "update", 22).pixmap(22, 22), QIcon.Normal, QIcon.On)
            self.upd_btn.setIcon(ic)
        hub_rel = self.model.hub_update()
        self.banner.setVisible(bool(hub_rel))
        if hub_rel:
            self.banner_lbl.setText(T("새 버전의 Readystart Hub (v{v})를 사용할 수 있습니다.", v=hub_rel.version))
        self.home.refresh()
        self.apps.refresh()
        self.dash.refresh()
        if self.detail.pid:
            self.detail.refresh()
        self._fill_updates()
        self._fill_settings()

    def _rail_clicked(self, i):
        if self.office_btn is not None and i == self.rail.items.index(self.office_btn):
            if self.office is not None:
                self.go("office")
            return                              # 별도 창이면 open_office 가 처리 (화면 전환 없음)
        if i == self.rail.items.index(self.dash_btn):
            self.go("dashboard")
            return
        if i == self.rail.items.index(self.design_btn):
            if self.design is not None:
                self.go("designlink")
            else:                               # Hub 창 안에 못 넣으면 기본 브라우저로 (화면 전환 없음)
                from .designlink import open_external
                err = open_external()
                if err:
                    self.toast(err, error=True)
            return
        name = {v: k for k, v in RAIL.items() if k != "detail"}.get(i, "home")
        self.go(name)

    def go(self, name: str, refresh=True):
        if name not in self.pages:
            return
        if name == "office" and not self.office_allowed():
            return
        if name != "detail" and self.page != "detail":
            self.prev = self.page
        if name == "apps" and refresh and self.apps.query:
            self.apps.query = ""
            self.search.clear()
            self.apps.refresh()
        if name == "members" and self.members is not None and self.page != "members":
            self.members.refresh()               # 새 가입 신청 · 앱 승인 요청을 바로 보이게
        self.page = name
        self.stack.setCurrentWidget(self.pages[name])
        if name == "office":
            self.rail.select(self.rail.items.index(self.office_btn))
        elif name == "dashboard":
            self.rail.select(self.rail.items.index(self.dash_btn))
        elif name == "designlink":
            self.rail.select(self.rail.items.index(self.design_btn))
        else:
            self.rail.select(RAIL[name])
        if name == "office":                     # 화면이 보인 다음에 웹 화면을 만든다 (네이티브 창이 생긴 뒤)
            QTimer.singleShot(0, self._load_office)
        elif name == "designlink":
            QTimer.singleShot(0, self._load_design)

    def _load_design(self):
        try:
            self.design.ensure_loaded()
        except Exception:                        # 창 안에 못 띄우면 기본 브라우저로
            from .designlink import open_external
            from .office import log_exc
            log_exc("designlink: ensure_loaded")
            self.go("home")
            open_external()

    def _load_office(self):
        try:
            err = self.office.ensure_loaded()
        except Exception:                        # 창 안에 못 띄우면 예전처럼 별도 창으로
            from .office import log_exc
            log_exc("office: ensure_loaded")
            self.go("home")
            self.open_office()
            return
        if err:
            self.toast(err, error=True)

    def back(self):
        self.go(self.prev if self.prev in self.pages and self.prev != "detail" else "apps")

    def show_detail(self, pid):
        if self.page != "detail":
            self.prev = self.page
        self.detail.show_product(pid)
        self.page = "detail"
        self.stack.setCurrentWidget(self.detail)
        self.rail.select(RAIL["detail"])

    def _fill_updates(self):
        k = pal()
        v = self.upd_v
        clear(v)
        head = QHBoxLayout()
        head.addWidget(text(T("업데이트 관리"), "h1"))
        head.addStretch(1)
        chk = pill(T("업데이트 확인"), "outline", small=False)
        chk.clicked.connect(self.check_updates)
        head.addWidget(chk)
        ups = self.model.updatable()
        allb = pill(T("모두 업데이트"), "primary", small=False)
        allb.setEnabled(bool(ups))
        allb.clicked.connect(self.update_all)
        head.addWidget(allb)
        v.addLayout(head)
        hub_rel = self.model.hub_update()
        if hub_rel:
            v.addWidget(self._update_card(HUB, VERSION, hub_rel, self.update_hub))
        if not ups and not hub_rel:
            v.addStretch(1)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("check_circle", k["ok"], 56))
            ic.setAlignment(Qt.AlignCenter)
            v.addWidget(ic)
            l1 = text(T("모든 앱이 최신 상태입니다"), "h2")
            l1.setAlignment(Qt.AlignCenter)
            v.addWidget(l1)
            l2 = text(T("새 버전이 나오면 여기와 알림 아이콘에 표시됩니다."), "p")
            l2.setAlignment(Qt.AlignCenter)
            v.addWidget(l2)
            v.addStretch(2)
            return
        if ups:
            v.addWidget(text(T("{n}개 앱의 새 버전을 사용할 수 있습니다.", n=len(ups)), "p"))
        for p in ups:
            rel, inst = self.model.latest[p.id], self.model.installed[p.id]
            v.addWidget(self._update_card(p, inst["version"], rel, lambda pid=p.id: self.do(pid, "update")))
        v.addStretch(1)

    def _update_card(self, p, cur, rel, fn):
        k = pal()
        card = Card("card", 14, True)
        cl = QHBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 18)
        cl.setSpacing(16)
        cl.addWidget(AppTile(p, 44), 0, Qt.AlignTop)
        items = "".join(f"<li>{n.lstrip('-• ').strip()}</li>" for n in rel.notes.splitlines()[:8] if n.strip())
        lab = QLabel(f"<b style='font-size:11pt'>{p.name}</b>&nbsp;&nbsp;"
                     f"<span style='color:{k['sub']}'>v{cur} → </span>"
                     f"<b style='color:{k['acc']}'>v{rel.version}</b>"
                     f"<ul style='margin-left:-20px;color:{k['mut']}'>{items}</ul>")
        lab.setWordWrap(True)
        cl.addWidget(lab, 1)
        job = self.model.jobs.get(p.id)
        b = pill(job.label() if job else T("업데이트"), "primary")
        b.setEnabled(not job)
        b.clicked.connect(fn)
        cl.addWidget(b, 0, Qt.AlignTop)
        return card

    def _fill_settings(self):
        v = self.set_v
        clear(v)
        v.addWidget(text(T("설정"), "h1"))
        v.addSpacing(6)
        for title, build in ((T("모양"), self._set_look), (T("언어"), self._set_lang), ("Readystart Hub", self._set_hub),
                             (T("계정"), self._set_acct)):
            c = Card("card", 14, True)
            cl = QVBoxLayout(c)
            cl.setContentsMargins(22, 18, 22, 18)
            cl.setSpacing(10)
            cl.addWidget(text(title, "h3"))
            build(cl)
            v.addWidget(c)
        v.addStretch(1)

    def _set_look(self, cl):
        from .widgets import chip
        row = QHBoxLayout()
        for label, dark in ((T("라이트"), False), (T("다크"), True)):
            b = chip(label, theme.dark_mode == dark, "moon" if dark else "sun")
            b.clicked.connect(lambda _=False, d=dark: self.set_dark(d))
            row.addWidget(b)
        row.addStretch(1)
        cl.addLayout(row)
        b = pill(T("시작 안내 다시 보기"), "outline")
        b.clicked.connect(self.start_tour)
        cl.addWidget(b, 0, Qt.AlignLeft)

    def _set_lang(self, cl):
        """환경 설정 · 대시보드 언어 (한국어 / English). 고른 언어는 기억한다."""
        from .widgets import chip
        row = QHBoxLayout()
        for label, code in (("한국어", "ko"), ("English", "en")):
            b = chip(label, dashlang.lang() == code)
            b.clicked.connect(lambda _=False, c=code: self.set_language(c))
            row.addWidget(b)
        row.addStretch(1)
        cl.addLayout(row)
        cl.addWidget(text(T("Readystart Hub 의 모든 화면에 적용됩니다."), "sub"))

    def set_language(self, code):
        if code != dashlang.lang():
            self.dash.set_lang(code)           # 언어를 저장하고 대시보드를 새로 만든다 (→ retranslate 로 Hub 전체)
        else:
            self._fill_settings()

    def _set_hub(self, cl):
        rel = self.model.hub_update()
        cl.addWidget(text(T("버전 v{v}", v=VERSION) + ("   ·   " + T("새 버전 v{v} 사용 가능", v=rel.version) if rel
                                                       else "   ·   " + T("최신 버전")), "p"))
        row = QHBoxLayout()
        b = pill(T("Hub 업데이트") if rel else T("업데이트 확인"), "primary" if rel else "outline")
        b.clicked.connect(self.update_hub if rel else self.check_updates)
        row.addWidget(b)
        b2 = pill(T("다운로드 폴더 열기"), "outline")
        b2.clicked.connect(self.open_downloads)
        row.addWidget(b2)
        b3 = pill(T("릴리스 페이지"), "outline")
        b3.clicked.connect(lambda: webbrowser.open(f"https://github.com/{REPO}/releases"))
        row.addWidget(b3)
        row.addStretch(1)
        cl.addLayout(row)

    def _set_acct(self, cl):
        role = T("관리자") if self.user.role == "admin" else T("회원")
        cl.addWidget(text(f"{self.user.display} ({self.user.username}) · {role}"
                          "   ·   " + T("Readystart 앱 공통 계정입니다."), "p"))
        lo = pill(T("로그아웃"), "outline")
        lo.clicked.connect(self.request_logout)
        cl.addWidget(lo, 0, Qt.AlignLeft)

    # 처음 실행 안내 ------------------------------------------------------------
    def start_tour(self):
        from .onboard import Tour
        if getattr(self, "_tour", None) is not None and self._tour.active:
            return                      # 이미 안내 중 (두 번 겹치지 않게)
        self.go("home")
        self.home.tab = "추천 항목"
        self.home.refresh()
        self._tour = Tour(self, self._tour_done)

    def _tour_done(self):
        self.settings.setValue(ONBOARD_KEY, "1")
        self._tour = None

    # 동작 -----------------------------------------------------------------
    def _auto(self, pid):
        p = next((x for x in APPS if x.id == pid), None)
        if not p:
            return
        st = self.model.state(p)
        self.go("apps")
        if st in ("none", "update"):
            self.do(pid, "install" if st == "none" else "update")

    def do(self, pid: str, act: str):
        p = next(x for x in APPS if x.id == pid)
        if act == "detail":
            self.show_detail(pid)
            return
        if act == "request":
            self.request_access(pid)
            return
        if act in ("open", "install", "update") and not self.model.can_use(pid):
            self.toast(T("{name} 사용 승인이 필요합니다. 관리자에게 요청하세요.", name=p.name), error=True)
            return
        if act == "open":
            if not updates.launch(p):
                self.toast(T("{name} 을(를) 실행할 수 없습니다. 다시 설치해 보세요.", name=p.name), error=True)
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
            if QMessageBox.question(self, p.name, T("{name} 이(가) 실행 중입니다.\n"
                                    "계속하면 {name} 을(를) 닫고 진행합니다. (작업 내용은 자동 저장되어 있습니다)\n\n"
                                    "계속할까요?", name=p.name)) != QMessageBox.Yes:
                return
        if act == "remove":
            if QMessageBox.question(self, T("앱 제거"), T("{name} 을(를) 제거할까요?\n작업 데이터(BOM 등)는 지워지지 않습니다.", name=p.name)) \
                    != QMessageBox.Yes:
                return
            job = Job(p, uninstall=True, parent=self)
        else:
            rel = self.model.latest.get(pid)
            if not rel:
                self.toast(T("설치 파일 정보를 가져오지 못했습니다. 인터넷 연결을 확인하세요."), error=True)
                return
            job = Job(p, rel, update=bool(self.model.installed.get(pid)), parent=self)
        self.model.jobs[pid] = job
        job.changed.connect(lambda pid=pid: self.jobs_tick.emit(pid))
        job.finished.connect(lambda ok, msg, pid=pid: self._job_done(pid, ok, msg))
        job.start()
        self.rebuild()
        self.jobs_changed.emit()

    def _tick(self, pid):
        self.apps.refresh_jobs()
        if self.page == "detail" and self.detail.pid == pid:
            self.detail.refresh_jobs()

    def _job_done(self, pid, ok, msg):
        p = next(x for x in APPS if x.id == pid)
        self.model.jobs.pop(pid, None)
        self.model.installed[pid] = updates.installed(p)
        self.model.history.append((time.time(), p.name, msg or (T("완료") if ok else T("실패")), ok))
        self.rebuild()
        self.jobs_changed.emit()
        if msg:
            self.toast(msg, error=not ok)

    # 앱 사용 승인 요청 / 즉시 반영 ----------------------------------------------------
    def request_access(self, pid: str):
        p = next(x for x in APPS if x.id == pid)
        if not hasattr(self.accounts, "request_app"):
            self.toast(T("{name} 사용 승인이 필요합니다. 관리자에게 요청하세요.", name=p.name), error=True)
            return
        from app.auth import AuthError
        try:
            self.accounts.request_app(pid)
        except AuthError as e:
            self.toast(T("승인 요청을 보내지 못했습니다: {e}", e=e), error=True)
            return
        self.rebuild()
        self.toast(T("관리자에게 {name} 사용 승인을 요청했습니다. 승인되면 바로 사용할 수 있습니다.", name=p.name))
        self.refresh_access()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and time.time() - self._access_last > 5:
            self.refresh_access()

    def _beat(self):
        threading.Thread(target=self.accounts.beat, daemon=True).start()

    def refresh_access(self):
        """서버에서 앱 권한 · 승인 요청을 다시 읽는다 (화면이 멈추지 않게 백그라운드에서)."""
        a = self.accounts
        if self._access_busy or not hasattr(a, "fetch_access") or getattr(a, "offline_user", None):
            return
        self._access_busy = True
        self._access_last = time.time()
        admin = self.members is not None
        see_online = admin and self.page == "members"

        def work():
            try:
                if admin:
                    req = a.app_requests()
                    res = ("admin", len(req or []), a.pending_count(), a.online_ids() if see_online else None)
                else:
                    res = ("member",) + a.fetch_access()
            except Exception:              # 인터넷 끊김 등: 다음 번에 다시
                res = None
            self.access_fetched.emit(res)
        threading.Thread(target=work, daemon=True).start()

    def _apply_access(self, res):
        self._access_busy = False
        if not res:
            return
        if res[0] == "admin":
            _, n_req, n_pending, online = res
            changed = (n_req, n_pending) != getattr(self, "_admin_counts", None)
            self._admin_counts = (n_req, n_pending)
            self.rail.set_badge(self.members_btn, n_req + n_pending > 0)
            if changed and self.page == "members":
                self.members.refresh()
            elif online is not None and self.page == "members":
                self.members.set_online(online)
            return
        _, apps, requested = res
        before = (self.accounts.apps, set(self.accounts.requested), self.accounts.requests_ok)
        new = self.accounts.apply_access(apps, requested)
        if before == (self.accounts.apps, self.accounts.requested, self.accounts.requests_ok):
            return
        self.rebuild()
        if new:
            names = [p.name for p in APPS if "*" in new or p.id in new]
            if names:
                self.toast(T("{names} 사용이 승인되었습니다. 바로 설치 · 실행할 수 있습니다.", names=", ".join(names)))

    def update_all(self):
        for p in self.model.updatable():
            self.do(p.id, "update")

    def check_updates(self, quiet=False):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.model.refresh()
        finally:
            QApplication.restoreOverrideCursor()
        self.rebuild()
        if quiet:
            return
        if self.model.error:
            self.toast(self.model.error, error=True)
        else:
            n = len(self.model.updatable())
            self.toast(T("{n}개 앱을 업데이트할 수 있습니다.", n=n) if n else T("모든 앱이 최신 상태입니다."))

    def update_hub(self):
        rel = self.model.hub_update()
        if not rel:
            return
        from app.ui.updater import UpdateDialog
        UpdateDialog(rel, VERSION, self).exec()

    def show_help(self, select: str | None = None):
        pnl = HelpPanel(self, select if isinstance(select, str) else None,
                        extra=[(T("시작 안내 다시 보기"), self.start_tour),
                               (T("릴리스 페이지"), lambda: webbrowser.open(f"https://github.com/{REPO}/releases"))])
        pnl.setAttribute(Qt.WA_DeleteOnClose)
        pnl.popup_under(self.b_help)

    def open_office(self):
        if not self.office_allowed():
            return
        from .office import open_office
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            err = open_office()
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            self.toast(err, error=True)
        else:
            self.toast(T("READY START 를 여는 중입니다…"))

    def open_account(self):
        self.avatar.click()

    def open_downloads(self):
        self.open_path(updates.download_dir())

    def open_path(self, path):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except OSError as e:
            self.toast(T("열 수 없습니다: {e}", e=e), error=True)

    def toast(self, msg, error=False):
        """화면 아래쪽에 잠깐 나타나는 알림 (Spectrum Toast)."""
        k = theme.tokens
        old = getattr(self, "_toast_lbl", None)
        if old is not None:
            try:
                old.deleteLater()        # 알림이 겹치지 않게 앞의 것은 지운다
            except RuntimeError:
                pass
        t = QLabel(T(msg), self)              # 서버 · 설치 오류 문구도 지금 언어로
        self._toast_lbl = t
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
        """라이트 · 다크 전환. 다 바꿀 때까지 화면을 멈춰 두었다가 제목 표시줄과 함께 한 번에 보여 준다
        (예전에는 제목 표시줄이 먼저 바뀌고 나머지가 뒤따라 바뀜)."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.setUpdatesEnabled(False)
        self._hold_title = True
        try:
            theme.apply(QApplication.instance(), on)
            self.settings.setValue("theme", "dark" if on else "light")
            self.rebuild()
        finally:
            self._hold_title = False
            self.setUpdatesEnabled(True)
            self.repaint()                     # 새 색으로 바로 그린 다음
            from .formeditor import color_title_bar
            color_title_bar(self)              # 제목 표시줄도 같은 순간에
            QApplication.restoreOverrideCursor()

    def about(self):
        from .about import AboutPanel
        AboutPanel(self).open()

    def _account_panel(self):
        """계정 창 (Creative Cloud 계정 메뉴 구성)."""
        pnl = account.AccountPanel(self.user, self, on_photo=self.edit_photo)
        pnl.head_link(T("프로필 사진 변경"), self.edit_photo)
        if hasattr(self.accounts, "change_own_password"):
            pnl.head_link(T("비밀번호 변경"), lambda: account.change_password(self, self.accounts, self.user))
        pnl.sep(0, 4)
        pnl.section(T("계정"))
        ok = [p.name for p in APPS if self.model.can_use(p.id)]
        pnl.row(T("내 앱"), lambda: self.go("apps"), arrow=True, sub=T("사용 가능 {n}개", n=len(ok)))
        if self.members is not None:
            pnl.row(T("회원 관리"), lambda: self.go("members"), arrow=True)
        pnl.section("Readystart Hub")
        new = self.model.hub_update()
        pnl.card("apps", f"Readystart Hub {VERSION}",
                 [(T("지금 업데이트") if new else T("업데이트 확인"), self.update_hub if new else self.check_updates),
                  (T("한 번 로그인하면 승인된 모든 앱을 로그인 없이 사용할 수 있습니다."), None)],
                 ext=lambda: self.go("updates"))
        pnl.sep()
        pnl.row(T("환경 설정"), lambda: self.go("settings"))
        pnl.row(T("라이트 모드") if theme.dark_mode else T("다크 모드"), self.toggle_theme)
        pnl.row(T("도움말"), self.show_help)
        pnl.sep()
        pnl.row(T("로그아웃"), self.request_logout, danger=True)
        return pnl

    def edit_photo(self):
        def changed():
            self.avatar.update()
            threading.Thread(target=self._sync_avatar, args=(True,), daemon=True).start()
        account.edit_photo(self, self.user, changed)

    def _sync_avatar(self, push: bool):
        """프로필 사진을 계정과 맞춘다 (push: 이 PC 에서 바꿈 → 올리기, 아니면 로그인할 때 받기)."""
        from app.ui.spectrum import avatar_path
        from . import usersync
        from .office import log
        try:
            path, st = avatar_path(self.user.username), QSettings("WorkManager", "NexusHub")
            if push:
                usersync.avatar_push(path, st)
            elif usersync.avatar_pull(path, st):
                self.avatar_synced.emit()
        except Exception as e:                 # 인터넷 끊김 · SQL 실행 전 등: 이 PC 사진은 그대로
            log("sync: avatar", "push" if push else "pull", e)

    def request_logout(self):
        from .dialogs import confirm_logout
        if not confirm_logout(self, [p.name for p in APPS]):
            return
        self._logging_out = True
        self.close()

    def closeEvent(self, e):
        busy = [j for j in self.model.jobs.values() if j.phase in ("download", "install", "remove")]
        if busy and QMessageBox.question(self, "Readystart Hub", T("설치가 진행 중입니다. 그래도 닫을까요?")) != QMessageBox.Yes:
            e.ignore()
            self._logging_out = False
            return
        for j in busy:
            j.cancel()
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(e)
        self.hide()                            # 종료 신호를 보내는 동안 창이 남아 있지 않게
        if hasattr(self.accounts, "stop_beat"):
            self.accounts.stop_beat()          # 회원 관리에 바로 '로그아웃' 으로 보이게
        if self._logging_out:
            from . import usersync
            usersync.set_cloud(None)
            self.logout_requested.emit()
