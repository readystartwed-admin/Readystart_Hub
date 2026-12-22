"""회원 관리 탭 (관리자 전용)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import theme
from ..auth import ROLE_LABEL, STATUS_LABEL, Accounts, AuthError, User, generate_temp_password

from ..products import GRANT_APPS as APPS   # 앱들 + '레디스타트' 탭 권한
from hub.dashlang import T, en as is_en

# 단추 이름: 같은 한국어라도 표 상태(Approved · Suspended)와 단추(Approve · Suspend)의 영어가 다름
BTN_EN = {"승인": "Approve", "정지": "Suspend"}


def B(ko: str) -> str:
    return BTN_EN.get(ko) or T(ko) if is_en() else ko


# 열 순서 (사용자 요청 2026-12-14): 이름 · 생년월일 · 부서 · 휴대폰 · 아이디 · 권한 · 상태 · 앱들 · 가입일 · 마지막 로그인 · 메모
BASE_COLS = ["이름", "생년월일", "부서", "휴대폰", "아이디", "권한", "상태"]   # 연락처 등은 관리자만 봄
TAIL_COLS = ["가입일", "마지막 로그인", "메모"]
APP_COL0 = len(BASE_COLS)          # 앱별 사용 권한 칸 시작 위치
COLS = BASE_COLS + [p.name for p in APPS] + TAIL_COLS
C_ROLE, C_STATUS = BASE_COLS.index("권한"), BASE_COLS.index("상태")


def status_text(u: User, online: set | None, me_id=None) -> tuple[str, str]:
    """상태 칸의 (글자, 색 이름). 승인된 회원은 지금 Hub 를 실행 중이면 '사용 중', 아니면 '로그아웃'.

    online 이 None 이면 실행 여부를 알 수 없으므로 예전처럼 계정 상태만 보여 준다.
    """
    if u.status == "active" and online is not None:
        if u.id in online or u.id == me_id:      # 이 화면을 보고 있는 나는 항상 사용 중
            return ("Online" if is_en() else "사용 중"), "ok"
        return ("Signed out" if is_en() else "로그아웃"), "sub"
    return T(STATUS_LABEL.get(u.status, u.status)), {"pending": "acc", "active": "ok", "suspended": "neg"}.get(u.status, "ink")


def short_date(ts: str | None) -> str:
    """'2026-12-09 02:00' → '26.12.09' (시간은 뺌)."""
    if not ts or len(ts) < 10 or ts[4] != "-":
        return ts or "-"
    return f"{ts[2:4]}.{ts[5:7]}.{ts[8:10]}"


def app_icon(p, size=18) -> QIcon:
    """앱 제목 옆에 붙일 로고 (앱 카드와 같은 그림)."""
    from .spectrum import paint_product
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing)
    paint_product(qp, QRectF(0.5, 0.5, size - 1, size - 1), p)
    qp.end()
    return QIcon(pm)


REQ_COLS = ["이름", "부서", "아이디", "요청한 앱", "요청 시각", ""]


class AddMemberDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("회원 추가"))
        f = QFormLayout(self)
        self.user, self.name, self.pw = QLineEdit(), QLineEdit(), QLineEdit(generate_temp_password())
        self.role = QComboBox()
        self.role.addItem(T("회원"), "member")
        self.role.addItem(T("관리자"), "admin")
        f.addRow(T("아이디"), self.user)
        f.addRow(T("이름"), self.name)
        f.addRow(T("비밀번호"), self.pw)
        f.addRow(T("권한"), self.role)
        f.addRow(QLabel(T("추가한 계정은 바로 사용할 수 있습니다 (승인 필요 없음).")))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T("추가"))
        bb.button(QDialogButtonBox.Ok).setProperty("primary", True)
        bb.button(QDialogButtonBox.Cancel).setText(T("취소"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.resize(380, 0)


class MembersTab(QWidget):
    pending_changed = Signal(int)

    def __init__(self, accounts: Accounts, me: User):
        super().__init__()
        self.accounts, self.me = accounts, me
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(10)
        self.title = QLabel(T("회원 관리"))
        self.title.setFont(theme.brand_font(26))
        lay.addWidget(self.title)
        self.sub = QLabel(T("가입 신청 승인, 앱 사용 승인 요청 처리, 앱별 사용 권한, 정지, 권한 변경, 비밀번호 초기화를 할 수 "
                            "있습니다. 앱 이름 칸을 체크하면 그 회원이 해당 앱을 쓸 수 있습니다 (회원 화면에 바로 반영). "
                            "이 탭은 관리자만 볼 수 있습니다."))
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btns = {}
        for key, text in [("approve", "승인"), ("suspend", "정지"), ("resume", "정지 해제"),
                          ("make_admin", "관리자 지정"), ("make_member", "관리자 해제"),
                          ("reset_pw", "비밀번호 초기화"), ("edit", "이름/메모 수정"), ("delete", "삭제")]:
            b = QPushButton(B(text))
            b.clicked.connect(lambda _=False, k=key: self.act(k))
            if key == "approve":
                b.setProperty("primary", True)
            if key == "delete":
                b.setProperty("danger", True)
            bar.addWidget(b)
            self.btns[key] = b
        bar.addStretch(1)
        add = QPushButton("+ " + T("회원 추가"))
        add.clicked.connect(self.add_member)
        bar.addWidget(add)
        lay.addLayout(bar)

        # 앱 사용 승인 요청 (회원이 Hub 의 '승인 요청' 버튼으로 보낸 것)
        self.req_box = QWidget()
        rl = QVBoxLayout(self.req_box)
        rl.setContentsMargins(0, 4, 0, 6)
        rl.setSpacing(6)
        self.req_title = QLabel()
        f = self.req_title.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() + 1.5); self.req_title.setFont(f)
        rl.addWidget(self.req_title)
        self.req_table = QTableWidget(0, len(REQ_COLS))
        self.req_table.setHorizontalHeaderLabels([T(c) for c in REQ_COLS])
        self.req_table.verticalHeader().hide()
        self.req_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.req_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.req_table.setShowGrid(False)
        self.req_table.verticalHeader().setDefaultSectionSize(46)
        rh = self.req_table.horizontalHeader()
        rh.setSectionResizeMode(QHeaderView.ResizeToContents)
        rh.setStretchLastSection(True)
        rh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        rl.addWidget(self.req_table)
        lay.addWidget(self.req_box)
        self.req_box.hide()

        self.summary = QLabel()
        lay.addWidget(self.summary)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels([T(c) for c in COLS])
        for i, p in enumerate(APPS):              # 앱 제목에 로고
            self.table.horizontalHeaderItem(APP_COL0 + i).setIcon(app_icon(p))
        self.table.setIconSize(QSize(18, 18))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setStretchLastSection(True)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda it: it.column() not in self._app_cols() and self.act("edit"))
        self.table.itemChanged.connect(self._on_item_changed)
        self._filling = False
        self._online: set | None = None      # 지금 Hub 를 실행 중인 회원 (None = 알 수 없음)
        lay.addWidget(self.table, 1)
        note = QLabel((T("※ 계정은 온라인 회원 서버에 저장되며 Readystart Hub 와 모든 앱이 함께 씁니다. ")
                       if getattr(accounts, "online", False) else T("※ 계정은 이 PC 의 데이터 파일에 저장됩니다. ")) +
                      T("비밀번호는 암호화되어 저장되며, 관리자도 원래 비밀번호는 볼 수 없습니다 (초기화만 가능)."))
        note.setWordWrap(True)
        self.note = note
        lay.addWidget(note)
        self.apply_theme()
        self.refresh()

    def apply_theme(self):
        self.sub.setStyleSheet(f"color:{theme.t('mut')};")
        self.note.setStyleSheet(f"color:{theme.t('mut')}; font-size:8.5pt;")
        self.summary.setStyleSheet(f"color:{theme.t('mut')};")
        self.req_title.setStyleSheet(f"color:{theme.t('acc')};")
        self.req_table.setStyleSheet(f"QTableWidget{{border:1px solid {theme.t('acc')}; border-radius:8px;}}"
                                     "QTableWidget::item{padding:0 10px;}")
        self.table.setStyleSheet(f"QTableWidget{{border:1px solid {theme.t('line')}; border-radius:8px;}}"
                                 "QTableWidget::item{padding:0 10px;}")
        if self.table.rowCount():
            self.refresh()

    # ------------------------------------------------------------------
    def refresh(self, select_id: int | None = None):
        cur = select_id or self.selected_id()
        try:
            users = self.accounts.list()
        except AuthError as ex:
            self.summary.setText(T("회원 목록을 불러오지 못했습니다: {e}", e=ex))
            return
        try:
            grants = self.accounts.grants()
        except AuthError:
            grants = None
        self._grants = grants
        try:
            reqs = self.accounts.app_requests() if hasattr(self.accounts, "app_requests") else None
        except AuthError:
            reqs = None
        self._reqs = {}
        for q in reqs or []:
            self._reqs.setdefault(q["user_id"], set()).add(q["app"])
        self._users = {u.id: u for u in users}
        try:
            self._online = self.accounts.online_ids() if hasattr(self.accounts, "online_ids") else None
        except AuthError:
            pass                                 # 잠깐 끊김: 직전에 알던 상태를 그대로
        self._filling = True
        self.table.setRowCount(len(users))
        for c in self._app_cols():
            self.table.setColumnHidden(c, grants is None)   # 앱 권한 기능이 없으면 숨김
        for r, u in enumerate(users):
            vals = [u.name, u.birth, u.dept, u.phone, u.username + ("  " + T("(나)") if u.id == self.me.id else ""),
                    T(ROLE_LABEL.get(u.role, u.role)), ""] + [""] * len(APPS) + \
                   [short_date(u.created_at), short_date(u.last_login), u.note]
            for c, v in enumerate(vals):
                if c in self._app_cols():
                    self.table.setItem(r, c, self._grant_item(u, APPS[c - APP_COL0].id, grants))
                    continue
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, u.id)
                if c == C_STATUS:
                    f = it.font(); f.setBold(True); it.setFont(f)
                    self._show_status(it, u)
                if c == C_ROLE and u.role == "admin":
                    it.setForeground(QColor(theme.t("brand")))
                self.table.setItem(r, c, it)
            if u.id == cur:
                self.table.selectRow(r)
        self._filling = False
        self._fill_requests(reqs or [])
        n_p = sum(u.status == "pending" for u in users)
        n_r = len(reqs or [])
        self.summary.setText(T("전체 {a}명  ·  관리자 {b}명  ·  승인 대기 {c}명  ·  앱 승인 요청 {d}건  ·  정지 {e}명",
                               a=len(users), b=sum(u.role == 'admin' for u in users), c=n_p, d=n_r,
                               e=sum(u.status == 'suspended' for u in users)))
        self.pending_changed.emit(n_p + n_r)
        self.update_buttons()

    # 사용 중 / 로그아웃 ------------------------------------------------------
    def _show_status(self, it, u):
        text, col = status_text(u, self._online, self.me.id)
        it.setText(text)
        it.setForeground(QColor(theme.t(col)))

    def set_online(self, online: set | None):
        """상태 칸만 바꾼다 (선택 · 스크롤은 그대로). 창이 20초마다 백그라운드에서 읽어 넘겨준다."""
        if online == self._online:
            return
        self._online = online
        self._filling = True
        for r in range(self.table.rowCount()):
            it = self.table.item(r, C_STATUS)
            u = self._users.get(it.data(Qt.UserRole)) if it else None
            if u:
                self._show_status(it, u)
        self._filling = False

    # 앱 사용 승인 요청 -------------------------------------------------------
    def _fill_requests(self, reqs):
        names = {p.id: p.name for p in APPS}
        prods = {p.id: p for p in APPS}
        rows = [q for q in reqs if q["user_id"] in self._users]
        self.req_box.setVisible(bool(rows))
        if not rows:
            return
        self.req_title.setText(T("앱 사용 승인 요청 {n}건 — 승인하면 회원 화면에 바로 반영됩니다", n=len(rows)))
        self.req_table.setRowCount(0)            # 이전 버튼들을 지우고 새로 채움
        self.req_table.setRowCount(len(rows))
        for r, q in enumerate(rows):
            u = self._users[q["user_id"]]
            for c, v in enumerate([u.name, u.dept, u.username, names.get(q["app"], q["app"]),
                                   (lambda t: f"{short_date(t)} {t[11:16]}".strip())(q.get("requested_at") or "")]):
                it = QTableWidgetItem(v)
                if c == 3 and q["app"] in prods:
                    it.setIcon(app_icon(prods[q["app"]]))
                self.req_table.setItem(r, c, it)
            w = QWidget()
            w.setAutoFillBackground(True)        # 버튼 뒤가 비치면 이전 그림이 겹쳐 보임
            h = QHBoxLayout(w)
            h.setContentsMargins(6, 4, 6, 4)
            h.setSpacing(6)
            ok = QPushButton(B("승인"))
            ok.setProperty("primary", True)
            ok.clicked.connect(lambda _=False, uid=u.id, app=q["app"]: self._answer(uid, app, True))
            no = QPushButton(T("거절"))
            no.clicked.connect(lambda _=False, uid=u.id, app=q["app"]: self._answer(uid, app, False))
            for b in (ok, no):
                b.setMinimumWidth(72)
                h.addWidget(b)
            h.addStretch(1)
            self.req_table.setCellWidget(r, len(REQ_COLS) - 1, w)
        self.req_table.viewport().update()
        self.req_table.setFixedHeight(min(6, len(rows)) * 46 + self.req_table.horizontalHeader().height() + 6)

    def _answer(self, uid, app, approve: bool):
        u = self._users.get(uid)
        name = next((p.name for p in APPS if p.id == app), app)
        if not approve and QMessageBox.question(
                self, T("승인 요청 거절"), T("'{u}' 의 {name} 사용 요청을 거절할까요?", u=u.username if u else uid, name=name)) != QMessageBox.Yes:
            return
        try:
            if approve:
                self.accounts.set_app_grant(self.me, uid, app, True)    # 서버에서 요청도 함께 지움
            else:
                self.accounts.dismiss_request(self.me, uid, app)
        except AuthError as ex:
            QMessageBox.warning(self, T("앱 사용 승인"), T(str(ex)))
        self.refresh(uid)

    # 앱별 사용 권한 ---------------------------------------------------------
    @staticmethod
    def _app_cols():
        return range(APP_COL0, APP_COL0 + len(APPS))

    def _grant_item(self, u, app_id, grants):
        it = QTableWidgetItem()
        it.setData(Qt.UserRole, u.id)
        it.setData(Qt.UserRole + 1, app_id)
        if u.role == "admin":            # 관리자는 모든 앱 사용
            it.setText(T("모든 앱"))
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setForeground(QColor(theme.t("sub")))
            it.setToolTip(T("관리자는 모든 앱을 사용할 수 있습니다."))
            return it
        on = bool(grants and app_id in grants.get(u.id, set()))
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        asked = not on and app_id in getattr(self, "_reqs", {}).get(u.id, set())
        it.setText(T("허용") if on else (T("요청됨") if asked else ""))
        if asked:
            it.setForeground(QColor(theme.t("acc")))
            f = it.font(); f.setBold(True); it.setFont(f)
        it.setToolTip(T("회원이 사용 승인을 요청했습니다. 체크하면 승인됩니다.") if asked
                      else T("체크하면 이 회원이 앱을 사용할 수 있습니다."))
        return it

    def _on_item_changed(self, it):
        if self._filling or it.column() not in self._app_cols():
            return
        uid, app_id = it.data(Qt.UserRole), it.data(Qt.UserRole + 1)
        on = it.checkState() == Qt.Checked
        try:
            self.accounts.set_app_grant(self.me, uid, app_id, on)
        except AuthError as ex:
            QMessageBox.warning(self, T("앱 사용 권한"), T(str(ex)))
        self.refresh(uid)

    def selected_id(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        return self.table.item(rows[0].row(), 0).data(Qt.UserRole)

    def update_buttons(self):
        uid = self.selected_id()
        u = getattr(self, "_users", {}).get(uid) if uid else None
        en = {
            "approve": bool(u and u.status == "pending"),
            "suspend": bool(u and u.status == "active" and u.id != self.me.id),
            "resume": bool(u and u.status == "suspended"),
            "make_admin": bool(u and u.role != "admin"),
            "make_member": bool(u and u.role == "admin" and u.id != self.me.id),
            "reset_pw": bool(u),
            "edit": bool(u),
            "delete": bool(u and u.id != self.me.id),
        }
        for k, b in self.btns.items():
            b.setEnabled(en[k])

    def act(self, key: str):
        from PySide6.QtWidgets import QApplication
        try:
            self._act(key)
        finally:
            while QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()

    def _act(self, key: str):
        uid = self.selected_id()
        if not uid:
            return
        u = self._users.get(uid)
        if not u:
            return
        a = self.accounts
        try:
            if key == "approve":
                a.set_status(self.me, uid, "active")
            elif key == "suspend":
                if QMessageBox.question(self, T("정지"), T("'{u}' 계정을 정지할까요?\n정지된 계정은 로그인할 수 없습니다.", u=u.username)) != QMessageBox.Yes:
                    return
                a.set_status(self.me, uid, "suspended")
            elif key == "resume":
                a.set_status(self.me, uid, "active")
            elif key == "make_admin":
                if QMessageBox.question(self, T("관리자 지정"), T("'{u}' 에게 관리자 권한을 줄까요?\n"
                                        "관리자는 회원 관리 탭을 사용할 수 있습니다.", u=u.username)) != QMessageBox.Yes:
                    return
                a.set_role(self.me, uid, "admin")
            elif key == "make_member":
                a.set_role(self.me, uid, "member")
            elif key == "reset_pw":
                pw, ok = QInputDialog.getText(self, T("비밀번호 초기화"),
                                              T("'{u}' 의 새 비밀번호 (6자 이상):", u=u.username), QLineEdit.Normal,
                                              generate_temp_password())
                if not ok:
                    return
                a.reset_password(self.me, uid, pw)
                QGuiApplication.clipboard().setText(pw)
                QMessageBox.information(self, T("비밀번호 초기화"),
                                        T("'{u}' 의 비밀번호를 바꿨습니다.\n새 비밀번호: {pw}\n(클립보드에 복사됨)", u=u.username, pw=pw))
            elif key == "edit":
                name, ok = QInputDialog.getText(self, T("이름 수정"), T("'{u}' 의 이름:", u=u.username), QLineEdit.Normal, u.name)
                if not ok:
                    return
                note, ok = QInputDialog.getText(self, T("메모 수정"), T("메모 (부서, 연락처 등):"), QLineEdit.Normal, u.note)
                a.set_name(self.me, uid, name, note if ok else None)
            elif key == "delete":
                if QMessageBox.warning(self, T("삭제"), T("'{u}' 계정을 삭제할까요?\n되돌릴 수 없습니다.", u=u.username),
                                       QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                a.delete(self.me, uid)
                uid = None
        except AuthError as ex:
            QMessageBox.warning(self, T("회원 관리"), T(str(ex)))
        self.refresh(uid)

    def add_member(self):
        d = AddMemberDialog(self)
        while d.exec() == QDialog.Accepted:
            try:
                u = self.accounts.create(d.user.text(), d.pw.text(), d.name.text(), role=d.role.currentData(),
                                         status="active")
            except AuthError as ex:
                QMessageBox.warning(self, T("회원 추가"), T(str(ex)))
                continue
            QGuiApplication.clipboard().setText(d.pw.text())
            QMessageBox.information(self, T("회원 추가"), T("'{u}' 계정을 만들었습니다.\n"
                                    "비밀번호: {pw}\n(클립보드에 복사됨)", u=u.username, pw=d.pw.text()))
            self.refresh(u.id)
            break
