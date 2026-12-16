"""계정 패널: 오른쪽 위 사용자 원을 누르면 열리는 창 (Creative Cloud / Photoshop 계정 메뉴 구성).

맨 위: 큰 사용자 원 + 이름 + 아이디 + 링크
그다음: 구역 제목(작은 대문자) + 줄 / 카드
맨 아래: 로그아웃(빨간 글자)
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QVBoxLayout, QWidget)

from .. import theme
from . import icons
from .spectrum import Avatar, avatar_path
from hub.dashlang import T


class PasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("비밀번호 변경"))
        f = QFormLayout(self)
        self.old, self.new, self.new2 = QLineEdit(), QLineEdit(), QLineEdit()
        for e in (self.old, self.new, self.new2):
            e.setEchoMode(QLineEdit.Password)
        f.addRow(T("현재 비밀번호"), self.old)
        f.addRow(T("새 비밀번호"), self.new)
        f.addRow(T("새 비밀번호 확인"), self.new2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T("변경"))
        bb.button(QDialogButtonBox.Cancel).setText(T("취소"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


def change_password(parent, accounts, user):
    from ..auth import AuthError
    d = PasswordDialog(parent)
    while d.exec() == QDialog.Accepted:
        if d.new.text() != d.new2.text():
            QMessageBox.warning(parent, T("비밀번호 변경"), T("새 비밀번호 확인이 일치하지 않습니다."))
            continue
        try:
            accounts.change_own_password(user, d.old.text(), d.new.text())
        except AuthError as ex:
            QMessageBox.warning(parent, T("비밀번호 변경"), T(str(ex)))
            continue
        QMessageBox.information(parent, T("비밀번호 변경"), T("비밀번호 변경이 완료되었습니다."))
        break


class _Row(QFrame):
    """누를 수 있는 한 줄 (마우스를 올리면 배경이 밝아짐)."""
    clicked = Signal()

    def __init__(self, text: str, arrow=False, danger=False, sub: str = ""):
        super().__init__(objectName="arow")
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(20, 8, 16, 8)
        h.setSpacing(8)
        lab = QLabel(text, objectName="adanger" if danger else "atext")
        h.addWidget(lab, 1)
        if sub:
            h.addWidget(QLabel(sub, objectName="asub"))
        if arrow:
            a = QLabel(objectName="aicon")
            a.setPixmap(icons.pixmap("chevron_r", theme.t("ink"), 14))
            h.addWidget(a)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


class _Link(QLabel):
    clicked = Signal()

    def __init__(self, text: str, name="alink"):
        super().__init__(text, objectName=name)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class AccountPanel(QWidget):
    """사용자 원 아래로 떨어지는 계정 창."""

    def __init__(self, user, parent=None, width=330, on_photo: Callable | None = None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(width)
        self.user = user
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(1, 1, 1, 10)
        self.v.setSpacing(0)
        # 머리글: 큰 사용자 원 + 이름 + 아이디 (+ 링크)
        head = QWidget()
        hh = QHBoxLayout(head)
        hh.setContentsMargins(20, 20, 20, 16)
        hh.setSpacing(16)
        av = Avatar(user.display or user.username, 64, username=user.username)
        if on_photo is None:
            av.setCursor(Qt.ArrowCursor)
            av.setAttribute(Qt.WA_TransparentForMouseEvents)
        else:                                   # 큰 사용자 원을 누르면 프로필 사진 바꾸기
            av.badge = True
            av.setToolTip(T("프로필 사진 변경"))
            av.clicked.connect(lambda: (self.close(), on_photo()))
        hh.addWidget(av, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addStretch(1)
        name = QLabel(user.display or user.username, objectName="aname")
        col.addWidget(name)
        role = T("관리자") if user.role == "admin" else T("회원")
        col.addWidget(QLabel(f"{user.username} · {role}", objectName="amail"))
        self._head_col = col
        col.addStretch(1)
        hh.addLayout(col, 1)
        self.v.addWidget(head)

    # 만들기 -----------------------------------------------------------------
    def _wrap(self, fn: Callable):
        def go():
            self.close()
            fn()
        return go

    def head_link(self, text: str, fn: Callable):
        lk = _Link(text)
        lk.clicked.connect(self._wrap(fn))
        self._head_col.insertWidget(self._head_col.count() - 1, lk)

    def sep(self, top=6, bottom=6):
        self.v.addSpacing(top)
        line = QFrame(objectName="asep")
        line.setFixedHeight(1)
        self.v.addWidget(line)
        self.v.addSpacing(bottom)

    def section(self, title: str):
        lab = QLabel(title.upper() if title.isascii() else title, objectName="asec")
        lab.setContentsMargins(20, 8, 20, 6)
        self.v.addWidget(lab)

    def row(self, text: str, fn: Callable, arrow=False, danger=False, sub=""):
        r = _Row(text, arrow, danger, sub)
        r.clicked.connect(self._wrap(fn))
        self.v.addWidget(r)
        return r

    def card(self, icon_name: str, title: str, lines: list[tuple[str, Callable | None]], ext: Callable | None = None,
             progress: float | None = None, note: str = ""):
        """둥근 카드: 아이콘 + 제목 (+ 오른쪽 바깥 링크 아이콘) / 밑줄 링크·설명 줄들."""
        outer = QWidget()
        ol = QVBoxLayout(outer)
        ol.setContentsMargins(16, 2, 16, 6)
        c = QFrame(objectName="acard")
        cl = QVBoxLayout(c)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, theme.t("ink"), 18))
        top.addWidget(ic)
        top.addWidget(QLabel(title, objectName="actitle"), 1)
        if ext:
            b = _Link("")
            b.setPixmap(icons.pixmap("external", theme.t("ink"), 16))
            b.setToolTip(T("열기"))
            b.clicked.connect(self._wrap(ext))
            top.addWidget(b)
        cl.addLayout(top)
        for text, fn in lines:
            if fn:
                lk = _Link(text, "aclink")
                lk.clicked.connect(self._wrap(fn))
                cl.addWidget(lk)
            else:
                lab = QLabel(text, objectName="acline")
                lab.setWordWrap(True)
                cl.addWidget(lab)
        if progress is not None:
            from .spectrum import ThinBar
            bar = ThinBar(height=6, color=theme.t("acc"))
            bar.setValue(progress)
            cl.addWidget(bar)
        if note:
            n = QLabel(note, objectName="acnote")
            n.setWordWrap(True)
            cl.addWidget(n)
        ol.addWidget(c)
        self.v.addWidget(outer)

    # 보이기 -----------------------------------------------------------------
    def restyle(self):
        k = theme.tokens
        dark = theme.dark_mode
        bg = "#1b1b1b" if dark else "#ffffff"
        card = "#111111" if dark else "#f5f5f5"
        self._bg, self._border = QColor(bg), QColor(k["line2"])
        self.setStyleSheet(f"""
        QLabel {{ background:transparent; color:{k['ink']}; }}
        QLabel#aname {{ font-size:13pt; font-weight:bold; }}
        QLabel#amail {{ color:{k['mut']}; font-size:9pt; }}
        QLabel#alink, QLabel#aclink {{ color:{k['acc']}; text-decoration:underline; font-size:9pt; }}
        QLabel#aclink {{ color:{k['ink']}; font-weight:bold; }}
        QLabel#asec {{ color:{k['mut']}; font-size:8pt; font-weight:bold; letter-spacing:0.5px; }}
        QLabel#atext {{ font-size:10pt; }}
        QLabel#asub {{ color:{k['sub']}; font-size:9pt; }}
        QLabel#adanger {{ color:{k['neg']}; font-size:10pt; }}
        QLabel#actitle {{ font-size:10.5pt; font-weight:bold; }}
        QLabel#acline {{ color:{k['mut']}; font-size:9pt; }}
        QLabel#acnote {{ color:{k['sub']}; font-size:8.5pt; }}
        QFrame#arow {{ background:transparent; border:none; }}
        QFrame#arow:hover {{ background:{k['hover']}; }}
        QFrame#acard {{ background:{card}; border:1px solid {k['line']}; border-radius:8px; }}
        QFrame#asep {{ background:{k['line']}; border:none; }}
        """)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 10, 10)
        p.fillPath(path, self._bg)
        p.setPen(self._border)
        p.drawPath(path)

    def popup_under(self, anchor: QWidget):
        self.restyle()
        self.adjustSize()
        g = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 6))
        x = g.x() - self.width()
        scr = anchor.screen().availableGeometry() if anchor.screen() else None
        if scr is not None:
            x = max(scr.left() + 4, min(x, scr.right() - self.width() - 4))
        self.move(x, g.y())
        self.show()


def attach(avatar, build: Callable[[], AccountPanel]):
    """사용자 원을 누르면 계정 창을 연다 (열 때마다 새로 만들어 최신 상태 반영)."""
    def open_panel():
        panel = build()
        panel.setAttribute(Qt.WA_DeleteOnClose)
        panel.popup_under(avatar)
    avatar.setMenu(None)
    avatar.setPopupMode(avatar.ToolButtonPopupMode.DelayedPopup)
    avatar.clicked.connect(open_panel)


def edit_photo(parent, user, changed: Callable[[], None]) -> None:
    """프로필 사진 바꾸기: 사진 고르기 / 기본 이미지(이름 첫 글자)로 되돌리기. 사진은 이 PC 에 저장된다."""
    import os
    from PySide6.QtGui import QCursor, QImage
    from PySide6.QtWidgets import QFileDialog, QMenu
    path = avatar_path(user.username)
    m = QMenu(parent)
    a_pick = m.addAction(T("사진 선택…"))
    a_reset = m.addAction(T("기본 이미지로 되돌리기"))
    a_reset.setEnabled(os.path.exists(path))
    act = m.exec(QCursor.pos())
    if act is a_pick:
        fn, _ = QFileDialog.getOpenFileName(parent, T("프로필 사진 선택"), os.path.expanduser("~"),
                                            T("그림 파일") + " (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
        if not fn:
            return
        img = QImage(fn)
        if img.isNull():
            QMessageBox.warning(parent, T("프로필 사진"), T("그림 파일을 열 수 없습니다."))
            return
        side = min(img.width(), img.height())          # 가운데를 정사각형으로 잘라 256px 로
        img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
        img = img.scaled(256, 256, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not img.save(path, "PNG"):
            QMessageBox.warning(parent, T("프로필 사진"), T("사진을 저장하지 못했습니다."))
            return
        changed()
    elif act is a_reset:
        try:
            os.remove(path)
        except OSError:
            pass
        changed()
