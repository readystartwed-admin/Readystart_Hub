"""'Readystart Hub 정보' 창 (Creative Cloud 정보 창 구성).

둥근 카드 한 장: 위에 큰 앱 아이콘 · 이름 · 버전 / 가운데 구성 요소별 버전 목록(스크롤) /
아래 저작권 문구 / 오른쪽 아래 Readystart 표시. 창 밖을 누르거나 Esc 를 누르면 닫힌다.
"""
from __future__ import annotations

import platform
import sys

from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from app import theme
from app.products import APPS, HUB
from app.ui.brand import asset
from app.ui.spectrum import AppTile

from .version import CHANGELOG, VERSION
from .widgets import pal
from .dashlang import T


class AboutPanel(QWidget):
    W, H = 580, 500

    def __init__(self, win):
        super().__init__(win, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedSize(self.W, self.H)
        k = pal()
        self.k = k
        v = QVBoxLayout(self)
        v.setContentsMargins(34, 30, 34, 26)
        v.setSpacing(0)

        # 머리글: 큰 아이콘 + 이름 + 버전
        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(AppTile(HUB, 60))
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addStretch(1)
        name = QLabel("Readystart Hub")
        f = QFont(theme.BRAND_FONT)
        f.setPixelSize(24)
        f.setBold(True)
        name.setFont(f)
        name.setStyleSheet(f"color:{k['ink']};background:transparent;")
        col.addWidget(name)
        date = next((d for ver, d, _ in CHANGELOG if ver == VERSION), "")
        ver = QLabel(T("버전 <b>{v}</b>", v=VERSION) + (f"  ·  {date}" if date else ""))
        ver.setStyleSheet(f"color:{k['sub']};background:transparent;font-size:9.5pt;")
        col.addWidget(ver)
        col.addStretch(1)
        head.addLayout(col, 1)
        v.addLayout(head)
        v.addSpacing(18)
        v.addWidget(self._line())

        # 구성 요소별 버전 (스크롤)
        rows = QWidget()
        rows.setStyleSheet("background:transparent;")
        rl = QVBoxLayout(rows)
        rl.setContentsMargins(0, 10, 12, 10)
        rl.setSpacing(12)
        model = getattr(win, "model", None)
        items = [(T("홈 · 앱 · 업데이트 관리"), VERSION), (T("설치 · 업데이트 관리자"), VERSION)]
        for p in APPS:
            inst = model.installed.get(p.id) if model else None
            items.append((p.name, inst["version"] if inst and inst.get("version") else T("설치되지 않음")))
        items += [(T("계정 · 로그인 (온라인 회원)"), VERSION),
                  ("Python", platform.python_version()),
                  ("Qt for Python (PySide6)", PYSIDE_VERSION),
                  _os_row()]
        for label, value in items:
            r = QLabel(f"{label}&nbsp;&nbsp;<span style='color:{k['sub']}'>{value}</span>")
            r.setStyleSheet(f"color:{k['ink']};background:transparent;font-size:10pt;")
            rl.addWidget(r)
        rl.addStretch(1)
        sc = QScrollArea()
        sc.setWidget(rows)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}")
        v.addWidget(sc, 1)
        v.addWidget(self._line())
        v.addSpacing(14)

        cp = QLabel("© 2026 Readystart. All rights reserved.<br>" +
                    T("Readystart Hub 와 Readystart 앱, 그림과 로고의 저작권은 Readystart 에 있습니다."))
        cp.setWordWrap(True)
        cp.setStyleSheet(f"color:{k['ink']};background:transparent;font-size:9pt;")
        v.addWidget(cp)
        v.addStretch(0)
        v.addSpacing(18)

        # 오른쪽 아래 Readystart 표시 (Hub 아이콘 + 글자)
        brand = QHBoxLayout()
        brand.addStretch(1)
        ic = QLabel()
        pm = QPixmap(asset("hub.png"))
        if not pm.isNull():
            ic.setPixmap(pm.scaled(22, 22, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        ic.setStyleSheet("background:transparent;")
        brand.addWidget(ic)
        brand.addSpacing(6)
        word = QLabel("Readystart")
        f2 = QFont(theme.BRAND_FONT)
        f2.setPixelSize(19)
        f2.setWeight(QFont.ExtraBold)
        word.setFont(f2)
        word.setStyleSheet(f"color:{k['ink']};background:transparent;")
        brand.addWidget(word)
        v.addLayout(brand)

    def _line(self):
        w = QWidget()
        w.setFixedHeight(1)
        w.setStyleSheet(f"background:{self.k['line']};")
        return w

    def open(self):
        par = self.parentWidget()
        c = par.mapToGlobal(par.rect().center())
        self.move(c.x() - self.W // 2, c.y() - self.H // 2)
        self.show()
        self.setFocus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 22, 22)
        p.fillPath(path, QColor(self.k["card"]))
        p.setPen(QColor(self.k["line"]))
        p.drawPath(path)


def _os_row() -> tuple[str, str]:
    if sys.platform.startswith("win"):
        return "Windows", platform.release()
    if sys.platform == "darwin":
        return "macOS", f"{platform.mac_ver()[0]} ({platform.machine()})"
    return platform.system(), platform.release()
