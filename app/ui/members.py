"""회원 관리 탭 (관리자 전용)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import theme
from ..auth import ROLE_LABEL, STATUS_LABEL, Accounts, AuthError, User, generate_temp_password

from ..products import APPS

BASE_COLS = ["아이디", "이름", "권한", "상태"]
TAIL_COLS = ["부서", "휴대폰", "생년월일", "가입일", "마지막 로그인", "메모"]   # 부서·연락처는 관리자만 봄
APP_COL0 = len(BASE_COLS)          # 앱별 사용 권한 칸 시작 위치
COLS = BASE_COLS + [p.name for p in APPS] + TAIL_COLS


class AddMemberDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("회원 추가")
        f = QFormLayout(self)
        self.user, self.name, self.pw = QLineEdit(), QLineEdit(), QLineEdit(generate_temp_password())
        self.role = QComboBox()
        self.role.addItem("회원", "member")
        self.role.addItem("관리자", "admin")
        f.addRow("아이디", self.user)
        f.addRow("이름", self.name)
        f.addRow("비밀번호", self.pw)
        f.addRow("권한", self.role)
        f.addRow(QLabel("추가한 계정은 바로 사용할 수 있습니다 (승인 필요 없음)."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("추가")
        bb.button(QDialogButtonBox.Ok).setProperty("primary", True)
        bb.button(QDialogButtonBox.Cancel).setText("취소")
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
        self.title = QLabel("회원 관리")
        self.title.setFont(theme.brand_font(26))
        lay.addWidget(self.title)
        self.sub = QLabel("가입 신청 승인, 앱별 사용 권한, 정지, 권한 변경, 비밀번호 초기화를 할 수 있습니다. "
                          "앱 이름 칸을 체크하면 그 회원이 해당 앱을 쓸 수 있습니다. 이 탭은 관리자만 볼 수 있습니다.")
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btns = {}
        for key, text in [("approve", "승인"), ("suspend", "정지"), ("resume", "정지 해제"),
                          ("make_admin", "관리자 지정"), ("make_member", "관리자 해제"),
                          ("reset_pw", "비밀번호 초기화"), ("edit", "이름/메모 수정"), ("delete", "삭제")]:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, k=key: self.act(k))
            if key == "approve":
                b.setProperty("primary", True)
            if key == "delete":
                b.setProperty("danger", True)
            bar.addWidget(b)
            self.btns[key] = b
        bar.addStretch(1)
        add = QPushButton("+ 회원 추가")
        add.clicked.connect(self.add_member)
        bar.addWidget(add)
        lay.addLayout(bar)

        self.summary = QLabel()
        lay.addWidget(self.summary)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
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
        lay.addWidget(self.table, 1)
        note = QLabel(("※ 계정은 온라인 회원 서버에 저장되며 Readystart Hub 와 모든 앱이 함께 씁니다. "
                       if getattr(accounts, "online", False) else "※ 계정은 이 PC 의 데이터 파일에 저장됩니다. ") +
                      "비밀번호는 암호화되어 저장되며, 관리자도 원래 비밀번호는 볼 수 없습니다 (초기화만 가능).")
        note.setWordWrap(True)
        self.note = note
        lay.addWidget(note)
        self.apply_theme()
        self.refresh()

    def apply_theme(self):
        self.sub.setStyleSheet(f"color:{theme.t('mut')};")
        self.note.setStyleSheet(f"color:{theme.t('mut')}; font-size:8.5pt;")
        self.summary.setStyleSheet(f"color:{theme.t('mut')};")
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
            self.summary.setText(f"회원 목록을 불러오지 못했습니다: {ex}")
            return
        try:
            grants = self.accounts.grants()
        except AuthError:
            grants = None
        self._grants = grants
        self._users = {u.id: u for u in users}
        self._filling = True
        self.table.setRowCount(len(users))
        for c in self._app_cols():
            self.table.setColumnHidden(c, grants is None)   # 앱 권한 기능이 없으면 숨김
        status_col = {"pending": theme.t("acc"), "active": theme.t("ok"), "suspended": theme.t("neg")}
        for r, u in enumerate(users):
            vals = [u.username + ("  (나)" if u.id == self.me.id else ""), u.name, ROLE_LABEL.get(u.role, u.role),
                    STATUS_LABEL.get(u.status, u.status)] + [""] * len(APPS) + \
                   [u.dept, u.phone, u.birth, (u.created_at or "")[:16], (u.last_login or "-")[:16], u.note]
            for c, v in enumerate(vals):
                if c in self._app_cols():
                    self.table.setItem(r, c, self._grant_item(u, APPS[c - APP_COL0].id, grants))
                    continue
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, u.id)
                if c == 3:
                    it.setForeground(QColor(status_col.get(u.status, theme.t("ink"))))
                    f = it.font(); f.setBold(True); it.setFont(f)
                if c == 2 and u.role == "admin":
                    it.setForeground(QColor(theme.t("brand")))
                self.table.setItem(r, c, it)
            if u.id == cur:
                self.table.selectRow(r)
        self._filling = False
        n_p = sum(u.status == "pending" for u in users)
        self.summary.setText(f"전체 {len(users)}명  ·  관리자 {sum(u.role == 'admin' for u in users)}명  ·  "
                             f"승인 대기 {n_p}명  ·  정지 {sum(u.status == 'suspended' for u in users)}명")
        self.pending_changed.emit(n_p)
        self.update_buttons()

    # 앱별 사용 권한 ---------------------------------------------------------
    @staticmethod
    def _app_cols():
        return range(APP_COL0, APP_COL0 + len(APPS))

    def _grant_item(self, u, app_id, grants):
        it = QTableWidgetItem()
        it.setData(Qt.UserRole, u.id)
        it.setData(Qt.UserRole + 1, app_id)
        if u.role == "admin":            # 관리자는 모든 앱 사용
            it.setText("모든 앱")
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setForeground(QColor(theme.t("sub")))
            it.setToolTip("관리자는 모든 앱을 사용할 수 있습니다.")
            return it
        on = bool(grants and app_id in grants.get(u.id, set()))
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        it.setText("허용" if on else "")
        it.setToolTip("체크하면 이 회원이 앱을 사용할 수 있습니다.")
        return it

    def _on_item_changed(self, it):
        if self._filling or it.column() not in self._app_cols():
            return
        uid, app_id = it.data(Qt.UserRole), it.data(Qt.UserRole + 1)
        on = it.checkState() == Qt.Checked
        try:
            self.accounts.set_app_grant(self.me, uid, app_id, on)
        except AuthError as ex:
            QMessageBox.warning(self, "앱 사용 권한", str(ex))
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
                if QMessageBox.question(self, "정지", f"'{u.username}' 계정을 정지할까요?\n정지된 계정은 로그인할 수 없습니다.") != QMessageBox.Yes:
                    return
                a.set_status(self.me, uid, "suspended")
            elif key == "resume":
                a.set_status(self.me, uid, "active")
            elif key == "make_admin":
                if QMessageBox.question(self, "관리자 지정", f"'{u.username}' 에게 관리자 권한을 줄까요?\n"
                                        "관리자는 회원 관리 탭을 사용할 수 있습니다.") != QMessageBox.Yes:
                    return
                a.set_role(self.me, uid, "admin")
            elif key == "make_member":
                a.set_role(self.me, uid, "member")
            elif key == "reset_pw":
                pw, ok = QInputDialog.getText(self, "비밀번호 초기화",
                                              f"'{u.username}' 의 새 비밀번호 (6자 이상):", QLineEdit.Normal,
                                              generate_temp_password())
                if not ok:
                    return
                a.reset_password(self.me, uid, pw)
                QGuiApplication.clipboard().setText(pw)
                QMessageBox.information(self, "비밀번호 초기화",
                                        f"'{u.username}' 의 비밀번호를 바꿨습니다.\n새 비밀번호: {pw}\n(클립보드에 복사됨)")
            elif key == "edit":
                name, ok = QInputDialog.getText(self, "이름 수정", f"'{u.username}' 의 이름:", QLineEdit.Normal, u.name)
                if not ok:
                    return
                note, ok = QInputDialog.getText(self, "메모 수정", "메모 (부서, 연락처 등):", QLineEdit.Normal, u.note)
                a.set_name(self.me, uid, name, note if ok else None)
            elif key == "delete":
                if QMessageBox.warning(self, "삭제", f"'{u.username}' 계정을 삭제할까요?\n되돌릴 수 없습니다.",
                                       QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                a.delete(self.me, uid)
                uid = None
        except AuthError as ex:
            QMessageBox.warning(self, "회원 관리", str(ex))
        self.refresh(uid)

    def add_member(self):
        d = AddMemberDialog(self)
        while d.exec() == QDialog.Accepted:
            try:
                u = self.accounts.create(d.user.text(), d.pw.text(), d.name.text(), role=d.role.currentData(),
                                         status="active")
            except AuthError as ex:
                QMessageBox.warning(self, "회원 추가", str(ex))
                continue
            QGuiApplication.clipboard().setText(d.pw.text())
            QMessageBox.information(self, "회원 추가", f"'{u.username}' 계정을 만들었습니다.\n"
                                    f"비밀번호: {d.pw.text()}\n(클립보드에 복사됨)")
            self.refresh(u.id)
            break
