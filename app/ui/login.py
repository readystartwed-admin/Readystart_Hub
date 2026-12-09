"""로그인 / 회원가입 / 첫 관리자 만들기 화면."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)
from PySide6.QtGui import QColor

from ..auth import Accounts, AuthError, User
from .brand import APP_NAME, GateBackground, GlowLogo, Wordmark, asset

GATE_CSS = """
QLabel { color:#eaf6fb; background:transparent; }
QLabel#gsub { color:#bcd3dc; font-size:10pt; }
QLabel#glabel { color:#dceef5; font-weight:bold; font-size:10pt; }
QLabel#gerr { color:#ff8a6a; font-size:9.5pt; }
QLabel#gok { color:#7fe3b0; font-size:9.5pt; }
QFrame#gcard { background:rgba(10,20,26,.80); border:1px solid rgba(95,212,255,.22); border-radius:20px; }
QLineEdit { background:rgba(255,255,255,.06); color:#eaf6fb; border:1px solid rgba(95,212,255,.25);
            border-radius:8px; padding:9px 10px; font-size:10.5pt; selection-background-color:#f37021; }
QLineEdit:focus { border:1px solid #5fd4ff; background:rgba(255,255,255,.09); }
QPushButton#gpri { background:#f37021; color:#1f1208; border:none; border-radius:8px; padding:10px;
                   font-weight:bold; font-size:11pt; }
QPushButton#gpri:hover { background:#ff8538; }
QPushButton#gpri:disabled { background:#7a4a2c; color:#2a1a0e; }
QPushButton#glink { background:transparent; color:#5fd4ff; border:none; padding:2px; font-size:9.5pt; }
QPushButton#glink:hover { color:#9fe8ff; text-decoration:underline; }
QCheckBox { color:#cfe3ea; background:transparent; font-size:9.5pt; }
QCheckBox::indicator { width:15px; height:15px; border:1px solid rgba(95,212,255,.45); border-radius:4px;
                       background:rgba(255,255,255,.06); }
QCheckBox::indicator:checked { background:#5fd4ff; border-color:#5fd4ff; }
"""


class LoginWindow(GateBackground):
    logged_in = Signal(object)          # User

    def __init__(self, accounts: Accounts, version: str = ""):
        super().__init__()
        self.accounts = accounts
        self.settings = QSettings("WorkManager", "WorkManager")
        from PySide6.QtGui import QIcon
        self.setWindowIcon(QIcon(asset("app.ico")))
        self.setWindowTitle(f"{APP_NAME} - 로그인")
        self.setStyleSheet(GATE_CSS)
        self.resize(620, 760)
        self.setMinimumSize(520, 640)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 16)
        outer.addStretch(1)
        self.card = QFrame(objectName="gcard")
        self.card.setFixedWidth(420)
        sh = QGraphicsDropShadowEffect(self.card)
        sh.setOffset(0, 18)
        sh.setBlurRadius(60)
        sh.setColor(QColor(0, 0, 0, 160))
        self.card.setGraphicsEffect(sh)
        outer.addWidget(self.card, 0, Qt.AlignHCenter)
        outer.addStretch(1)
        online = getattr(accounts, "online", False)
        foot = QLabel((f"{APP_NAME}  v{version}" if version else APP_NAME) + ("   ·   온라인 회원" if online else ""))
        foot.setStyleSheet("color:rgba(234,246,251,.40); font-size:8pt;")
        outer.addWidget(foot, 0, Qt.AlignHCenter)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(26, 28, 26, 24)
        lay.setSpacing(6)
        lay.addWidget(GlowLogo(72, pulse=False), 0, Qt.AlignHCenter)
        lay.addSpacing(8)
        lay.addWidget(Wordmark(34), 0, Qt.AlignHCenter)
        self.sub = QLabel(objectName="gsub")
        self.sub.setAlignment(Qt.AlignCenter)
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)
        lay.addSpacing(14)

        def field(label, echo=False, ph=""):
            l = QLabel(label, objectName="glabel")
            e = QLineEdit()
            e.setPlaceholderText(ph)
            if echo:
                e.setEchoMode(QLineEdit.Password)
            e.returnPressed.connect(self.submit)
            lay.addWidget(l)
            lay.addWidget(e)
            lay.addSpacing(4)
            return l, e

        self.l_user, self.e_user = field("아이디", ph="아이디를 입력하세요")
        self.l_name, self.e_name = field("이름", ph="표시될 이름 (선택)")
        self.l_pw, self.e_pw = field("비밀번호", True, "비밀번호")
        self.l_pw2, self.e_pw2 = field("비밀번호 확인", True, "비밀번호를 한 번 더")

        row = QHBoxLayout()
        self.remember = QCheckBox("아이디 저장")
        row.addWidget(self.remember)
        row.addStretch(1)
        lay.addLayout(row)
        self.msg = QLabel(objectName="gerr")
        self.msg.setWordWrap(True)
        self.msg.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.msg)
        lay.addSpacing(4)
        self.btn = QPushButton(objectName="gpri")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self.submit)
        lay.addWidget(self.btn)
        lay.addSpacing(6)
        self.switch = QPushButton(objectName="glink")
        self.switch.setCursor(Qt.PointingHandCursor)
        self.switch.clicked.connect(self.toggle_mode)
        lay.addWidget(self.switch, 0, Qt.AlignHCenter)

        saved = self.settings.value("login/username", "")
        if saved:
            self.e_user.setText(saved)
            self.remember.setChecked(True)
        self.set_mode("setup" if accounts.count() == 0 else "login")
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.center() - self.rect().center())

    # ------------------------------------------------------------------
    def set_mode(self, mode: str, note: str = "", ok=False):
        self.mode = mode
        signup = mode in ("signup", "setup")
        for w in (self.l_name, self.e_name, self.l_pw2, self.e_pw2):
            w.setVisible(signup)
        self.remember.setVisible(mode == "login")
        if mode == "login":
            self.sub.setText("회원 전용 업무 통합 관리 프로그램입니다.\n가입된 계정으로 로그인하세요.")
            self.btn.setText("로그인")
            self.switch.setText("계정이 없으신가요?  회원가입")
        elif mode == "signup":
            self.sub.setText("회원가입 신청 후 관리자가 승인하면 사용할 수 있습니다.")
            self.btn.setText("가입 신청")
            self.switch.setText("← 로그인으로 돌아가기")
        else:
            self.sub.setText("처음 실행되었습니다.\n이 PC 의 관리자 계정을 만들어 주세요.")
            self.btn.setText("관리자 계정 만들기")
        self.switch.setVisible(mode != "setup")
        self.e_pw.clear()
        self.e_pw2.clear()
        self.e_name.clear()
        self.show_msg(note, ok)
        (self.e_pw if mode == "login" and self.e_user.text() else self.e_user).setFocus()

    def show_msg(self, text: str, ok=False):
        self.msg.setObjectName("gok" if ok else "gerr")
        self.msg.setStyleSheet("")      # objectName 변경 반영
        self.msg.style().unpolish(self.msg)
        self.msg.style().polish(self.msg)
        self.msg.setText(text)
        self.msg.setMinimumHeight(self.msg.fontMetrics().lineSpacing() * max(2, text.count("\n") + 1) + 4)
        self.msg.setVisible(bool(text))
        self.card.adjustSize()

    def toggle_mode(self):
        self.set_mode("signup" if self.mode == "login" else "login")

    def submit(self):
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._submit()
        finally:
            QApplication.restoreOverrideCursor()

    def _submit(self):
        user, pw = self.e_user.text().strip(), self.e_pw.text()
        try:
            if self.mode == "login":
                if not user or not pw:
                    raise AuthError("아이디와 비밀번호를 입력하세요.")
                u = self.accounts.login(user, pw)
                self.settings.setValue("login/username", user if self.remember.isChecked() else "")
                self.e_pw.clear()
                self.logged_in.emit(u)
                return
            if pw != self.e_pw2.text():
                raise AuthError("비밀번호 확인이 일치하지 않습니다.")
            if self.mode == "setup":
                u = self.accounts.create_first_admin(user, pw, self.e_name.text())
                self.settings.setValue("login/username", user)
                self.logged_in.emit(u)
                return
            self.accounts.create(user, pw, self.e_name.text())
            self.set_mode("login", "가입 신청이 완료되었습니다.\n관리자 승인 후 로그인할 수 있습니다.", ok=True)
        except AuthError as ex:
            self.show_msg(str(ex))
            if self.mode == "login":
                self.e_pw.selectAll()
                self.e_pw.setFocus()

    def reset(self, note=""):
        self.set_mode("setup" if self.accounts.count() == 0 else "login", note, ok=True)
