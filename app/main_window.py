"""메인 창 (Adobe Creative Cloud 구성).

위: 앱 타일·이름 / 가운데 검색 / 오른쪽 테마·도움말·알림·사용자(아바타) 메뉴
왼쪽: 아이콘 메뉴(NavRail) / 가운데: 화면
"""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QStackedWidget,
                               QTextBrowser, QVBoxLayout, QWidget, QWidgetAction)

from . import db, theme
from .auth import Accounts, AuthError, User
from .bom.store import BomStore
from .bom.widget import BomTab
from .products import NEXUS
from .tabs.placeholder import PlaceholderTab
from .ui import icons
from .ui.icons import badge_icon as _badge_icon
from .ui.brand import APP_NAME, asset
from .ui.members import MembersTab
from .ui.spectrum import AppTile, ArtView, Avatar, IconButton, NavRail
from .version import CHANGELOG, VERSION

PLANNED_TABS = [
    ("원자재 단가", "원자재 월별 단가", "chart", ["재질별·월별 단가 입력", "엑셀 가져오기", "추이 그래프", "BOM 금액 연동"]),
    ("물성표", "재질별 물성표", "flask", ["밀도·인장강도 등 물성 관리", "BOM 재질 입력 시 밀도 자동 입력"]),
    ("KS / ISO", "KS / ISO 규격", "book", ["규격 번호·명칭·파일 링크 관리", "검색"]),
    ("업체", "업체 리스트", "building", ["BOM 업체 자동 수집", "담당자·연락처", "취급 품목"]),
    ("전자 문서", "전자 문서 작성", "doc", ["양식 기반 문서 작성", "PDF / 엑셀 출력"]),
    ("계산 양식", "계산 양식", "calc", ["중량·단가·공차 계산기", "결과를 BOM 에 반영"]),
    ("캘린더", "일정 (구글 캘린더)", "calendar", ["구글 캘린더 연동", "업무 일정·마감 관리"]),
]


def read_theme(settings: QSettings) -> bool:
    """다크 모드 여부 (처음 실행은 다크)."""
    v = settings.value("main/theme", "")
    return v != "light"


class TopBar(QFrame):
    """Creative Cloud 머리글."""
    theme_toggle = Signal()
    search_changed = Signal(str)

    def __init__(self, user: User, menu: QMenu):
        super().__init__()
        self.setObjectName("top")
        self.setFixedHeight(54)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 0, 14, 0)
        h.setSpacing(6)
        h.addWidget(AppTile(NEXUS, 28))
        h.addSpacing(6)
        self.name = QLabel(APP_NAME, objectName="appname")
        h.addWidget(self.name)
        h.addStretch(1)
        self.search = QLineEdit(objectName="search")
        self.search.setPlaceholderText("Nexus 검색  (BOM 품명 · 코드 · 재질 · 업체)")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(460)
        self.search.setFocusPolicy(Qt.ClickFocus)      # 처음 열 때 검색칸에 커서가 가지 않게
        self.search_act = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.search_changed.emit)
        h.addWidget(self.search)
        h.addStretch(1)
        self.b_theme = IconButton("sun", "라이트 / 다크 모드")
        self.b_theme.clicked.connect(self.theme_toggle.emit)
        self.b_help = IconButton("help", "도움말 · 단축키")
        self.b_bell = IconButton("bell", "알림")
        for b in (self.b_theme, self.b_help, self.b_bell):
            h.addWidget(b)
        h.addSpacing(6)
        self.avatar = Avatar(user.display or user.username, 32)
        self.avatar.setToolTip(f"{user.display} ({'관리자' if user.role == 'admin' else '회원'})")
        self.avatar.setMenu(menu)
        self.avatar.setPopupMode(Avatar.InstantPopup)
        h.addWidget(self.avatar)
        self.badge = False
        self.restyle()

    def set_badge(self, on: bool):
        self.badge = on
        self.restyle()

    def restyle(self):
        k = theme.tokens
        self.setStyleSheet(f"""
        QFrame#top {{ background:{k['base']}; border:none; border-bottom:1px solid {k['line']}; }}
        QLabel#appname {{ color:{k['ink']}; font-size:12pt; font-weight:bold; }}
        QLineEdit#search {{ background:{k['raised']}; border:1px solid {k['line']}; border-radius:16px;
                            padding:6px 12px; color:{k['ink']}; }}
        QLineEdit#search:focus {{ border:2px solid {k['acc']}; padding:5px 11px; }}
        """)
        self.search_act.setIcon(icons.icon("search", k["sub"], 16))
        self.b_theme.icon_name = "sun" if theme.dark_mode else "moon"
        for b in (self.b_theme, self.b_help, self.b_bell):
            b.restyle()
        if self.badge:
            self.b_bell.setIcon(_badge_icon(k["mut"]))




class PasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("비밀번호 변경")
        f = QFormLayout(self)
        self.old, self.new, self.new2 = QLineEdit(), QLineEdit(), QLineEdit()
        for e in (self.old, self.new, self.new2):
            e.setEchoMode(QLineEdit.Password)
        f.addRow("현재 비밀번호", self.old)
        f.addRow("새 비밀번호", self.new)
        f.addRow("새 비밀번호 확인", self.new2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("변경")
        bb.button(QDialogButtonBox.Cancel).setText("취소")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class MainWindow(QMainWindow):
    logout_requested = Signal()

    def __init__(self, conn, user: User, accounts: Accounts, update=None):
        super().__init__()
        self.conn, self.user, self.accounts, self.update_info = conn, user, accounts, update
        self.setWindowTitle(f"{APP_NAME}  v{VERSION}")
        self.setWindowIcon(QIcon(asset("app.ico")))
        self.resize(1600, 920)
        self.settings = QSettings("WorkManager", "WorkManager")
        self._logging_out = False
        self.bom_tab = BomTab(BomStore(self.conn))

        menu = QMenu(self)
        role = "관리자" if user.role == "admin" else "회원"
        card = QWidget()
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(10)
        cl.addWidget(Avatar(user.display or user.username, 40))
        info = QLabel(f"<b style='font-size:11pt'>{user.display}</b><br>"
                      f"<span style='color:{theme.t('sub')}'>{user.username} · {role}</span>")
        cl.addWidget(info)
        wa = QWidgetAction(menu)
        wa.setDefaultWidget(card)
        menu.addAction(wa)
        menu.addSeparator()
        menu.addAction("비밀번호 변경…", self.change_password)
        menu.addSeparator()
        menu.addAction("BOM 엑셀 가져오기…", self.bom_tab.import_excel)
        menu.addAction("BOM 엑셀 내보내기…", self.bom_tab.export_excel)
        menu.addSeparator()
        menu.addAction("데이터 백업…", self.backup)
        menu.addAction("데이터 폴더 열기", self.open_data_dir)
        menu.addSeparator()
        menu.addAction("업데이트 확인…", self.check_update)
        menu.addAction("Nexus 정보", self.show_about)
        menu.addSeparator()
        menu.addAction("로그아웃", self.request_logout)
        menu.addAction("종료", self.close)

        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.top = TopBar(user, menu)
        self.top.theme_toggle.connect(lambda: self.set_dark(not theme.dark_mode))
        self.top.b_help.clicked.connect(self.show_help)
        self.top.b_bell.clicked.connect(self.show_notifications)
        self.top.search_changed.connect(self._search)
        v.addWidget(self.top)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.rail = NavRail()
        body.addWidget(self.rail)
        self.stack = QStackedWidget(objectName="stage")
        body.addWidget(self.stack, 1)
        v.addLayout(body, 1)
        self.setCentralWidget(central)

        self.pages: list[QWidget] = []
        self.bom_tab.status.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.bom_tab.search.textChanged.connect(self._search_back)
        self._add_page("bom", "BOM", self.bom_tab)
        self.placeholders = []
        for short, title, ic, plan in PLANNED_TABS:
            w = PlaceholderTab(title, plan, ic)
            self.placeholders.append(w)
            self._add_page(ic, short, w)
        self.updates_tab = self._make_updates_tab()
        self._add_page("sparkle", "새 기능", self.updates_tab, bottom=True)
        self.members_tab = None
        if user.is_admin:   # 회원 관리: 관리자 계정에만 만들어짐
            self.members_tab = MembersTab(accounts, user)
            self.members_btn = self._add_page("people", "회원 관리", self.members_tab, bottom=True)
            self.members_tab.pending_changed.connect(self._pending_badge)
            self._pending_badge(accounts.pending_count())
        self.rail.changed.connect(self._on_rail)
        self.rail.select(0)
        self._apply_stage()

        offline = getattr(accounts, "offline_user", None) is not None
        self.statusBar().showMessage(f"{user.display} 님, 환영합니다." +
                                     ("   [오프라인 로그인: 인터넷 연결 후 다시 로그인하세요]" if offline else "") +
                                     f"   데이터: {db.db_path()}")
        if update:
            self.top.set_badge(True)
        geo = self.settings.value("main/geometry")
        if geo:
            self.restoreGeometry(geo)
        self.bom_tab.restore_state(self.settings)

    # 화면 전환 ----------------------------------------------------------
    def _add_page(self, icon_name: str, label: str, widget: QWidget, bottom=False):
        self.stack.addWidget(widget)
        self.pages.append(widget)
        return self.rail.add(icon_name, label, bottom)

    def _on_rail(self, i: int):
        self._show(self.pages[i])

    def _show(self, w):
        if w is self.members_tab:
            try:
                cur = self.accounts.get(self.user.id)
            except AuthError:
                cur = None
            if not cur or not cur.is_admin:     # 권한이 바뀐 경우
                QMessageBox.warning(self, "회원 관리", "관리자만 사용할 수 있습니다.")
                self.go(self.bom_tab)
                return
            self.members_tab.refresh()
        self.stack.setCurrentWidget(w)

    def go(self, w):
        i = self.pages.index(w)
        self.rail.select(i)
        self._show(w)

    def _search(self, text):
        if self.bom_tab.search.text() != text:
            self.bom_tab.search.setText(text)
        if text and self.stack.currentWidget() is not self.bom_tab:
            self.go(self.bom_tab)

    def _search_back(self, text):
        if self.top.search.text() != text:
            self.top.search.blockSignals(True)
            self.top.search.setText(text)
            self.top.search.blockSignals(False)

    def _pending_badge(self, n: int):
        self.members_btn.setText(f"회원 관리\n● {n}" if n else "회원 관리")

    def _apply_stage(self):
        k = theme.tokens
        self.stack.setStyleSheet(f"QStackedWidget#stage{{background:{k['bg']};}}")

    def _make_updates_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(32, 26, 32, 22)
        lay.setSpacing(14)
        hero = ArtView(NEXUS.art, radius=12, fx=0.4, shade=170)
        hero.setFixedHeight(170)
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(30, 26, 30, 24)
        hl.addStretch(1)
        self.upd_title = QLabel()
        self.upd_title.setStyleSheet("background:transparent;color:white;")
        hl.addWidget(self.upd_title)
        lay.addWidget(hero)
        self.upd_tb = QTextBrowser()
        lay.addWidget(self.upd_tb, 1)
        self._fill_updates()
        return w

    def _fill_updates(self):
        k = theme.tokens
        self.upd_title.setText(f"<span style='font-size:22pt;font-weight:bold'>{APP_NAME}의 새로운 기능</span><br>"
                               f"<span style='font-size:10.5pt;color:#d6e9f2'>현재 버전 v{VERSION} · "
                               f"버전별 업데이트 내역</span>")
        html = []
        for i, (ver, date, notes) in enumerate(CHANGELOG):
            items = "".join(f"<li style='margin:3px 0'>{n}</li>" for n in notes)
            tag = (f"&nbsp;<span style='background:{k['acc']};color:white;font-size:8pt'>&nbsp;최신&nbsp;</span>"
                   if i == 0 else "")
            html.append(f"<h3 style='margin-bottom:2px'>v{ver}{tag} <span style='color:{k['sub']};"
                        f"font-weight:normal;font-size:9pt'>&nbsp;{date}</span></h3>"
                        f"<ul style='color:{k['mut']}'>{items}</ul>")
        self.upd_tb.setHtml("".join(html))
        self.upd_tb.setStyleSheet(f"QTextBrowser{{background:{k['panel']};border:1px solid {k['line']};"
                                  f"border-radius:12px;padding:14px 18px;}}")

    # 테마 ---------------------------------------------------------------
    def set_dark(self, on: bool):
        theme.apply(QApplication.instance(), on)
        self.settings.setValue("main/theme", "dark" if on else "light")
        self.top.restyle()
        self.rail.restyle()
        self._apply_stage()
        self.bom_tab.apply_theme()
        self._fill_updates()
        for w in self.placeholders:
            w.apply_theme()
        if self.members_tab:
            self.members_tab.apply_theme()

    # 업데이트 -------------------------------------------------------------
    def show_notifications(self):
        if self.update_info:
            self.open_update(self.update_info)
        else:
            self.go(self.updates_tab)

    def check_update(self):
        from . import updates
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rel = updates.latest(NEXUS)
        except updates.UpdateError as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "업데이트 확인", str(ex))
            return
        QApplication.restoreOverrideCursor()
        if rel and updates.is_newer(rel.version, VERSION):
            self.update_info = rel
            self.top.set_badge(True)
            self.open_update(rel)
        else:
            QMessageBox.information(self, "업데이트 확인", f"최신 버전(v{VERSION})을 사용하고 있습니다.")

    def open_update(self, rel):
        from .ui.updater import UpdateDialog
        UpdateDialog(rel, VERSION, self).exec()

    def show_about(self):
        from .ui.splash import Splash
        s = Splash(VERSION)
        s.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        s.status = f"버전 {VERSION}   ·   데이터: {db.db_path()}"
        s.progress = 1.0
        s.setWindowModality(Qt.ApplicationModal)
        s.mousePressEvent = lambda e: s.close()
        s.setToolTip("클릭하면 닫힙니다")
        s.show()
        self._about = s

    # 계정 ---------------------------------------------------------------
    def change_password(self):
        d = PasswordDialog(self)
        while d.exec() == QDialog.Accepted:
            if d.new.text() != d.new2.text():
                QMessageBox.warning(self, "비밀번호 변경", "새 비밀번호 확인이 일치하지 않습니다.")
                continue
            try:
                self.accounts.change_own_password(self.user, d.old.text(), d.new.text())
            except AuthError as ex:
                QMessageBox.warning(self, "비밀번호 변경", str(ex))
                continue
            QMessageBox.information(self, "비밀번호 변경", "비밀번호를 바꿨습니다.")
            break

    def request_logout(self):
        if QMessageBox.question(self, "로그아웃", "로그아웃할까요?") != QMessageBox.Yes:
            return
        self._logging_out = True
        self.close()

    # 기타 ---------------------------------------------------------------
    def backup(self):
        default = str(db.data_dir() / "backup")
        os.makedirs(default, exist_ok=True)
        from datetime import datetime
        f, _ = QFileDialog.getSaveFileName(self, "백업 저장", os.path.join(
            default, f"nexus_{datetime.now():%Y%m%d_%H%M}.db"), "DB (*.db)")
        if f:
            from pathlib import Path
            db.backup(self.conn, Path(f))
            self.statusBar().showMessage(f"백업 완료: {f}", 8000)

    def open_data_dir(self):
        p = str(db.data_dir())
        if sys.platform.startswith("win"):
            os.startfile(p)
        else:
            subprocess.Popen(["xdg-open", p])

    def show_help(self):
        QMessageBox.information(self, "단축키", (
            "BOM 표\n"
            "  한 번 클릭 / F2 / 글자 입력 : 셀 편집 (Enter 확정, Shift+Enter 줄바꿈)\n"
            "  Tab / Shift+Tab : 다음 / 이전 칸\n"
            "  Ctrl+N : 행 추가   Delete : 삭제   Ctrl+D : 행 복사\n"
            "  Ctrl+Z / Ctrl+Y : 되돌리기 / 다시 실행\n"
            "  행을 마우스로 끌어서 이동 (No. 자동 갱신)\n"
            "  Ctrl+I : 사진 창 (Ctrl+V 로 캡처 붙여넣기)   Ctrl+Shift+I : 도면(DWG/PDF) 창\n"
            "  파일을 IMAGE / DRAWING 칸으로 끌어놓기 가능\n"
            "  CCY 머리글 클릭 : 환산 통화 선택   열 머리글 오른쪽 클릭 : 열 숨기기/보이기\n"
            "  Ctrl+E : 엑셀 내보내기\n\n"
            "QTY 에는 =18*16 처럼 수식 입력 가능\n"
            "Weight 가 비어 있으면 Volume × Density ÷ 1000 으로 자동 계산(* 표시)"))

    def closeEvent(self, e):
        self.settings.setValue("main/geometry", self.saveGeometry())
        self.bom_tab.save_state(self.settings)
        super().closeEvent(e)
        if self._logging_out:
            self.logout_requested.emit()
