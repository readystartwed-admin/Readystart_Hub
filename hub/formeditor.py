"""대시보드 '액션' 양식 편집 창.

양식(회의록 · 견적 요청서 · 출장 업무 보고서 …)을 누르면 이 창이 따로 뜬다. 칸에 내용을 쓰고 '저장' 을 누르면
저장할 곳을 고른 뒤 hub/forms.py 의 build_xlsx 로 같은 모양의 엑셀(.xlsx) 문서를 만든다.
- 창 제목 표시줄: Windows 의 최소화 · 최대화 · 닫기 단추 (대시보드 새 창과 같은 색)
- Esc: 창 닫기 (쓴 내용이 있으면 먼저 묻는다) · Ctrl+S: 저장
칸 구성은 forms.FORMS 를 그대로 따른다 (info → 입력 칸, text → 여러 줄 글, table/amount → 표).
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea,
                               QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from app import theme

from . import dashlang, forms
from .dashlang import T
from .widgets import pal, pill

# 이 창에서만 쓰는 글자 (영어) — dashlang.py 는 다른 작업과 자주 겹쳐 여기서 등록한다.
dashlang.EN.update({
    "{name} 작성": "Write {name}",
    "내용을 쓰고 저장을 누르면 엑셀(.xlsx) 문서로 저장됩니다. Esc 로 닫기 · Ctrl+S 로 저장":
        "Fill in the form and press Save to make an Excel (.xlsx) file. Esc closes · Ctrl+S saves",
    "저장": "Save", "줄 추가": "Add row", "줄 지우기": "Remove row", "저장한 뒤 파일 열기": "Open the file after saving",
    "작성 중인 내용을 저장하지 않고 닫을까요?": "Close without saving what you wrote?",
    "닫기 확인": "Close", "저장 안 하고 닫기": "Close without saving",
    "{name} 저장함 · {path}": "{name} saved · {path}",
    "기본 정보": "Details", "합계 {v}": "Total {v}", "날짜 추가": "Add day", "마지막 날짜 지우기": "Remove last day",
})


def color_title_bar(w: QWidget):
    """Windows 제목 표시줄을 Hub 바탕색과 같게 (단추는 Windows 것 그대로). 대시보드 새 창과 같은 방식."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = wintypes.HWND(int(w.winId()))
        dwm = ctypes.windll.dwmapi
        k = pal()

        def colorref(hexcol: str) -> ctypes.c_uint:
            c = QColor(hexcol)
            return ctypes.c_uint(c.red() | (c.green() << 8) | (c.blue() << 16))

        dark = ctypes.c_int(1 if theme.dark_mode else 0)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        bg, ink = colorref(k["stage"]), colorref(k["ink"])
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(bg), ctypes.sizeof(bg))
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(ink), ctypes.sizeof(ink))
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(bg), ctypes.sizeof(bg))
    except Exception:
        pass


class _Table(QTableWidget):
    """양식 표 한 개. 'No' 열은 번호를 채우고 잠근다. amount 표는 금액 = 수량 × 단가 를 바로 계산."""

    def __init__(self, cols, rows, amount=False, total=None):
        super().__init__(rows, len(cols))
        self.cols, self.amount, self.total = cols, amount, total
        self.setHorizontalHeaderLabels([T(c) for c, _w in cols])
        self.verticalHeader().hide()
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.horizontalHeader().setHighlightSections(False)
        self.verticalHeader().setDefaultSectionSize(30)
        self.total_lbl = None
        self._busy = False
        for r in range(rows):
            self._init_row(r)
        self.itemChanged.connect(self._changed)
        self._fit()

    def _locked(self, j):
        label = self.cols[j][0]
        return label == "No" or (self.amount and label == "금액")

    def _init_row(self, r):
        self._busy = True
        for j, (label, _w) in enumerate(self.cols):
            it = QTableWidgetItem(str(r + 1) if label == "No" else "")
            if self._locked(j):
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if label == "No" or self._numeric(j):
                it.setTextAlignment(Qt.AlignVCenter | (Qt.AlignHCenter if label == "No" else Qt.AlignRight))
            self.setItem(r, j, it)
        self._busy = False

    def _numeric(self, j):
        label = self.cols[j][0]
        return (self.total is not None and j == self.total) or label in ("단가", "금액") or \
            (self.amount and label == "수량")

    def add_row(self):
        r = self.rowCount()
        self.insertRow(r)
        self._init_row(r)
        self._fit()

    def remove_row(self):
        if self.rowCount() > 1:
            self.removeRow(self.rowCount() - 1)
            self._fit()
            self._recalc()

    def _fit(self):
        self.setFixedHeight(self.horizontalHeader().height() + 30 * self.rowCount() + 4)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        full = self.viewport().width()
        tot = sum(w for _c, w in self.cols)
        used = 0
        for j, (_c, w) in enumerate(self.cols):
            px = full - used if j == len(self.cols) - 1 else int(full * w / tot)
            self.setColumnWidth(j, px)
            used += px
        self._fit()

    def _changed(self, _it):
        if not self._busy:
            self._recalc()

    def _recalc(self):
        if self.total is None:
            return
        self._busy = True
        if self.amount:
            for r in range(self.rowCount()):
                q, p = (forms._num(self.item(r, j).text()) if self.item(r, j).text().strip() else None for j in (2, 3))
                txt = f"{q * p:,.0f}" if q is not None and p is not None else ""
                self.item(r, 4).setText(txt)
        s = 0
        for r in range(self.rowCount()):
            v = forms._num(self.item(r, self.total).text()) if self.item(r, self.total).text().strip() else None
            s += v or 0
        self._busy = False
        if self.total_lbl is not None:
            self.total_lbl.setText(T("합계 {v}", v=f"{s:,.0f}"))

    def values(self):
        out = []
        for r in range(self.rowCount()):
            out.append([("" if self._locked(j) else self.item(r, j).text()) for j in range(len(self.cols))])
        return out

    def dirty(self):
        return any(any(x.strip() for x in row) for row in self.values())


_OPEN: dict[str, "FormEditor"] = {}       # 양식 이름 → 열려 있는 창 (같은 양식은 창 하나)


def open_form(win, name: str):
    """양식 편집 창을 띄운다 (이미 열려 있으면 앞으로)."""
    ed = _OPEN.get(name)
    if ed is None:
        ed = _OPEN[name] = FormEditor(win, name)
    ed.show()
    ed.setWindowState(ed.windowState() & ~Qt.WindowMinimized)
    ed.raise_()
    ed.activateWindow()
    return ed


class _GrowText(QPlainTextEdit):
    """여러 줄 글 칸: 내용이 늘면 칸도 같이 커져 스크롤 없이 다 보인다 (최소 140px)."""
    MIN = 140

    def __init__(self):
        super().__init__(objectName="fe_text")
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().contentsChanged.connect(self._fit)
        self.setFixedHeight(self.MIN)

    def _fit(self):
        lines = 0
        b = self.document().begin()
        while b.isValid():
            lay = b.layout()
            lines += max(1, lay.lineCount() if lay is not None else 1)
            b = b.next()
        m = self.contentsMargins()
        h = int(lines * self.fontMetrics().lineSpacing() + 2 * self.document().documentMargin()
                + m.top() + m.bottom() + 14)
        h = max(self.MIN, h)
        if h != self.height():
            self.setFixedHeight(h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != e.size().width():   # 폭이 바뀌면 줄바꿈이 달라진다
            self._fit()


class _CellBox(QFrame):
    """일자 · 장소 칸: 옆 업무 내용 칸과 같은 높이의 상자, 글은 가운데."""

    def __init__(self):
        super().__init__(objectName="fe_box")
        self.setCursor(Qt.IBeamCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 0, 6, 0)
        self.edit = QLineEdit(objectName="fe_bare")
        self.edit.setAlignment(Qt.AlignCenter)
        self.edit.installEventFilter(self)
        v.addWidget(self.edit, 0, Qt.AlignVCenter)

    def mousePressEvent(self, e):
        self.edit.setFocus()
        super().mousePressEvent(e)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.setProperty("focus", ev.type() == QEvent.FocusIn)
            self.style().unpolish(self)
            self.style().polish(self)
        return False


class _LogTable(QWidget):
    """일자별 기록 (출장 업무 보고서): 한 줄 = 일자 · 여러 줄 업무 내용 · 장소.
    '날짜 추가' 를 누르면 앞 줄 일자 다음 날을 미리 채운다."""

    def __init__(self, cols, rows):
        super().__init__()
        self.cols = cols
        self.mid = next(j for j, (_l, w) in enumerate(cols) if w == max(w for _l, w in cols))
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(8)
        for j, (label, w) in enumerate(cols):
            l = QLabel(T(label), objectName="fe_label")
            l.setAlignment(Qt.AlignCenter)
            head.addWidget(l, w)
        self.v.addLayout(head)
        self.rows: list[list] = []
        for _ in range(rows):
            self.add_row(prefill=False)

    def add_row(self, prefill=True):
        h = QHBoxLayout()
        h.setSpacing(8)
        cells = []
        for j, (label, w) in enumerate(self.cols):
            if j == self.mid:
                ed = _GrowText()
                h.addWidget(ed, w)
            else:
                box = _CellBox()
                ed = box.edit
                h.addWidget(box, w)
            cells.append(ed)
        if prefill and self.rows:
            nxt = _next_day(self.rows[-1][0].text())
            if nxt:
                cells[0].setText(nxt)
            if len(self.cols) > 2:
                cells[-1].setText(self.rows[-1][-1].text())
        self.v.addLayout(h)
        self.rows.append(cells)
        self.updateGeometry()

    def remove_row(self):
        if len(self.rows) <= 1:
            return
        cells = self.rows.pop()
        lay = self.v.takeAt(self.v.count() - 1)
        for w in cells:
            (w.parentWidget() if isinstance(w.parentWidget(), _CellBox) else w).deleteLater()
        if lay is not None and lay.layout() is not None:
            lay.layout().deleteLater()

    def values(self):
        return [[(c.toPlainText() if isinstance(c, QPlainTextEdit) else c.text()) for c in row] for row in self.rows]

    def dirty(self):
        return any(any(x.strip() for x in row) for row in self.values())


def _next_day(text: str) -> str:
    """'2026-10-30' · '2026.10.30' · '10/30' 처럼 쓴 날짜의 다음 날 (같은 모양으로). 못 읽으면 빈 글자."""
    import datetime as dt
    import re
    t = text.strip()
    m = re.fullmatch(r"(\d{4})([-./])(\d{1,2})\2(\d{1,2})", t)
    if m:
        try:
            d = dt.date(int(m[1]), int(m[3]), int(m[4])) + dt.timedelta(days=1)
        except ValueError:
            return ""
        sep = m[2]
        return f"{d.year}{sep}{d.month:02d}{sep}{d.day:02d}"
    m = re.fullmatch(r"(\d{1,2})([/.])(\d{1,2})", t)
    if m:
        y = dt.date.today().year
        try:
            d = dt.date(y, int(m[1]), int(m[3])) + dt.timedelta(days=1)
        except ValueError:
            return ""
        return f"{d.month}{m[2]}{d.day}"
    return ""


class FormEditor(QWidget):
    """양식 하나를 쓰는 창. win 은 Hub 본 창 (알림 · 파일 열기 · 로그인 이름)."""

    def __init__(self, win, name: str):
        super().__init__(None, Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint
                         | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.win, self.name = win, name
        self.settings = QSettings("WorkManager", "NexusHub")      # 대시보드와 같은 설정 (forms/last_dir …)
        self.writer = getattr(self.win.user, "display", "") or ""
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setObjectName("page")
        self.setWindowTitle(f"{T(name)} · Readystart Hub")
        self.setWindowIcon(self.win.windowIcon())
        self.saved = False
        self.info: dict[str, QLineEdit] = {}
        self.texts: dict[str, QPlainTextEdit] = {}
        self.tables: dict[str, _Table] = {}
        self._build()
        self.restyle()
        QShortcut(QKeySequence.Save, self, activated=self.save)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.close, context=Qt.WindowShortcut)
        scr = (self.win.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.resize(min(880, scr.width() - 60), min(940, scr.height() - 60))
        self.move(scr.center().x() - self.width() // 2, scr.center().y() - self.height() // 2)

    # 화면 ---------------------------------------------------------------------
    def _build(self):
        _n, desc, blocks = forms.form_spec(self.name)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        head = QWidget(objectName="fe_head")
        hv = QVBoxLayout(head)
        hv.setContentsMargins(32, 22, 32, 16)
        hv.setSpacing(4)
        t = QLabel(T(self.name), objectName="fe_title")
        hv.addWidget(t)
        d = QLabel(T(desc) + "\n" + T("내용을 쓰고 저장을 누르면 엑셀(.xlsx) 문서로 저장됩니다. Esc 로 닫기 · Ctrl+S 로 저장"),
                   objectName="fe_sub")
        d.setWordWrap(True)
        hv.addWidget(d)
        outer.addWidget(head)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        body = QWidget(objectName="fe_body")
        v = QVBoxLayout(body)
        v.setContentsMargins(32, 8, 32, 24)
        v.setSpacing(8)
        first = None
        for b in blocks:
            kind = b[0]
            if kind == "info":
                v.addWidget(self._sec(T("기본 정보")))
                g = QGridLayout()
                g.setHorizontalSpacing(12)
                g.setVerticalSpacing(8)
                for r, row in enumerate(b[1]):
                    for j, label in enumerate(row):
                        lb = QLabel(T(label), objectName="fe_label")
                        ed = QLineEdit(forms.default_value(label, self.writer))
                        ed.setObjectName("fe_input")
                        self.info[label] = ed
                        first = first or ed
                        span = 3 if len(row) == 1 else 1
                        g.addWidget(lb, r, j * 2)
                        g.addWidget(ed, r, j * 2 + 1, 1, span)
                g.setColumnStretch(1, 1)
                g.setColumnStretch(3, 1)
                v.addLayout(g)
            elif kind == "text":
                _k, title, n = b
                v.addWidget(self._sec(T(title)))
                ed = QPlainTextEdit(objectName="fe_text")
                ed.setTabChangesFocus(True)
                ed.setMinimumHeight(max(72, 24 * n + 14))
                self.texts[title] = ed
                first = first or ed
                v.addWidget(ed)
            elif kind == "log":
                _k, title, cols, n = b
                v.addWidget(self._sec(T(title)))
                lg = _LogTable(cols, n)
                self.tables[title] = lg
                v.addWidget(lg)
                row = QHBoxLayout()
                add = pill("+ " + T("날짜 추가"), "outline")
                add.clicked.connect(lambda _=False, t=lg: t.add_row())
                rm = pill("− " + T("마지막 날짜 지우기"), "outline")
                rm.clicked.connect(lg.remove_row)
                row.addWidget(add)
                row.addWidget(rm)
                row.addStretch(1)
                v.addLayout(row)
            else:
                if kind == "amount":
                    _k, title, n = b
                    cols, total = forms.AMOUNT_COLS, 4
                else:
                    _k, title, cols, n, total = b
                v.addWidget(self._sec(T(title)))
                tb = _Table(cols, n, amount=kind == "amount", total=total)
                tb.setObjectName("fe_table")
                self.tables[title] = tb
                v.addWidget(tb)
                row = QHBoxLayout()
                add = pill("+ " + T("줄 추가"), "outline")
                add.clicked.connect(tb.add_row)
                rm = pill("− " + T("줄 지우기"), "outline")
                rm.clicked.connect(tb.remove_row)
                row.addWidget(add)
                row.addWidget(rm)
                row.addStretch(1)
                if total is not None:
                    tl = QLabel(objectName="fe_total")
                    tb.total_lbl = tl
                    tb._recalc()
                    row.addWidget(tl)
                v.addLayout(row)
        v.addStretch(1)
        sc.setWidget(body)
        outer.addWidget(sc, 1)

        foot = QWidget(objectName="fe_foot")
        fh = QHBoxLayout(foot)
        fh.setContentsMargins(32, 12, 32, 14)
        self.open_after = QCheckBox(T("저장한 뒤 파일 열기"))
        self.open_after.setChecked(self.settings.value("forms/open_after", "true") in (True, "true"))
        fh.addWidget(self.open_after)
        fh.addStretch(1)
        cancel = pill(T("닫기"), "outline", small=False)
        cancel.clicked.connect(self.close)
        ok = pill(T("저장"), "primary", small=False)
        ok.clicked.connect(self.save)
        fh.addWidget(cancel)
        fh.addWidget(ok)
        outer.addWidget(foot)
        if first is not None:
            first.setFocus()

    def _sec(self, title):
        l = QLabel(title, objectName="fe_sec")
        return l

    def restyle(self):
        k = pal()
        acc = theme.t("acc")
        self.setStyleSheet(self.win.styleSheet() + f"""
        QWidget#page, QWidget#fe_body {{ background:{k['stage']}; }}
        QWidget#fe_head {{ background:{k['stage']}; border-bottom:1px solid {k['line']}; }}
        QWidget#fe_foot {{ background:{k['card']}; border-top:1px solid {k['line']}; }}
        QLabel#fe_title {{ color:{k['ink']}; font-size:17pt; font-weight:bold; background:transparent; }}
        QLabel#fe_sub {{ color:{k['sub']}; font-size:9pt; background:transparent; }}
        QLabel#fe_sec {{ color:{k['ink']}; font-size:10.5pt; font-weight:bold; padding-top:12px;
                         background:transparent; }}
        QLabel#fe_label {{ color:{k['mut']}; font-size:9pt; background:transparent; min-width:64px; }}
        QLabel#fe_total {{ color:{k['ink']}; font-size:10pt; font-weight:bold; background:transparent; }}
        QLineEdit#fe_input, QPlainTextEdit#fe_text {{ background:{k['card']}; color:{k['ink']};
            border:1px solid {k['line2']}; border-radius:6px; padding:5px 8px; font-size:10pt; }}
        QLineEdit#fe_input:focus, QPlainTextEdit#fe_text:focus {{ border:1.5px solid {acc}; }}
        QFrame#fe_box {{ background:{k['card']}; border:1px solid {k['line2']}; border-radius:6px; }}
        QFrame#fe_box[focus="true"] {{ border:1.5px solid {acc}; }}
        QLineEdit#fe_bare {{ background:transparent; color:{k['ink']}; border:none; font-size:10pt; padding:4px 0; }}
        QTableWidget#fe_table {{ background:{k['card']}; color:{k['ink']}; gridline-color:{k['line']};
            border:1px solid {k['line2']}; border-radius:6px; font-size:9.5pt; }}
        QTableWidget#fe_table QHeaderView::section {{ background:{k['card2']}; color:{k['mut']}; border:none;
            border-bottom:1px solid {k['line']}; border-right:1px solid {k['line']}; padding:5px; font-weight:bold; }}
        QTableWidget#fe_table::item {{ padding:0 6px; }}
        QTableWidget#fe_table::item:selected {{ background:{k['chip']}; color:{k['ink']}; }}
        QCheckBox {{ color:{k['mut']}; background:transparent; }}
        """)
        color_title_bar(self)

    def showEvent(self, e):
        super().showEvent(e)
        color_title_bar(self)

    # 내용 · 저장 -----------------------------------------------------------------
    def values(self) -> dict:
        return {"info": {k: e.text() for k, e in self.info.items()},
                "text": {k: e.toPlainText() for k, e in self.texts.items()},
                "table": {k: t.values() for k, t in self.tables.items()}}

    def dirty(self) -> bool:
        if self.saved:
            return False
        if any(e.text().strip() != forms.default_value(k, self.writer) for k, e in self.info.items()):
            return True
        return any(e.toPlainText().strip() for e in self.texts.values()) or any(t.dirty() for t in self.tables.values())

    def save(self):
        last = self.settings.value("forms/last_dir", "") or os.path.dirname(forms.forms_dir())
        start = os.path.join(last, forms.new_name(T(self.name), ".xlsx"))
        dst, _ = QFileDialog.getSaveFileName(self, T("{name} 새 문서 저장", name=T(self.name)), start,
                                             T("{x} 파일", x="XLSX") + " (*.xlsx)")
        if not dst:
            return
        if not dst.lower().endswith(".xlsx"):
            dst += ".xlsx"
        try:
            forms.build_xlsx(self.name, dst, self.writer, T=T, values=self.values())
        except Exception as e:
            QMessageBox.warning(self, T(self.name), T("문서를 만들지 못했습니다: {e}", e=e))
            return
        st = self.settings
        st.setValue("forms/last_dir", os.path.dirname(dst))
        st.setValue("forms/open_after", "true" if self.open_after.isChecked() else "false")
        self.saved = True
        self.win.toast(T("{name} 저장함 · {path}", name=T(self.name), path=os.path.basename(dst)))
        if self.open_after.isChecked():
            self.win.open_path(dst)
        self.close()

    def closeEvent(self, e):
        if self.dirty():
            box = QMessageBox(QMessageBox.Question, T(self.name), T("작성 중인 내용을 저장하지 않고 닫을까요?"),
                              parent=self)
            yes = box.addButton(T("저장 안 하고 닫기"), QMessageBox.DestructiveRole)
            box.addButton(T("취소"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is not yes:
                e.ignore()
                return
        if _OPEN.get(self.name) is self:
            _OPEN.pop(self.name, None)
        super().closeEvent(e)
