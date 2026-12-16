"""로그인 / 회원가입 / 첫 관리자 만들기 화면 (Adobe 계정 로그인 화면 구성).

창 전체에 아트워크를 깔고, 왼쪽에 흰색 로그인 카드를 띄운다.
Nexus 와 Readystart Hub 가 같은 화면을 쓴다 (product 로 앱 이름·그림만 바뀜).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QLinearGradient, QPainter
from PySide6.QtWidgets import (QCheckBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ..auth import Accounts, AuthError, check_profile
from .brand import asset
from .spectrum import AppTile, art, paint_cover
from hub.dashlang import T

GATE_CSS = """
QFrame#gcard { background:#ffffff; border-radius:16px; }
QFrame#gcard QLabel { color:#222222; background:transparent; }
QLabel#gname { font-size:12pt; font-weight:bold; color:#131313; }
QLabel#gtitle { font-size:20pt; font-weight:bold; color:#131313; }
QLabel#gsub { color:#505050; font-size:9.5pt; }
QLabel#glabel { color:#505050; font-size:9pt; }
QLabel#gerr { color:#d7373f; font-size:9pt; }
QLabel#gok { color:#12805c; font-size:9pt; }
QLabel#gfoot { color:rgba(255,255,255,.65); font-size:8pt; background:transparent; }
QPushButton#gupd { background:#3b63fb; color:#ffffff; border:none; border-radius:16px; padding:7px 18px;
                   font-weight:bold; font-size:9.5pt; }
QPushButton#gupd:hover { background:#274dea; }
QFrame#gcard QLineEdit { background:#ffffff; color:#131313; border:1px solid #8f8f8f; border-radius:8px;
            padding:8px 10px; font-size:10.5pt; selection-background-color:#3b63fb; }
QFrame#gcard QLineEdit:hover { border-color:#505050; }
QFrame#gcard QLineEdit:focus { border:2px solid #3b63fb; padding:7px 9px; }
QPushButton#gpri { background:#3b63fb; color:#ffffff; border:none; border-radius:18px; padding:8px 26px;
                   font-weight:bold; font-size:10.5pt; min-height:20px; }
QPushButton#gpri:hover { background:#274dea; }
QPushButton#gpri:disabled { background:#c6c6c6; color:#ffffff; }
QPushButton#glink { background:transparent; color:#3b63fb; border:none; padding:0; font-size:9.5pt;
                    font-weight:normal; min-height:0; }
QPushButton#glink:hover { color:#274dea; text-decoration:underline; background:transparent; }
QFrame#gcard QCheckBox { color:#222222; background:transparent; font-size:9.5pt; }
QFrame#gcard QCheckBox::indicator { width:14px; height:14px; border:2px solid #6d6d6d; border-radius:3px;
                                    background:#ffffff; }
QFrame#gcard QCheckBox::indicator:checked { background:#3b63fb; border-color:#3b63fb; }
"""


class LoginWindow(QWidget):
    logged_in = Signal(object)          # User

    def __init__(self, accounts: Accounts, version: str = "", product=None):
        super().__init__()
        if product is None:
            from ..products import NEXUS as product
        self.product = product
        self.accounts = accounts
        self.settings = QSettings("WorkManager", "WorkManager")
        self.setWindowIcon(QIcon(asset("hub.png" if product.id == "hub" else "app.png")))
        self.setWindowTitle(product.name + " - " + T("로그인"))
        self.setStyleSheet(GATE_CSS)
        self.resize(1040, 700)
        self.setMinimumSize(760, 620)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(64, 40, 40, 28)
        col = QVBoxLayout()
        col.addStretch(1)
        self.card = QFrame(objectName="gcard")
        self.card.setFixedWidth(400)
        sh = QGraphicsDropShadowEffect(self.card)
        sh.setOffset(0, 12)
        sh.setBlurRadius(48)
        sh.setColor(QColor(0, 0, 0, 120))
        self.card.setGraphicsEffect(sh)
        col.addWidget(self.card)
        col.addStretch(1)
        online = getattr(accounts, "online", False)
        foot = QLabel((f"{product.name}  v{version}" if version else product.name) +
                      ("   ·   " + T("온라인 회원") if online else ""), objectName="gfoot")
        self._col = col
        col.addWidget(foot)
        outer.addLayout(col)
        outer.addStretch(1)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(36, 34, 36, 30)
        lay.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(AppTile(product, 30))
        brand.addWidget(QLabel(product.name, objectName="gname"))
        brand.addStretch(1)
        lay.addLayout(brand)
        lay.addSpacing(14)
        self.title = QLabel(objectName="gtitle")
        lay.addWidget(self.title)
        sw = QHBoxLayout()
        sw.setSpacing(6)
        self.switch_lbl = QLabel(objectName="gsub")
        sw.addWidget(self.switch_lbl)
        self.switch = QPushButton(objectName="glink")
        self.switch.setCursor(Qt.PointingHandCursor)
        self.switch.clicked.connect(self.toggle_mode)
        sw.addWidget(self.switch)
        sw.addStretch(1)
        lay.addLayout(sw)
        self.sub = QLabel(objectName="gsub")
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)
        lay.addSpacing(16)

        def field(label, echo=False, ph="", into=None):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 4)
            bl.setSpacing(6)
            l = QLabel(label, objectName="glabel")
            e = QLineEdit()
            e.setPlaceholderText(ph)
            if echo:
                e.setEchoMode(QLineEdit.Password)
            e.returnPressed.connect(self.submit)
            bl.addWidget(l)
            bl.addWidget(e)
            (into or lay).addWidget(box)
            return box, e

        def pair():
            h = QHBoxLayout()
            h.setSpacing(12)
            lay.addLayout(h)
            return h

        self.l_user, self.e_user = field(T("아이디"))
        h = pair()
        self.l_name, self.e_name = field(T("이름"), ph=T("홍길동"), into=h)
        self.l_dept, self.e_dept = field(T("부서"), ph=T("예: 기구설계팀"), into=h)
        h = pair()
        self.l_phone, self.e_phone = field(T("휴대폰 번호"), ph="010-1234-5678", into=h)
        self.l_birth, self.e_birth = field(T("생년월일"), ph="1990-01-31", into=h)
        self.l_pw, self.e_pw = field(T("비밀번호"), True)
        self.l_pw2, self.e_pw2 = field(T("비밀번호 확인"), True)

        self.remember = QCheckBox(T("아이디 저장"))
        lay.addWidget(self.remember)
        self.msg = QLabel(objectName="gerr")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        lay.addSpacing(10)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn = QPushButton(objectName="gpri")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self.submit)
        row.addWidget(self.btn)
        lay.addLayout(row)

        saved = self.settings.value("login/username", "")
        if saved:
            self.e_user.setText(saved)
            self.remember.setChecked(True)
        self.set_mode("setup" if accounts.count() == 0 else "login")
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.center() - self.rect().center())

    def offer_update(self, text: str, on_click) -> None:
        """새 버전이 있으면 로그인하지 않아도 바로 업데이트할 수 있게 버튼을 보여 준다."""
        if getattr(self, "_upd", None) is not None:
            self._upd.setText(text)
            return
        self._upd = QPushButton(text, objectName="gupd")
        self._upd.setCursor(Qt.PointingHandCursor)
        self._upd.clicked.connect(on_click)
        row = QHBoxLayout()
        row.addWidget(self._upd)
        row.addStretch(1)
        self._col.insertLayout(self._col.count() - 1, row)
        self._col.insertSpacing(self._col.count() - 1, 10)

    def paintEvent(self, e):
        """바탕: 같은 그림을 흐리게 꽉 채우고, 오른쪽에 세로 포스터 그림을 통째로 (글자가 가리지 않게)."""
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        pm = art(self.product.login_art or self.product.art)
        if not hasattr(self, "_blur") or self._blur[0] is not pm:
            small = pm.scaled(max(8, pm.width() // 28), max(8, pm.height() // 28), Qt.KeepAspectRatio,
                              Qt.SmoothTransformation)
            self._blur = (pm, small.scaled(pm.width() // 4, pm.height() // 4, Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation))
        paint_cover(p, self._blur[1], r, fx=0.5, fy=0.5)
        p.fillRect(r, QColor(0, 0, 0, 90))
        if not pm.isNull():
            ph = r.height()
            pw = ph * pm.width() / pm.height()
            pr = QRectF(r.right() - pw, 0, pw, ph)
            src = QRectF(pm.rect())
            if pr.left() < 480:
                # 창이 좁으면 카드 오른쪽부터 창 끝까지만 그린다. 그림의 오른쪽 끝(아래 READYSTART 글자 로고)은
                # 잘리지 않게 두고, 모자라는 폭만큼 그림의 왼쪽을 덜어 낸다.
                keep = max(0.0, r.right() - 480) / pw
                src = QRectF(pm.width() * (1 - keep), 0, pm.width() * keep, pm.height())
                pr = QRectF(480, 0, r.right() - 480, ph)
            p.drawPixmap(pr, pm, src)
            g = QLinearGradient(pr.topLeft(), pr.topLeft() + QPointF(70, 0))   # 왼쪽 가장자리를 부드럽게
            g.setColorAt(0, QColor(0, 0, 0, 150))
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(QRectF(pr.left(), 0, 70, ph), g)

    # ------------------------------------------------------------------
    def set_mode(self, mode: str, note: str = "", ok=False):
        self.mode = mode
        signup = mode in ("signup", "setup")
        for w in (self.l_name, self.l_dept, self.l_phone, self.l_birth, self.l_pw2):
            w.setVisible(signup)
        self.remember.setVisible(mode == "login")
        name = self.product.name
        if mode == "login":
            self.title.setText(T("로그인"))
            self.switch_lbl.setText(T("새 사용자입니까?"))
            self.switch.setText(T("회원가입"))
            self.sub.setText(T("가입된 계정으로 로그인해주세요"))
            self.btn.setText(T("계속"))
        elif mode == "signup":
            self.title.setText(T("계정 만들기"))
            self.switch_lbl.setText(T("이미 계정이 있습니까?"))
            self.switch.setText(T("로그인"))
            self.sub.setText(T("Readystart Hub 계정을 만든 뒤 관리자의 승인을 받으면, 승인된 앱을 로그인 없이 "
                               "바로 실행할 수 있습니다."))
            self.btn.setText(T("가입 신청"))
        else:
            self.title.setText(T("관리자 계정 만들기"))
            self.switch_lbl.setText("")
            self.sub.setText(T("처음 실행되었습니다. 관리자 계정을 만들어 주세요."))
            self.btn.setText(T("관리자 계정 만들기"))
        self.switch.setVisible(mode != "setup")
        self.switch_lbl.setVisible(mode != "setup")
        self.e_pw.clear()
        self.e_pw2.clear()
        self._fit_height()
        for e in (self.e_name, self.e_dept, self.e_phone, self.e_birth):
            e.clear()
        self.show_msg(note, ok)
        (self.e_pw if mode == "login" and self.e_user.text() else self.e_user).setFocus()

    def _fit_height(self):
        """가입 화면은 입력칸이 많으므로 창 높이를 카드에 맞춰 늘린다."""
        self.card.adjustSize()
        need = self.card.sizeHint().height() + 110
        scr = QGuiApplication.primaryScreen().availableGeometry()
        if self.height() < need:
            self.resize(self.width(), min(need, scr.height() - 40))

    def show_msg(self, text: str, ok=False):
        self.msg.setObjectName("gok" if ok else "gerr")
        self.msg.setStyleSheet("")      # objectName 변경 반영
        self.msg.style().unpolish(self.msg)
        self.msg.style().polish(self.msg)
        text = T(text)                  # 서버 오류 문구도 지금 언어로
        self.msg.setText(text)
        self.msg.setMinimumHeight(self.msg.fontMetrics().lineSpacing() * max(2, text.count("\n") + 1) + 4)
        self.msg.setVisible(bool(text))
        self.card.adjustSize()
        self._fit_height()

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
                    raise AuthError(T("아이디와 비밀번호를 입력하세요."))
                u = self.accounts.login(user, pw)
                self.settings.setValue("login/username", user if self.remember.isChecked() else "")
                self.e_pw.clear()
                self.logged_in.emit(u)
                return
            if not self.e_name.text().strip():
                raise AuthError(T("이름을 입력하세요."))
            profile = check_profile(self.e_phone.text(), self.e_birth.text(), self.e_dept.text())
            if pw != self.e_pw2.text():
                raise AuthError(T("비밀번호 확인이 일치하지 않습니다."))
            if self.mode == "setup":
                u = self.accounts.create_first_admin(user, pw, self.e_name.text(), profile=profile)
                self.settings.setValue("login/username", user)
                self.logged_in.emit(u)
                return
            self.accounts.create(user, pw, self.e_name.text(), profile=profile)
            self.set_mode("login", "가입 신청이 완료되었습니다.\n관리자가 승인하면 승인된 앱을 사용할 수 있습니다.", ok=True)
        except AuthError as ex:
            self.show_msg(str(ex))
            if self.mode == "login":
                self.e_pw.selectAll()
                self.e_pw.setFocus()

    def reset(self, note=""):
        self.set_mode("setup" if self.accounts.count() == 0 else "login", note, ok=True)
