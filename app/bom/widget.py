"""BOM 탭 UI."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import (QByteArray, QBuffer, QDate, QEvent, QIODevice, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            QThread, QTimer, Signal)
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QImage, QKeySequence, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QGridLayout, QGraphicsDropShadowEffect, QScrollArea, QTabBar, QTabWidget,
    QDockWidget, QMainWindow, QStackedWidget,
    QAbstractItemView, QApplication, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy, QSplitter, QStyle, QStyledItemDelegate,
    QTableWidget, QTableWidgetItem, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import excel_io
from ..preview import make_preview
from .. import theme
from .store import code_order, code_prefix, pin_t_codes, renumber
from .store import (CALC_KEYS, CATEGORIES, COLUMNS, CURRENCIES, FINISHES, STEPS, TOOLS, TYPES, BomItem, BomStore,
                    compute_levels, convert, fmt_number, subtree_end, to_number, tree_parents)

COL_KEYS = [c[0] for c in COLUMNS]
COL_INDEX = {k: i for i, k in enumerate(COL_KEYS)}
NUMERIC = {c[0] for c in COLUMNS if c[3]}
MULTILINE = {"part_name", "etc", "others", "vendor", "item_type", "code", "mold_code"}
# 목록 선택 칸 (모두 맨 아래에 "직접입력" 항목). material 은 재질 목록(DB)에서 가져옴
CHOICES = {"item_type": TYPES, "step": STEPS, "finish": FINISHES, "category": CATEGORIES, "tool": TOOLS}
DIRECT_INPUT = "직접입력"
COST_CCY_KEY = {"quote_price": "mold_ccy", "unit_price": "currency"}  # 금액 열 → 통화 필드
HIDDEN_BY_DEFAULT: set[str] = set()
ROLE_ID = Qt.UserRole + 1
ROLE_ADD = Qt.UserRole + 2     # 맨 아래 '＋ 부품 추가' 행
ADD_ROW_H = 30
IMG_BOX = QSize(96, 64)          # IMAGE 칸 고정 크기 (모든 사진 같은 크기로 표시)
ROW_MIN_H = IMG_BOX.height() + 8
ROW_EMPTY_H = 34                 # 사진 없는 행 최소 높이
CELL_PAD = 14                    # 칸 안 좌우 여백 합
COL_MIN_W = {"quote_price": 120, "unit_price": 120, "size": 170, "item_no": 56, "step": 52, "item_type": 80,
             "set_price": 90, "set_price_conv": 90, "category": 110, "qty": 48}
CODE_SAMPLE = "MDASS0001TOH"   # CODE 는 12자리 기본
WRAP_SAMPLE = "ABCDEFGHIJKLMNOPQRST"   # 20자가 넘으면 줄바꿈
FILE_COLORS = {"pdf": ("#D93025", "PDF"), "dwg": ("#1A73E8", "DWG"), "dxf": ("#0B8043", "DXF"),
               "png": ("#7E57C2", "IMG"), "jpg": ("#7E57C2", "IMG"), "jpeg": ("#7E57C2", "IMG")}
IMAGE_EXT = {"png", "jpg", "jpeg", "bmp", "gif"}


def file_badge(ext: str) -> tuple[str, str]:
    return FILE_COLORS.get((ext or "").lower(), ("#5F6368", ((ext or "")[:3] or "FILE").upper()))


def draw_badge(p: QPainter, rect: QRect, ext: str):
    color, text = file_badge(ext)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(rect, 4, 4)
    fold = min(rect.width(), rect.height()) // 4
    p.setBrush(QColor(255, 255, 255, 110))
    p.drawPolygon([rect.topRight() + QPoint(-fold, 0), rect.topRight(), rect.topRight() + QPoint(0, fold)])
    p.setPen(Qt.white)
    f = p.font()
    f.setBold(True)
    f.setPointSizeF(max(6.5, rect.height() / 4.2))
    p.setFont(f)
    p.drawText(rect, Qt.AlignCenter, text)
    p.restore()


def badge_rects(r: QRect, n: int) -> list[QRect]:
    """DRAWING 칸 안의 아이콘 위치 (그리기/마우스 올림 공통)"""
    bw, bh, gap = 30, 36, 4
    total = n * bw + (n - 1) * gap
    x = r.center().x() - min(total, r.width() - 6) // 2
    y = r.top() + (r.height() - bh - 14) // 2
    out = []
    for _ in range(n):
        if x + bw > r.right():
            break
        out.append(QRect(x, y, bw, bh))
        x += bw + gap
    return out


def badge_icon(ext: str, size=32) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_badge(p, QRect(2, 2, size - 4, size - 4), ext)
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------------- 두 줄 머리글
# ---------------------------------------------------------------------- 대문자 변환
ELEMENTS = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr
Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re
Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu""".split())
# 소문자로 입력해도 원소 기호로 바꿔 주는 금속 (도금/소재에 자주 쓰는 것)
METALS = {e.lower(): e for e in ["Al", "Cu", "Zn", "Mg", "Be", "Au", "Ag", "Sn", "Ni", "Fe", "Cr", "Ti", "Pb", "Mn",
                                 "Mo", "Co", "Si", "Pd", "Pt", "Rh", "Cd", "Bi", "Sb"]}
UNITS = {"x", "mm", "cm", "m", "um", "t", "g", "kg", "ea"}   # 숫자 뒤에 오는 단위는 그대로 (10mm, 1.0t, 2 x 3)
UPPER_KEYS = {"item_type", "code", "part_name", "material", "finish", "etc", "category", "vendor", "others", "tool",
              "mold_code"}


def smart_upper(text: str, keep=()) -> str:
    """영문 소문자 → 대문자. 원소 기호(Al, Cu, Ni-P …)와 숫자 뒤 단위는 그대로 둔다."""
    if not text or text in keep:
        return text

    def one(m):
        w = m.group(0)
        if len(w) <= 2 and w[0].isupper() and w[1:].islower() and w in ELEMENTS:
            return w                                   # Al, Cu, Sn …
        if not w.isupper() and w.lower() in METALS:
            return METALS[w.lower()]                   # al → Al
        before = text[:m.start()].rstrip()
        after = text[m.end():].lstrip()
        if w in UNITS and (before[-1:].isdigit() or text[m.start() - 1:m.start()] in ("µ", "μ")):
            return w                                   # 10mm, 1.0t, 55µm
        if w == "x" and before[-1:].isalnum() and (after[:1].isdigit() or after[:1] in "ΦØ"):
            return w                                   # 2.0t x 10
        return w.upper()
    return re.sub(r"[A-Za-z]+", one, text)


def make_icon(kind: str, size=22) -> QIcon:
    """BOM 목록용 아이콘 (그림 파일 없이 직접 그림)."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2 * size / 22, 2 * size / 22)    # 22x22 좌표로 그림
    dark = theme.dark_mode
    ink = QColor("#D0D4DA") if dark else QColor("#4A5361")

    def pen(col, w=1.6):
        pe = QPen(QColor(col), w)
        pe.setJoinStyle(Qt.RoundJoin)
        pe.setCapStyle(Qt.RoundCap)
        return pe

    def can(col):
        p.setPen(pen(col))
        p.setBrush(Qt.NoBrush)
        p.drawLine(4, 6, 18, 6)
        p.drawLine(9, 6, 9, 4)
        p.drawLine(9, 4, 13, 4)
        p.drawLine(13, 4, 13, 6)
        path = QPainterPath()
        path.moveTo(5.5, 6)
        path.lineTo(7, 19)
        path.lineTo(15, 19)
        path.lineTo(16.5, 6)
        p.drawPath(path)
        p.drawLine(9.3, 9, 9.6, 16)
        p.drawLine(12.7, 9, 12.4, 16)

    if kind == "new":
        p.setPen(pen(ink))
        path = QPainterPath()
        path.moveTo(5, 2.5)
        path.lineTo(12.5, 2.5)
        path.lineTo(17, 7)
        path.lineTo(17, 19.5)
        path.lineTo(5, 19.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(12.5, 2.5, 12.5, 7)
        p.drawLine(12.5, 7, 17, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1E8E3E"))
        p.drawEllipse(10.5, 11.5, 10, 10)
        p.setPen(pen("#FFFFFF", 1.8))
        p.drawLine(15.5, 14, 15.5, 19)
        p.drawLine(13, 16.5, 18, 16.5)
    elif kind == "excel":   # 엑셀 시트 (녹색 표 + X)
        p.setPen(pen("#1D6F42", 1.4))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(6, 2.5, 14, 17, 1.5, 1.5)
        p.setPen(pen("#1D6F42", 1.0))
        for y in (7, 11, 15):
            p.drawLine(11, y, 19, y)
        p.drawLine(15, 3, 15, 19)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1D6F42"))
        p.drawRoundedRect(1.5, 6.5, 11, 11, 1.5, 1.5)
        p.setPen(pen("#FFFFFF", 1.8))
        p.drawLine(4.5, 9.5, 9.5, 14.5)
        p.drawLine(9.5, 9.5, 4.5, 14.5)
    elif kind == "export":  # 엑셀 시트 + 밖으로 나가는 화살표
        p.setPen(pen("#1D6F42", 1.4))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(2.5, 2.5, 13, 17), 1.5, 1.5)
        p.setPen(pen("#1D6F42", 1.0))
        for y in (7, 11, 15):
            p.drawLine(QPointF(3, y), QPointF(15, y))
        p.drawLine(QPointF(9, 3), QPointF(9, 19))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E37400"))
        p.drawEllipse(QRectF(10.5, 10.5, 11, 11))
        p.setPen(pen("#FFFFFF", 1.7))
        p.drawLine(QPointF(13, 16), QPointF(19, 16))
        p.drawLine(QPointF(16.5, 13.5), QPointF(19, 16))
        p.drawLine(QPointF(16.5, 18.5), QPointF(19, 16))
    elif kind == "copy":    # 겹친 두 장 (뒤 회색, 앞 파랑) + '2'
        p.setPen(pen("#80868B", 1.4))
        p.setBrush(QColor("#E8EAED"))
        p.drawRoundedRect(2.5, 2.5, 11, 13, 1.5, 1.5)
        p.setPen(pen("#1A73E8", 1.5))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(8, 7, 11.5, 13, 1.5, 1.5)
        f = QFont()
        f.setPixelSize(9)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#1A73E8"))
        p.drawText(QRectF(8, 8.5, 11.5, 11), Qt.AlignCenter, "2")
    elif kind == "delete":
        can("#D93025")
    elif kind == "trash":
        can(ink)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1A73E8"))
        p.drawEllipse(12, 11, 10, 10)
        p.setPen(pen("#FFFFFF", 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawArc(14.5, 13.5, 5, 5, 90 * 16, 270 * 16)   # 복구 화살표
        p.drawLine(17, 13.5, 15.6, 12.4)
        p.drawLine(17, 13.5, 15.8, 14.9)
    elif kind in ("lock", "unlock"):
        # 밝은 색 + 진한 테두리: 흰 바탕/파란 선택 바탕 모두에서 잘 보이게
        locked = kind == "lock"
        body = QColor("#FFC107") if locked else QColor("#FFFFFF")
        edge = QColor("#7A4F00") if locked else QColor("#5F6368")
        p.setPen(pen(edge, 2.4))
        p.setBrush(Qt.NoBrush)
        if locked:
            p.drawArc(QRectF(6.5, 2.5, 9, 11), 0, 180 * 16)
            p.drawLine(6.5, 8, 6.5, 10)
            p.drawLine(15.5, 8, 15.5, 10)
        else:
            p.drawArc(QRectF(11, 1.5, 9, 11), 0, 180 * 16)
            p.drawLine(20, 7, 20, 9)
        p.setPen(pen(edge, 1.4))
        p.setBrush(body)
        p.drawRoundedRect(QRectF(3.5, 9.5, 15, 10.5), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(edge)
        p.drawEllipse(QRectF(9.6, 13, 2.8, 2.8))
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


class GroupHeader(QHeaderView):
    """위 줄 = 그룹(MOLD MANUFACTURING, PRICE…), 아래 줄 = 세부 항목. 그룹이 없는 열은 두 줄 병합."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.groups = {i: c[2] for i, c in enumerate(COLUMNS)}
        self.subs = {i: c[1] for i, c in enumerate(COLUMNS)}
        self.setSectionsClickable(True)
        self.setSectionsMovable(False)
        self.setDefaultAlignment(Qt.AlignCenter)

    clicked_ccy = Signal()

    def sizeHint(self):
        s = super().sizeHint()
        s.setHeight(self.fontMetrics().height() * 3 + 16)
        return s

    def mousePressEvent(self, e):
        logical = self.logicalIndexAt(e.position().toPoint())
        if logical >= 0 and COLUMNS[logical][0] == "set_price_conv":
            self.clicked_ccy.emit()
            return
        super().mousePressEvent(e)

    def _span(self, logical):
        g = self.groups[logical]
        cols = [i for i in range(self.count()) if self.groups[i] == g and not self.isSectionHidden(i)]
        return min(cols, key=self.visualIndex), max(cols, key=self.visualIndex)

    def paintSection(self, painter: QPainter, rect: QRect, logical: int):
        painter.save()
        g = self.groups.get(logical)
        half = self.fontMetrics().height() + 8  # 위 줄(그룹) 높이
        bg = theme.c("header_bg")
        line = QPen(theme.c("header_line"))
        text = theme.c("header_text")
        f = painter.font()
        f.setBold(True)
        painter.setFont(f)
        sub = QColor(theme.t("sub"))

        def box(r):        # 오른쪽·아래 가는 선만 (Spectrum 표 머리글)
            painter.setPen(line)
            painter.drawLine(r.topRight(), r.bottomRight())
            painter.drawLine(r.bottomLeft(), r.bottomRight())
        if g is None:
            painter.fillRect(rect, bg)
            box(rect)
            painter.setPen(text)
            painter.drawText(rect.adjusted(2, 0, -2, 0), Qt.AlignCenter | Qt.TextWordWrap, self.subs[logical])
        else:
            first, last = self._span(logical)
            x1 = self.sectionViewportPosition(first)
            x2 = self.sectionViewportPosition(last) + self.sectionSize(last)
            top = QRect(x1, rect.top(), x2 - x1, half)
            painter.setClipRect(QRect(rect.left(), rect.top(), rect.width(), half))
            painter.fillRect(top, bg)
            box(top)
            painter.setPen(sub)
            painter.drawText(top, Qt.AlignCenter, g)
            painter.setClipping(False)
            bot = QRect(rect.left(), rect.top() + half, rect.width(), rect.height() - half)
            painter.fillRect(bot, bg)
            box(bot)
            painter.setPen(text)
            painter.drawText(bot.adjusted(2, 0, -2, 0), Qt.AlignCenter | Qt.TextWordWrap, self.subs[logical])
        painter.restore()


# ---------------------------------------------------------------------- 편집 위젯
class _AutoCloseMixin:
    """편집창 밖으로 포커스가 나가면 자동으로 확정/닫힘 (사용하는 클래스에 done Signal 필요)"""

    def _watch_focus(self):
        self._closing = False
        QApplication.instance().focusChanged.connect(self._focus_changed)

    def _focus_changed(self, old, new):
        if self._closing:
            return
        # 통화 목록(팝업 창)이 열릴 때도 포커스가 바뀌므로, 잠시 뒤 실제 포커스 위치로 판단
        QTimer.singleShot(0, self._check_focus)

    def _owns(self, w) -> bool:
        while w is not None:          # isAncestorOf 는 팝업 창에서 멈추므로 부모를 직접 따라감
            if w is self:
                return True
            w = w.parentWidget()
        return False

    def _check_focus(self):
        if getattr(self, "_closing", True):
            return
        try:
            if QApplication.activePopupWidget() is not None:   # 콤보 목록이 열려 있는 중
                return
            w = QApplication.focusWidget()
            if w is not None and self._owns(w):
                return
            if w is None and not QApplication.activeWindow():   # 다른 프로그램으로 전환
                return
            self._finish()
        except RuntimeError:
            pass

    def _finish(self):
        if not self._closing:
            self._closing = True
            try:
                QApplication.instance().focusChanged.disconnect(self._focus_changed)
            except (RuntimeError, TypeError):
                pass
            self.done.emit()


class ChoiceEditor(QComboBox):
    """목록 선택 + 맨 아래 '직접입력'. 칸을 클릭하면 목록이 바로 열린다."""
    done = Signal()

    def __init__(self, parent=None, items=(), allow_direct=True, tips=None):
        super().__init__(parent)
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")   # 목록이 셀 아래로, 짧게
        self.setMaxVisibleItems(8)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(1)
        self.view().setTextElideMode(Qt.ElideRight)
        self.addItem("")
        self.addItems(list(items))
        for i, t in enumerate(items, start=1):
            self.setItemData(i, (tips or {}).get(t) or (t if len(t) > 30 else None), Qt.ToolTipRole)
        self.allow_direct = allow_direct
        if allow_direct:
            self.addItem(DIRECT_INPUT)
            self.setItemData(self.count() - 1, QColor("#1A73E8"), Qt.ForegroundRole)
        self.tab_filter = None
        self.activated.connect(self._on_activated)

    def showPopup(self):
        # 목록 창 폭을 글자에 맞춰서 ('직접입력' 등이 잘리지 않게), 너무 긴 항목은 최대 640px
        fm = self.view().fontMetrics()
        w = max((fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0) + 40
        self.view().setMinimumWidth(min(max(w, self.width()), 640))
        super().showPopup()

    def set_value(self, raw: str):
        i = self.findText(raw) if raw else 0
        if i < 0 or (raw and raw == DIRECT_INPUT):
            self.insertItem(1, raw)
            i = 1
        self.setCurrentIndex(i)
        QTimer.singleShot(0, self._open)

    def _open(self):
        try:
            if not self.isEditable():
                self.showPopup()
        except RuntimeError:
            pass

    def _on_activated(self, idx):
        if self.itemText(idx) == DIRECT_INPUT:
            self.setEditable(True)
            self.setInsertPolicy(QComboBox.NoInsert)
            self.lineEdit().clear()
            self.lineEdit().setAlignment(Qt.AlignCenter)
            self.lineEdit().setPlaceholderText("직접 입력 후 Enter")
            self.lineEdit().returnPressed.connect(self._direct_done)
            if self.tab_filter is not None:
                self.lineEdit().installEventFilter(self.tab_filter)
            self.lineEdit().setFocus()
        else:
            self._advance = True
            self.done.emit()

    def _direct_done(self):
        self._advance = True
        self.done.emit()

    def value(self) -> str:
        t = self.currentText().strip()
        return "" if t == DIRECT_INPUT else t


class CostEditor(_AutoCloseMixin, QWidget):
    """통화 선택 + 금액 입력. 통화를 바꾸면 환율로 금액을 자동 환산."""
    done = Signal()

    def __init__(self, parent=None, rates=None):
        super().__init__(parent)
        self.rates = rates or {}
        self._prev_ccy = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.ccy = QComboBox()
        self.ccy.addItems([""] + CURRENCIES)
        self.amount = QLineEdit()
        self.amount.setPlaceholderText("금액")
        self.ccy.setStyleSheet("QComboBox { combobox-popup: 0; }")
        self.ccy.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ccy.setMinimumContentsLength(3)
        self.amount.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.ccy)
        lay.addWidget(self.amount, 1)
        self.setAutoFillBackground(True)
        self.setFocusProxy(self.amount)
        self.ccy.currentTextChanged.connect(self._on_ccy)
        self.ccy.activated.connect(lambda *_: (self.amount.setFocus(), self.amount.selectAll()))
        self.amount.returnPressed.connect(self._enter)
        self._watch_focus()

    def _enter(self):
        self._advance = True
        self._finish()

    def tab_inside(self, obj, backward) -> bool:
        """Tab: 통화 → 금액 (금액에서 Tab 은 다음 칸)"""
        if not backward and obj is not self.amount and not self.amount.isAncestorOf(obj):
            self.amount.setFocus()
            self.amount.selectAll()
            return True
        if backward and (obj is self.amount):
            self.ccy.setFocus()
            return True
        return False

    def set_values(self, ccy: str, amount: str):
        self.ccy.blockSignals(True)
        self.ccy.setCurrentText(ccy)
        self.ccy.blockSignals(False)
        self._prev_ccy = ccy
        self.amount.setText(amount)

    def _on_ccy(self, new):
        old, self._prev_ccy = self._prev_ccy, new
        n = to_number(self.amount.text())
        if n is None or not old or not new:
            return
        v = convert(n, old, new, self.rates)
        if v is not None:
            self.amount.setText(f"{v:.4f}".rstrip("0").rstrip("."))


class SizeEditor(_AutoCloseMixin, QWidget):
    """SIZE 입력: (가로) x (세로) x (높이). 편집할 때만 나타나고, 높이에서 Enter 또는 칸을 벗어나면 닫힌다."""
    done = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QToolButton
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        self.fields = []
        phi = QToolButton()
        phi.setText("Φ")
        phi.setToolTip("지름 기호(Φ) 넣기 - 봉재 등")
        phi.setFocusPolicy(Qt.NoFocus)
        phi.clicked.connect(self._insert_phi)
        lay.addWidget(phi)
        for i, ph in enumerate(["가로", "세로", "높이"]):
            e = QLineEdit()
            e.setPlaceholderText(ph)
            e.setAlignment(Qt.AlignCenter)
            e.setMinimumWidth(10)
            e.returnPressed.connect(lambda i=i: self._next(i))
            self.fields.append(e)
            lay.addWidget(e, 1)
            if i < 2:
                lay.addWidget(QLabel("x"))
        self.extra = ""
        self.setAutoFillBackground(True)
        self.setFocusProxy(self.fields[0])
        self._watch_focus()

    def tab_inside(self, obj, backward) -> bool:
        i = self.fields.index(obj) if obj in self.fields else -1
        j = i + (-1 if backward else 1)
        if i >= 0 and 0 <= j < 3:
            self.fields[j].setFocus()
            self.fields[j].selectAll()
            return True
        return False

    def _insert_phi(self):
        e = self.focusWidget() if isinstance(self.focusWidget(), QLineEdit) else self.fields[0]
        e.setFocus()
        e.insert("Φ")

    def _next(self, i):
        if i < 2:
            self.fields[i + 1].setFocus()
            self.fields[i + 1].selectAll()
        else:
            self._advance = True
            self._finish()

    def set_text(self, raw: str):
        import re
        lines = (raw or "").split("\n")
        first, self.extra = lines[0], "\n".join(lines[1:])
        parts = [p.strip() for p in re.split(r"\s*[xX×]\s*", first)] if first.strip() else []
        if len(parts) > 3:
            parts = parts[:2] + [" x ".join(parts[2:])]
        for e, v in zip(self.fields, parts + ["", "", ""]):
            e.setText(v)

    def text(self) -> str:
        vals = [e.text().strip() for e in self.fields]
        while vals and not vals[-1]:
            vals.pop()
        first = " x ".join(vals)
        return first + ("\n" + self.extra if self.extra else "")


class _MultiLineEdit(QPlainTextEdit):
    """Enter=확정, Shift/Ctrl+Enter=줄바꿈"""
    commit = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            if e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
                self.insertPlainText("\n")
            else:
                self._advance = True
                self.commit.emit()
            return
        super().keyPressEvent(e)


class CellDelegate(QStyledItemDelegate):
    def __init__(self, owner: "BomTab"):
        super().__init__(owner.tree)
        self.owner = owner
        self.active_editor = None

    def finish_editing(self):
        """열린 편집기를 확정하고 닫는다."""
        ed = self.active_editor
        self.active_editor = None
        if ed is not None:
            try:
                self.commitData.emit(ed)
                self.closeEditor.emit(ed, QStyledItemDelegate.NoHint)
            except RuntimeError:  # 이미 삭제된 편집기
                pass

    def destroyEditor(self, editor, index):
        if editor is self.active_editor:
            self.active_editor = None
        adv = getattr(editor, "_advance", False)
        adv = -1 if adv == -1 else (1 if adv else 0)
        node = self.owner.tree.itemFromIndex(index)
        iid = node.data(0, ROLE_ID) if node is not None else None
        col = index.column()
        super().destroyEditor(editor, index)
        if adv and iid is not None:   # 입력 완료(Enter/선택/Tab) → 다음 칸
            QTimer.singleShot(0, lambda: self.owner._advance_from(iid, col, adv))

    @staticmethod
    def grid(painter, r: QRect):
        """칸 테두리 (부품끼리 구분)"""
        painter.save()
        painter.setPen(QPen(theme.c("grid"), 1))
        painter.drawLine(r.right(), r.top(), r.right(), r.bottom())
        painter.drawLine(r.left(), r.bottom(), r.right(), r.bottom())
        painter.restore()

    def paint(self, painter, option, index):
        node = self.owner.tree.itemFromIndex(index)
        if node is not None and node.data(0, ROLE_ADD):
            return self._paint_add_row(painter, option)
        key = COL_KEYS[index.column()]
        if key not in ("image", "drawing"):
            super().paint(painter, option, index)
            self.grid(painter, option.rect)
            return
        self._paint_media(painter, option, index, key)
        self.grid(painter, option.rect)

    def _paint_add_row(self, painter, option):
        r = option.rect
        painter.save()
        hover = bool(option.state & QStyle.State_MouseOver)
        btn = QRect(r.left() + 6, r.top() + 4, 150, r.height() - 8)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(theme.t("acc")), 1, Qt.DashLine))
        painter.setBrush(QColor(26, 115, 232, 40 if hover else 14))
        painter.drawRoundedRect(btn, 4, 4)
        painter.setPen(QColor(theme.t("acc")))
        f = painter.font()
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(btn, Qt.AlignCenter, "＋  부품 추가")
        painter.restore()

    def _paint_media(self, painter, option, index, key):
        self.initStyleOption(option, index)
        option.text = ""
        QApplication.style().drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)
        node = self.owner.tree.itemFromIndex(index)
        iid = node.data(0, ROLE_ID) if node else None
        r = option.rect
        painter.save()
        if key == "image":
            pm = self.owner.thumb_cache.get(iid)
            box = QRect(0, 0, IMG_BOX.width(), IMG_BOX.height())
            box.moveCenter(r.center())
            if pm is not None:
                scaled = pm.scaled(IMG_BOX, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                tgt = QRect(0, 0, scaled.width(), scaled.height())
                tgt.moveCenter(box.center())
                painter.drawPixmap(tgt, scaled)
                n = self.owner.image_counts.get(iid, 0)
                if n > 1:
                    painter.setPen(QColor("#555"))
                    painter.drawText(r.adjusted(0, 0, -3, -1), Qt.AlignRight | Qt.AlignBottom, f"+{n - 1}")
            else:
                box = QRect(0, 0, min(IMG_BOX.width(), r.width() - 8), min(IMG_BOX.height(), r.height() - 8))
                box.moveCenter(r.center())
                painter.setPen(QPen(theme.c("placeholder"), 1, Qt.DashLine))
                painter.drawRect(box.adjusted(0, 0, -1, -1))
                painter.setPen(theme.c("placeholder"))
                painter.drawText(box, Qt.AlignCenter, "+ 사진")
        else:
            files = self.owner.files_cache.get(iid, [])
            if not files:
                painter.setPen(theme.c("placeholder"))
                painter.drawText(r, Qt.AlignCenter, "+ 도면")
            else:
                n = len(files)
                rects = badge_rects(r, n)
                for fr, br in zip(files, rects):
                    draw_badge(painter, br, fr["ext"])
                y, bh = rects[0].top(), rects[0].height()
                if len(rects) < n:
                    painter.setPen(QColor("#555"))
                    painter.drawText(QRect(rects[-1].right() + 2, y, 14, bh), Qt.AlignCenter, "…")
                f = painter.font()
                f.setPointSizeF(7)
                painter.setFont(f)
                painter.setPen(QColor("#444"))
                label = files[0]["filename"] if n == 1 else f"{n}개 파일"
                painter.drawText(QRect(r.left() + 2, y + bh + 1, r.width() - 4, 13), Qt.AlignCenter,
                                 painter.fontMetrics().elidedText(label, Qt.ElideMiddle, r.width() - 4))
        painter.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        node = self.owner.tree.itemFromIndex(index)
        if node is not None and node.data(0, ROLE_ADD):
            return QSize(s.width(), ADD_ROW_H)
        # 행 높이: 글자 줄 수에 맞춰 (사진이 있으면 사진 높이 이상)
        key = COL_KEYS[index.column()]
        iid = node.data(0, ROLE_ID) if node is not None else None
        if key == "image":
            return QSize(s.width(), ROW_MIN_H if iid in self.owner.thumb_cache else ROW_EMPTY_H)
        if key == "drawing":
            return QSize(s.width(), 60 if self.owner.files_cache.get(iid) else ROW_EMPTY_H)
        text = index.data(Qt.DisplayRole) or ""
        w = self.owner.tree.columnWidth(index.column()) - CELL_PAD
        if index.column() == self.owner.tree.treePosition():
            w -= self.owner.tree.indentation() * (self.owner._depth(node) + 1)
        fm = QFontMetrics(index.data(Qt.FontRole) or option.font)
        h = fm.boundingRect(QRect(0, 0, max(w, 10), 100000), Qt.TextWordWrap | Qt.AlignCenter, text).height()
        return QSize(s.width(), max(h + 16, ROW_EMPTY_H))

    def createEditor(self, parent, option, index):
        ed = self._create(parent, index)
        self.active_editor = ed
        if ed is not None and hasattr(ed, "done"):
            ed.done.connect(lambda ed=ed: self._commit_close(ed))
        if ed is not None:      # Tab 키 = 다음 칸 (편집창 안쪽 칸에서도)
            self._tab_children = set()
            for ch in ed.findChildren(QWidget):
                ch.installEventFilter(self)
                self._tab_children.add(ch)
            if isinstance(ed, ChoiceEditor):
                ed.tab_filter = self
        return ed

    def eventFilter(self, obj, ev):
        ed = self.active_editor
        if ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Tab, Qt.Key_Backtab) and ed is not None:
            try:
                mine = obj is ed or (isinstance(obj, QWidget) and ed.isAncestorOf(obj))
            except RuntimeError:
                mine = False
            if mine:
                backward = ev.key() == Qt.Key_Backtab or bool(ev.modifiers() & Qt.ShiftModifier)
                if hasattr(ed, "tab_inside") and ed.tab_inside(obj, backward):
                    return True
                ed._advance = -1 if backward else 1
                self._commit_close(ed)
                return True
        if obj is not ed:          # 편집창 안쪽 위젯: Tab 외에는 그대로
            return False
        return super().eventFilter(obj, ev)

    def _commit_close(self, ed):
        if self.active_editor is ed:
            self.active_editor = None
            try:
                self.commitData.emit(ed)
                self.closeEditor.emit(ed, QStyledItemDelegate.NoHint)
            except RuntimeError:
                pass

    def _create(self, parent, index):
        key = COL_KEYS[index.column()]
        if key in CALC_KEYS:
            return None
        if key in COST_CCY_KEY:
            return CostEditor(parent, self.owner.rates)
        if key == "size":
            return SizeEditor(parent)
        if key == "set_price":
            cb = ChoiceEditor(parent, CURRENCIES, allow_direct=False)
            cb.setToolTip("Set 금액의 통화 (Unit 통화와 다르면 환율로 환산)")
            return cb
        if key in CHOICES or key == "material":
            return ChoiceEditor(parent, self.owner.choices(key),
                                tips=self.owner.finish_tips() if key == "finish" else None)
        if key in MULTILINE:
            ed = _MultiLineEdit(parent)
            ed.commit.connect(lambda ed=ed: (self.commitData.emit(ed), self.closeEditor.emit(ed)))
            return ed
        ed = QLineEdit(parent)
        ed.returnPressed.connect(lambda ed=ed: setattr(ed, "_advance", True))
        return ed

    def setEditorData(self, editor, index):
        node = self.owner.tree.itemFromIndex(index)
        _, it = self.owner._item_of(node)
        key = COL_KEYS[index.column()]
        raw = it.get(key) if it else ""
        if key == "set_price":
            raw = it.get("set_ccy") if it else ""
        if isinstance(editor, CostEditor):
            editor.set_values(it.get(COST_CCY_KEY[key]) if it else "", raw)
        elif isinstance(editor, SizeEditor):
            editor.set_text(raw)
        elif isinstance(editor, ChoiceEditor):
            editor.set_value(raw)
        elif isinstance(editor, _MultiLineEdit):
            editor.setPlainText(raw)
            editor.selectAll()
        elif isinstance(editor, QLineEdit):
            editor.setText(raw)
            editor.setAlignment(Qt.AlignCenter)
        else:
            editor.setText(raw)

    def setModelData(self, editor, model, index):
        node = self.owner.tree.itemFromIndex(index)
        if node is None:
            return
        key = COL_KEYS[index.column()]
        self.owner.begin_edit()
        try:
            self._set_model(editor, node, key)
        finally:
            self.owner.end_edit()

    def _set_model(self, editor, node, key):
        if key in UPPER_KEYS:   # 직접 입력한 영문 소문자는 대문자로 (원소 기호 제외)
            keep = self.owner.choices(key)
            if isinstance(editor, ChoiceEditor):
                self.owner.set_value(node, key, smart_upper(editor.value(), keep))
            elif isinstance(editor, _MultiLineEdit):
                self.owner.set_value(node, key, smart_upper(editor.toPlainText().strip(), keep))
            else:
                self.owner.set_value(node, key, smart_upper(editor.text().strip(), keep))
            return
        if isinstance(editor, CostEditor):
            self.owner.set_value(node, COST_CCY_KEY[key], editor.ccy.currentText())
            self.owner.set_value(node, key, editor.amount.text().strip())
        elif isinstance(editor, SizeEditor):
            self.owner.set_value(node, key, editor.text())
        elif key == "set_price":
            self.owner.set_value(node, "set_ccy", editor.value())
        elif isinstance(editor, ChoiceEditor):
            self.owner.set_value(node, key, editor.value())
        elif isinstance(editor, _MultiLineEdit):
            self.owner.set_value(node, key, editor.toPlainText().strip())
        else:
            self.owner.set_value(node, key, editor.text().strip())

    def updateEditorGeometry(self, editor, option, index):
        # 모든 편집창은 셀 영역 안에만 표시
        r = option.rect.adjusted(1, 1, -1, -1)
        if not isinstance(editor, QPlainTextEdit):
            h = min(r.height(), max(26, editor.sizeHint().height()))
            r = QRect(r.left(), r.center().y() - h // 2, r.width(), h)
        editor.setGeometry(r)


# ---------------------------------------------------------------------- 사진 창
def _image_to_png(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def image_info(data: bytes) -> str:
    """Format: PNG | File size: 1.90 MB | Image size: 640 x 480 px"""
    from PySide6.QtGui import QImageReader
    ba = QByteArray(data)
    buf = QBuffer(ba)
    buf.open(QIODevice.ReadOnly)
    rd = QImageReader(buf)
    fmt = bytes(rd.format()).decode().upper() or "-"
    sz = rd.size()
    n = len(data)
    size_txt = f"{n / 1024 / 1024:.2f} MB" if n >= 1024 * 1024 else f"{n / 1024:.1f} KB"
    dims = f"{sz.width()} x {sz.height()} px" if sz.isValid() else "-"
    return f"Format: {'JPEG' if fmt == 'JPG' else fmt}   |   File size: {size_txt}   |   Image size: {dims}"


def read_image_file(path: str) -> bytes | None:
    """원본 파일 그대로 보관 (PNG/JPEG/GIF/BMP), 그 외 형식은 PNG 로 변환"""
    data = Path(path).read_bytes()
    ext = path.rsplit(".", 1)[-1].lower()
    if ext in ("png", "jpg", "jpeg", "gif", "bmp"):
        return data
    img = QImage(path)
    return None if img.isNull() else _image_to_png(img)


class _FitImage(QLabel):
    """창 크기에 맞춰 사진 전체를 한눈에 표시 (스크롤 없음)"""

    def __init__(self):
        super().__init__(alignment=Qt.AlignCenter)
        self._pm = QPixmap()
        self.setMinimumSize(200, 150)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def set_pixmap(self, pm: QPixmap | None, empty_text=""):
        self._pm = pm or QPixmap()
        if self._pm.isNull():
            self.setPixmap(QPixmap())
            self.setText(empty_text)
        else:
            self._rescale()

    def _rescale(self):
        if not self._pm.isNull():
            self.setPixmap(self._pm.scaled(self.size() - QSize(8, 8), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._rescale()


class ImageDialog(QDialog):
    """사진은 품목당 1개. 새로 첨부하면 기존 사진과 바뀐다."""
    changed = Signal()

    def __init__(self, store: BomStore, item_id: int, title: str, parent=None):
        super().__init__(parent)
        self.store, self.item_id = store, item_id
        self.setWindowTitle(f"IMAGE - {title}")
        self.resize(860, 620)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("품목당 사진 1개 (새로 첨부하면 바뀝니다). Ctrl+V 로 붙여넣기도 됩니다."))
        self.view = _FitImage()
        self.view.setStyleSheet("QLabel{background:%s;border:1px solid %s;}" % (
            theme.c("totals_bg").name(), theme.c("totals_line").name()))
        lay.addWidget(self.view, 1)
        self.info = QLabel()
        self.info.setStyleSheet("QLabel{padding:4px;font-weight:bold;}")
        lay.addWidget(self.info)
        btns = QHBoxLayout()
        for text, fn in [("사진 파일 첨부", self._add_file), ("붙여넣기 (Ctrl+V)", self._paste),
                         ("삭제", self._delete), ("파일로 저장", self._save)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        close = QPushButton("닫기")
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        lay.addLayout(btns)
        pa = QAction(self)
        pa.setShortcut(QKeySequence.Paste)
        pa.triggered.connect(self._paste)
        self.addAction(pa)
        self._reload()

    def _reload(self):
        rows = [r for r in self.store.get_images(self.item_id) if r["kind"] == "image"]
        self.row = rows[0] if rows else None
        if self.row is None:
            self.view.set_pixmap(None, "사진이 없습니다. '사진 파일 첨부' 또는 Ctrl+V 로 추가하세요.")
            self.info.setText("")
            return
        data = bytes(self.row["data"])
        pm = QPixmap()
        pm.loadFromData(data)
        self.view.set_pixmap(pm)
        self.info.setText(image_info(data))

    def _set(self, data: bytes):
        self.store.set_single_image(self.item_id, data)
        self._reload()
        self.changed.emit()

    def _add_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "사진 선택", "", "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if f:
            data = read_image_file(f)
            if data:
                self._set(data)

    def _paste(self):
        img = QGuiApplication.clipboard().image()
        if img.isNull():
            QMessageBox.information(self, "붙여넣기", "클립보드에 이미지가 없습니다.")
            return
        self._set(_image_to_png(img))

    def _delete(self):
        if self.row is not None:
            self.store.delete_image(self.row["id"])
            self._reload()
            self.changed.emit()

    def _save(self):
        if self.row is None:
            return
        data = bytes(self.row["data"])
        ext = image_info(data).split("|")[0].replace("Format:", "").strip().lower().replace("jpeg", "jpg") or "png"
        f, _ = QFileDialog.getSaveFileName(self, "저장", f"image.{ext}")
        if f:
            Path(f).write_bytes(data)


# ---------------------------------------------------------------------- 도면 개체 창
MAX_FILE_MB = 100


def open_blob(filename: str, data: bytes):
    d = Path(tempfile.gettempdir()) / "WorkManager"
    d.mkdir(exist_ok=True)
    p = d / filename
    p.write_bytes(data)
    if sys.platform.startswith("win"):
        os.startfile(str(p))
    else:
        subprocess.Popen(["xdg-open", str(p)])


def add_files_to_item(store: BomStore, item_id: int, paths: list[str], parent=None) -> int:
    n = 0
    for f in paths:
        p = Path(f)
        if not p.is_file():
            continue
        if p.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            QMessageBox.warning(parent, "파일 크기", f"{p.name} 은(는) {MAX_FILE_MB}MB 를 넘어 삽입하지 않았습니다.")
            continue
        store.add_file(item_id, p.name, p.read_bytes())
        n += 1
    return n


class PreviewPopup(QLabel):
    """마우스를 올렸을 때 뜨는 미리보기 창"""

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setStyleSheet("QLabel{background:white;border:1px solid #8A99AD;padding:6px;}")
        self.setAlignment(Qt.AlignCenter)
        self.key = None

    def show_for(self, key, pixmap: QPixmap | None, title: str, global_pos: QPoint):
        if self.key != key:
            self.key = key
            if pixmap is not None and not pixmap.isNull():
                self.setPixmap(pixmap)
                self.setToolTip(title)
            else:
                self.setText(f"{title}\n\n(미리보기를 만들 수 없는 파일입니다)")
            self.adjustSize()
        scr = QGuiApplication.screenAt(global_pos) or QGuiApplication.primaryScreen()
        geo = scr.availableGeometry()
        x, y = global_pos.x() + 18, global_pos.y() + 18
        if x + self.width() > geo.right():
            x = global_pos.x() - self.width() - 12
        if y + self.height() > geo.bottom():
            y = max(geo.top(), geo.bottom() - self.height())
        self.move(x, y)
        self.show()

    def hide_popup(self):
        self.key = None
        self.hide()


_preview_cache: dict[int, QPixmap | None] = {}
_popup: PreviewPopup | None = None


def popup() -> PreviewPopup:
    global _popup
    if _popup is None:
        _popup = PreviewPopup()
    return _popup


def file_preview(store: BomStore, file_id: int, ext: str) -> QPixmap | None:
    if file_id not in _preview_cache:
        pm = None
        row = store.get_file_data(file_id)
        if row is not None:
            png = make_preview(ext, bytes(row["data"]))
            if png:
                pm = QPixmap()
                pm.loadFromData(png)
        _preview_cache[file_id] = pm
    return _preview_cache[file_id]


class _HoverList(QListWidget):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.rows = []
        self.setMouseTracking(True)
        self.setIconSize(QSize(32, 32))

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        it = self.itemAt(e.position().toPoint())
        if it is None:
            popup().hide_popup()
            return
        r = self.rows[self.row(it)]
        popup().show_for(("dlg", r["id"]), file_preview(self.store, r["id"], r["ext"]), r["filename"],
                         e.globalPosition().toPoint())

    def leaveEvent(self, e):
        popup().hide_popup()
        super().leaveEvent(e)


class DrawingDialog(QDialog):
    """왼쪽 = 도면(DWG/DXF 등), 오른쪽 = PDF"""
    changed = Signal()

    def __init__(self, store: BomStore, item_id: int, title: str, parent=None):
        super().__init__(parent)
        self.store, self.item_id = store, item_id
        self.setWindowTitle(f"DRAWING - {title}")
        self.resize(900, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("도면 파일을 개체로 삽입합니다 (파일은 프로그램 데이터에 함께 저장). "
                             "아이콘에 마우스를 올리면 미리보기, 더블클릭하면 연결된 프로그램으로 엽니다."))
        split = QSplitter(Qt.Horizontal)
        self.lists = {}
        for side, label in (("dwg", "도면 (DWG / DXF)"), ("pdf", "PDF")):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            head = QLabel(f"<b>{label}</b>")
            head.setStyleSheet("QLabel{padding:4px;background:%s;color:white;}" %
                               ("#1A73E8" if side == "dwg" else "#D93025"))
            bl.addWidget(head)
            lw = _HoverList(store)
            lw.itemDoubleClicked.connect(lambda *_a, lw=lw: self._open(lw))
            lw.currentRowChanged.connect(lambda _r, lw=lw: setattr(self, "active", lw))
            bl.addWidget(lw, 1)
            split.addWidget(box)
            self.lists[side] = lw
        self.active = self.lists["dwg"]
        lay.addWidget(split, 1)
        btns = QHBoxLayout()
        for text, fn in [("도면 삽입", self._add), ("열기", lambda: self._open(self.active)),
                         ("이름 변경 (F2)", self._rename), ("↶ 이름 되돌리기 (Ctrl+Z)", self._undo_rename),
                         ("다른 이름으로 저장", self._save), ("삭제", self._delete)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        close = QPushButton("닫기")
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        lay.addLayout(btns)
        ren = QAction(self)
        ren.setShortcut(QKeySequence(Qt.Key_F2))
        ren.triggered.connect(self._rename)
        self.addAction(ren)
        self._rename_hist: list[tuple[int, str]] = []    # (file id, 이전 이름)
        und = QAction(self)
        und.setShortcut(QKeySequence.Undo)
        und.triggered.connect(self._undo_rename)
        self.addAction(und)
        self._reload()

    def _reload(self):
        rows = self.store.get_files(self.item_id)
        for side, lw in self.lists.items():
            lw.clear()
            lw.rows = [r for r in rows if (r["ext"] == "pdf") == (side == "pdf")]
            for r in lw.rows:
                lw.addItem(QListWidgetItem(badge_icon(r["ext"]), f"{r['filename']}\n{r['added_at']}"))

    def _add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "도면 파일 선택", "",
                                                "도면 (*.dwg *.dxf *.pdf);;모든 파일 (*.*)")
        if files and add_files_to_item(self.store, self.item_id, files, self):
            self._reload()
            self.changed.emit()

    def _current(self, lw=None):
        lw = lw or self.active
        row = lw.currentRow()
        return lw.rows[row] if 0 <= row < len(lw.rows) else None

    def _open(self, lw):
        r = self._current(lw)
        if r:
            d = self.store.get_file_data(r["id"])
            open_blob(d["filename"], bytes(d["data"]))

    def _save(self):
        r = self._current()
        if r:
            f, _ = QFileDialog.getSaveFileName(self, "저장", r["filename"])
            if f:
                Path(f).write_bytes(bytes(self.store.get_file_data(r["id"])["data"]))

    def _rename(self):
        r = self._current()
        if not r:
            QMessageBox.information(self, "이름 변경", "이름을 바꿀 파일을 먼저 선택하세요.")
            return
        old = r["filename"]
        stem, ext = (old.rsplit(".", 1) + [""])[:2] if "." in old else (old, "")
        name, ok = QInputDialog.getText(self, "파일 이름 변경", f"새 이름 (확장자 .{ext} 유지)" if ext else "새 이름",
                                        text=stem)
        name = (name or "").strip()
        if not ok or not name:
            return
        name = "".join(ch for ch in name if ch not in '\\/:*?"<>|')
        if ext and not name.lower().endswith("." + ext.lower()):
            name = f"{name}.{ext}"
        if name == old:
            return
        self._rename_hist.append((r["id"], old))
        self.store.rename_file(r["id"], name)
        self._reload()
        self.changed.emit()

    def _undo_rename(self):
        if not self._rename_hist:
            QMessageBox.information(self, "되돌리기", "되돌릴 이름 변경이 없습니다.")
            return
        fid, old = self._rename_hist.pop()
        self.store.rename_file(fid, old)
        _preview_cache.pop(fid, None)
        self._reload()
        self.changed.emit()

    def _delete(self):
        r = self._current()
        if r and QMessageBox.question(self, "삭제", f"'{r['filename']}' 을(를) 삭제할까요?") == QMessageBox.Yes:
            self.store.delete_file(r["id"])
            _preview_cache.pop(r["id"], None)
            self._reload()
            self.changed.emit()

    def done(self, r):
        popup().hide_popup()
        super().done(r)


# ---------------------------------------------------------------------- 하나은행 환율 조회 (백그라운드)
class FxWorker(QThread):
    result = Signal(object, str)   # rates, error

    def __init__(self, year, month):
        super().__init__()
        self.year, self.month = year, month

    def run(self):
        from ..fx import FxError, fetch_month
        try:
            self.result.emit(fetch_month(self.year, self.month), "")
        except FxError as e:
            self.result.emit({}, str(e))
        except Exception as e:  # noqa
            self.result.emit({}, f"알 수 없는 오류: {e}")


# ---------------------------------------------------------------------- 휴지통
class TrashDialog(QDialog):
    def __init__(self, store: BomStore, parent=None):
        super().__init__(parent)
        self.store = store
        self.restored_id = None
        self.setWindowTitle("휴지통 - 삭제한 BOM")
        self.resize(560, 380)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("삭제한 BOM 은 여기에 보관됩니다. 복구하거나 영구 삭제할 수 있습니다."))
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        btns = QHBoxLayout()
        b1 = QPushButton("복구")
        b1.clicked.connect(self._restore)
        b2 = QPushButton("영구 삭제")
        b2.clicked.connect(self._purge)
        close = QPushButton("닫기")
        close.clicked.connect(self.accept)
        btns.addWidget(b1)
        btns.addWidget(b2)
        btns.addStretch()
        btns.addWidget(close)
        lay.addLayout(btns)
        self._reload()

    def _reload(self):
        self.list.clear()
        self.rows = self.store.list_trash()
        for r in self.rows:
            self.list.addItem(f"{r['title']}    (삭제: {r['deleted_at']})")
        if not self.rows:
            self.list.addItem("(휴지통이 비어 있습니다)")

    def _cur(self):
        i = self.list.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def _restore(self):
        r = self._cur()
        if r:
            self.store.restore_bom(r["id"])
            self.restored_id = r["id"]
            self._reload()

    def _purge(self):
        r = self._cur()
        if r and QMessageBox.question(self, "영구 삭제", f"'{r['title']}' 을(를) 영구 삭제할까요?\n"
                                                         "사진·도면을 포함해 다시 복구할 수 없습니다.") == QMessageBox.Yes:
            self.store.delete_bom(r["id"])
            self._reload()


# ---------------------------------------------------------------------- 날짜 (칸 클릭 시 달력)
class ClickDateEdit(QDateEdit):
    """입력칸 아무 곳이나 누르면 달력이 열린다."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCalendarPopup(True)
        self._opening = False
        self.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, e):
        if obj is self.lineEdit() and e.type() == QEvent.MouseButtonPress and self.isEnabled():
            QTimer.singleShot(0, self.open_calendar)
            return True
        return super().eventFilter(obj, e)

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if self.isEnabled() and not self._opening:
            QTimer.singleShot(0, self.open_calendar)

    def calendar_open(self) -> bool:
        cw = self.calendarWidget()
        return cw is not None and cw.window() is not self.window() and cw.window().isVisible()

    def open_calendar(self):
        """오른쪽 ▼ 버튼을 누른 것과 같은 동작으로 달력을 연다."""
        if self._opening or self.calendar_open():
            return
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QStyleOptionComboBox
        opt = QStyleOptionComboBox()
        opt.initFrom(self)
        opt.editable = True
        opt.subControls = QStyle.SC_All
        arrow = self.style().subControlRect(QStyle.CC_ComboBox, opt, QStyle.SC_ComboBoxArrow, self)
        pos = arrow.center() if arrow.isValid() else QPoint(self.width() - 8, self.height() // 2)
        self._opening = True
        try:
            for t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
                ev = QMouseEvent(t, pos, self.mapToGlobal(pos), Qt.LeftButton,
                                 Qt.LeftButton if t == QEvent.MouseButtonPress else Qt.NoButton, Qt.NoModifier)
                QApplication.sendEvent(self, ev)
        finally:
            self._opening = False


# ---------------------------------------------------------------------- 환율 창
class RatesDialog(QDialog):
    def __init__(self, rates, parent=None):
        super().__init__(parent)
        self.setWindowTitle("환율 설정 (1 단위당 원화)")
        self.resize(460, 300)
        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["CCY", "KRW", "Note"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        for r in rates:
            self._add(r["currency"], r["krw_per_unit"], r["note"])
        lay.addWidget(self.table)
        h = QHBoxLayout()
        add = QPushButton("행 추가")
        add.clicked.connect(lambda: self._add("", "", ""))
        rm = QPushButton("행 삭제")
        rm.clicked.connect(lambda: self.table.removeRow(self.table.currentRow()))
        h.addWidget(add)
        h.addWidget(rm)
        h.addStretch()
        lay.addLayout(h)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _add(self, cur, krw, note):
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, v in enumerate([cur, "" if krw == "" else fmt_number(float(krw), 4), note]):
            self.table.setItem(r, c, QTableWidgetItem(str(v)))

    def result_rows(self):
        out = []
        for r in range(self.table.rowCount()):
            cur = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip().upper()
            krw = to_number(self.table.item(r, 1).text() if self.table.item(r, 1) else "")
            note = self.table.item(r, 2).text() if self.table.item(r, 2) else ""
            if cur and krw is not None:
                out.append((cur, krw, note))
        return out


# ---------------------------------------------------------------------- BOM 목록 (제목 왼쪽 잠금 아이콘)
class BomListDelegate(QStyledItemDelegate):
    """[자물쇠] 01  BOM 이름 : 선택하면 둥근 배경 (Spectrum Side Nav)"""
    ICON = 18
    ROW_H = 36

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.ROW_H)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        k = theme.tokens
        r = option.rect.adjusted(0, 2, -2, -2)
        sel = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        if sel or hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(k["tagbg"] if sel else k["hover"]))
            painter.drawRoundedRect(QRectF(r), 8, 8)
        if sel:
            painter.setBrush(QColor(k["acc"]))
            painter.drawRoundedRect(QRectF(r.left(), r.top() + 8, 3, r.height() - 16), 1.5, 1.5)
        icon = index.data(Qt.DecorationRole)
        ir = QRect(r.left() + 10, r.center().y() - self.ICON // 2, self.ICON, self.ICON)
        if isinstance(icon, QIcon):
            icon.paint(painter, ir)
        f = QFont(option.font)
        painter.setFont(f)
        num_r = QRect(ir.right() + 8, r.top(), 22, r.height())
        painter.setPen(QColor(k["sub"]))
        painter.drawText(num_r, Qt.AlignVCenter | Qt.AlignLeft, f"{index.row() + 1:02d}")
        f.setBold(sel)
        painter.setFont(f)
        painter.setPen(QColor(k["ink"]))
        tr = QRect(num_r.right() + 6, r.top(), r.right() - num_r.right() - 10, r.height())
        painter.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft,
                         painter.fontMetrics().elidedText(index.data(Qt.DisplayRole) or "", Qt.ElideRight, tr.width()))
        painter.restore()


class BomList(QListWidget):
    lock_clicked = Signal(int)   # bom id

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(BomListDelegate(self))
        self.setMouseTracking(True)

    def _on_icon(self, pos) -> QListWidgetItem | None:
        it = self.itemAt(pos)
        if it is None:
            return None
        r = self.visualItemRect(it)
        return it if pos.x() <= r.left() + BomListDelegate.ICON + 10 else None

    def mousePressEvent(self, e):
        it = self._on_icon(e.position().toPoint()) if e.button() == Qt.LeftButton else None
        if it is not None:
            self.lock_clicked.emit(it.data(ROLE_ID))
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        on = self._on_icon(e.position().toPoint()) is not None
        self.viewport().setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)
        super().mouseMoveEvent(e)


# ---------------------------------------------------------------------- 열 숨기기/표시
class ColumnsDialog(QDialog):
    """그룹별로 열을 숨기거나 표시. 숨긴 열은 엑셀 내보내기에서도 빠진다."""

    def __init__(self, header: QHeaderView, parent=None):
        super().__init__(parent)
        self.setWindowTitle("열 숨기기 / 표시")
        self.resize(340, 560)
        self.h = header
        lay = QVBoxLayout(self)
        tip = QLabel("체크를 끄면 숨겨집니다. 숨긴 열은 <b>엑셀 내보내기</b>에서도 빠집니다.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        self.tw = QTreeWidget()
        self.tw.setHeaderHidden(True)
        lay.addWidget(self.tw, 1)
        groups: dict[str, QTreeWidgetItem] = {}
        for c, (key, label, group, _) in enumerate(COLUMNS):
            if key == "part_name":
                continue
            g = group or "기타 (CATEGORY / Q'ty / VENDOR / NOTE)"
            if g not in groups:
                gi = QTreeWidgetItem(self.tw, [g])
                gi.setFlags(gi.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                f = gi.font(0)
                f.setBold(True)
                gi.setFont(0, f)
                groups[g] = gi
            text = label.replace("\n", " ")
            if key == "set_price_conv":
                text = "환산 금액 " + text.replace(" ▾", "")
            ci = QTreeWidgetItem(groups[g], [text])
            ci.setData(0, ROLE_ID, c)
            ci.setFlags(ci.flags() | Qt.ItemIsUserCheckable)
            ci.setCheckState(0, Qt.Unchecked if header.isSectionHidden(c) else Qt.Checked)
        self.tw.expandAll()
        self.tw.itemChanged.connect(self._changed)
        row = QHBoxLayout()
        b_all = QPushButton("모두 표시")
        b_all.clicked.connect(self._show_all)
        row.addWidget(b_all)
        row.addStretch()
        b_close = QPushButton("닫기")
        b_close.clicked.connect(self.accept)
        row.addWidget(b_close)
        lay.addLayout(row)

    def _changed(self, item, _col):
        c = item.data(0, ROLE_ID)
        if c is not None:
            self.h.setSectionHidden(c, item.checkState(0) != Qt.Checked)
            self.h.viewport().update()

    def _show_all(self):
        for i in range(self.tw.topLevelItemCount()):
            self.tw.topLevelItem(i).setCheckState(0, Qt.Checked)


# ---------------------------------------------------------------------- FINISH 목록
class FinishDialog(QDialog):
    """FINISH 선택 목록 + 적용 부품 (마우스를 올리면 표시되는 내용)"""

    def __init__(self, store: BomStore, owner: "BomTab"):
        super().__init__(owner)
        self.store, self.owner = store, owner
        self.setWindowTitle("FINISH 목록 / 적용 부품")
        self.resize(1000, 520)
        lay = QVBoxLayout(self)
        tip = QLabel("FINISH 칸 목록에 나오는 항목입니다. '적용 부품'은 직접 적어 두는 참고용이며, "
                     "FINISH 칸이나 목록에 마우스를 올리면 표시됩니다.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["FINISH", "적용 부품"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 260)
        self.table.setWordWrap(True)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)
        for r in store.finish_rows():
            self._add(r["name"], r["parts"] or "")
        btns = QHBoxLayout()
        for text, fn in [("＋ 추가", lambda: self._add("", "", edit=True)), ("삭제", self._del),
                         ("▲", lambda: self._move(-1)), ("▼", lambda: self._move(1))]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        btns.addWidget(bb)
        lay.addLayout(btns)

    def _add(self, name, parts, edit=False):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(name))
        self.table.setItem(r, 1, QTableWidgetItem(parts))
        if edit:
            self.table.setCurrentCell(r, 0)
            self.table.editItem(self.table.item(r, 0))

    def _del(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _move(self, d):
        r = self.table.currentRow()
        j = r + d
        if r < 0 or not (0 <= j < self.table.rowCount()):
            return
        for c in range(2):
            a, b = self.table.takeItem(r, c), self.table.takeItem(j, c)
            self.table.setItem(r, c, b)
            self.table.setItem(j, c, a)
        self.table.setCurrentCell(j, self.table.currentColumn())

    def _save(self):
        rows = []
        for r in range(self.table.rowCount()):
            n = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            p = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
            if n:
                rows.append((n, p))
        self.store.replace_finishes(rows)
        self.accept()


# ---------------------------------------------------------------------- 트리 (휠 버튼 이동 + 파일 끌어놓기)
class BomTree(QTreeWidget):
    files_dropped = Signal(object, int, list)  # node, column, paths
    rows_moved = Signal(object, int)           # 끌어서 옮긴 대상 node, 위치(위/아래/위에)
    hovered = Signal(object, int, QPoint, QPoint)  # node, column, viewport pos, global pos

    def drawBranches(self, painter, rect, index):
        super().drawBranches(painter, rect, index)
        if not index.data(ROLE_ADD):   # 펼치기 아이콘 칸에도 아래 테두리
            painter.save()
            painter.setPen(QPen(theme.c("grid"), 1))
            painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())
            painter.restore()

    def leaveEvent(self, e):
        popup().hide_popup()
        super().leaveEvent(e)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pan_start: QPoint | None = None
        self._pan_origin = (0, 0)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragEnabled(True)                      # 행을 끌어서 위치 이동
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(True)
        self.setMouseTracking(True)

    # 마우스 가운데(휠) 버튼을 누른 채 끌면 상하좌우로 이동
    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self._pan_start = e.position().toPoint()
            self._pan_origin = (self.horizontalScrollBar().value(), self.verticalScrollBar().value())
            self.viewport().setCursor(Qt.ClosedHandCursor)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._pan_start is not None:
            d = e.position().toPoint() - self._pan_start
            # 반전: 마우스를 움직인 방향으로 화면이 이동
            self.horizontalScrollBar().setValue(self._pan_origin[0] + d.x())
            self.verticalScrollBar().setValue(self._pan_origin[1] + d.y())
            e.accept()
            return
        if e.buttons() == Qt.NoButton:
            pos = e.position().toPoint()
            self.hovered.emit(self.itemAt(pos), self.columnAt(pos.x()), pos, e.globalPosition().toPoint())
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton and self._pan_start is not None:
            self._pan_start = None
            self.viewport().unsetCursor()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.source() is self:
            return super().dragEnterEvent(e)
        e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()

    def dragMoveEvent(self, e):
        if e.source() is self:
            super().dragMoveEvent(e)
            e.setDropAction(Qt.CopyAction)   # 실제 이동은 BOM 탭에서 (Qt 가 행을 지우지 않게)
            e.accept()
            return
        e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()

    def dropEvent(self, e):
        if e.source() is self:
            target = self.itemAt(e.position().toPoint())
            where = int(self.dropIndicatorPosition().value) if hasattr(self.dropIndicatorPosition(), "value") \
                else int(self.dropIndicatorPosition())
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.rows_moved.emit(target, where)
            return
        if not e.mimeData().hasUrls():
            return e.ignore()
        pos = e.position().toPoint()
        node = self.itemAt(pos)
        col = self.columnAt(pos.x())
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if node is not None and paths:
            self.files_dropped.emit(node, col, paths)
            e.acceptProposedAction()


class ActionBar(QFrame):
    """Spectrum Action Bar: 조용한(quiet) 아이콘 버튼 + 묶음 사이 세로 구분선."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("actionbar")
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(6, 4, 6, 4)
        self.lay.setSpacing(2)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(420)

    def add_action(self, a: QAction, text=True) -> QToolButton:
        b = QToolButton(objectName="abtn")
        b.setProperty("wants_text", text)
        self.buttons = getattr(self, "buttons", [])
        self.buttons.append(b)
        b.setDefaultAction(a)
        b.setIconSize(QSize(18, 18))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly)
        b.setCursor(Qt.PointingHandCursor)
        self.lay.addWidget(b)
        return b

    def addSeparator(self):
        f = QFrame(objectName="vsep")
        f.setFixedSize(1, 22)
        self.lay.addSpacing(4)
        self.lay.addWidget(f)
        self.lay.addSpacing(4)

    def finish(self):
        self.lay.addStretch(1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not hasattr(self, "_full"):
            self.set_compact(False)
            self._full = self.lay.sizeHint().width()
        self.set_compact(self.width() < self._full)

    def set_compact(self, on: bool):
        """좁은 화면에서는 이름을 숨기고 아이콘만 (Spectrum 액션 바와 같은 동작)."""
        for b in getattr(self, "buttons", []):
            show = b.property("wants_text") and not on
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if show else Qt.ToolButtonIconOnly)


_CLOSE_CACHE: dict[str, str] = {}


def _close_png(col: str, tag="n") -> str:
    """문서 탭 닫기(×) 그림 파일 경로 (스타일시트 url() 용)."""
    key = col + tag
    if key not in _CLOSE_CACHE:
        from ..ui import icons as sp_icons
        d = Path(tempfile.gettempdir()) / "WorkManager"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"tabx_{col.strip('#')}_{tag}.png"
        sp_icons.pixmap("x", col, 14, dpr=2.0).save(str(f))
        _CLOSE_CACHE[key] = f.as_posix()
    return _CLOSE_CACHE[key]


class Canvas(QWidget):
    """포토샵 작업 영역(대지 바깥 회색 바탕). 떠 있는 작업 표시줄을 띄운다.

    작업 표시줄은 손잡이(⠿)를 끌어서 어디든 옮길 수 있고, 가장자리·가운데 가까이 가면 자석처럼 달라붙는다.
    """
    SNAP = 28       # 이 거리(px) 안으로 오면 달라붙음
    MARGIN = 12

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.floating: QWidget | None = None
        self.anchor: tuple[float, float] | None = None   # (가로 0~1, 세로 0~1) 위치. None = 아래 가운데
        self.moved = None   # 옮긴 뒤 호출 (위치 저장)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.place_floating()

    def _size(self):
        f = self.floating
        if not hasattr(f, "_full_w"):
            f.set_compact(False)
            f._full_w = f.lay.sizeHint().width()
        return max(160, min(f._full_w, self.width() - 40)), 46

    def place_floating(self):
        f = self.floating
        if f is None:
            return
        w, h = self._size()
        if self.anchor is None:
            x, y = (self.width() - w) // 2, self.height() - h - self.MARGIN
        else:
            ax, ay = self.anchor
            x = int(ax * max(0, self.width() - w))
            y = int(ay * max(0, self.height() - h))
        f.setGeometry(x, y, w, h)
        f.raise_()

    def snap_pos(self, x: int, y: int) -> tuple[int, int, list]:
        """끌고 있는 위치를 자석처럼 가장자리·가운데에 맞춘다. 맞춘 선 목록도 돌려준다."""
        w, h = self._size()
        m, W, H = self.MARGIN, self.width(), self.height()
        x = max(0, min(x, W - w))
        y = max(0, min(y, H - h))
        guides = []
        for tx, tag in ((m, "left"), ((W - w) // 2, "cx"), (W - w - m, "right")):
            if abs(x - tx) <= self.SNAP:
                x = tx
                guides.append(tag)
                break
        for ty, tag in ((m, "top"), ((H - h) // 2, "cy"), (H - h - m, "bottom")):
            if abs(y - ty) <= self.SNAP:
                y = ty
                guides.append(tag)
                break
        return x, y, guides

    def drag_to(self, x: int, y: int, final=False):
        f = self.floating
        w, h = self._size()
        x, y, self._guides = self.snap_pos(x, y)
        f.setGeometry(x, y, w, h)
        if final:
            self._guides = []
            self.anchor = (x / max(1, self.width() - w), y / max(1, self.height() - h))
            if self.moved:
                self.moved()
        self.update()

    def reset_floating(self):
        self.anchor = None
        self.place_floating()
        if self.moved:
            self.moved()

    def paintEvent(self, e):
        super().paintEvent(e)
        guides = getattr(self, "_guides", [])
        if not guides or self.floating is None:
            return
        p = QPainter(self)      # 달라붙은 기준선 (포토샵 스마트 가이드처럼 분홍색 선)
        p.setPen(QPen(QColor("#ff3dbb"), 1, Qt.DashLine))
        g = self.floating.geometry()
        if "cx" in guides:
            p.drawLine(self.width() // 2, 0, self.width() // 2, self.height())
        if "cy" in guides:
            p.drawLine(0, self.height() // 2, self.width(), self.height() // 2)
        for tag, line in (("left", (g.left(), 0, g.left(), self.height())),
                          ("right", (g.right(), 0, g.right(), self.height())),
                          ("top", (0, g.top(), self.width(), g.top())),
                          ("bottom", (0, g.bottom(), self.width(), g.bottom()))):
            if tag in guides:
                p.drawLine(*line)


class DragGrip(QLabel):
    """작업 표시줄 손잡이: 끌어서 옮기고, 두 번 누르면 원래 자리(아래 가운데)로."""

    def __init__(self, canvas: Canvas, parent=None):
        super().__init__(parent, objectName="grip")
        self.canvas = canvas
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip("끌어서 옮기기 (가장자리·가운데에 자석처럼 붙음) · 두 번 누르면 원래 자리로")
        self._off = None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._off = e.globalPosition().toPoint() - self.canvas.floating.pos()

    def mouseMoveEvent(self, e):
        if self._off is not None:
            pt = e.globalPosition().toPoint() - self._off
            self.canvas.drag_to(pt.x(), pt.y())

    def mouseReleaseEvent(self, e):
        if self._off is not None:
            pt = e.globalPosition().toPoint() - self._off
            self._off = None
            self.canvas.drag_to(pt.x(), pt.y(), final=True)

    def mouseDoubleClickEvent(self, e):
        self.canvas.reset_floating()


class PanelGroup(QTabWidget):
    """포토샵 패널 묶음: 작은 탭 이름 + 오른쪽 위 메뉴(≡) 버튼."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pgroup")
        self.setDocumentMode(True)
        self.tabBar().setDrawBase(False)
        self.tabBar().setExpanding(False)
        self.menu = QMenu(self)
        b = QToolButton(objectName="pmenu")
        b.setFixedSize(28, 24)
        b.setCursor(Qt.PointingHandCursor)
        b.setPopupMode(QToolButton.InstantPopup)
        b.setMenu(self.menu)
        b.setToolTip("패널 메뉴")
        self.menu_btn = b
        self.setCornerWidget(b, Qt.TopRightCorner)


class _DockTitle(QFrame):
    """패널 맨 위 얇은 줄 (포토샵): 왼쪽 손잡이(끌어서 옮기기), 오른쪽 » 접기 단추."""

    def __init__(self, dock: "PanelDock"):
        super().__init__(objectName="docktitle")
        self.dock = dock
        self.setFixedHeight(16)
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 0, 4, 0)
        h.setSpacing(0)
        self.grip = QLabel(objectName="dgrip")
        self.grip.setToolTip("끌어서 패널 옮기기 (다른 패널 옆·아래에 자석처럼 붙음)")
        h.addWidget(self.grip)
        h.addStretch(1)
        self.fold = QToolButton(objectName="dfold")
        self.fold.setFixedSize(20, 14)
        self.fold.setCursor(Qt.PointingHandCursor)
        self.fold.clicked.connect(lambda: dock.fold_requested.emit())
        h.addWidget(self.fold)
        self.setCursor(Qt.SizeAllCursor)


class PanelDock(QDockWidget):
    """포토샵 패널: 끌어서 다른 자리(왼쪽·오른쪽·아래, 다른 패널 옆)에 붙이고, » 로 아이콘만 남게 접는다."""
    fold_requested = Signal()

    def __init__(self, title: str, group: PanelGroup, name: str, icon_kinds: list[str], parent=None):
        super().__init__(title, parent)
        self.setObjectName(name)
        self.group = group
        self.icon_kinds = icon_kinds
        self.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable |
                         QDockWidget.DockWidgetClosable)
        self.title_bar = _DockTitle(self)
        self.setTitleBarWidget(self.title_bar)
        self.stack = QStackedWidget()
        self.stack.addWidget(group)
        # 접었을 때: 탭마다 아이콘 + 이름 (포토샵 '아이콘으로 축소')
        self.strip = QWidget(objectName="dstrip")
        sl = QVBoxLayout(self.strip)
        sl.setContentsMargins(4, 6, 4, 6)
        sl.setSpacing(2)
        self.strip_btns = []
        for i in range(group.count()):
            b = QToolButton(objectName="dstripbtn")
            b.setToolTip(group.tabText(i))
            b.setFixedSize(36, 34)
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.open_tab(i))
            sl.addWidget(b, 0, Qt.AlignHCenter)
            self.strip_btns.append(b)
        sl.addStretch(1)
        self.stack.addWidget(self.strip)
        self.setWidget(self.stack)
        self.folded = False
        self.on_open_tab = None

    def set_folded(self, on: bool):
        self.folded = on
        self.stack.setCurrentIndex(1 if on else 0)
        self.group.setVisible(not on)
        self.strip.setVisible(on)
        self.setMinimumWidth(44 if on else 240)
        self.setMaximumWidth(44 if on else 16777215)
        self.apply_icons()

    def open_tab(self, i: int):
        self.group.setCurrentIndex(i)
        if self.on_open_tab:
            self.on_open_tab()

    def apply_icons(self):
        from ..ui import icons as sp_icons
        k = theme.tokens
        for b, kind in zip(self.strip_btns, self.icon_kinds):
            b.setIcon(sp_icons.icon(kind, k["mut"], 18))
        self.title_bar.grip.setPixmap(sp_icons.pixmap("grip_h", k["sub"], 14))
        self.title_bar.fold.setIcon(sp_icons.icon("fold_l" if self.folded else "fold_r", k["sub"], 14))
        self.title_bar.fold.setToolTip("패널 펼치기" if self.folded else "아이콘으로 접기 (작업 영역 넓게)")


# ---------------------------------------------------------------------- BOM 탭
class BomTab(QWidget):
    status = Signal(str)

    def __init__(self, store: BomStore, parent=None):
        super().__init__(parent)
        self.store = store
        self.bom_id: int | None = None
        self.items: list[BomItem] = []
        self.rates = {"KRW": 1.0}
        from PySide6.QtCore import QSettings
        self._settings = QSettings("WorkManager", "WorkManager")
        self.conv_ccy = self._settings.value("bom/conv_ccy", "KRW")
        self.thumb_cache: dict[int, QPixmap] = {}
        self.image_counts: dict[int, int] = {}
        self.files_cache: dict[int, list] = {}
        self._loading = False
        # 되돌리기(Ctrl+Z) / 다시(Ctrl+Y)
        self._undo: list[dict] = []
        self._redo: list[dict] = []
        self._undo_bom = None
        self._edit_snap = None
        self.finish_parts: dict[str, str] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._tb_icons = []
        self.acts: dict[str, QAction] = {}

        # ── 옵션 막대 (포토샵 위쪽 Options bar: 현재 도구의 설정) ─────────────────────
        opt = QFrame(objectName="optbar")
        opt.setFixedHeight(44)
        oh = QHBoxLayout(opt)
        oh.setContentsMargins(10, 0, 12, 0)
        oh.setSpacing(6)
        self.tool_badge = QToolButton(objectName="quiet")
        self.tool_badge.setIconSize(QSize(20, 20))
        self.tool_badge.setFixedSize(34, 30)
        self.tool_badge.setToolTip("BOM 도구")
        oh.addWidget(self.tool_badge)
        oh.addWidget(self._vsep())
        self.search = QLineEdit(objectName="bomsearch")
        self.search.setPlaceholderText("품명 · 코드 · 재질 · 업체 검색")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(170)
        self.search.setMaximumWidth(260)
        self._search_icon = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.apply_filter)
        oh.addWidget(self.search)
        self.cat_filter = QComboBox(objectName="spcombo")
        self.cat_filter.addItems(["ALL CATEGORY"] + CATEGORIES)
        self.cat_filter.currentIndexChanged.connect(self.apply_filter)
        oh.addWidget(self.cat_filter)
        oh.addWidget(self._vsep())
        for a, text in ((self._act(None, "모두 펼치기", lambda: self.tree.expandAll(), None, "모두 펼치기",
                                   icon="expand"), False),
                        (self._act(None, "모두 접기", lambda: self.tree.collapseAll(), None, "모두 접기",
                                   icon="collapse"), False),
                        (self._act(None, "열 표시 설정", self.choose_columns, None,
                                   "표에 보일 열을 고릅니다 (숨긴 열은 엑셀 내보내기에서도 빠짐)", icon="col_eye"), True),
                        (self._act(None, "FINISH", self.edit_finishes, None, "FINISH 선택 목록과 적용 부품 편집",
                                   icon="bucket"), True)):
            oh.addWidget(self._opt_button(a, text))
        oh.addStretch(1)
        self.rate_chip = QLabel(objectName="ratechip")
        self.rate_chip.setTextFormat(Qt.RichText)
        self.rate_chip.setToolTip("현재 BOM 의 환율 (속성 패널에서 바꿀 수 있어요)")
        oh.addWidget(self.rate_chip)
        oh.addSpacing(8)
        self.export_btn = QPushButton("  내보내기")
        self.export_btn.setProperty("primary", True)
        self.export_btn.setToolTip("엑셀 내보내기 (Ctrl+E, 숨긴 열 제외)")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.clicked.connect(self.export_excel)
        sc = QAction(self)
        sc.setShortcut(QKeySequence("Ctrl+E"))
        sc.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        sc.triggered.connect(self.export_excel)
        self.addAction(sc)
        oh.addWidget(self.export_btn)
        opt.setMinimumWidth(560)

        # 작업 공간: 옵션 막대·패널을 끌어서 옮기고 붙일 수 있는 틀 (포토샵 작업 영역)
        ws = QMainWindow(self)
        ws.setWindowFlags(Qt.Widget)
        ws.setObjectName("bomws")
        ws.setDockNestingEnabled(True)
        ws.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowTabbedDocks | QMainWindow.AllowNestedDocks)
        root.addWidget(ws, 1)
        self.ws = ws
        self.optbar = QToolBar("옵션 막대", ws)
        self.optbar.setObjectName("optbar_tb")
        self.optbar.setMovable(True)
        self.optbar.setFloatable(True)
        self.optbar.setAllowedAreas(Qt.TopToolBarArea | Qt.BottomToolBarArea)
        self.optbar.setToolTip("왼쪽 손잡이를 끌어 위·아래로 옮길 수 있습니다")
        self.optbar.addWidget(opt)
        ws.addToolBar(Qt.TopToolBarArea, self.optbar)

        # ── 작업 영역: 문서 탭 + 캔버스 + 상태 줄 ─────────────────────────────
        work = QWidget(objectName="workspace")
        wl = QVBoxLayout(work)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)
        self.doc_tabs = QTabBar(objectName="doctabs")
        self.doc_tabs.setDocumentMode(True)
        self.doc_tabs.setTabsClosable(True)
        self.doc_tabs.setMovable(True)
        self.doc_tabs.setExpanding(False)
        self.doc_tabs.setDrawBase(False)
        self.doc_tabs.setElideMode(Qt.ElideRight)
        self.doc_tabs.setUsesScrollButtons(True)
        self.doc_tabs.currentChanged.connect(self._on_doc_tab)
        self.doc_tabs.tabCloseRequested.connect(self._close_doc_tab)
        tabrow = QFrame(objectName="tabrow")
        trl = QHBoxLayout(tabrow)
        trl.setContentsMargins(0, 0, 0, 0)
        trl.addWidget(self.doc_tabs)
        trl.addStretch(1)
        wl.addWidget(tabrow)
        self.ws_btn = QToolButton(objectName="quiet")      # 작업 영역 넓게 (패널 모두 접기/펼치기)
        self.ws_btn.setIconSize(QSize(16, 16))
        self.ws_btn.setFixedSize(30, 26)
        self.ws_btn.setCursor(Qt.PointingHandCursor)
        self.ws_btn.setToolTip("작업 영역 넓게 보기 (Ctrl+Shift+F): 옵션 막대·패널 숨기기 / 다시 보이기")
        self.ws_btn.clicked.connect(self.toggle_wide)
        trl.addWidget(self.ws_btn)
        trl.addSpacing(6)
        self.canvas = Canvas(objectName="canvas")
        cl = QVBoxLayout(self.canvas)
        cl.setContentsMargins(16, 14, 16, 66)       # 아래 여백 = 떠 있는 작업 표시줄 자리
        wl.addWidget(self.canvas, 1)

        # 떠 있는 작업 표시줄 (포토샵 Contextual Task Bar) ---------------------------------
        tb = ActionBar(self.canvas)
        tb.setObjectName("taskbar")
        tb.setMinimumWidth(0)
        self.tb = tb
        grip = DragGrip(self.canvas)
        grip.setFixedSize(14, 26)
        tb.lay.addWidget(grip)
        self._grip = grip
        self._act(tb, "되돌리기", self.undo, "Ctrl+Z", "이전 작업으로 되돌리기", icon="undo", text=False)
        self._act(tb, "다시 실행", self.redo, "Ctrl+Y", "되돌린 작업 다시 실행", icon="redo", text=False)
        tb.addSeparator()
        self._act(tb, "행 추가", self.add_row, "Ctrl+N", "선택 행 아래에 같은 단계로 추가", icon="row_add")
        self._act(tb, "하위 추가", self.add_child, "Ctrl+Shift+N", "선택한 조립(STEP) 행의 하위 부품으로 추가",
                  icon="child_add")
        self._act(tb, "행 복사", self.copy_rows, "Ctrl+D", "선택 행 복제", icon="duplicate")
        self._act(tb, "삭제", self.delete_rows, "Delete", "선택 행(하위 포함) 삭제", icon="row_remove")
        tb.addSeparator()
        self._act(tb, "위로", lambda: self.move_rows(-1), "Alt+Up", "선택 행을 위로", icon="up", text=False)
        self._act(tb, "아래로", lambda: self.move_rows(1), "Alt+Down", "선택 행을 아래로", icon="down", text=False)
        tb.addSeparator()
        self._act(tb, "사진", self.open_images, "Ctrl+I", "선택 품목 사진 첨부/보기", icon="image")
        self._act(tb, "도면", self.open_drawings, "Ctrl+Shift+I", "선택 품목 도면(DWG/PDF) 삽입/열기", icon="drawing")
        tb.finish()
        shadow = QGraphicsDropShadowEffect(tb)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 110))
        tb.setGraphicsEffect(shadow)
        self.canvas.floating = tb
        self.canvas.moved = self._save_layout_soon

        self.totals = QLabel(objectName="totals")     # 메인 창 아래 상태 줄 오른쪽에 붙는다 (포토샵 문서 정보)
        self.totals.setTextFormat(Qt.RichText)
        ws.setCentralWidget(work)

        # ── 오른쪽 패널 (포토샵 패널 그룹: 탭 + 메뉴) ─────────────────────────────

        # 속성 패널 (문서 정보 + 환율) — 라벨은 입력칸 위 (Spectrum 필드 라벨)
        self.f_title = QLineEdit()
        self.f_model = QLineEdit()
        self.f_code = QLineEdit()
        self.f_date = ClickDateEdit()
        self.f_date.setDisplayFormat("yyyy.MM.dd")
        self.f_date.setDate(QDate.currentDate())
        self.f_note = QLineEdit()
        self.f_title.setPlaceholderText("BOM 파일 이름")
        self.f_model.setPlaceholderText("모델명")
        self.f_code.setPlaceholderText("고객사 코드")
        self.f_note.setPlaceholderText("메모")
        self._field_labels = []
        prop = QWidget(objectName="ppage")
        pv = QVBoxLayout(prop)
        pv.setContentsMargins(14, 10, 14, 12)
        pv.setSpacing(3)

        def section(text):
            l = QLabel(text, objectName="psection")
            pv.addWidget(l)

        def field(label, w):
            l = QLabel(label, objectName="flabel")
            self._field_labels.append(l)
            pv.addWidget(l)
            pv.addWidget(w)

        section("문서")
        field("File name", self.f_title)
        field("Model", self.f_model)
        two = QHBoxLayout()
        two.setSpacing(10)
        for label, w in (("Date", self.f_date), ("Customer Code", self.f_code)):
            col = QVBoxLayout()
            col.setSpacing(3)
            l = QLabel(label, objectName="flabel")
            self._field_labels.append(l)
            col.addWidget(l)
            col.addWidget(w)
            two.addLayout(col, 1)
        pv.addLayout(two)
        field("Note", self.f_note)
        self.f_date.setFixedHeight(self.f_title.sizeHint().height())
        self.f_code.setFixedHeight(self.f_title.sizeHint().height())
        for w, key in [(self.f_title, "title"), (self.f_model, "model"), (self.f_code, "sec_code"),
                       (self.f_note, "note")]:
            w.editingFinished.connect(lambda w=w, key=key: self._save_header(key, w.text()))
        self.f_date.dateChanged.connect(lambda d: self._save_header("bom_date", d.toString("yyyy.MM.dd")))
        pv.addSpacing(10)
        section("환율")
        self.rate_label = QLabel(objectName="ratevalue")
        self.rate_label.setTextFormat(Qt.RichText)
        self.rate_label.setWordWrap(True)
        rb = QPushButton("설정")
        rb.setToolTip("환율 직접 입력")
        rb.clicked.connect(self.edit_rates)
        rate_line = QHBoxLayout()
        rate_line.setSpacing(8)
        rate_line.addWidget(self.rate_label, 1)
        rate_line.addWidget(rb, 0, Qt.AlignTop)
        pv.addLayout(rate_line)
        basis_l = QLabel("기준 월 (하나은행 월평균 매매기준율)", objectName="flabel")
        self._field_labels.append(basis_l)
        pv.addWidget(basis_l)
        basis = QHBoxLayout()
        basis.setSpacing(6)
        self.fx_year = QComboBox(objectName="spcombo")
        self.fx_month = QComboBox(objectName="spcombo")
        this_year = QDate.currentDate().year()
        self.fx_year.addItems([str(y) for y in range(this_year, 2014, -1)])
        self.fx_month.addItems([f"{m:02d}" for m in range(1, 13)])
        basis.addWidget(self.fx_year)
        basis.addWidget(QLabel("년"))
        basis.addWidget(self.fx_month)
        basis.addWidget(QLabel("월"))
        basis.addStretch()
        self.fx_btn = QPushButton("적용")
        self.fx_btn.setToolTip("하나은행 월평균 환율(매매기준율, 최종 고시)을 가져와 USD / CNY 에 적용")
        self.fx_btn.clicked.connect(self.fetch_fx)
        basis.addWidget(self.fx_btn)
        pv.addLayout(basis)
        pv.addStretch(1)
        self.fx_year.activated.connect(lambda *_: self.fetch_fx())
        self.fx_month.activated.connect(lambda *_: self.fetch_fx())
        prop_scroll = QScrollArea(objectName="pscroll")
        prop_scroll.setWidgetResizable(True)
        prop_scroll.setFrameShape(QFrame.NoFrame)
        prop_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        prop_scroll.setWidget(prop)

        # 요약 패널 (포토샵 정보 패널)
        self.info = QLabel(objectName="info")
        self.info.setTextFormat(Qt.RichText)
        self.info.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.info.setWordWrap(True)
        self.info.setContentsMargins(16, 12, 16, 12)

        g1 = PanelGroup()
        g1.addTab(prop_scroll, "속성")
        g1.addTab(self.info, "요약")
        m1 = g1.menu
        m1.addAction("환율 직접 입력…", self.edit_rates)
        m1.addAction("하나은행 환율 적용", self.fetch_fx)
        m1.addSeparator()
        m1.addAction("FINISH 목록 편집…", self.edit_finishes)

        # BOM 패널 (포토샵 레이어 패널처럼: 목록 + 아래쪽 작은 아이콘 줄)
        lib = QWidget(objectName="ppage")
        ll = QVBoxLayout(lib)
        ll.setContentsMargins(8, 8, 8, 6)
        ll.setSpacing(6)
        head = QHBoxLayout()
        head.setContentsMargins(6, 0, 4, 0)
        self.side_title = QLabel("모든 BOM", objectName="sidetitle")
        head.addWidget(self.side_title)
        head.addStretch(1)
        self.side_count = QLabel(objectName="sidecount")
        head.addWidget(self.side_count)
        ll.addLayout(head)
        self.bom_list = BomList()
        self.bom_list.setObjectName("bomlist")
        self.bom_list.setFrameShape(QFrame.NoFrame)
        self.bom_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bom_list.currentItemChanged.connect(self._on_bom_selected)
        self.bom_list.lock_clicked.connect(self.toggle_lock)
        self.bom_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.bom_list.customContextMenuRequested.connect(self._bom_list_menu)
        ll.addWidget(self.bom_list, 1)
        sep = QFrame(objectName="hsep")
        sep.setFixedHeight(1)
        ll.addWidget(sep)
        icons_row = QHBoxLayout()
        icons_row.setSpacing(0)
        icons_row.addStretch(1)
        self.list_buttons = []
        for kind, tip, fn in [("import", "엑셀 가져오기", self.import_excel),
                              ("export", "엑셀 내보내기 (Ctrl+E)", self.export_excel),
                              ("duplicate", "복제", self.duplicate_bom),
                              ("restore", "휴지통 열기 (복구)", self.open_trash),
                              ("plus", "새 BOM", self.new_bom),
                              ("trash", "삭제 (휴지통으로)", self.delete_bom)]:
            b = QToolButton(objectName="quiet")
            b.setIconSize(QSize(18, 18))
            b.setFixedSize(30, 28)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("icon_kind", kind)
            b.clicked.connect(fn)
            icons_row.addWidget(b)
            self.list_buttons.append(b)
            if kind == "plus":
                self.new_btn = b
        ll.addLayout(icons_row)

        # 작업 기록 패널 (포토샵 작업 내역: 누르면 그 단계로 되돌아감)
        self.history = QListWidget(objectName="history")
        self.history.setFrameShape(QFrame.NoFrame)
        self.history.itemClicked.connect(lambda it: self._jump_history(self.history.row(it)))

        g2 = PanelGroup()
        g2.addTab(lib, "BOM")
        g2.addTab(self.history, "작업 기록")
        m2 = g2.menu
        m2.addAction("새 BOM…", self.new_bom)
        m2.addAction("File name 변경…", self._rename_bom)
        m2.addAction("복제…", self.duplicate_bom)
        m2.addAction("잠금 / 잠금 해제", self.toggle_lock)
        m2.addSeparator()
        m2.addAction("엑셀 가져오기…", self.import_excel)
        m2.addAction("엑셀 내보내기…", self.export_excel)
        m2.addSeparator()
        m2.addAction("삭제 (휴지통으로)", self.delete_bom)
        m2.addAction("휴지통 열기", self.open_trash)
        self.panel_groups = {"속성": g1, "BOM": g2}
        d1 = PanelDock("속성 · 요약", g1, "dock_props", ["sliders", "info"], ws)
        d2 = PanelDock("BOM · 작업 기록", g2, "dock_bom", ["layers", "history"], ws)
        self.docks = {"속성": d1, "BOM": d2}
        for d in (d1, d2):
            d.fold_requested.connect(lambda d=d: self.set_panels_folded(not d.folded))
            d.on_open_tab = lambda: self.set_panels_folded(False)
            d.setMinimumWidth(240)
        ws.addDockWidget(Qt.RightDockWidgetArea, d1)
        ws.splitDockWidget(d1, d2, Qt.Vertical)
        ws.resizeDocks([d1], [310], Qt.Horizontal)
        ws.resizeDocks([d1, d2], [380, 420], Qt.Vertical)
        self._default_ws = ws.saveState()
        self._wide_state = None
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+Shift+F"))
        a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        a.triggered.connect(self.toggle_wide)
        self.addAction(a)

        self.tree = BomTree()
        self.tree.setHeader(GroupHeader(self.tree))
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels([c[1] for c in COLUMNS])
        self.tree.setTreePosition(COL_INDEX["item_no"])   # 펼치기/접기 아이콘은 No. 칸 안에
        self.tree.setIndentation(12)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectItems)  # 선택한 칸만 표시
        self.apply_theme(rebuild=False)
        self.tree.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                                  QAbstractItemView.AnyKeyPressed)
        self.tree.clicked.connect(self._on_clicked)            # 한 번 클릭으로 편집
        self.tree.hovered.connect(self._on_hover)
        self.tree.setAlternatingRowColors(False)   # 음영 없음
        self.tree.setUniformRowHeights(False)
        self.tree.setWordWrap(True)
        self.tree.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.delegate = CellDelegate(self)
        self.tree.setItemDelegate(self.delegate)
        self.tree.files_dropped.connect(self._on_files_dropped)
        self.tree.rows_moved.connect(lambda t, w: QTimer.singleShot(0, lambda: self._on_rows_moved(t, w)))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        h = self.tree.header()
        h.clicked_ccy.connect(self._choose_conv_ccy)
        h.setContextMenuPolicy(Qt.CustomContextMenu)
        h.customContextMenuRequested.connect(self._header_menu)
        self._relayout = QTimer(self)        # 열 폭을 직접 바꾸면 행 높이 다시 계산
        self._relayout.setSingleShot(True)
        self._relayout.setInterval(120)
        self._relayout.timeout.connect(self.tree.doItemsLayout)
        h.sectionResized.connect(lambda *_: self._relayout.start())
        widths = {"item_no": 64, "step": 52, "code": 120, "part_name": 250, "image": IMG_BOX.width() + 14,
                  "drawing": 110, "material": 160, "size": 220, "finish": 200, "etc": 190, "category": 115,
                  "qty": 55, "vendor": 130, "others": 220, "tool": 100, "mold_code": 100, "quote_price": 140,
                  "unit_price": 140, "set_price": 120, "set_price_conv": 110, "surface": 95,
                  "volume": 95, "density": 95, "weight": 80, "total_weight": 115, "item_type": 110}
        for k, w in widths.items():
            self.tree.setColumnWidth(COL_INDEX[k], w)
        for k in HIDDEN_BY_DEFAULT:
            h.setSectionHidden(COL_INDEX[k], True)
        cl.addWidget(self.tree, 1)
        self.apply_theme(rebuild=False)

        self._update_conv_header()
        self.refresh_bom_list()

    # ------------------------------------------------------------------ 공통
    def _vsep(self) -> QFrame:
        f = QFrame(objectName="vsep")
        f.setFixedSize(1, 22)
        return f

    def _opt_button(self, a: QAction, text=False) -> QToolButton:
        b = QToolButton(objectName="abtn")
        b.setDefaultAction(a)
        b.setIconSize(QSize(18, 18))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _act(self, tb, label, fn, shortcut=None, tip=None, icon=None, text=True):
        """액션 바 버튼. text=False 면 아이콘만 (이름은 마우스를 올리면 표시). tb=None 이면 액션만."""
        a = QAction(label, self)
        self.acts[label] = a
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        a.setToolTip(f"{tip or label}" + (f"  ({shortcut})" if shortcut else ""))
        a.triggered.connect(fn)
        self.addAction(a)
        if icon:
            a.setProperty("icon_kind", icon)
            self._tb_icons.append(a)
        if isinstance(tb, ActionBar):
            tb.add_action(a, text)
        elif tb is not None:
            tb.addAction(a)
        return a

    def apply_theme(self, rebuild=True):
        from ..ui import icons as sp_icons
        k = theme.tokens
        self._lock_icons = {True: sp_icons.icon("lock", k["warn"], 18), False: sp_icons.icon("unlock", k["sub"], 18)}
        for b in getattr(self, "list_buttons", []):
            kind = b.property("icon_kind")
            b.setIcon(sp_icons.icon("trash" if kind == "restore" else kind, k["mut"], 20))
            if kind == "restore":
                b.setIcon(sp_icons.badge_icon(k["mut"], "trash", 20))
        if hasattr(self, "export_btn"):
            self.export_btn.setIcon(sp_icons.icon("export", "#ffffff", 16))
        for a in getattr(self, "_tb_icons", []):
            a.setIcon(sp_icons.icon(a.property("icon_kind"), k["mut"], 18))
        if hasattr(self, "_search_icon"):
            self._search_icon.setIcon(sp_icons.icon("search", k["sub"], 16))
        if hasattr(self, "tool_badge"):
            self.tool_badge.setIcon(sp_icons.icon("bom", k["ink"], 20))
            self._grip.setPixmap(sp_icons.pixmap("grip", k["sub"], 14))
            for d in getattr(self, "docks", {}).values():
                d.apply_icons()
            if hasattr(self, "ws_btn"):
                self._apply_ws_icon()
            for g in self.panel_groups.values():
                g.menu_btn.setIcon(sp_icons.icon("menu", k["sub"], 16))
        close_png = _close_png(k["sub"])
        close_hover = _close_png(k["ink"], "h")
        self.setStyleSheet(f"""
        QFrame#hsep, QFrame#vsep {{ background:{k['line']}; border:none; }}
        QToolButton#quiet {{ border:none; border-radius:6px; background:transparent; }}
        QToolButton#quiet:hover {{ background:{k['hover']}; }}
        QToolButton#quiet:pressed {{ background:{k['tagbg']}; }}
        QFrame#optbar {{ background:{k['chrome']}; border:none; border-bottom:1px solid {k['line']}; }}
        QLabel#ratechip {{ color:{k['mut']}; font-size:9pt; }}
        QFrame#tabrow {{ background:{k['chrome']}; border:none; border-bottom:1px solid {k['line']}; }}
        QTabBar#doctabs {{ background:transparent; }}
        QTabBar#doctabs::tab {{ background:transparent; color:{k['sub']}; border:none; border-right:1px solid {k['line']};
                                padding:7px 8px 7px 14px; min-width:90px; max-width:280px; }}
        QTabBar#doctabs::tab:selected {{ background:{k['canvas']}; color:{k['ink']}; }}
        QTabBar#doctabs::tab:hover:!selected {{ background:{k['hover']}; color:{k['mut']}; }}
        QTabBar#doctabs::close-button {{ image:url({close_png}); subcontrol-position:right; margin:2px; }}
        QTabBar#doctabs::close-button:hover {{ image:url({close_hover}); background:{k['hover']}; border-radius:4px; }}
        QWidget#canvas {{ background:{k['canvas']}; }}
        QFrame#taskbar {{ background:{k['raised']}; border:1px solid {k['line2']}; border-radius:10px; }}
        QFrame#taskbar QLabel#grip {{ background:transparent; }}
        QToolButton#abtn {{ border:none; border-radius:6px; padding:5px 8px; color:{k['ink']};
                            background:transparent; }}
        QToolButton#abtn:hover {{ background:{k['hover']}; }}
        QToolButton#abtn:pressed {{ background:{k['tagbg']}; }}
        QLineEdit#bomsearch {{ border-radius:8px; background:{k['input']}; border:1px solid {k['line2']};
                               padding:4px 8px; }}
        QLineEdit#bomsearch:focus {{ border:2px solid {k['acc']}; padding:3px 7px; }}
        QComboBox#spcombo {{ background:{k['input']}; color:{k['ink']}; border:1px solid {k['line2']};
                             border-radius:8px; padding:3px 10px; min-height:20px; }}
        QComboBox#spcombo:hover {{ border-color:{k['sub']}; }}
        QComboBox#spcombo QAbstractItemView {{ background:{k['panel']}; color:{k['ink']}; border:1px solid {k['line2']};
                                               selection-background-color:{k['tagbg']}; outline:0; }}
        QLabel#totals {{ background:transparent; border:none; padding:0 10px; font-size:9pt; color:{k['mut']}; }}
        QSplitter#dock {{ background:{k['line']}; }}
        QSplitter::handle {{ background:{k['line']}; }}
        QTabWidget#pgroup::pane {{ border:none; background:{k['chrome']}; }}
        QTabWidget#pgroup {{ background:{k['chrome']}; }}
        QTabWidget#pgroup QTabBar {{ background:{k['chrome']}; }}
        QTabWidget#pgroup QTabBar::tab {{ background:{k['chrome']}; color:{k['sub']}; border:none;
                                          border-bottom:2px solid transparent; padding:8px 4px 6px 4px;
                                          margin:0 8px 0 10px; font-size:9pt; }}
        QTabWidget#pgroup QTabBar::tab:selected {{ color:{k['ink']}; font-weight:bold;
                                                   border-bottom:2px solid {k['ink']}; }}
        QTabWidget#pgroup QTabBar::tab:hover:!selected {{ color:{k['mut']}; }}
        QToolButton#pmenu {{ border:none; border-radius:4px; background:transparent; margin-right:4px; }}
        QToolButton#pmenu:hover {{ background:{k['hover']}; }}
        QToolButton#pmenu::menu-indicator {{ image:none; width:0; }}
        QWidget#ppage, QScrollArea#pscroll {{ background:{k['chrome']}; border:none; }}
        QLabel#psection {{ color:{k['ink']}; font-weight:bold; font-size:9.5pt; padding:6px 0 4px 0; }}
        QLabel#sidetitle {{ color:{k['mut']}; font-size:9pt; font-weight:bold; }}
        QLabel#sidecount {{ color:{k['sub']}; font-size:8.5pt; }}
        QLabel#flabel {{ color:{k['sub']}; font-size:8.5pt; padding-top:5px; }}
        QLabel#ratevalue {{ color:{k['ink']}; }}
        QLabel#info {{ background:{k['chrome']}; color:{k['mut']}; }}
        QListWidget#bomlist {{ background:transparent; border:none; outline:0; }}
        QListWidget#history {{ background:{k['chrome']}; border:none; outline:0; color:{k['mut']}; padding:6px; }}
        QListWidget#history::item {{ padding:6px 8px; border-radius:6px; }}
        QListWidget#history::item:hover {{ background:{k['hover']}; }}
        QListWidget#history::item:selected {{ background:{k['tagbg']}; color:{k['ink']}; }}
        QTreeView {{ border:1px solid {k['line']}; }}
        QMainWindow#bomws {{ background:{k['canvas']}; }}
        QMainWindow#bomws::separator {{ background:{k['line']}; width:1px; height:1px; }}
        QMainWindow#bomws::separator:hover {{ background:{k['acc']}; }}
        QToolBar#optbar_tb {{ background:{k['chrome']}; border:none; border-bottom:1px solid {k['line']};
                              padding:0; spacing:0; }}
        QToolBar#optbar_tb::handle {{ width:10px; margin:10px 0 10px 4px;
                                      border-left:2px dotted {k['sub']}; }}
        QDockWidget {{ color:{k['ink']}; }}
        QFrame#docktitle {{ background:{k['chrome']}; border:none; border-top:1px solid {k['line']}; }}
        QFrame#docktitle QLabel {{ background:transparent; }}
        QToolButton#dfold {{ border:none; background:transparent; border-radius:3px; }}
        QToolButton#dfold:hover {{ background:{k['hover']}; }}
        QWidget#dstrip {{ background:{k['chrome']}; }}
        QToolButton#dstripbtn {{ border:none; border-radius:6px; background:transparent; }}
        QToolButton#dstripbtn:hover {{ background:{k['hover']}; }}
        """)
        if hasattr(self, "history"):
            self.refresh_history()
        if hasattr(self, "bom_list"):
            for i in range(self.bom_list.count()):
                it = self.bom_list.item(i)
                bom = self.store.get_bom(it.data(ROLE_ID))
                it.setIcon(self._lock_icons[bool(bom and bom["locked"])])
        pal = self.tree.palette()
        for grp in (pal.ColorGroup.Active, pal.ColorGroup.Inactive):
            pal.setColor(grp, pal.ColorRole.Highlight, theme.c("select_bg"))
            pal.setColor(grp, pal.ColorRole.HighlightedText, theme.c("select_text"))
        self.tree.setPalette(pal)
        self.tree.header().viewport().update()
        if rebuild and self.bom_id:
            self._rebuild_tree(None, self._expanded_ids())

    def material_choices(self) -> list[str]:
        return self.store.material_names()

    def choices(self, key) -> list[str]:
        if key == "material":
            return self.material_choices()
        if key == "finish":
            return self.store.finish_names()
        return CHOICES.get(key, [])

    def finish_used_by(self, finish: str) -> str:
        """FINISH 적용 부품: 'FINISH 목록'에서 직접 지정한 값"""
        return (self.finish_parts.get(finish) or "").strip()

    def finish_tips(self) -> dict[str, str]:
        return {f: f"적용 부품 : {self.finish_used_by(f) or '(지정 안 됨)'}" for f in self.store.finish_names()}

    def edit_finish_parts(self, finish: str):
        """표의 FINISH 칸에서 바로 적용 부품 지정"""
        if not finish:
            return
        rows = [(r["name"], r["parts"] or "") for r in self.store.finish_rows()]
        cur = dict(rows).get(finish, "")
        text, ok = QInputDialog.getMultiLineText(self, "적용 부품 지정", f"FINISH : {finish}\n\n적용 부품", cur)
        if not ok:
            return
        if finish in dict(rows):
            rows = [(n, text.strip() if n == finish else p) for n, p in rows]
        else:
            rows.append((finish, text.strip()))
        self.store.replace_finishes(rows)
        self.finish_parts = self.store.finish_parts()
        self.refresh_calc()

    def edit_finishes(self):
        d = FinishDialog(self.store, self)
        if d.exec() == QDialog.Accepted:
            self.finish_parts = self.store.finish_parts()
            self.refresh_calc()

    # ------------------------------------------------------------------ BOM 목록
    def refresh_bom_list(self, select_id=None):
        self.bom_list.blockSignals(True)
        self.bom_list.clear()
        sel_row = 0
        for i, r in enumerate(self.store.list_boms()):
            it = QListWidgetItem(r["title"] or "(no name)")
            it.setData(ROLE_ID, r["id"])
            it.setIcon(self._lock_icons[bool(r["locked"])])
            it.setToolTip(("🔒 잠김 - 삭제할 수 없음 (자물쇠 클릭으로 해제)" if r["locked"] else
                           "자물쇠를 클릭하면 잠급니다") +
                          f"\n{r['model']}\n{r['bom_date']}\n수정: {r['updated_at']}")
            self.bom_list.addItem(it)
            if r["id"] == (select_id or self.bom_id):
                sel_row = i
        self.bom_list.blockSignals(False)
        if hasattr(self, "side_count"):
            self.side_count.setText(f"{self.bom_list.count()}개")
        self._sync_doc_tabs()
        if self.bom_list.count():
            self.bom_list.setCurrentRow(sel_row)
            self._on_bom_selected(self.bom_list.currentItem(), None)
        else:
            self.bom_id = None
            self.load_bom()

    def _on_bom_selected(self, cur, _prev):
        if cur is None:
            return
        self.bom_id = cur.data(ROLE_ID)
        self._open_doc(self.bom_id)
        self.load_bom()

    # ------------------------------------------------------------------ 문서 탭 (포토샵처럼 여러 BOM 열기)
    def _doc_index(self, bom_id) -> int:
        for i in range(self.doc_tabs.count()):
            if self.doc_tabs.tabData(i) == bom_id:
                return i
        return -1

    def _add_doc_tab(self, bom_id) -> int:
        i = self._doc_index(bom_id)
        if i >= 0:
            return i
        bom = self.store.get_bom(bom_id)
        if not bom:
            return -1
        self.doc_tabs.blockSignals(True)
        i = self.doc_tabs.addTab(bom["title"] or "(no name)")
        self.doc_tabs.setTabData(i, bom_id)
        self.doc_tabs.setTabToolTip(i, f"{bom['title']}\n{bom['model'] or ''}")
        self.doc_tabs.blockSignals(False)
        return i

    def _open_doc(self, bom_id):
        i = self._add_doc_tab(bom_id)
        if i >= 0 and self.doc_tabs.currentIndex() != i:
            self.doc_tabs.blockSignals(True)
            self.doc_tabs.setCurrentIndex(i)
            self.doc_tabs.blockSignals(False)

    def _select_in_list(self, bom_id):
        for r in range(self.bom_list.count()):
            if self.bom_list.item(r).data(ROLE_ID) == bom_id:
                self.bom_list.setCurrentRow(r)
                return True
        return False

    def _on_doc_tab(self, i):
        if i < 0:
            return
        bid = self.doc_tabs.tabData(i)
        if bid != self.bom_id:
            self._select_in_list(bid)

    def _close_doc_tab(self, i):
        self.doc_tabs.removeTab(i)          # 지금 탭을 닫으면 옆 탭이 열린다 (currentChanged)
        if self.doc_tabs.count() == 0:
            self.bom_list.blockSignals(True)
            self.bom_list.setCurrentRow(-1)
            self.bom_list.clearSelection()
            self.bom_list.blockSignals(False)
            self.bom_id = None
            self.load_bom()

    def _sync_doc_tabs(self):
        """목록이 바뀌면 탭 이름을 맞추고 지워진 BOM 탭은 닫는다."""
        if not hasattr(self, "doc_tabs"):
            return
        names = {self.bom_list.item(r).data(ROLE_ID): self.bom_list.item(r).text()
                 for r in range(self.bom_list.count())}
        self.doc_tabs.blockSignals(True)
        for i in reversed(range(self.doc_tabs.count())):
            bid = self.doc_tabs.tabData(i)
            if bid not in names:
                self.doc_tabs.removeTab(i)
            else:
                self.doc_tabs.setTabText(i, names[bid])
        self.doc_tabs.blockSignals(False)

    def close_current_doc(self):
        i = self.doc_tabs.currentIndex()
        if i >= 0:
            self._close_doc_tab(i)

    def open_doc_ids(self) -> list[int]:
        return [self.doc_tabs.tabData(i) for i in range(self.doc_tabs.count())]

    def _bom_list_menu(self, pos):
        m = QMenu(self)
        m.addAction("File name 변경", self._rename_bom)
        m.addAction("복제", self.duplicate_bom)
        m.addAction("엑셀 내보내기", self.export_excel)
        bom = self.store.get_bom(self.bom_id) if self.bom_id else None
        m.addAction("잠금 해제" if bom and bom["locked"] else "잠금", self.toggle_lock)
        m.addSeparator()
        m.addAction("삭제 (휴지통으로)", self.delete_bom)
        m.addAction("휴지통 열기", self.open_trash)
        m.exec(self.bom_list.mapToGlobal(pos))

    def _rename_bom(self):
        if self.bom_id is None:
            return
        name, ok = QInputDialog.getText(self, "File name 변경", "File name", text=self.f_title.text())
        if ok and name.strip():
            self._save_header("title", name.strip())
            self.f_title.setText(name.strip())

    def new_bom(self):
        name, ok = QInputDialog.getText(self, "새 BOM", "File name")
        if not ok or not name.strip():
            return
        bid = self.store.create_bom(name.strip(), bom_date=QDate.currentDate().toString("yyyy.MM.dd"))
        self.refresh_bom_list(bid)
        d = QDate.currentDate()
        self.fx_year.setCurrentText(str(d.year()))
        self.fx_month.setCurrentText(f"{d.month():02d}")
        self.fetch_fx()

    def duplicate_bom(self):
        if self.bom_id is None:
            return
        name, ok = QInputDialog.getText(self, "BOM 복제", "새 File name", text=self.f_title.text() + "_copy")
        if ok and name.strip():
            self.refresh_bom_list(self.store.duplicate_bom(self.bom_id, name.strip()))

    def delete_bom(self):
        if self.bom_id is None:
            return
        bom = self.store.get_bom(self.bom_id)
        if bom["locked"]:
            QMessageBox.information(self, "잠긴 BOM", f"'{bom['title']}' 은(는) 잠겨 있어 삭제할 수 없습니다.\n"
                                                    "먼저 잠금을 해제해 주세요.")
            return
        if QMessageBox.question(self, "삭제", f"'{bom['title']}' BOM을 휴지통으로 옮길까요?\n"
                                              "휴지통에서 다시 복구할 수 있습니다.") != QMessageBox.Yes:
            return
        self.store.move_to_trash(self.bom_id)
        self.bom_id = None
        self.refresh_bom_list()
        self.status.emit("휴지통으로 옮겼습니다.")

    def toggle_lock(self, bom_id=None):
        bom_id = bom_id or self.bom_id
        if bom_id is None:
            return
        bom = self.store.get_bom(bom_id)
        self.store.set_locked(bom_id, not bom["locked"])
        # 목록의 아이콘만 바꿈 (선택/편집 중인 BOM 은 그대로)
        for i in range(self.bom_list.count()):
            it = self.bom_list.item(i)
            if it.data(ROLE_ID) == bom_id:
                it.setIcon(self._lock_icons[not bom["locked"]])
                it.setToolTip(("🔒 잠김 - 삭제할 수 없음 (자물쇠 클릭으로 해제)" if not bom["locked"] else
                               "자물쇠를 클릭하면 잠급니다") +
                              f"\n{bom['model']}\n{bom['bom_date']}\n수정: {bom['updated_at']}")
        self.status.emit(f"'{bom['title']}' " + ("잠금 해제" if bom["locked"] else "잠금 (삭제 불가)"))

    def open_trash(self):
        d = TrashDialog(self.store, self)
        d.exec()
        if d.restored_id:
            self.refresh_bom_list(d.restored_id)

    # ------------------------------------------------------------------ 하나은행 환율
    def fetch_fx(self):
        if self.bom_id is None:
            return
        y, m = int(self.fx_year.currentText()), int(self.fx_month.currentText())
        ym = f"{y:04d}{m:02d}"
        today = QDate.currentDate()
        cached = self.store.get_fx(ym)
        # 지난 달 자료는 한 번 받으면 바뀌지 않으므로 저장된 값 사용, 이번 달은 매번 새로 조회
        if cached and (y, m) != (today.year(), today.month()):
            self._apply_fx(ym, cached)
            return
        self.fx_btn.setEnabled(False)
        self.fx_btn.setText("조회 중…")
        bom_id = self.bom_id
        self._fx_thread = FxWorker(y, m)
        self._fx_thread.result.connect(lambda rates, err: self._fx_done(bom_id, ym, rates, err))
        self._fx_thread.start()

    def _fx_done(self, bom_id, ym, rates, err):
        self.fx_btn.setEnabled(True)
        self.fx_btn.setText("하나은행 월 평균 기준 적용")
        if err:
            cached = self.store.get_fx(ym)
            if cached and bom_id == self.bom_id:
                self._apply_fx(ym, cached)
                self.status.emit(f"하나은행 연결 실패 - 저장해 둔 {ym[:4]}.{ym[4:]} 환율 사용 ({err})")
                return
            QMessageBox.warning(self, "환율 조회 실패", f"{err}\n\n'환율 설정'에서 직접 입력할 수 있습니다.")
            return
        self.store.save_fx(ym, rates)
        if bom_id == self.bom_id:
            self._apply_fx(ym, rates)

    def _apply_fx(self, ym, rates):
        self.store.apply_fx_to_bom(self.bom_id, ym, rates)
        self._update_rate_label()
        self.refresh_calc()
        self.status.emit(f"하나은행 {ym[:4]}년 {ym[4:]}월 월평균 환율 적용: " +
                         ", ".join(f"{c} {fmt_number(rates[c], 2)}" for c in ("USD", "CNY") if c in rates))

    def import_excel(self):
        f, _ = QFileDialog.getOpenFileName(self, "BOM 엑셀 선택", "", "Excel (*.xlsx *.xlsm)")
        if not f:
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            title, header, rates, items = excel_io.import_bom(f)
            bid = self.store.save_imported(title, header, rates, items)
        except Exception as e:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "가져오기 실패", str(e))
            return
        QGuiApplication.restoreOverrideCursor()
        n_img = sum(len(i.images) for i in items)
        self.refresh_bom_list(bid)
        self.status.emit(f"가져오기 완료: 품목 {len(items)}개, 그림 {n_img}개")

    def export_excel(self):
        if self.bom_id is None:
            return
        bom = self.store.get_bom(self.bom_id)
        safe = "".join(ch for ch in (bom["title"] or "BOM") if ch not in '\\/:*?"<>|')
        f, _ = QFileDialog.getSaveFileName(self, "엑셀로 내보내기", f"{safe}.xlsx", "Excel (*.xlsx)")
        if not f:
            return
        images, files = {}, {}
        for it in self.items:
            imgs = [("image", bytes(r["data"])) for r in self.store.get_images(it.id) if r["kind"] == "image"][:1]
            if imgs:
                images[it.id] = imgs
            fl = self.store.get_files(it.id, with_data=True)
            if fl:   # PDF / DWG 등은 DRAWING 칸에 개체로 삽입
                files[it.id] = [(r["filename"], bytes(r["data"])) for r in fl]
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            excel_io.export_bom(f, bom, self.store.get_rates(self.bom_id), self.items, images, files,
                                exclude=excel_io.export_keys_excluded(self.hidden_keys()),
                                total_ccy=self.conv_ccy, rate_ym=bom["rate_ym"] or "")
        except PermissionError:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "저장 실패", "파일이 엑셀에서 열려 있는지 확인해 주세요.")
            return
        except Exception as e:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "저장 실패", str(e))
            return
        QGuiApplication.restoreOverrideCursor()
        hid = self.hidden_keys()
        self.status.emit(f"저장됨: {f}" + (f"  (숨긴 열 {len(hid)}개 제외)" if hid else ""))

    # ------------------------------------------------------------------ 헤더/환율
    def _save_header(self, key, value):
        if self.bom_id is None or self._loading:
            return
        bom = self.store.get_bom(self.bom_id)
        if bom[key] == value:
            return
        self.store.update_bom(self.bom_id, **{key: value})
        if key == "title":
            cur = self.bom_list.currentItem()
            if cur:
                cur.setText(value)
            i = self._doc_index(self.bom_id)
            if i >= 0:
                self.doc_tabs.setTabText(i, value)

    def edit_rates(self):
        if self.bom_id is None:
            return
        d = RatesDialog(self.store.get_rates(self.bom_id), self)
        if d.exec() == QDialog.Accepted:
            self.store.replace_rates(self.bom_id, d.result_rows())
            self._update_rate_label()
            self.refresh_calc()

    def _update_rate_label(self):
        rows = self.store.get_rates(self.bom_id) if self.bom_id else []
        rows = [r for r in rows if r["currency"] in ("USD", "CNY")] + \
            [r for r in rows if r["currency"] not in ("USD", "CNY")]
        txt = " &nbsp; ".join(f"<b>{r['currency']}</b> 1 = {fmt_number(r['krw_per_unit'], 2)} KRW" for r in rows)
        self.rate_label.setText(txt or "<i>환율 없음 - 기준 월을 고르고 '적용'</i>")
        k = theme.tokens
        chip = " &nbsp;·&nbsp; ".join(f"<span style='color:{k['sub']}'>{r['currency']}</span> "
                                      f"{fmt_number(r['krw_per_unit'], 2)}" for r in rows[:2])
        self.rate_chip.setText(chip)
        bom = self.store.get_bom(self.bom_id) if self.bom_id else None
        ym = (bom["rate_ym"] if bom else "") or ""
        if len(ym) == 6:
            self.fx_year.setCurrentText(ym[:4])
            self.fx_month.setCurrentText(ym[4:])
        self.rates = self.store.rate_map(self.bom_id) if self.bom_id else {"KRW": 1.0}

    # ------------------------------------------------------------------ 트리
    def load_bom(self, keep_selection_ids=None, expanded_ids=None):
        self._close_editor()
        self._loading = True
        bom = self.store.get_bom(self.bom_id) if self.bom_id else None
        for w, key in [(self.f_title, "title"), (self.f_model, "model"), (self.f_code, "sec_code"),
                       (self.f_note, "note")]:
            w.setText(bom[key] if bom else "")
            w.setEnabled(bom is not None)
        raw_date = ((bom["bom_date"] if bom else "") or "").strip().replace("-", ".").replace("/", ".")
        d = QDate.fromString(raw_date, "yyyy.MM.dd")
        if not d.isValid():
            d = QDate.fromString(raw_date, "yyyy.M.d")
        self.f_date.setDate(d if d.isValid() else QDate.currentDate())
        self.f_date.setEnabled(bom is not None)
        self._update_rate_label()
        self.items = self.store.load_items(self.bom_id) if bom else []
        self.finish_parts = self.store.finish_parts()
        if self._undo_bom != self.bom_id:     # 다른 BOM 으로 바꾸면 되돌리기 기록 초기화
            self._undo.clear()
            self._redo.clear()
            self._undo_bom = self.bom_id
            self.refresh_history()
        self._loading = False
        self._rebuild_tree(keep_selection_ids, expanded_ids)

    def _close_editor(self):
        """열린 셀 편집기를 먼저 확정해서 닫는다 (트리 재구성 중 크래시 방지)."""
        self.delegate.finish_editing()

    def _reload_media(self):
        self.thumb_cache.clear()
        if self.bom_id:
            for iid, data in self.store.first_image_map(self.bom_id).items():
                pm = QPixmap()
                pm.loadFromData(bytes(data))
                self.thumb_cache[iid] = pm.scaled(IMG_BOX * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.image_counts = self.store.image_counts(self.bom_id)
            self.files_cache = self.store.file_map(self.bom_id)
        else:
            self.image_counts, self.files_cache = {}, {}

    def _rebuild_tree(self, keep_selection_ids=None, expanded_ids=None):
        self._close_editor()
        self._loading = True
        compute_levels(self.items)
        self._reload_media()
        self.tree.clear()
        parents = tree_parents(self.items)
        nodes: list[QTreeWidgetItem] = []
        for i, it in enumerate(self.items):
            p = parents[i]
            node = QTreeWidgetItem(nodes[p] if p is not None else self.tree)
            node.setData(0, ROLE_ID, it.id)
            node.setFlags(node.flags() | Qt.ItemIsEditable)
            self._fill_node(node, it)
            nodes.append(node)
        if self.bom_id:   # 맨 아래 '＋ 부품 추가' 행
            add = QTreeWidgetItem(self.tree)
            add.setData(0, ROLE_ADD, True)
            add.setFlags(Qt.ItemIsEnabled)
            add.setFirstColumnSpanned(True)
            add.setToolTip(0, "마지막 부품 아래에 추가 (No. 자동 +1, TYPE 부터 입력)")
        if expanded_ids is None:
            self.tree.expandAll()
        else:
            for node, it in zip(nodes, self.items):
                node.setExpanded(it.id in expanded_ids)
        if keep_selection_ids:
            for node, it in zip(nodes, self.items):
                if it.id in keep_selection_ids:
                    node.setSelected(True)
                    self.tree.setCurrentItem(node)
                    self.tree.scrollToItem(node)
        self._loading = False
        self.apply_filter()
        self.fit_columns()
        self.refresh_totals()

    def _money(self, ccy: str, v: float | None, digits=2) -> str:
        if v is None:
            return ""
        return f"{ccy} {fmt_number(v, 0 if ccy == 'KRW' else digits)}".strip()

    def set_amount(self, it: BomItem) -> tuple[str, float | None]:
        """Set 금액 (Set 통화가 지정되면 환산)"""
        uccy = (it.get("currency") or "").upper()
        sccy = (it.get("set_ccy") or "").upper() or uccy
        return sccy, convert(it.set_price(), uccy or "KRW", sccy or "KRW", self.rates)

    def conv_amount(self, it: BomItem) -> float | None:
        return convert(it.set_price(), (it.get("currency") or "KRW"), self.conv_ccy, self.rates)

    def _fill_node(self, node: QTreeWidgetItem, it: BomItem):
        is_assy = bool(it.get("step"))
        for c, key in enumerate(COL_KEYS):
            tip = ""
            if key in ("image", "drawing"):
                txt = ""
            elif key == "total_weight":
                txt = fmt_number(it.total_weight(), 2)
            elif key == "set_price":
                sccy, v = self.set_amount(it)
                txt = self._money(sccy, v)
                if it.set_price() is not None and v is None:
                    txt, tip = "환율 필요", f"{it.get('currency')} → {sccy} 환율을 '환율 설정'에 입력하세요"
            elif key == "set_price_conv":
                v = self.conv_amount(it)
                txt = self._money(self.conv_ccy, v)
                if it.set_price() is not None and v is None:
                    txt = "환율 필요"
            elif key == "weight" and not it.get("weight") and it.weight_num() is not None:
                txt = fmt_number(it.weight_num(), 2) + " *"
                tip = "Volume × Density ÷ 1000 으로 자동 계산"
            elif key == "qty" and it.get("qty").startswith("="):
                txt = fmt_number(it.qty_num())
                tip = f"수식: {it.get('qty')}"
            elif key in COST_CCY_KEY:
                amt = it.get(key)
                n = to_number(amt)
                ccy = it.get(COST_CCY_KEY[key])
                amt_txt = fmt_number(n, 0 if ccy == "KRW" else 4) if n is not None and not amt.startswith("=") else amt
                txt = f"{ccy} {amt_txt}".strip() if amt else ""
            else:
                txt = it.get(key)
                if key == "finish" and txt:
                    tip = f"적용 부품 : {self.finish_used_by(txt) or '(지정 안 됨 - 오른쪽 클릭으로 지정)'}"
                if key in NUMERIC and txt and to_number(txt) is not None and not txt.startswith("="):
                    txt = fmt_number(to_number(txt), 3)
            node.setText(c, txt)
            node.setToolTip(c, tip)
            node.setTextAlignment(c, Qt.AlignCenter)   # 모든 칸 가운데 정렬
            node.setBackground(c, QBrush())   # 음영 없음
        f = QFont()
        f.setBold(is_assy)
        node.setFont(COL_INDEX["part_name"], f)
        node.setFont(COL_INDEX["step"], f)

    def _choose_conv_ccy(self):
        m = QMenu(self)
        for c in CURRENCIES:
            a = m.addAction(f"({c})")
            a.setCheckable(True)
            a.setChecked(c == self.conv_ccy)
            a.triggered.connect(lambda _=False, c=c: self.set_conv_ccy(c))
        h = self.tree.header()
        col = COL_INDEX["set_price_conv"]
        m.exec(h.mapToGlobal(QPoint(h.sectionViewportPosition(col), h.height())))

    def set_conv_ccy(self, ccy: str):
        self.conv_ccy = ccy
        self._settings.setValue("bom/conv_ccy", ccy)
        self._update_conv_header()
        self.refresh_calc()

    def _update_conv_header(self):
        h = self.tree.header()
        h.subs[COL_INDEX["set_price_conv"]] = f"({self.conv_ccy}) ▾"
        h.viewport().update()

    def _item_of(self, node) -> tuple[int, BomItem] | tuple[None, None]:
        if node is None:
            return None, None
        iid = node.data(0, ROLE_ID)
        for i, it in enumerate(self.items):
            if it.id == iid:
                return i, it
        return None, None

    @staticmethod
    def _edit_label(key, it) -> str:
        head = next((c[1] for c in COLUMNS if c[0] == key), key)
        name = (it.get("part_name") or it.get("code") or "").strip()
        return f"{head} 수정" + (f" · {name[:18]}" if name else "")

    def set_value(self, node, key, new):
        """셀 편집기에서 값이 확정될 때 호출"""
        if self._loading:
            return
        _, it = self._item_of(node)
        if it is None or it.get(key) == new:
            return
        snap = self._edit_snap
        if snap is None:
            self._push_undo(label=self._edit_label(key, it))
        elif snap is not False:          # 한 번의 편집(통화+금액 등)은 한 번에 되돌림
            self._push_undo(entry=snap, label=self._edit_label(key, it))
            self._edit_snap = False
        it.values[key] = new
        self.store.update_item_field(it.id, key, new)
        self.store.touch(self.bom_id)
        if key == "material" and not it.get("density"):
            d = self.store.material_density(new)
            if d:
                it.values["density"] = str(d)
                self.store.update_item_field(it.id, "density", str(d))
        if key == "vendor":
            self.store.sync_vendors([new])
        if key == "code" and code_prefix(it):
            # CODE 첫 글자 T / S / M 규칙으로 자리 정리
            QTimer.singleShot(0, lambda: self._reorder_by_code([it.id]))
            return
        if key == "step":  # 트리 구조가 바뀌므로 편집기가 닫힌 뒤 다시 그림
            if code_prefix(it):
                QTimer.singleShot(0, lambda: self._reorder_by_code([it.id]))
            else:
                QTimer.singleShot(0, lambda: self._commit_structure([it.id]))
            return
        self._fill_node(node, it)
        self.fit_columns([key] + ([COST_CCY_KEY.get(key)] if key in COST_CCY_KEY else []) +
                         (["set_price", "set_price_conv"] if key in ("unit_price", "currency", "qty", "set_ccy") else []))
        self.refresh_totals()

    @staticmethod
    def _depth(node) -> int:
        d = 0
        while node is not None and node.parent() is not None:
            node = node.parent()
            d += 1
        return d

    def fit_columns(self, keys=None):
        """열 폭을 글자 길이에 맞춰 자동 조절 (조금 여유를 두고, 너무 길면 줄바꿈)"""
        tree = self.tree
        fm = tree.fontMetrics()
        bf = QFont(tree.font())
        bf.setBold(True)
        bfm = QFontMetrics(bf)
        nodes = [n for n in self._all_nodes() if not n.data(0, ROLE_ADD)]
        max_depth = max((self._depth(n) for n in nodes), default=0)
        for c, key in enumerate(COL_KEYS):
            if keys is not None and key not in keys:
                continue
            if key == "image":
                w = IMG_BOX.width() + 14
            elif key == "drawing":
                w = 110
            else:
                sub = tree.header().subs.get(c, "")
                w = max(bfm.horizontalAdvance(line) for line in sub.split("\n")) + 20
                for n in nodes:
                    f = n.font(c)
                    m = QFontMetrics(f) if f.bold() else fm
                    for line in n.text(c).split("\n"):
                        w = max(w, m.horizontalAdvance(line) + CELL_PAD + 10)
                if c == tree.treePosition():
                    w += tree.indentation() * (max_depth + 1)
                mn = COL_MIN_W.get(key, 48)
                if key == "code":
                    mn = max(mn, bfm.horizontalAdvance(CODE_SAMPLE) + CELL_PAD + 12)
                mx = max(fm.horizontalAdvance(WRAP_SAMPLE) + CELL_PAD + 10, mn)
                if c == tree.treePosition():
                    mx += tree.indentation() * (max_depth + 1)
                w = min(max(w, mn), mx)
            if tree.columnWidth(c) != w:
                tree.setColumnWidth(c, w)
        tree.doItemsLayout()     # 행 높이 다시 계산

    def _on_clicked(self, index):
        """한 번 클릭으로 편집 (Ctrl/Shift 로 여러 칸 선택할 때는 제외)"""
        node = self.tree.itemFromIndex(index)
        if node is not None and node.data(0, ROLE_ADD):
            self.add_last()
            return
        if QApplication.keyboardModifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
            return
        key = COL_KEYS[index.column()]
        if key == "image":
            self.open_images()
        elif key == "drawing":
            self.open_drawings()
        elif key not in CALC_KEYS:
            self.tree.edit(index)

    def _on_hover(self, node, col, pos, gpos):
        if node is None or col < 0 or COL_KEYS[col] != "drawing":
            popup().hide_popup()
            return
        files = self.files_cache.get(node.data(0, ROLE_ID), [])
        rect = self.tree.visualItemRect(node)
        cell = QRect(self.tree.header().sectionViewportPosition(col), rect.top(), self.tree.columnWidth(col),
                     rect.height())
        for fr, br in zip(files, badge_rects(cell, len(files))):
            if br.adjusted(-2, -2, 2, 2).contains(pos):
                popup().show_for(("tbl", fr["id"]), file_preview(self.store, fr["id"], fr["ext"]), fr["filename"],
                                 gpos)
                return
        popup().hide_popup()

    def _on_files_dropped(self, node, col, paths):
        _, it = self._item_of(node)
        if it is None:
            return
        key = COL_KEYS[col] if 0 <= col < len(COL_KEYS) else ""
        imgs = [p for p in paths if p.rsplit(".", 1)[-1].lower() in IMAGE_EXT]
        if key == "image" and imgs:
            data = read_image_file(imgs[0])
            if data:
                self.store.set_single_image(it.id, data)
            self.status.emit("사진 첨부 (품목당 1개)")
        else:
            n = add_files_to_item(self.store, it.id, paths, self)
            self.status.emit(f"도면 {n}개 삽입")
        self._rebuild_tree([it.id], self._expanded_ids())

    def refresh_calc(self):
        for node in self._all_nodes():
            _, it = self._item_of(node)
            if it is not None:
                self._fill_node(node, it)
        self.fit_columns()
        self.refresh_totals()

    def _all_nodes(self):
        out = []

        def walk(n):
            for i in range(n.childCount()):
                c = n.child(i)
                out.append(c)
                walk(c)
        walk(self.tree.invisibleRootItem())
        return out

    def refresh_totals(self):
        if not self.bom_id:
            self.totals.setText("열린 BOM 이 없습니다. 오른쪽 BOM 패널에서 BOM 을 고르거나 '새 BOM' 을 만드세요.")
            self.info.setText(f"<span style='color:{theme.t('sub')}'>열린 BOM 이 없습니다.</span>")
            return
        tw = 0.0
        total = 0.0
        missing = set()
        n_parts = 0
        for it in self.items:
            if not it.get("step"):
                n_parts += 1
            w = it.total_weight()
            if w is not None:
                tw += w
            if it.set_price() is not None:
                v = self.conv_amount(it)
                src = (it.get("currency") or "KRW").upper()
                if v is None and src not in self.rates:
                    missing.add(src)
                elif v is not None:
                    total += v
        if self.conv_ccy not in self.rates:
            missing.add(self.conv_ccy)
        warn = f" <span style='color:#C00'>(환율 필요: {', '.join(sorted(missing))} → '환율 설정')</span>" \
            if missing else ""
        k = theme.tokens

        sep = f"&nbsp;&nbsp;<span style='color:{k['line2']}'>|</span>&nbsp;&nbsp;"
        money = self._money(self.conv_ccy, total)
        self.totals.setText(
            f"<b style='color:{k['ink']}'>{len(self.items)}</b> 행 · 부품 {n_parts}" + sep +
            f"총 중량 <b style='color:{k['ink']}'>{fmt_number(tw, 2)} g</b> ({fmt_number(tw / 1000, 3)} kg)" + sep +
            f"SET 합계 <b style='color:{k['ink']}'>{money}</b>" + warn)
        bom = self.store.get_bom(self.bom_id)
        n_assy = sum(1 for it in self.items if it.get("step"))
        n_img = sum(1 for it in self.items if self.image_counts.get(it.id))
        cats: dict[str, int] = {}
        for it in self.items:
            c = (it.get("category") or "").strip()
            if c:
                cats[c] = cats.get(c, 0) + 1

        def row(label, value):
            return (f"<tr><td style='color:{k['sub']};padding:3px 14px 3px 0'>{label}</td>"
                    f"<td style='color:{k['ink']};padding:3px 0'>{value}</td></tr>")

        big = (f"<div style='color:{k['sub']};font-size:8.5pt'>SET 합계 ({self.conv_ccy})</div>"
               f"<div style='color:{k['ink']};font-size:20pt;font-weight:bold'>{money}</div>"
               f"<div style='color:{k['sub']};font-size:8.5pt;margin-top:10px'>총 중량</div>"
               f"<div style='color:{k['ink']};font-size:15pt;font-weight:bold'>{fmt_number(tw, 2)} g</div>")
        rows = (row("전체 행", f"{len(self.items)}") + row("부품", f"{n_parts}") + row("조립(STEP)", f"{n_assy}") +
                row("사진 있는 행", f"{n_img}") +
                "".join(row(c, f"{n}") for c, n in sorted(cats.items(), key=lambda x: -x[1])[:6]) +
                row("모델", (bom["model"] or "-") if bom else "-") +
                row("수정", (bom["updated_at"] or "-") if bom else "-"))
        self.info.setText(big + f"<table style='margin-top:12px'>{rows}</table>" +
                          (f"<p style='color:{k['neg']}'>환율 필요: {', '.join(sorted(missing))}</p>"
                           if missing else ""))

    # ------------------------------------------------------------------ 필터
    def apply_filter(self):
        q = self.search.text().strip().lower()
        cat = self.cat_filter.currentText()
        cat = "" if cat.startswith("ALL") else cat

        def match(node):
            _, it = self._item_of(node)
            if it is None:
                return False
            if cat and it.get("category") != cat:
                return False
            if q and not any(q in (it.get(k) or "").lower() for k in
                             ("part_name", "code", "material", "vendor", "others", "etc", "size", "finish")):
                return False
            return True

        def walk(node):
            any_visible = False
            for i in range(node.childCount()):
                c = node.child(i)
                if c.data(0, ROLE_ADD):      # '＋ 부품 추가' 줄은 항상 보이게
                    c.setHidden(False)
                    continue
                child_vis = walk(c)
                vis = child_vis or (match(c) if (q or cat) else True)
                c.setHidden(not vis)
                any_visible |= vis
            return any_visible
        walk(self.tree.invisibleRootItem())

    # ------------------------------------------------------------------ 행 편집
    def _selected_indices(self) -> list[int]:
        ids = {n.data(0, ROLE_ID) for n in self.tree.selectedItems()}
        return [i for i, it in enumerate(self.items) if it.id in ids]

    def _expanded_ids(self):
        return {n.data(0, ROLE_ID) for n in self._all_nodes() if n.isExpanded()}

    def _renumber(self):
        for it in renumber(self.items):
            self.store.update_item_field(it.id, "item_no", it.get("item_no"))

    def _reorder_by_code(self, select_ids):
        if self.bom_id is None:
            return
        self.items = code_order(self.items)
        self._renumber()
        self._commit_structure(select_ids)
        self.status.emit("CODE 규칙(T → S → M)으로 순서를 정리했습니다. (Ctrl+Z 로 되돌리기)")

    def _on_rows_moved(self, target, where):
        """끌어서 놓기로 행(하위 포함) 이동 → No. 자동 갱신"""
        sel = self._selected_indices()
        if not sel or self.bom_id is None:
            return
        self._close_editor()
        i = sel[0]
        block = self.items[i:subtree_end(self.items, i)]
        ids = {b.id for b in block}
        _, tgt = self._item_of(target) if target is not None else (None, None)
        if tgt is not None and tgt.id in ids:
            return
        self._push_undo(label="행 이동 (끌어놓기)")
        rest = [it for it in self.items if it.id not in ids]
        if tgt is None:                       # 빈 곳 / '＋ 부품 추가' 위 → 맨 끝
            pos = len(rest)
        else:
            ti = next(k for k, it in enumerate(rest) if it.id == tgt.id)
            if where == int(QAbstractItemView.AboveItem.value if hasattr(QAbstractItemView.AboveItem, "value")
                            else QAbstractItemView.AboveItem):
                pos = ti
            elif target.childCount() and target.isExpanded():
                pos = ti + 1                  # 펼친 조립 행 바로 아래
            else:
                pos = subtree_end(rest, ti)
        self.items = pin_t_codes(rest[:pos] + block + rest[pos:])
        self._renumber()
        self._commit_structure([block[0].id])
        self.status.emit("행을 옮기고 No. 를 다시 매겼습니다.")

    def _commit_structure(self, select_ids):
        exp = self._expanded_ids()
        compute_levels(self.items)
        self.store.save_order(self.items)
        self.store.touch(self.bom_id)
        self._rebuild_tree(select_ids, exp | set(select_ids))

    def _new_item(self, step="", values=None) -> BomItem:
        v = {"part_name": "NEW PART", "qty": "1", "step": step} if values is None else dict(values)
        # 카테고리 필터가 걸려 있으면 새 행도 그 카테고리로 (안 그러면 추가해도 필터에 가려 안 보임)
        cat = self.cat_filter.currentText()
        if not cat.startswith("ALL"):
            v.setdefault("category", cat)
        if self.search.text().strip():   # 검색어 때문에 새 행이 숨지 않게 검색을 비운다
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        return BomItem(bom_id=self.bom_id, values=v)

    def add_row(self):
        if self.bom_id is None:
            return
        self._close_editor()
        sel = self._selected_indices()
        if sel:
            i = sel[-1]
            pos, step = subtree_end(self.items, i), self.items[i].get("step")
        else:
            pos, step = len(self.items), ""
        self._push_undo(label="행 추가")
        it = self._new_item(step)
        self.store.insert_item(it)
        self.items.insert(pos, it)
        self._commit_structure([it.id])
        self._edit_name(it.id)

    def add_child(self):
        sel = self._selected_indices()
        if self.bom_id is None or not sel:
            return
        self._close_editor()
        i = sel[-1]
        if not self.items[i].get("step"):
            QMessageBox.information(self, "하위 추가",
                                    "하위 부품은 STEP 값이 있는 조립 행 아래에만 추가할 수 있습니다.\n"
                                    "먼저 해당 행의 STEP 을 선택해 주세요.")
            return
        self._push_undo(label="하위 추가")
        it = self._new_item("")
        self.store.insert_item(it)
        j = i + 1  # 조립 행 바로 아래 부품들 다음(하위 조립 앞)
        while j < len(self.items) and self.items[j].level > self.items[i].level and not self.items[j].get("step"):
            j += 1
        self.items.insert(j, it)
        self._commit_structure([it.id])
        self._edit_name(it.id)

    def add_last(self):
        """맨 아래 '＋ 부품 추가': No. = 마지막 번호 + 1, TYPE 부터 차례로 입력"""
        if self.bom_id is None:
            return
        self._close_editor()
        no = 1
        for it in reversed(self.items):
            m = re.fullmatch(r"\s*(\d+)\s*", it.get("item_no"))
            if m:
                no = int(m.group(1)) + 1
                break
        self._push_undo(label="행 추가")
        it = self._new_item(values={"item_no": str(no), "qty": "1"})
        self.store.insert_item(it)
        self.items.append(it)
        self._commit_structure([it.id])
        first = next((k for k in self._edit_order() if k == "item_type"), None) or \
            next(iter(self._edit_order()), None)
        if first:
            self._edit_cell(it.id, first)   # TYPE 부터 입력, Enter/Tab 으로 다음 칸

    def _edit_order(self) -> list[str]:
        """화면에 보이는 편집 가능한 칸 (왼쪽 → 오른쪽)"""
        h = self.tree.header()
        cols = sorted(range(len(COL_KEYS)), key=h.visualIndex)
        return [COL_KEYS[c] for c in cols if not h.isSectionHidden(c) and COL_KEYS[c] not in CALC_KEYS]

    def _advance_from(self, iid, col, step):
        """입력 완료 후 같은 행의 다음(또는 이전) 칸 편집을 연다."""
        if self.delegate.active_editor is not None or self.bom_id is None:
            return
        order = self._edit_order()
        key = COL_KEYS[col]
        if key not in order:
            return
        j = order.index(key) + step
        if 0 <= j < len(order):
            self._edit_cell(iid, order[j])

    def _edit_cell(self, iid, key):
        for n in self._all_nodes():
            if n.data(0, ROLE_ID) == iid:
                col = COL_INDEX[key]
                self.tree.scrollToItem(n)
                self.tree.setCurrentItem(n, col)
                self.tree.editItem(n, col)
                return

    # ------------------------------------------------------------------ 되돌리기
    def _snapshot(self) -> dict:
        return {"bom_id": self.bom_id, "items": [(it.id, dict(it.values)) for it in self.items], "media": {}}

    def _push_undo(self, entry=None, media_ids=(), label="편집"):
        if self.bom_id is None:
            return
        entry = entry or self._snapshot()
        entry["label"] = label
        for iid in media_ids:
            entry["media"][iid] = self.store.item_media(iid)
        self._undo.append(entry)
        del self._undo[:-50]          # 최대 50단계
        self._redo.clear()
        self.refresh_history()

    def begin_edit(self):
        self._edit_snap = self._snapshot() if self.bom_id else None

    def end_edit(self):
        self._edit_snap = None

    def _swap(self, src: list, dst: list, label: str):
        if self.bom_id is None or not src:
            self.status.emit(f"{label}할 작업이 없습니다.")
            return
        self._close_editor()
        entry = src.pop()
        cur = self._snapshot()
        gone = {iid for iid, _ in cur["items"]} - {iid for iid, _ in entry["items"]}
        for iid in gone:
            cur["media"][iid] = self.store.item_media(iid)
        cur["label"] = entry.get("label", "편집")
        dst.append(cur)
        exp = self._expanded_ids()
        self.store.restore_items(self.bom_id, entry["items"], entry["media"])
        self.store.touch(self.bom_id)
        self.items = self.store.load_items(self.bom_id)
        changed = [iid for iid, v in entry["items"] if iid not in dict(cur["items"]) or dict(cur["items"])[iid] != v]
        self._rebuild_tree(changed[:1], exp | set(changed))
        self.status.emit(f"{label} 완료 (남은 단계 {len(src)})")
        self.refresh_history()

    def refresh_history(self):
        """작업 기록 패널: 맨 위 'BOM 열기' + 한 작업씩. 되돌린 작업은 흐리게."""
        if not hasattr(self, "history"):
            return
        from ..ui import icons as sp_icons
        k = theme.tokens
        h = self.history
        h.blockSignals(True)
        h.clear()
        if self.bom_id is None:
            h.blockSignals(False)
            return
        base = QListWidgetItem(sp_icons.icon("bom", k["mut"], 16), "BOM 열기")
        h.addItem(base)
        for e in self._undo:
            h.addItem(QListWidgetItem(sp_icons.icon("history", k["mut"], 16), e.get("label", "편집")))
        for e in reversed(self._redo):
            it = QListWidgetItem(sp_icons.icon("history", k["line2"], 16), e.get("label", "편집"))
            it.setForeground(QColor(k["sub"]))
            it.setToolTip("되돌린 작업 - 누르면 다시 실행")
            h.addItem(it)
        h.setCurrentRow(len(self._undo))
        h.blockSignals(False)

    def _jump_history(self, row: int):
        cur = len(self._undo)
        if row < cur:
            for _ in range(cur - row):
                self.undo()
        elif row > cur:
            for _ in range(row - cur):
                self.redo()

    def undo(self):
        self._swap(self._undo, self._redo, "되돌리기")

    def redo(self):
        self._swap(self._redo, self._undo, "다시 실행")

    def choose_columns(self):
        ColumnsDialog(self.tree.header(), self).exec()

    def hidden_keys(self) -> set[str]:
        h = self.tree.header()
        return {k for k in COL_KEYS if h.isSectionHidden(COL_INDEX[k])}

    def _edit_name(self, iid):
        for n in self._all_nodes():
            if n.data(0, ROLE_ID) == iid:
                self.tree.scrollToItem(n)
                self.tree.setCurrentItem(n, COL_INDEX["part_name"])
                self.tree.editItem(n, COL_INDEX["part_name"])
                break

    def delete_rows(self):
        sel = self._selected_indices()
        if not sel:
            return
        self._close_editor()
        ids = set()
        for i in sel:
            for j in range(i, subtree_end(self.items, i)):
                ids.add(self.items[j].id)
        if QMessageBox.question(self, "삭제", f"{len(ids)}개 행(하위 포함)을 삭제할까요?\n"
                                              "(Ctrl+Z 로 되돌릴 수 있습니다)") != QMessageBox.Yes:
            return
        self._push_undo(media_ids=ids, label="행 삭제")
        self.store.delete_items(list(ids))
        self.items = [it for it in self.items if it.id not in ids]
        self._commit_structure([])

    def copy_rows(self):
        sel = self._selected_indices()
        if not sel:
            return
        self._close_editor()
        i = sel[0]
        end = subtree_end(self.items, i)
        self._push_undo(label="행 복사")
        new_items = []
        for src in self.items[i:end]:
            it = BomItem(bom_id=self.bom_id, values=dict(src.values))
            self.store.insert_item(it, commit=False)
            for im in self.store.get_images(src.id):
                self.store.add_image(it.id, bytes(im["data"]), im["kind"], commit=False)
            for fl in self.store.get_files(src.id, with_data=True):
                self.store.add_file(it.id, fl["filename"], bytes(fl["data"]), commit=False)
            new_items.append(it)
        self.store.conn.commit()
        self.items[end:end] = new_items
        self._commit_structure([new_items[0].id])

    def move_rows(self, d):
        sel = self._selected_indices()
        if not sel:
            return
        self._close_editor()
        i = sel[0]
        end = subtree_end(self.items, i)
        block = self.items[i:end]
        lvl = self.items[i].level
        if d < 0:
            j = i - 1
            while j >= 0 and self.items[j].level > lvl:
                j -= 1
            if j < 0 or self.items[j].level < lvl:
                return
            self._push_undo(label="위로 이동")
            del self.items[i:end]
            self.items[j:j] = block
        else:
            if end >= len(self.items) or self.items[end].level < lvl:
                return
            self._push_undo(label="아래로 이동")
            nend = subtree_end(self.items, end)
            self.items[i:nend] = self.items[end:nend] + block
        self._renumber()
        self._commit_structure([block[0].id])

    def _current_item(self):
        return self._item_of(self.tree.currentItem())[1]

    def open_images(self):
        it = self._current_item()
        if it is None:
            return
        before = self.image_counts.get(it.id, 0)
        d = ImageDialog(self.store, it.id, it.get("part_name"), self)
        changed = []
        d.changed.connect(lambda: changed.append(1))
        if not before:
            d._add_file()  # 사진이 없으면 바로 파일 선택 창
        d.exec()
        if changed:
            self._rebuild_tree([it.id], self._expanded_ids())

    def open_drawings(self):
        it = self._current_item()
        if it is None:
            return
        d = DrawingDialog(self.store, it.id, it.get("part_name"), self)
        changed = []
        d.changed.connect(lambda: changed.append(1))
        if not self.files_cache.get(it.id):
            d._add()
        d.exec()
        if changed:
            self._rebuild_tree([it.id], self._expanded_ids())

    # ------------------------------------------------------------------ 메뉴
    def _tree_menu(self, pos):
        m = QMenu(self)
        m.addAction("행 추가 (같은 단계)", self.add_row)
        m.addAction("하위 부품 추가", self.add_child)
        m.addAction("행 복사", self.copy_rows)
        m.addSeparator()
        m.addAction("사진 첨부 / 보기…", self.open_images)
        m.addAction("클립보드 사진 붙여넣기", self._paste_image_to_current)
        m.addAction("도면 삽입 / 열기 (DWG, PDF)…", self.open_drawings)
        m.addSeparator()
        m.addAction("▲ 위로", lambda: self.move_rows(-1))
        m.addAction("▼ 아래로", lambda: self.move_rows(1))
        m.addSeparator()
        m.addAction("삭제", self.delete_rows)
        idx = self.tree.indexAt(pos)
        it = self._current_item()
        if idx.isValid() and COL_KEYS[idx.column()] == "finish" and it is not None and it.get("finish"):
            m.addSeparator()
            m.addAction("이 FINISH 적용 부품 지정…", lambda f=it.get("finish"): self.edit_finish_parts(f))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _paste_image_to_current(self):
        it = self._current_item()
        img = QGuiApplication.clipboard().image()
        if it is None or img.isNull():
            QMessageBox.information(self, "붙여넣기", "행을 선택하고, 이미지를 복사한 뒤 사용하세요.")
            return
        self.store.set_single_image(it.id, _image_to_png(img))
        self._rebuild_tree([it.id], self._expanded_ids())

    def _header_menu(self, pos):
        m = QMenu(self)
        h = self.tree.header()
        for c, (key, label, group, _) in enumerate(COLUMNS):
            if key == "part_name":
                continue
            label = label.replace("\n", " ")
            a = m.addAction(f"{group} / {label}" if group else label)
            a.setCheckable(True)
            a.setChecked(not h.isSectionHidden(c))
            a.toggled.connect(lambda on, c=c: (h.setSectionHidden(c, not on), h.viewport().update()))
        m.exec(h.mapToGlobal(pos))

    # ------------------------------------------------------------------ 설정 저장
    STATE_KEY = "bom/header_v4"

    # 작업 영역 (패널 접기 · 넓게 보기) -----------------------------------------------
    def set_panels_folded(self, on: bool):
        """포토샵 '아이콘으로 축소': 오른쪽 패널을 아이콘 줄로 접어 작업 영역을 넓힌다."""
        for d in self.docks.values():
            d.set_folded(on)
        if not on:
            self.ws.resizeDocks([self.docks["속성"]], [310], Qt.Horizontal)
        self._save_layout_soon()

    def toggle_wide(self):
        """작업 영역 넓게 보기: 옵션 막대·패널을 숨겼다가 다시 보인다."""
        if self._wide_state is None:
            self._wide_state = self.ws.saveState()
            for d in self.docks.values():
                d.hide()
            self.optbar.hide()
        else:
            self.ws.restoreState(self._wide_state)
            self._wide_state = None
            self.optbar.show()
        self._apply_ws_icon()

    def reset_layout(self):
        """작업 영역 초기화: 처음 배치로."""
        self._wide_state = None
        self.ws.restoreState(self._default_ws)
        for d in self.docks.values():
            d.setFloating(False)
            d.show()
        self.optbar.show()
        self.set_panels_folded(False)
        self.tb.show()
        self.canvas.reset_floating()
        self._apply_ws_icon()

    def _apply_ws_icon(self):
        from ..ui import icons as sp_icons
        self.ws_btn.setIcon(sp_icons.icon("shrink" if self._wide_state is not None else "expand_ws",
                                          theme.t("sub"), 16))

    def _save_layout_soon(self):
        pass

    def save_state(self, settings):
        settings.setValue(self.STATE_KEY, self.tree.header().saveState())
        settings.setValue("bom/open_docs", ",".join(str(i) for i in self.open_doc_ids()))
        settings.setValue("bom/current", self.bom_id or "")
        settings.setValue("bom/ws", self.ws.saveState())
        settings.setValue("bom/folded", self.docks["속성"].folded)
        settings.setValue("bom/taskbar", "" if self.canvas.anchor is None else
                          f"{self.canvas.anchor[0]:.4f},{self.canvas.anchor[1]:.4f}")

    def restore_state(self, settings):
        st = settings.value(self.STATE_KEY)
        if st:
            self.tree.header().restoreState(st)
        v = settings.value("bom/ws")
        if v:
            self.ws.restoreState(v)
        if str(settings.value("bom/folded", "false")).lower() == "true":
            self.set_panels_folded(True)
        tb = str(settings.value("bom/taskbar", "") or "")
        try:
            ax, ay = (float(x) for x in tb.split(","))
            self.canvas.anchor = (min(1, max(0, ax)), min(1, max(0, ay)))
            self.canvas.place_floating()
        except ValueError:
            pass
        ids = [int(x) for x in str(settings.value("bom/open_docs", "") or "").split(",") if x.strip().isdigit()]
        for bid in ids:
            self._add_doc_tab(bid)
        cur = str(settings.value("bom/current", "") or "")
        if cur.isdigit() and self._doc_index(int(cur)) >= 0:
            self._select_in_list(int(cur))
