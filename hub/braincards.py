"""세컨드 브레인 데이터베이스의 갤러리 · 보드 · 구체 보기 (hub/braindb.py 의 '보기 편집 › 레이아웃').

- CardView: 갤러리 카드(그림 칸 + 제목 · 출처 · 날짜 · 요약 · 태그) 또는 보드의 작은 카드. 보이는 카드만 그려 수만 개도 가볍다.
- Board: 프로젝트(또는 묶기에서 고른 값)마다 세로 칸 하나.
- globe_data: 항목들을 프로젝트별 구역으로 나눈 지구본 자료 → foldermap.MapCanvas 가 그린다.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QAbstractListModel, QItemSelectionModel, QModelIndex, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QTextLayout, QTextOption
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QListView, QScrollArea, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from app import theme
from app.ui import icons

from . import cadpreview, docpreview
from . import folderscan as fs
from .dashlang import T
from .widgets import clear, pal

PIC_H = 96                                        # 갤러리 그림 칸 높이
ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000         # Windows: 열면 내려받게 되는 파일 (OneDrive 온라인 전용)


class CardModel(QAbstractListModel):
    """step 이 있으면 그만큼씩만 내놓고 아래로 내리면 더 내놓는다 (높이가 제각각인 보드 카드를 한꺼번에 재지 않게)."""

    def __init__(self, step=0):
        super().__init__()
        self.recs, self.step, self.n = [], step, 0

    def fill(self, recs, upto=0):
        self.beginResetModel()
        self.recs = list(recs)
        self.n = min(len(self.recs), max(self.step, upto)) if self.step else len(self.recs)
        self.endResetModel()

    def rowCount(self, _p=QModelIndex()):
        return self.n

    def canFetchMore(self, _p):
        return self.n < len(self.recs)

    def fetchMore(self, _p):
        m = min(len(self.recs), self.n + self.step)
        self.beginInsertRows(QModelIndex(), self.n, m - 1)
        self.n = m
        self.endInsertRows()

    def data(self, ix, role=Qt.DisplayRole):
        r = self.recs[ix.row()]
        return r if role == Qt.UserRole else (r.path or r.title) if role == Qt.ToolTipRole else None


class Thumbs(QWidget):
    """갤러리 그림. 화면에 보인 카드만 하나씩 만들어 창이 멈추지 않게 한다 (CAD 는 cadpreview 가 뒤에서 만든다)."""
    ready = Signal()

    def __init__(self, settings, parent):
        super().__init__(parent)
        self.hide()
        from .libpanel import flags
        self.flags = {**flags(settings), "library/pv_dwg_hd": False}     # 고화질 도면 만들기는 라이브러리에서만
        self.done: dict[str, QPixmap | None] = {}
        self.queue: list = []
        self.loader = cadpreview.Loader(self)
        self.loader.ready.connect(self._cad)
        self.timer = QTimer(self, interval=15, timeout=self._step)

    def get(self, r, size: QSize, dpr: float) -> QPixmap | None:
        if r.src != "file" or not self.flags.get("library/pv_on", True):
            return None
        if r.path in self.done:
            return self.done[r.path]
        job = (r.path, r.ext, size, dpr)
        if job not in self.queue:
            self.queue = self.queue[-59:] + [job]          # 빨리 넘기며 지나간 카드는 버린다
            self.timer.start()
        return None

    def _step(self):
        if not self.queue or not self.isEnabled():
            self.timer.stop()
            return
        path, ext, size, dpr = self.queue.pop()
        img = None
        try:
            st = os.stat(path)
            if not getattr(st, "st_file_attributes", 0) & ONLINE_ONLY:
                if ext in cadpreview.IMG_EXTS:
                    rd = QImageReader(path)
                    rd.setAutoTransform(True)
                    sz = rd.size()
                    if self.flags.get("library/pv_doc", True) and sz.isValid() and sz.width() > 0:
                        rd.setScaledSize(sz.scaled(size * dpr, Qt.KeepAspectRatioByExpanding))
                        img = rd.read()
                elif ext in docpreview.DOC_EXTS:
                    if self.flags.get("library/pv_doc", True) and 0 < st.st_size < 8_000_000:
                        img = docpreview.card_image(path, ext, st.st_mtime)
                elif self.loader.known(path):
                    img = self.loader.get(path, ext, self.flags, size)
                else:
                    self.loader.get(path, ext, self.flags, size)       # 다 되면 _cad
                    return
        except (OSError, ValueError):
            img = None
        pm = None
        if img is not None and not img.isNull():
            pm = QPixmap.fromImage(img.scaled(size * dpr, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            pm.setDevicePixelRatio(dpr)
        if len(self.done) > 600:
            self.done.clear()
        self.done[path] = pm
        self.ready.emit()

    def _cad(self, path):
        self.done.pop(path, None)
        self.ready.emit()                                  # 다시 그릴 때 get → _step 이 만들어진 그림을 가져간다


def two_lines(p: QPainter, rc: QRectF, txt: str, lines: int) -> float:
    """글을 lines 줄까지만 그린다 (넘치면 …). 쓴 높이를 돌려준다."""
    fm = QFontMetricsF(p.font())
    lay = QTextLayout(txt, p.font())
    o = QTextOption()
    o.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    lay.setTextOption(o)
    lay.beginLayout()
    y, h = rc.top(), fm.height() + 1
    for i in range(lines):
        ln = lay.createLine()
        if not ln.isValid():
            break
        ln.setLineWidth(rc.width())
        a, n = ln.textStart(), ln.textLength()
        part = txt[a:] if i == lines - 1 else txt[a:a + n]
        p.drawText(QRectF(rc.left(), y, rc.width(), h), Qt.AlignVCenter, fm.elidedText(part.strip(), Qt.ElideRight, rc.width()))
        y += h
    lay.endLayout()
    return y - rc.top()


class CardPainter(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.v = view

    def sizeHint(self, opt, ix):
        v = self.v
        return v.cell if v.pictures else QSize(v.cell.width(), v.height_of(ix.data(Qt.UserRole), opt.font))

    @staticmethod
    def check_rect(r) -> QRectF:
        return QRectF(r.left() + 9, r.top() + 9, 13, 13)

    def paint(self, p, opt, ix):
        from . import braindb as db
        r = ix.data(Qt.UserRole)
        if r is None:
            return
        k, v = pal(), self.v
        sel, hov = bool(opt.state & QStyle.State_Selected), bool(opt.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        rc = v.card_rect(opt.rect)
        path = QPainterPath()
        path.addRoundedRect(rc, 9, 9)
        p.fillPath(path, QColor(k["card2"] if theme.dark_mode else k["card"]))
        y = rc.top() + 9
        name, ic, col = db.SRC[r.src]
        if v.pictures:                                     # 위 그림 칸: 파일 미리보기, 없으면 종류 아이콘
            top = QRectF(rc.left(), rc.top(), rc.width(), PIC_H)
            p.setClipPath(path)
            p.fillRect(top, QColor(k["chip"]))
            pm = v.thumbs.get(r, QSize(int(rc.width()), PIC_H), v.devicePixelRatioF())
            if pm is not None:
                w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
                p.setClipRect(top, Qt.IntersectClip)
                p.drawPixmap(QRectF(top.center().x() - w / 2, top.top(), w, h), pm, QRectF(pm.rect()))
            else:
                p.drawPixmap(int(top.center().x() - 10), int(top.center().y() - 10), icons.pixmap(ic, k["mut"], 20))
            p.setClipping(False)
            c = self.check_rect(rc)
            p.setPen(QPen(QColor(db.accent() if sel else k["line2"]), 1.2))
            p.setBrush(QColor(db.accent() if sel else k["card"]))
            p.drawRoundedRect(c, 3, 3)
            if sel:
                p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([c.topLeft() + d for d in map(lambda t: _pt(*t), ((3, 6.8), (5.6, 9.4), (10, 4)))])
            p.setBrush(Qt.NoBrush)
            y = top.bottom() + 9
        p.setPen(QPen(QColor(db.accent() if sel else k["line2"] if hov else k["line"]), 1.6 if sel else 1))
        p.drawPath(path)
        x, w = rc.left() + 10, rc.width() - 20
        p.drawPixmap(int(x), int(y + 1), icons.pixmap(ic, k["mut"], 13))
        f = QFont(opt.font)
        f.setPointSizeF(8.8)
        f.setBold(True)
        f.setStrikeOut(r.done)
        p.setFont(f)
        p.setPen(QColor(k["sub"] if r.done else k["ink"]))
        y += two_lines(p, QRectF(x + 18, y, w - 18, 40), r.title, 2) + 4
        f.setStrikeOut(False)
        f.setBold(False)
        cols = v.cols
        if "src" in cols:
            db.chip(p, QRectF(x, y, w, 18), T(name), col, f)
            y += 22
        f.setPointSizeF(8)
        p.setFont(f)
        rest = [r.day()] if "date" in cols else []
        rest += [r.proj] if "proj" in cols and r.proj else []
        rest += [db.type_label(r.ftype)] if "ftype" in cols and r.ftype else []
        if rest:
            p.setPen(QColor(k["mut"]))
            y += two_lines(p, QRectF(x, y, w, 20), " · ".join(t for t in rest if t), 1) + 3
        tags = r.tags if "tag" in cols else []
        end = rc.bottom() - 4 - (24 if tags else 0)
        if "summary" in cols and r.summary:
            p.setPen(QColor(k["sub"]))
            n = int((end - y) // (QFontMetricsF(f).height() + 1))
            if n > 0:
                two_lines(p, QRectF(x, y, w, end - y), r.summary, min(3 if v.pictures else 2, n))
        for t in tags:
            x += db.chip(p, QRectF(x, rc.bottom() - 27, rc.right() - 10 - x, 18), t, db.tag_col(t), f) + 5
            if rc.right() - 10 - x < 26:
                break
        p.restore()


def _pt(x, y):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)


class CardView(QListView):
    """카드 목록. pictures=True 갤러리(창 너비에 맞춰 여러 줄), False 보드의 세로 칸."""
    GAP = 10

    def __init__(self, cols, thumbs=None):
        super().__init__()
        self.pictures, self.thumbs, self.cols = thumbs is not None, thumbs, cols
        self.cell = QSize(170, 250) if self.pictures else QSize(220, 126)
        self.setModel(CardModel(0 if self.pictures else 100))
        self.setItemDelegate(CardPainter(self))
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet("QListView { background:transparent; border:none; outline:0; }")
        self.viewport().setAutoFillBackground(False)
        self.setMouseTracking(True)
        self.setUniformItemSizes(self.pictures)            # 보드 카드는 내용만큼만 높다
        self._fm = None
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(40)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn if self.pictures else Qt.ScrollBarAsNeeded)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        if self.pictures:
            self.setViewMode(QListView.IconMode)
            self.setMovement(QListView.Static)
            self.setResizeMode(QListView.Adjust)
            self.setDragEnabled(False)
            thumbs.ready.connect(self.viewport().update)

    def keep(self, keys, cur):
        """다시 채운 뒤 전에 고른 것들을 되살린다."""
        m, sm = self.model(), self.selectionModel()
        for i, r in enumerate(m.recs):
            if r.key in keys:
                sm.select(m.index(i), QItemSelectionModel.Select)
                if r.key == cur:
                    sm.setCurrentIndex(m.index(i), QItemSelectionModel.NoUpdate)

    def height_of(self, r, font) -> int:
        """보드 카드 높이: 제목 한두 줄 + 켜 둔 속성 + 요약 두 줄까지."""
        if self._fm is None:
            f = QFont(font)
            f.setPointSizeF(8)
            b = QFont(font)
            b.setPointSizeF(8.8)
            b.setBold(True)
            self._fm = QFontMetricsF(b), QFontMetricsF(f)
        big, small = self._fm
        w, c = self.cell.width() - self.GAP - 20, self.cols
        h = 9 + (2 if big.horizontalAdvance(r.title) > w - 18 else 1) * (big.height() + 1) + 4
        h += 22 if "src" in c else 0
        h += small.height() + 4 if "date" in c or ("proj" in c and r.proj) or ("ftype" in c and r.ftype) else 0
        if "summary" in c and r.summary:
            h += (2 if small.horizontalAdvance(r.summary) > w else 1) * (small.height() + 1) + 2
        h += 26 if "tag" in c and r.tags else 0
        return int(h) + 8 + self.GAP

    def card_rect(self, rect) -> QRectF:
        return QRectF(rect).adjusted(0.5, 0.5, -self.GAP, -self.GAP)

    def resizeEvent(self, e):
        w = self.viewport().width()
        if self.pictures:
            n = max(1, w // 175)
            cell = QSize((w - 2) // n, 250)
        else:
            cell = QSize(w, 126)
        if cell != self.cell:
            self.cell = cell
            if self.pictures:
                self.setGridSize(cell)
            self.scheduleDelayedItemsLayout()
        super().resizeEvent(e)

    def mousePressEvent(self, e):
        ix = self.indexAt(e.position().toPoint())
        if self.pictures and ix.isValid() and e.button() == Qt.LeftButton:
            c = CardPainter.check_rect(self.card_rect(self.visualRect(ix)))
            if c.adjusted(-7, -7, 7, 7).contains(e.position()):          # 체크 칸: 다른 선택은 그대로 두고 더하기 · 빼기
                self.selectionModel().setCurrentIndex(ix, QItemSelectionModel.NoUpdate)
                self.selectionModel().select(ix, QItemSelectionModel.Toggle)
                return
        super().mousePressEvent(e)


class Board(QScrollArea):
    """보드: 묶음마다 세로 칸. picked(항목 또는 None, 칸), opened(항목), menu(칸, 자리)."""
    picked = Signal(object, object)
    opened = Signal(object)
    menu = Signal(object, object)
    MAX = 40

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea { background:transparent; border:none; } QWidget#bdin { background:transparent; }")
        self.viewport().setAutoFillBackground(False)
        w = QWidget(objectName="bdin")
        self.row = QHBoxLayout(w)
        self.row.setContentsMargins(0, 0, 0, 6)
        self.row.setSpacing(12)
        self.setWidget(w)
        self.lists: list[CardView] = []

    def fill(self, groups, cols, colors, keep=None):
        """groups: [(이름, 항목들)], colors: 이름 → 이름표 색"""
        from .braindb import lab
        at = self.horizontalScrollBar().value()
        clear(self.row)
        self.lists = []
        k = pal()
        for name, recs in groups[:self.MAX]:
            c = QFrame(objectName="bdc")
            c.setFixedWidth(250)
            c.setStyleSheet(f"QFrame#bdc {{ background:{'#191919' if theme.dark_mode else k['card2']}; border:none;"
                            " border-radius:12px; }")
            v = QVBoxLayout(c)
            v.setContentsMargins(10, 10, 4, 4)
            v.setSpacing(8)
            h = QHBoxLayout()
            q = QColor(colors(name))
            t = lab(name if len(name) < 20 else name[:19] + "…", 8.6, "ink", True)
            ink = q.lighter(150) if theme.dark_mode else q.darker(150)
            t.setStyleSheet(f"color:{ink.name()}; background:rgba({q.red()},{q.green()},{q.blue()},{70 if theme.dark_mode else 40});"
                            " border-radius:5px; padding:3px 8px; font-size:8.6pt; font-weight:bold;")
            t.setToolTip(name)
            h.addWidget(t)
            h.addWidget(lab(f"{len(recs):,}", 8.3, "sub"))
            h.addStretch(1)
            v.addLayout(h)
            lv = CardView(cols)
            i = next((i for i, r in enumerate(recs) if r.key == keep), None) if keep else None
            lv.model().fill(recs, 0 if i is None else i + 1)
            if keep:
                if i is not None:
                    lv.setCurrentIndex(lv.model().index(i))
            lv.selectionModel().selectionChanged.connect(lambda *_a, lv=lv: self._sel(lv))
            lv.doubleClicked.connect(lambda ix: self.opened.emit(ix.data(Qt.UserRole)))
            lv.customContextMenuRequested.connect(lambda pos, lv=lv: self.menu.emit(lv, pos))
            v.addWidget(lv, 1)
            self.row.addWidget(c)
            self.lists.append(lv)
        if len(groups) > self.MAX:
            self.row.addWidget(lab(T("묶음 {n}개 더 있음 — 필터로 줄여 보세요", n=len(groups) - self.MAX), 8.5, "sub"))
        self.row.addStretch(1)
        self.widget().setMinimumWidth(len(self.lists) * (250 + self.row.spacing()))     # 칸이 눌리지 않고 옆으로 넘기게
        QTimer.singleShot(0, self, lambda: self.horizontalScrollBar().setValue(at))

    def _sel(self, lv):
        ix = lv.selectionModel().selectedIndexes()
        if ix:
            for o in self.lists:                 # 한 번에 한 칸에서만 고른다
                if o is not lv and o.selectionModel().hasSelection():
                    o.selectionModel().blockSignals(True)
                    o.clearSelection()
                    o.selectionModel().blockSignals(False)
                    o.viewport().update()
        self.picked.emit(ix[-1].data(Qt.UserRole) if ix else None, lv)


class GlobeView(QWidget):
    """구체: 분류 칩 줄 + 지구본. picked · opened 는 항목(또는 None)."""
    picked = Signal(object)
    opened = Signal(object)

    def __init__(self):
        super().__init__()
        from .foldermap import ChipBar, MapCanvas
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.chips = ChipBar(left=True)
        self.map = MapCanvas(self)
        v.addWidget(self.chips)
        v.addWidget(self.map, 1)
        self.key, self.recs, self.nodes = None, {}, {}
        self.chips.toggled.connect(self.toggle)
        self.chips.focus.connect(self._focus)
        self.chips.more.connect(self._more)
        self.map.picked.connect(lambda i: self.picked.emit(self.recs.get(i)))
        self.map.opened.connect(lambda i: self.opened.emit(self.recs.get(i)))

    def fill(self, key, groups, colors):
        if key == self.key:                                # 항목이 그대로면 돌던 모양을 그대로 둔다
            return
        self.key = key
        d, self.recs = globe_data(groups(), colors)
        self.nodes = {r.key: i for i, r in self.recs.items()}
        self.map.hidden = set()
        self.map.set_data(d)
        self.chips.fill(d, self.map.hidden)

    def select(self, key):
        self.map.sel = self.nodes.get(key)
        self.map.update()

    def toggle(self, ci):
        self.map.hidden ^= {ci}
        self.chips.fill(self.map.data, self.map.hidden)
        self.map.invalidate()

    def _focus(self, node):
        m = self.map
        n = m.data.nodes[node]
        m._proj_nodes([n])
        m._user_moved = True
        m.fly(n.x, n.y, max(m.scale, m._fit_scale * 2.2))

    def _more(self):
        """칩이 두 줄을 넘칠 때: 나머지를 메뉴에서 켜고 끈다."""
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        for ci, name, cnt, _col, on, _n in self.chips.items:
            a = m.addAction(f"{name}   {cnt}", lambda ci=ci: self.toggle(ci))
            a.setCheckable(True)
            a.setChecked(on)
        m.exec(QCursor.pos())

    def home(self):
        """처음 모습으로."""
        self.map.yaw, self.map.pitch = 0.0, 0.5
        self.map.project()
        self.map.fit()


def globe_data(groups, colors) -> tuple[fs.FolderData, dict[int, object]]:
    """[(이름, 항목들)] → 지구본 자료. 항목 하나가 별 하나, 묶음 하나가 구역 하나. (자료, 노드 번호 → 항목)"""
    nodes = [fs.Node(0, T("세컨드 브레인"), "", "root", None, -1, 0)]
    cats, of = [], {}
    for name, recs in groups:
        ci, hub = len(cats), len(nodes)
        nodes.append(fs.Node(hub, name, "", "cat", 0, ci, 1, files=len(recs)))
        nodes[0].children.append(hub)
        cats.append(fs.Category(name, colors(name) or fs.PALETTE[ci % len(fs.PALETTE)], hub, len(recs)))
        for r in recs:
            i = len(nodes)
            nodes.append(fs.Node(i, r.title, r.path, "file", hub, ci, 2, r.size, r.ts))
            nodes[hub].children.append(i)
            of[i] = r
    nodes[0].files = len(of)
    d = fs.FolderData([], nodes, cats)
    fs.layout_map(d)
    return d, of
