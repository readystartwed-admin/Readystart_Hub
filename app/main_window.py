"""메인 창: CareerHub 스타일 머리글 + 오른쪽 정렬 메뉴 + 화면 전환."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout,
                               QWidget)

from . import db, theme
from .auth import Accounts, AuthError, User
from .bom.store import BomStore
from .bom.widget import BomTab
from .tabs.placeholder import PlaceholderTab
from .ui.brand import APP_NAME, GlowLogo, Wordmark, asset
from .ui.members import MembersTab
from .version import CHANGELOG, VERSION

PLANNED_TABS = [
    ("원자재 단가", "원자재 월별 단가", ["재질별·월별 단가 입력/엑셀 가져오기", "추이 그래프", "BOM 금액 계산에 연동"]),
    ("물성표", "재질별 물성표", ["밀도·인장강도 등 물성 관리", "BOM 재질 입력 시 밀도 자동 입력"]),
    ("KS / ISO", "KS / ISO 규격", ["규격 번호·명칭·파일 링크 관리", "검색"]),
    ("업체 리스트", "업체 리스트", ["BOM에서 자동 수집된 업체 목록 편집", "담당자·연락처·취급 품목"]),
    ("전자 문서", "전자 문서 작성", ["양식 기반 문서 작성", "PDF/엑셀 출력"]),
    ("계산 양식", "계산 양식", ["중량·단가·공차 등 계산기", "결과를 BOM에 반영"]),
    ("캘린더", "일정 (구글 캘린더)", ["구글 캘린더 연동", "업무 일정·마감 관리"]),
]


def read_theme(settings: QSettings) -> bool:
    """다크 모드 여부 (처음 실행은 다크)."""
    v = settings.value("main/theme", "")
    return v != "light"


class HeaderBar(QFrame):
    theme_changed = Signal(bool)
    logout = Signal()

    def __init__(self, user: User, menu: QMenu):
        super().__init__()
        self.setObjectName("hdr")
        g = QGridLayout(self)
        g.setContentsMargins(22, 12, 22, 10)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(2, 1)

        # 왼쪽: 라이트/다크 알약 버튼
        self.pill = QFrame(objectName="pill")
        pl = QHBoxLayout(self.pill)
        pl.setContentsMargins(3, 3, 3, 3)
        pl.setSpacing(2)
        self.b_light, self.b_dark = QPushButton("☀ 라이트"), QPushButton("☾ 다크")
        grp = QButtonGroup(self)
        for b in (self.b_light, self.b_dark):
            b.setCheckable(True)
            b.setObjectName("pillbtn")
            b.setCursor(Qt.PointingHandCursor)
            grp.addButton(b)
            pl.addWidget(b)
        self.b_dark.setChecked(theme.dark_mode)
        self.b_light.setChecked(not theme.dark_mode)
        self.b_dark.toggled.connect(lambda on: self.theme_changed.emit(on))
        g.addWidget(self.pill, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)

        # 가운데: 로고 + Nexus
        mid = QWidget()
        ml = QHBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(10)
        self.logo = GlowLogo(30, pulse=False, glow=False)
        ml.addWidget(self.logo)
        self.word = Wordmark(28, on_gate=False)
        ml.addWidget(self.word)
        g.addWidget(mid, 0, 1, Qt.AlignCenter)

        # 오른쪽: 사용자 / 설정 / 로그아웃
        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        role = "관리자" if user.role == "admin" else "회원"
        self.who = QLabel(f"<span style='font-weight:bold'>{role}</span>&nbsp; {user.username}")
        self.who.setObjectName("who")
        rl.addWidget(self.who)
        self.menu_btn = QToolButton(objectName="hbtn")
        self.menu_btn.setText("설정 ▾")
        self.menu_btn.setPopupMode(QToolButton.InstantPopup)
        self.menu_btn.setMenu(menu)
        self.menu_btn.setCursor(Qt.PointingHandCursor)
        rl.addWidget(self.menu_btn)
        self.out_btn = QPushButton("로그아웃", objectName="hout")
        self.out_btn.setCursor(Qt.PointingHandCursor)
        self.out_btn.clicked.connect(self.logout.emit)
        rl.addWidget(self.out_btn)
        g.addWidget(right, 0, 2, Qt.AlignRight | Qt.AlignVCenter)

        # 아래: 오른쪽 정렬 메뉴
        self.nav = QHBoxLayout()
        self.nav.setContentsMargins(0, 8, 0, 0)
        self.nav.setSpacing(2)
        self.nav.addStretch(1)
        g.addLayout(self.nav, 1, 0, 1, 3)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.restyle()

    def add_nav(self, text: str) -> QPushButton:
        b = QPushButton(text, objectName="nav")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        self.nav_group.addButton(b)
        self.nav.addWidget(b)
        return b

    def restyle(self):
        k = theme.tokens
        self.setStyleSheet(f"""
        QFrame#hdr {{ background:{k['bg']}; border:none; border-bottom:1px solid {k['line']}; }}
        QFrame#pill {{ background:{k['soft']}; border:1px solid {k['line']}; border-radius:15px; }}
        QPushButton#pillbtn {{ background:transparent; color:{k['mut']}; border:none; border-radius:12px;
                               padding:4px 12px; font-size:9pt; }}
        QPushButton#pillbtn:checked {{ background:{k['tagbg']}; color:{k['ink']}; font-weight:bold; }}
        QLabel#who {{ color:{k['mut']}; }}
        QToolButton#hbtn {{ color:{k['ink']}; background:transparent; border:1px solid {k['line']};
                            border-radius:8px; padding:4px 10px; }}
        QToolButton#hbtn:hover {{ border-color:{k['acc']}; }}
        QToolButton#hbtn::menu-indicator {{ image:none; width:0; }}
        QPushButton#hout {{ color:{k['ink']}; background:transparent; border:1px solid {k['line']};
                            border-radius:8px; padding:4px 12px; }}
        QPushButton#hout:hover {{ border-color:{k['neg']}; color:{k['neg']}; }}
        QPushButton#nav {{ background:transparent; color:{k['mut']}; border:none; border-radius:0;
                           border-bottom:2px solid transparent; padding:6px 12px 7px 12px; font-size:10pt; }}
        QPushButton#nav:hover {{ color:{k['ink']}; }}
        QPushButton#nav:checked {{ color:{k['acc']}; border-bottom:2px solid {k['acc']}; font-weight:bold; }}
        """)
        self.word.restyle()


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

    def __init__(self, conn, user: User, accounts: Accounts):
        super().__init__()
        self.conn, self.user, self.accounts = conn, user, accounts
        self.setWindowTitle(f"{APP_NAME}  v{VERSION}")
        self.setWindowIcon(QIcon(asset("app.ico")))
        self.resize(1600, 920)
        self.settings = QSettings("WorkManager", "WorkManager")
        self._logging_out = False

        menu = QMenu(self)
        menu.addAction("비밀번호 변경…", self.change_password)
        menu.addSeparator()
        self.bom_tab = BomTab(BomStore(self.conn))
        menu.addAction("BOM 엑셀 가져오기…", self.bom_tab.import_excel)
        menu.addAction("BOM 엑셀 내보내기…", self.bom_tab.export_excel)
        menu.addSeparator()
        menu.addAction("데이터 백업…", self.backup)
        menu.addAction("데이터 폴더 열기", self.open_data_dir)
        menu.addSeparator()
        menu.addAction("단축키", self.show_help)
        menu.addAction("업데이트 정보", lambda: self.go(self.updates_tab))
        menu.addAction("정보", lambda: QMessageBox.about(
            self, APP_NAME, f"{APP_NAME} v{VERSION}\n\n데이터 파일:\n{db.db_path()}"))
        menu.addSeparator()
        menu.addAction("종료", self.close)

        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.header = HeaderBar(user, menu)
        self.header.theme_changed.connect(self.set_dark)
        self.header.logout.connect(self.request_logout)
        v.addWidget(self.header)
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.pages = {}
        self.bom_tab.status.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self._add_page("BOM", self.bom_tab)
        for short, title, plan in PLANNED_TABS:
            self._add_page(short, PlaceholderTab(title, plan))
        self.updates_tab = self._make_updates_tab()
        self._add_page("업데이트 정보", self.updates_tab)
        self.members_tab = None
        if user.is_admin:   # 회원 관리: 관리자 계정에만 만들어짐
            self.members_tab = MembersTab(accounts, user)
            self.members_btn = self._add_page("회원 관리", self.members_tab)
            self.members_tab.pending_changed.connect(self._pending_badge)
            self._pending_badge(accounts.pending_count())
        self.pages[self.bom_tab].setChecked(True)

        offline = getattr(accounts, "offline_user", None) is not None
        self.statusBar().showMessage(f"{user.display} 님, 환영합니다." +
                                     ("   [오프라인 로그인: 인터넷 연결 후 다시 로그인하세요]" if offline else "") +
                                     f"   데이터: {db.db_path()}")
        geo = self.settings.value("main/geometry")
        if geo:
            self.restoreGeometry(geo)
        self.bom_tab.restore_state(self.settings)

    # 화면 전환 ----------------------------------------------------------
    def _add_page(self, label: str, widget: QWidget) -> QPushButton:
        self.stack.addWidget(widget)
        b = self.header.add_nav(label)
        b.toggled.connect(lambda on, w=widget: on and self._show(w))
        self.pages[widget] = b
        return b

    def _show(self, w):
        if w is self.members_tab:
            try:
                cur = self.accounts.get(self.user.id)
            except AuthError:
                cur = None
            if not cur or not cur.is_admin:     # 권한이 바뀐 경우
                QMessageBox.warning(self, "회원 관리", "관리자만 사용할 수 있습니다.")
                self.pages[self.bom_tab].setChecked(True)
                return
            self.members_tab.refresh()
        self.stack.setCurrentWidget(w)

    def go(self, w):
        self.pages[w].setChecked(True)

    def _pending_badge(self, n: int):
        self.members_btn.setText(f"회원 관리  ●{n}" if n else "회원 관리")

    def _make_updates_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 22, 28, 22)
        self.upd_title = QLabel()
        lay.addWidget(self.upd_title)
        self.upd_tb = QTextBrowser()
        lay.addWidget(self.upd_tb, 1)
        self._fill_updates()
        return w

    def _fill_updates(self):
        k = theme.tokens
        self.upd_title.setText(f"<span style='font-size:20pt;font-weight:bold'>{APP_NAME}</span>"
                               f"&nbsp;&nbsp;<span style='font-size:14pt;color:{k['acc']}'>v{VERSION}</span>"
                               f"<br><span style='color:{k['mut']}'>버전별 업데이트(공지) 내역입니다.</span>")
        html = []
        for ver, date, notes in CHANGELOG:
            items = "".join(f"<li style='margin:2px 0'>{n}</li>" for n in notes)
            html.append(f"<h3 style='color:{k['acc']}'>v{ver} <span style='color:{k['mut']};font-weight:normal;"
                        f"font-size:9pt'>({date})</span></h3><ul>{items}</ul>")
        self.upd_tb.setHtml("".join(html))
        self.upd_tb.setStyleSheet(f"QTextBrowser{{border:1px solid {k['line']};border-radius:8px;padding:8px;}}")

    # 테마 ---------------------------------------------------------------
    def set_dark(self, on: bool):
        theme.apply(QApplication.instance(), on)
        self.settings.setValue("main/theme", "dark" if on else "light")
        self.header.restyle()
        self.bom_tab.apply_theme()
        self._fill_updates()
        if self.members_tab:
            self.members_tab.apply_theme()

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
