"""아직 만들지 않은 탭의 자리 표시."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class PlaceholderTab(QWidget):
    def __init__(self, title: str, plan: list[str], parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        items = "".join(f"<li>{p}</li>" for p in plan)
        lbl = QLabel(f"<h2>{title}</h2><p style='color:#666'>다음 단계에서 만들 예정입니다.</p><ul>{items}</ul>")
        lbl.setTextFormat(Qt.RichText)
        lay.addWidget(lbl)
