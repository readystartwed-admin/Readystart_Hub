"""Creative Cloud 처럼 생긴 확인 창 (둥근 카드, 큰 제목 + 구분선, 안내 · 항목 목록, 오른쪽 아래 둥근 버튼)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import style
from .widgets import pal, pill
from .dashlang import T


class ConfirmCard(QDialog):
    """제목 · 안내 · 항목 목록 · '취소' / 확인 버튼. exec() 가 Accepted 면 확인."""

    def __init__(self, parent, title: str, body: str, items: list[str], ok_text=None, width=480):
        ok_text = ok_text or T("계속")
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(width)
        self.setStyleSheet(style.sheet())
        k = self.k = pal()
        v = QVBoxLayout(self)
        v.setContentsMargins(40, 34, 40, 30)
        v.setSpacing(0)
        t = QLabel(title)
        t.setStyleSheet(f"color:{k['ink']};background:transparent;font-size:17pt;font-weight:bold;")
        v.addWidget(t)
        v.addSpacing(12)
        line = QWidget()
        line.setFixedHeight(2)
        line.setStyleSheet(f"background:{k['line']};")
        v.addWidget(line)
        v.addSpacing(18)
        b = QLabel(body)
        b.setWordWrap(True)
        b.setStyleSheet(f"color:{k['ink']};background:transparent;font-size:10.5pt;")
        v.addWidget(b)
        if items:
            v.addSpacing(14)
            lst = QLabel("".join(f"<li style='margin-bottom:6px'>{i}</li>" for i in items))
            lst.setTextFormat(Qt.RichText)
            lst.setText(f"<ul style='margin:0 0 0 -22px'>{lst.text()}</ul>")
            lst.setWordWrap(True)
            lst.setStyleSheet(f"color:{k['ink']};background:transparent;font-size:10pt;")
            v.addWidget(lst)
        v.addSpacing(30)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addStretch(1)
        no = pill(T("취소"), "outline", small=False)
        no.clicked.connect(self.reject)
        ok = pill(ok_text, "outline", small=False)
        ok.clicked.connect(self.accept)
        ok.setDefault(True)
        row.addWidget(no)
        row.addWidget(ok)
        v.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        par = self.parentWidget()
        if par:
            self.adjustSize()
            c = par.mapToGlobal(par.rect().center())
            self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.fillPath(path, QColor(self.k["card"]))
        p.setPen(QColor(self.k["line"]))
        p.drawPath(path)


def confirm_logout(parent, apps: list[str]) -> bool:
    names = ", ".join(apps) if apps else "Nexus, VectorFlow"
    dlg = ConfirmCard(parent, T("로그아웃"),
                      T("다시 로그인하기 전까지 다음 항목 또는 기능이 비활성화된다는 점을 참고하십시오."),
                      [T("설치된 모든 Readystart 앱 ({names})", names=names),
                       T("한 번 로그인으로 모든 앱을 쓰는 자동 로그인"),
                       T("앱 설치 · 업데이트 및 업데이트 알림")])
    return dlg.exec() == QDialog.Accepted
