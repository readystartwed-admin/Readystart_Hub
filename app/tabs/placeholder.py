"""아직 만들지 않은 화면: Adobe 의 '빈 화면(empty state)' 구성 (큰 아이콘, 제목, 설명, 예정 기능)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import theme
from ..ui import icons


class PlaceholderTab(QWidget):
    def __init__(self, title: str, plan: list[str], icon_name="doc", parent=None):
        super().__init__(parent)
        self.title_text, self.plan, self.icon_name = title, plan, icon_name
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 32, 40, 32)
        self.head = QLabel(title)
        self.head.setFont(theme.brand_font(24))
        lay.addWidget(self.head)
        lay.addStretch(1)
        box = QVBoxLayout()
        box.setAlignment(Qt.AlignHCenter)
        box.setSpacing(10)
        self.ic = QLabel()
        self.ic.setAlignment(Qt.AlignCenter)
        box.addWidget(self.ic, 0, Qt.AlignHCenter)
        self.big = QLabel(f"{title} 화면을 준비하고 있습니다")
        self.big.setFont(theme.brand_font(18))
        self.big.setAlignment(Qt.AlignCenter)
        box.addWidget(self.big)
        self.desc = QLabel("다음 업데이트에서 아래 기능이 추가될 예정입니다.\nReadystart Hub 에서 업데이트 알림을 받을 수 있습니다.")
        self.desc.setAlignment(Qt.AlignCenter)
        box.addWidget(self.desc)
        box.addSpacing(10)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addStretch(1)
        self.chips = []
        for p in plan:
            c = QLabel(p, objectName="chip")
            chips.addWidget(c)
            self.chips.append(c)
        chips.addStretch(1)
        box.addLayout(chips)
        lay.addLayout(box)
        lay.addStretch(2)
        if not plan:   # 내용 없는 빈 화면 (제목만)
            for w in (self.ic, self.big, self.desc):
                w.hide()
        self.apply_theme()

    def apply_theme(self):
        k = theme.tokens
        self.ic.setPixmap(icons.pixmap(self.icon_name, k["sub"], 64))
        self.desc.setStyleSheet(f"color:{k['mut']};")
        for c in self.chips:
            c.setStyleSheet(f"QLabel#chip{{background:{k['raised']};color:{k['ink']};border:1px solid {k['line']};"
                            f"border-radius:13px;padding:5px 12px;}}")
