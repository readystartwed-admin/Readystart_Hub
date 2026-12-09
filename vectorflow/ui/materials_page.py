"""재질 물성표 탭과 재질 고르기 패널.

재질 이름만 고르면 물성(강도 · 경도 · 연신율 · 열 물성 …)이 자동으로 따라온다.
사용자 재질을 추가 · 수정할 수 있다 (기본 재질은 바꿀 수 없고, 복사해서 고친다).
"""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView,
                               QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .. import materials as M
from .widgets import heading, note, number


def fmt(v):
    if v is None or v == "":
        return "—"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


class PropertyTable(QTableWidget):
    """한 재질의 물성 (이름 · 값 · 쉬운 설명)"""

    def __init__(self, parent=None):
        super().__init__(0, 3, parent)
        self.setHorizontalHeaderLabels(["물성", "값", "뜻"])
        self.verticalHeader().hide()
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionMode(QTableWidget.NoSelection)
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.setWordWrap(True)

    def show_material(self, m: dict | None):
        self.setRowCount(0)
        if not m:
            return
        for key, name, unit, desc in M.FIELDS:
            r = self.rowCount()
            self.insertRow(r)
            self.setItem(r, 0, QTableWidgetItem(name))
            v = m.get(key)
            txt = fmt(v) + (f" {unit}" if unit and v not in (None, "") else "")
            if key == "yield" and not v and m.get("brittle"):
                txt = "없음 (취성)"
            self.setItem(r, 1, QTableWidgetItem(txt))
            self.setItem(r, 2, QTableWidgetItem(desc))
        self.resizeRowsToContents()


class MaterialPicker(QWidget):
    """작업 영역 오른쪽 패널: 분류 → 재질 고르기 → 물성 자동 표시"""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.cat = QComboBox()
        self.cat.addItem("모든 분류")
        self.cat.addItems(M.categories() + (["사용자 재질"] if any(not m["builtin"] for m in M.materials()) else []))
        self.search = QLineEdit()
        self.search.setPlaceholderText("재질 이름 검색 (예: 304, 6061, SS)")
        self.combo = QComboBox()
        self.combo.setMaxVisibleItems(20)
        self.table = PropertyTable()
        self.use = note("")
        row = QHBoxLayout()
        row.addWidget(self.cat)
        row.addWidget(self.search, 1)
        v.addLayout(row)
        v.addWidget(self.combo)
        v.addWidget(self.use)
        v.addWidget(self.table, 1)
        self.cat.currentIndexChanged.connect(self._fill)
        self.search.textChanged.connect(self._fill)
        self.combo.currentIndexChanged.connect(self._changed)
        self._quiet = False
        self._fill()

    def _fill(self):
        cur = self.current()
        cat = self.cat.currentText()
        q = self.search.text().strip().lower()
        self._quiet = True
        self.combo.clear()
        self.combo.addItem("— 재질을 고르세요 —", None)
        for m in M.materials():
            if cat == "사용자 재질" and m["builtin"]:
                continue
            if cat not in ("모든 분류", "사용자 재질") and m["category"] != cat:
                continue
            if q and q not in (m["name"] + m["id"] + m.get("standard", "")).lower():
                continue
            self.combo.addItem(f"{m['name']}   ·  {m['category']}", m["id"])
        self._quiet = False
        self.set_current(cur, emit=False)

    def current(self) -> str | None:
        return self.combo.currentData()

    def set_current(self, mid: str | None, emit=False):
        self._quiet = not emit
        i = self.combo.findData(mid) if mid else 0
        self.combo.setCurrentIndex(max(i, 0))
        self._quiet = False
        self._show(mid if i > 0 else None)

    def _show(self, mid):
        m = M.get(mid) if mid else None
        self.table.show_material(m)
        if m:
            extra = f"  ·  {m['standard']}" if m.get("standard") else ""
            self.use.setText(f"주 용도: {m.get('use', '')}{extra}" + (f"\n※ {m['note']}" if m.get("note") else ""))
        else:
            self.use.setText("재질을 고르면 강도 · 경도 · 연신율 · 열 물성이 아래에 자동으로 채워져요.")

    def _changed(self):
        mid = self.current()
        self._show(mid)
        if not self._quiet and mid:
            self.picked.emit(mid)


class MaterialEditor(QDialog):
    """사용자 재질 추가 · 수정"""

    def __init__(self, base: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("재질 추가 · 수정")
        self.setMinimumWidth(460)
        base = dict(base or {})
        f = QFormLayout(self)
        self.name = QLineEdit(base.get("name", "") + (" (복사)" if base.get("builtin") else ""))
        self.cat = QComboBox()
        self.cat.setEditable(True)
        self.cat.addItems(M.categories())
        self.cat.setCurrentText(base.get("category", "사용자"))
        self.std = QLineEdit(base.get("standard", ""))
        f.addRow("이름", self.name)
        f.addRow("분류", self.cat)
        f.addRow("규격", self.std)
        self.fields = {}
        for key, name, unit, desc in M.FIELDS:
            if key == "hardness":
                w = QLineEdit(str(base.get(key, "") or ""))
            else:
                w = number(float(base.get(key) or 0), 0, 1e7, 4, unit)
            w.setToolTip(desc)
            self.fields[key] = w
            f.addRow(name, w)
        self.brittle = QComboBox()
        self.brittle.addItems(["연성 (늘어나다 끊어짐: 강 · 알루미늄 등)", "취성 (갑자기 깨짐: 주철 · 세라믹 등)"])
        self.brittle.setCurrentIndex(1 if base.get("brittle") else 0)
        f.addRow("파손 형태", self.brittle)
        self.base_id = None if base.get("builtin") else base.get("id")
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _save(self):
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, "재질", "이름을 입력하세요.")
            return
        vals = {k: (w.text().strip() if isinstance(w, QLineEdit) else w.value()) for k, w in self.fields.items()}
        if vals["E"] <= 0 or not (0 < vals["nu"] < 0.5) or vals["density"] <= 0:
            QMessageBox.warning(self, "재질", "탄성계수 · 밀도는 0 보다 크고, 포아송비는 0 ~ 0.5 사이여야 해요.")
            return
        mid = self.base_id or "user_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:24] or "user_mat"
        mat = dict(id=mid, name=name, category=self.cat.currentText() or "사용자", standard=self.std.text().strip(),
                   brittle=self.brittle.currentIndex() == 1, use="사용자 재질", **vals)
        if mat["yield"] == 0:
            mat["yield"] = None
        M.save_user(mat)
        self.accept()


class MaterialsPage(QWidget):
    """'재질 물성표' 탭: 전체 재질 표 + 선택한 재질 자세히 + 사용자 재질 관리"""
    changed = Signal()

    COLS = [("name", "재질"), ("category", "분류"), ("E", "탄성계수 GPa"), ("yield", "항복 MPa"), ("tensile", "인장 MPa"),
            ("elongation", "연신율 %"), ("hardness", "경도"), ("density", "밀도 g/cm³"), ("k", "열전도 W/mK"),
            ("alpha", "열팽창 10⁻⁶/K")]

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        top = QHBoxLayout()
        top.addWidget(heading("재질 물성표", 20))
        top.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("검색")
        self.search.setMaximumWidth(240)
        self.search.textChanged.connect(self.reload)
        top.addWidget(self.search)
        for text, fn, primary in [("새 재질", self._new, True), ("복사해서 수정", self._copy, False), ("삭제", self._delete, False)]:
            b = QPushButton(text)
            if primary:
                b.setProperty("primary", True)
            b.clicked.connect(fn)
            top.addWidget(b)
        v.addLayout(top)
        v.addWidget(note(M.library()["note"]))
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels([c[1] for c in self.COLS])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._sel)
        self.table.doubleClicked.connect(lambda *_: self._copy())
        v.addWidget(self.table, 3)
        self.detail_title = heading("", 15)
        v.addWidget(self.detail_title)
        self.detail = PropertyTable()
        v.addWidget(self.detail, 2)
        self.reload()

    def reload(self):
        q = self.search.text().strip().lower()
        self.table.setRowCount(0)
        for m in M.materials():
            if q and q not in (m["name"] + m["category"] + m.get("standard", "")).lower():
                continue
            r = self.table.rowCount()
            self.table.insertRow(r)
            for c, (key, _) in enumerate(self.COLS):
                v = m.get(key)
                it = QTableWidgetItem()
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    it.setData(Qt.DisplayRole, float(v))
                else:
                    it.setText(fmt(v) + ("  (사용자)" if key == "name" and not m["builtin"] else ""))
                it.setData(Qt.UserRole, m["id"])
                self.table.setItem(r, c, it)

    def _cur(self):
        items = self.table.selectedItems()
        return M.get(items[0].data(Qt.UserRole)) if items else None

    def _sel(self):
        m = self._cur()
        self.detail_title.setText(m["name"] if m else "")
        self.detail.show_material(m)

    def _new(self):
        if MaterialEditor(None, self).exec():
            self.reload()
            self.changed.emit()

    def _copy(self):
        m = self._cur()
        if not m:
            QMessageBox.information(self, "재질", "표에서 재질을 먼저 고르세요.")
            return
        if MaterialEditor(m, self).exec():
            self.reload()
            self.changed.emit()

    def _delete(self):
        m = self._cur()
        if not m:
            return
        if m["builtin"]:
            QMessageBox.information(self, "재질", "기본 재질은 지울 수 없어요. 사용자 재질만 지울 수 있습니다.")
            return
        if QMessageBox.question(self, "재질", f"'{m['name']}' 을(를) 지울까요?") == QMessageBox.Yes:
            M.delete_user(m["id"])
            self.reload()
            self.changed.emit()
