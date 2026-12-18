"""라이브러리 갤러리: 도면 · 모델 · 문서를 '갤러리 카드' 로 묶어 정리한다.

라이브러리 창을 열면 먼저 갤러리 카드가 보이고, 카드를 두 번 누르면 그 안의 파일이 보인다 (Nexus 의 종류 카드처럼).
- 갤러리 = 이름 + 표지 그림 + 넣은 파일 + 연결한 폴더 (그 폴더 안의 라이브러리 파일은 저절로 들어감).
- 표지 그림: 직접 고른 그림 > '표지로 쓰기' 한 파일의 미리보기 > 갤러리 안 최근 도면의 미리보기 > 기본 색.
- 이름 · 표지 그림 · 연결한 폴더는 카드 오른쪽 버튼 '편집…' (또는 카드의 연필 단추) 에서 바꾼다.
- 저장: QSettings library/galleries (JSON). 고른 표지 그림은 %LOCALAPPDATA%\\Readystart Hub\\library_images 에 복사.
영어 문구는 여기서 dashlang.EN 에 더한다.
"""
from __future__ import annotations

import json
import os
import uuid

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QStyle, QStyledItemDelegate,
                               QVBoxLayout)

from app import theme
from app.ui import icons

from . import cadpreview as cp
from . import dashlang
from .dashlang import T
from .widgets import pal, pill, text

KEY = "library/galleries"
ALL = "__all__"                    # '2D 도면 전체' 같은 종류별 전체 카드 (갤러리로 묶지 않은 것까지 전부 보기)
KINDS = ("2D 도면", "3D 모델", "문서")   # 갤러리는 종류 하나에만 속한다 (2D · 3D · 문서를 따로 관리)

dashlang.EN.update({
    "두 번 누르면 열기 · 오른쪽 버튼으로 갤러리에 넣기 · 폴더에서 보기 · 상태 정리 · 라이브러리에서 빼기  ·  "
    "Ctrl+S 고른 항목 내려받기 · Backspace 갤러리로 돌아가기":
        "Double-click to open · right-click to add to a gallery, show in folder, set status or remove  ·  "
        "Ctrl+S saves the selected files · Backspace goes back to galleries",
    "갤러리": "Galleries", "모든 갤러리": "All galleries", "모든 파일": "All files",
    "라이브러리의 모든 도면 · 모델 · 문서": "Every drawing, model and document in the library",
    "새 갤러리": "New gallery", "＋ 새 갤러리": "＋ New gallery", "새 갤러리…": "New gallery…",
    "하위 폴더마다 갤러리 만들기…": "Make a gallery for each subfolder…",
    "갤러리 편집": "Edit gallery", "편집…": "Edit…", "갤러리 이름": "Gallery name",
    "표지 그림": "Cover picture", "그림 고르기…": "Choose picture…", "그림 지우기": "Remove picture",
    "고른 그림이 없으면 갤러리 안 최근 도면의 미리보기를 표지로 씁니다.":
        "Without a picture, the preview of the newest drawing in the gallery is used as the cover.",
    "이 갤러리의 폴더": "This gallery's folders", "폴더 지정…": "Assign folder…", "지정 해제": "Unassign",
    "여기 지정한 폴더(하위 폴더 포함)의 파일이 이 갤러리에 들어갑니다. 갤러리마다 따로 지정합니다.":
        "Files in these folders (and subfolders) go into this gallery. Each gallery has its own folders.",
    "직접 넣은 파일 {n}개": "{n} files added by hand", "저장": "Save",
    "갤러리 지우기": "Delete gallery",
    "'{name}' 갤러리를 지울까요? 안의 파일은 그대로 남습니다.":
        "Delete the '{name}' gallery? The files inside stay where they are.",
    "갤러리에 넣기": "Add to gallery", "이 갤러리에서 빼기 ({n}개)": "Remove from this gallery ({n})",
    "이 그림을 갤러리 표지로": "Use as gallery cover",
    "파일 {n}개": "{n} files", "2D {a} · 3D {b} · 문서 {c}": "2D {a} · 3D {b} · Docs {c}",
    "아직 갤러리가 없습니다. '＋ 새 갤러리' 로 프로젝트 · 제품별 갤러리를 만들고 도면을 넣어 보세요.":
        "No galleries yet. Click '＋ New gallery' to group drawings by project or product.",
    "갤러리가 비어 있습니다. '모든 갤러리' 로 돌아가 '모든 파일' 에서 파일을 고르고 오른쪽 버튼 → '갤러리에 넣기' 를 누르거나, "
    "'＋ 추가' 로 이 갤러리에 폴더를 지정하세요.":
        "This gallery is empty. Go back to 'All galleries', open 'All files', right-click files → 'Add to gallery', "
        "or assign a folder with '＋ Add'.",
    "하위 폴더 {n}개로 갤러리 {m}개를 만들었습니다.": "Made {m} galleries from {n} subfolders.",
    "하위 폴더가 없습니다.": "That folder has no subfolders.",
    "두 번 누르면 갤러리 열기 · 오른쪽 버튼으로 이름 · 표지 그림 편집": "Double-click to open a gallery · right-click to edit its name and cover",
    "‹ 모든 갤러리": "‹ All galleries", "그림 파일": "Pictures",
})


# 저장 ----------------------------------------------------------------------------------
def load(settings) -> list[dict]:
    try:
        v = json.loads(settings.value(KEY, "") or "[]")
    except ValueError:
        return []
    out = []
    for g in v if isinstance(v, list) else []:
        if isinstance(g, dict) and g.get("id"):
            g.setdefault("name", T("새 갤러리"))
            for k in ("files", "folders", "out"):
                g.setdefault(k, [])
            g.setdefault("image", "")
            g.setdefault("cover", "")
            g["kind"] = g.get("kind") if g.get("kind") in (0, 1, 2) else 0
            out.append(g)
    return out


def save(settings, gals: list[dict]):
    settings.setValue(KEY, json.dumps(gals, ensure_ascii=False))


def find(gals: list[dict], gid) -> dict | None:
    return next((g for g in gals if g["id"] == gid), None)


def new(name: str, kind: int = 0) -> dict:
    return {"id": uuid.uuid4().hex[:12], "name": name, "kind": kind, "image": "", "cover": "", "files": [], "folders": [],
            "out": []}


def _nc(p: str) -> str:
    return os.path.normcase(os.path.normpath(p))


class Member:
    """갤러리 하나에 어떤 파일이 들어 있는지 빨리 보는 도구 (넣은 파일 + 연결 폴더 안 - 뺀 파일)."""

    def __init__(self, g: dict):
        self.files = {_nc(p) for p in g.get("files", [])}
        self.out = {_nc(p) for p in g.get("out", [])}
        self.dirs = [_nc(d).rstrip("\\/") + os.sep for d in g.get("folders", []) if d]

    def __contains__(self, path: str) -> bool:
        p = _nc(path)
        if p in self.out:
            return False
        return p in self.files or any(p.startswith(d) for d in self.dirs)


def set_image(settings, g: dict, image_file: str) -> bool:
    """고른 그림을 Hub 폴더에 복사해 표지로 쓴다 (원본을 옮기거나 지워도 남게)."""
    img = QImage(image_file)
    if img.isNull():
        return False
    if img.width() > 1200 or img.height() > 1200:
        img = img.scaled(QSize(1200, 1200), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    dst = os.path.join(cp.data_dir("library_images"), f"gallery_{g['id']}_{uuid.uuid4().hex[:6]}.png")
    if not img.save(dst, "PNG"):
        return False
    _drop_image(g)
    g["image"] = dst
    return True


def _drop_image(g: dict):
    old = g.get("image")
    g["image"] = ""
    if old and os.path.basename(old).startswith("gallery_"):
        try:
            os.remove(old)
        except OSError:
            pass


def add_files(settings, gid, paths):
    gals = load(settings)
    g = find(gals, gid)
    if g is None:
        return
    have = {_nc(p) for p in g["files"]}
    outs = {_nc(p) for p in paths}
    g["out"] = [p for p in g["out"] if _nc(p) not in outs]
    g["files"] += [p for p in paths if _nc(p) not in have]
    save(settings, gals)


def remove_files(settings, gid, paths):
    gals = load(settings)
    g = find(gals, gid)
    if g is None:
        return
    rm = {_nc(p) for p in paths}
    g["files"] = [p for p in g["files"] if _nc(p) not in rm]
    mem = Member({"folders": g["folders"]})
    g["out"] = sorted(set(g["out"]) | {p for p in paths if p in mem})     # 연결 폴더로 들어온 것은 '뺀 파일' 로 남긴다
    if g.get("cover") and _nc(g["cover"]) in rm:
        g["cover"] = ""
    save(settings, gals)


# 카드 ------------------------------------------------------------------------------------
class GalleryDelegate(QStyledItemDelegate):
    """갤러리 카드: 위 표지 그림 + 아래 이름 · 파일 수. '새 갤러리' 카드는 점선 + 더하기."""
    W, H, TH = 214, 206, 140

    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.covers: dict[str, QPixmap | None] = {}

    def forget(self):
        self.covers.clear()

    def sizeHint(self, _opt, _idx):
        return QSize(self.W + 16, self.H + 16)

    def _image(self, path: str) -> QPixmap | None:
        if path in self.covers:
            return self.covers[path]
        img = QImage(path)
        pm = None
        if not img.isNull():
            dpr = self.dlg.devicePixelRatioF()
            img = img.scaled(QSize(round((self.W - 12) * dpr), round((self.TH - 6) * dpr)),
                             Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(dpr)
        self.covers[path] = pm
        return pm

    def cover(self, d: dict):
        """(그림, 바탕색, 꽉 채움?) — 직접 고른 그림 > 표지로 쓴 파일 > 갤러리 안 최근 도면."""
        g = d.get("g") or {}
        if g.get("image") and os.path.isfile(g["image"]):
            return self._image(g["image"]), QColor("#ffffff"), True
        fd = self.dlg.delegate                              # 파일 카드가 쓰는 미리보기 그림을 그대로 쓴다
        for p in ([g["cover"]] if g.get("cover") else []) + d.get("auto", []):
            pm = fd._thumb(p)
            if pm is not None:
                return pm, fd.bgs.get(p, QColor("#ffffff")), False
        return None, None, False

    def paint(self, p, opt, idx):
        d = idx.data(Qt.UserRole)
        if not d:
            return
        k = pal()
        acc = "#5b8ee0" if theme.dark_mode else "#2b5ea7"
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(8, 8, -8, -8)
        sel = bool(opt.state & QStyle.State_Selected)
        hov = bool(opt.state & QStyle.State_MouseOver)
        card = QPainterPath()
        card.addRoundedRect(r, 14, 14)
        if d["kind"] == "new":
            p.fillPath(card, QColor(k["card"]) if hov else QColor(0, 0, 0, 0))
            pen = QPen(QColor(k["line2"] if hov else k["line"]), 1.5, Qt.DashLine)
            p.setPen(pen)
            p.drawPath(card)
            ip = icons.pixmap("plus", k["mut"], 28)
            p.drawPixmap(int(r.center().x() - 14), int(r.center().y() - 30), ip)
            f = QFont(opt.font)
            f.setPointSizeF(9.5)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(k["mut"]))
            p.drawText(r.adjusted(0, 24, 0, 0), Qt.AlignCenter, T("새 갤러리"))
            p.restore()
            return
        p.fillPath(card, QColor(k["card"]))
        p.setPen(QPen(QColor(acc if sel else (k["line2"] if hov else k["line"])), 2 if sel else 1))
        p.drawPath(card)
        tr = QRectF(r.left() + 6, r.top() + 6, r.width() - 12, self.TH - 6)
        clip = QPainterPath()
        clip.addRoundedRect(tr, 10, 10)
        p.setClipPath(clip)
        pm, bg, fill = self.cover(d) if d["kind"] == "gal" else (None, None, False)
        if pm is not None:
            p.fillRect(tr, bg or QColor("#ffffff"))
            pw, ph = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            p.drawPixmap(QPointF(tr.center().x() - pw / 2, tr.center().y() - ph / 2), pm)
        else:
            g = QLinearGradient(tr.topLeft(), tr.bottomRight())
            base = QColor("#3d4f7a" if d["kind"] == "all" else _tint(d["g"]["id"]))
            g.setColorAt(0, base.lighter(135))
            g.setColorAt(1, base.darker(140) if theme.dark_mode else base)
            p.fillRect(tr, g)
            from .dashboard import LIBRARY
            ip = icons.pixmap(LIBRARY[d.get("lib", 0)][1], "#ffffff", 40)
            p.setOpacity(0.85)
            p.drawPixmap(int(tr.center().x() - 20), int(tr.center().y() - 20), ip)
            p.setOpacity(1)
        p.setClipping(False)
        # 파일 수 알약 (오른쪽 위)
        f = QFont(opt.font)
        f.setPointSizeF(7.5)
        f.setBold(True)
        p.setFont(f)
        cnt = f"{d['n']:,}"
        bw = p.fontMetrics().horizontalAdvance(cnt) + 18
        br = QRectF(tr.right() - bw - 7, tr.top() + 7, bw, 20)
        bp = QPainterPath()
        bp.addRoundedRect(br, 10, 10)
        p.fillPath(bp, QColor(acc))
        p.setPen(QColor("#ffffff"))
        p.drawText(br, Qt.AlignCenter, cnt)
        # 이름 · 종류별 수
        f.setPointSizeF(9.6)
        p.setFont(f)
        p.setPen(QColor(k["ink"]))
        nr = QRectF(r.left() + 12, r.top() + self.TH + 8, r.width() - 24, 22)
        name = T("{k} 전체", k=T(KINDS[d.get("lib", 0)])) if d["kind"] == "all" else d["g"]["name"]
        p.drawText(nr, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, int(nr.width())))
        f.setPointSizeF(7.6)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(k["sub"]))
        mr = QRectF(r.left() + 12, nr.bottom() + 1, r.width() - 24, 18)
        if d["kind"] == "all":
            sub = T("갤러리로 묶지 않은 것까지 모두")
        else:
            dirs = d["g"].get("folders") or []
            sub = T("파일 {n}개", n=f"{d['n']:,}") + (" · " + os.path.basename(dirs[0].rstrip("\\/")) if dirs else "")
        p.drawText(mr, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(sub, Qt.ElideRight, int(mr.width())))
        p.restore()


def _tint(gid: str) -> str:
    cols = ["#2b5ea7", "#7a4cc2", "#1f8a70", "#c2642b", "#a73a5e", "#4b6b8a", "#8a7a2b", "#3a7ca7"]
    return cols[int(gid[:6], 16) % len(cols)] if all(c in "0123456789abcdef" for c in gid[:6]) else cols[0]


class GalleryView(QListWidget):
    """갤러리 카드 격자. opened(gid) = 카드를 두 번 누름, create() = '새 갤러리' 카드."""
    opened = Signal(str)

    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.gd = GalleryDelegate(dlg)
        self.setItemDelegate(self.gd)
        self.setStyleSheet("QListWidget { background:transparent; border:none; outline:0; }"
                           "QListWidget::item, QListWidget::item:selected, QListWidget::item:hover "
                           "{ background:transparent; border:none; }")
        self.itemActivated.connect(self._activate)
        self.itemClicked.connect(lambda it: (it.data(Qt.UserRole) or {}).get("kind") == "new" and self.dlg.new_gallery())
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        dlg.delegate.loader.ready.connect(lambda _p: self.viewport().update())   # 자동 표지 그림이 다 만들어지면

    def _activate(self, it):
        d = it.data(Qt.UserRole) or {}
        if d.get("kind") == "all":
            self.opened.emit(ALL)
        elif d.get("kind") == "gal":
            self.opened.emit(d["g"]["id"])

    def fill(self, items, q: str, lib: int = 0):
        """items = 라이브러리 파일 전부, lib = 지금 종류 (0 2D · 1 3D · 2 문서). 그 종류의 갤러리 카드만 보인다."""
        from .dashboard import _kind_of
        gals = [g for g in load(self.dlg.st) if g["kind"] == lib]
        items = [x for x in items if _kind_of(x.ext) == lib]
        self.clear()
        self.gd.forget()

        def entry(kind, g, its):
            kinds = [0, 0, 0]
            for x in its:
                kk = _kind_of(x.ext)
                if kk >= 0:
                    kinds[kk] += 1
            # 표지 후보: 갤러리 안 최근 파일 (문서는 그림 파일 먼저)
            auto = sorted(its, key=lambda x: (lib == 2 and x.ext not in cp.IMG_EXTS, -x.mtime))[:4]
            return {"kind": kind, "lib": lib, "g": g, "n": len(its), "kinds": kinds, "auto": [x.path for x in auto]}
        all_name = T("{k} 전체", k=T(KINDS[lib])).lower()
        rows = [entry("all", None, items)] if not q or q in all_name else []
        for g in gals:
            if q and q not in g["name"].lower():
                continue
            m = Member(g)
            rows.append(entry("gal", g, [x for x in items if x.path in m]))
        rows.append({"kind": "new", "lib": lib})
        for d in rows:
            li = QListWidgetItem()
            li.setData(Qt.UserRole, d)
            if d["kind"] == "gal":
                li.setToolTip(d["g"]["name"] + ("\n" + "\n".join(d["g"]["folders"]) if d["g"]["folders"] else ""))
            self.addItem(li)
        return len(gals)

    def _menu(self, pos):
        it = self.itemAt(pos)
        d = (it.data(Qt.UserRole) if it else None) or {}
        m = QMenu(self)
        if d.get("kind") == "gal":
            g = d["g"]
            m.addAction(T("열기"), lambda: self.opened.emit(g["id"]))
            m.addAction(T("편집…"), lambda: self.dlg.edit_gallery(g["id"]))
            m.addAction(T("그림 고르기…"), lambda: self.dlg.pick_gallery_image(g["id"]))
            if g.get("image") or g.get("cover"):
                m.addAction(T("그림 지우기"), lambda: self.dlg.clear_gallery_image(g["id"]))
            m.addSeparator()
            m.addAction(T("갤러리 지우기"), lambda: self.dlg.delete_gallery(g["id"]))
        elif d.get("kind") == "all":
            m.addAction(T("열기"), lambda: self.opened.emit(ALL))
        else:
            m.addAction(T("새 갤러리…"), self.dlg.new_gallery)
            m.addAction(T("하위 폴더마다 갤러리 만들기…"), self.dlg.galleries_from_subfolders)
        m.exec(self.viewport().mapToGlobal(pos))


# 편집 창 ---------------------------------------------------------------------------------
class GalleryEditDialog(QDialog):
    """이름 · 표지 그림 · 연결한 폴더 편집. 저장하면 g 를 고친다 (저장은 부르는 쪽)."""

    def __init__(self, parent, settings, g: dict, title: str):
        super().__init__(parent)
        self.st, self.g = settings, dict(g)
        self.new_image = None          # 새로 고른 그림 경로 / "" = 지움 / None = 그대로
        k = pal()
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self.setStyleSheet(f"QDialog {{ background:{k['stage']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(text(T("갤러리 이름"), "h3"))
        self.name = QLineEdit(self.g.get("name", ""))
        self.name.setMaxLength(60)
        self.name.selectAll()
        v.addWidget(self.name)
        from PySide6.QtWidgets import QComboBox
        kr = QHBoxLayout()
        kr.addWidget(text(T("종류"), "h3"))
        self.kind = QComboBox()
        self.kind.addItems([T(x) for x in KINDS])
        self.kind.setCurrentIndex(self.g.get("kind", 0))
        kr.addWidget(self.kind)
        kr.addStretch(1)
        v.addSpacing(4)
        v.addLayout(kr)
        v.addSpacing(6)
        v.addWidget(text(T("표지 그림"), "h3"))
        row = QHBoxLayout()
        self.pic = QLabel()
        self.pic.setFixedSize(200, 130)
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setStyleSheet(f"QLabel {{ background:{k['card2']}; border:1px solid {k['line']}; border-radius:10px;"
                               f" color:{k['sub']}; }}")
        row.addWidget(self.pic)
        col = QVBoxLayout()
        b1 = pill(T("그림 고르기…"))
        b1.clicked.connect(self._pick)
        col.addWidget(b1)
        self.b_clear = pill(T("그림 지우기"))
        self.b_clear.clicked.connect(self._clear)
        col.addWidget(self.b_clear)
        col.addStretch(1)
        row.addLayout(col)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(text(T("고른 그림이 없으면 갤러리 안 최근 도면의 미리보기를 표지로 씁니다."), "sub"))
        v.addSpacing(6)
        v.addWidget(text(T("이 갤러리의 폴더"), "h3"))
        self.dirs = QListWidget()
        self.dirs.setFixedHeight(96)
        self.dirs.addItems(self.g.get("folders", []))
        v.addWidget(self.dirs)
        drow = QHBoxLayout()
        b3 = pill(T("폴더 지정…"))
        b3.clicked.connect(self._add_dir)
        drow.addWidget(b3)
        b4 = pill(T("지정 해제"))
        b4.clicked.connect(lambda: [self.dirs.takeItem(self.dirs.row(i)) for i in self.dirs.selectedItems()])
        drow.addWidget(b4)
        drow.addStretch(1)
        nf = len(self.g.get("files", []))
        if nf:
            drow.addWidget(text(T("직접 넣은 파일 {n}개", n=nf), "sub"))
        v.addLayout(drow)
        v.addWidget(text(T("여기 지정한 폴더(하위 폴더 포함)의 파일이 이 갤러리에 들어갑니다. 갤러리마다 따로 지정합니다.")
                         .replace(". ", ".\n", 1), "sub"))
        v.addSpacing(8)
        bot = QHBoxLayout()
        bot.addStretch(1)
        cancel = pill(T("취소"))
        cancel.clicked.connect(self.reject)
        bot.addWidget(cancel)
        ok = pill(T("저장"), "primary")
        ok.setDefault(True)
        ok.clicked.connect(self._ok)
        bot.addWidget(ok)
        v.addLayout(bot)
        self._show_pic()

    def _cur_image(self):
        return self.g.get("image") if self.new_image is None else self.new_image

    def _show_pic(self):
        p = self._cur_image()
        img = QImage(p) if p else QImage()
        if img.isNull():
            self.pic.setPixmap(QPixmap())
            self.pic.setText(T("최근 도면 미리보기"))
        else:
            dpr = self.devicePixelRatioF()
            pm = QPixmap.fromImage(img.scaled(QSize(round(198 * dpr), round(128 * dpr)), Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation))
            pm.setDevicePixelRatio(dpr)
            self.pic.setPixmap(pm)
        self.b_clear.setEnabled(bool(p))

    def _pick(self):
        f, _ = QFileDialog.getOpenFileName(self, T("표지 그림"), self.st.value("library/last_img_dir", "") or "",
                                           T("그림 파일") + " (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if f and not QImage(f).isNull():
            self.st.setValue("library/last_img_dir", os.path.dirname(f))
            self.new_image = f
            self._show_pic()

    def _clear(self):
        self.new_image = ""
        self._show_pic()

    def _add_dir(self):
        d = QFileDialog.getExistingDirectory(self, T("폴더 지정…"), self.st.value("library/last_dir", "") or "")
        if d:
            d = os.path.normpath(d)
            if d not in [self.dirs.item(i).text() for i in range(self.dirs.count())]:
                self.dirs.addItem(d)

    def _ok(self):
        self.g["name"] = self.name.text().strip() or T("새 갤러리")
        self.g["kind"] = self.kind.currentIndex()
        self.g["folders"] = [self.dirs.item(i).text() for i in range(self.dirs.count())]
        self.accept()


dashlang.EN.update({"최근 도면 미리보기": "Newest drawing preview"})


def confirm_delete(parent, g) -> bool:
    return QMessageBox.question(parent, T("갤러리 지우기"), T("'{name}' 갤러리를 지울까요? 안의 파일은 그대로 남습니다.",
                                                              name=g["name"])) == QMessageBox.Yes


# 라이브러리 창에 붙는 부분 ---------------------------------------------------------------------
dashlang.EN.update({
    "두 번 누르면 열기 · 오른쪽 버튼으로 갤러리에 넣기 · 폴더에서 보기 · 상태 정리 · 라이브러리에서 빼기  ·  "
    "Backspace 갤러리로 돌아가기":
        "Double-click to open · right-click to add to a gallery, show in folder, set status or remove  ·  "
        "Backspace goes back to galleries",
    "이름 · 표지 그림 편집": "Edit name and cover", "새 갤러리 이름": "New gallery name",
    "갤러리를 만들 하위 폴더가 있는 폴더": "Folder whose subfolders become galleries",
    "갤러리 이름 · 경로 검색": "Search gallery names", "이름 · 경로 검색": "Search name or path",
})


class GalleryMixin:
    """LibraryDialog 에 갤러리 화면을 더한다. self.gal: None = 갤러리 카드 화면, ALL = 지금 종류 전체, 그 밖 = 갤러리 id.
    2D 도면 · 3D 모델 · 문서는 따로 관리한다: 종류 탭(모두 탭 없음)마다 그 종류의 갤러리만 보인다."""

    def _gal_setup(self, v):
        """도구 줄 아래 길 안내 줄 (‹ 모든 갤러리 / 이름 ✎ · ＋ 새 갤러리) + 갤러리 카드 격자 (stack 3번째)."""
        k = pal()
        self.gal = None
        # 위 단추 줄 = 지금 종류의 갤러리 (전체 · A · B …). 종류(2D · 3D · 문서)는 제목 옆 '2D 도면 ▾' 에서 바꾼다.
        for b in self.kind_btns:
            b.hide()
        head = v.itemAt(0).layout()
        from PySide6.QtWidgets import QToolButton
        self.kind_pick = QToolButton()
        self.kind_pick.setPopupMode(QToolButton.InstantPopup)
        self.kind_pick.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.kind_pick.setCursor(Qt.PointingHandCursor)
        self.kind_pick.setToolTip(T("2D 도면 · 3D 모델 · 문서 바꾸기"))
        self.kind_pick.setStyleSheet(f"QToolButton {{ border:1px solid {k['line']}; border-radius:10px; padding:5px 10px;"
                                     f" color:{k['ink']}; font-size:9.5pt; font-weight:bold; background:{k['card2']}; }}"
                                     f"QToolButton:hover {{ border-color:{k['line2']}; }}"
                                     "QToolButton::menu-indicator { subcontrol-position: right center; right:6px; }")
        km = QMenu(self.kind_pick)
        km.aboutToShow.connect(lambda: self._fill_kind_menu(km))
        self.kind_pick.setMenu(km)
        head.insertWidget(head.indexOf(self.seg), self.kind_pick)
        self.gtab_btns = []
        self.gtab_style = (f"QToolButton {{ border:none; border-radius:8px; padding:5px 12px; color:{k['mut']};"
                           f" font-size:9pt; background:transparent; }}"
                           f"QToolButton:hover {{ color:{k['ink']}; }}"
                           f"QToolButton:checked {{ background:{k['card']}; color:{k['ink']}; font-weight:bold; }}"
                           "QToolButton::menu-indicator { image:none; width:0; }")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.g_back = pill(T("‹ 모든 갤러리"), "outline")
        self.g_back.clicked.connect(self.go_galleries)
        row.addWidget(self.g_back)
        self.g_title = text("", "h3")
        row.addWidget(self.g_title)
        from PySide6.QtWidgets import QToolButton
        self.g_edit = QToolButton()
        self.g_edit.setIcon(icons.icon("edit", k["mut"], 15))
        self.g_edit.setToolTip(T("이름 · 표지 그림 편집"))
        self.g_edit.setCursor(Qt.PointingHandCursor)
        self.g_edit.setFixedSize(26, 26)
        self.g_edit.setStyleSheet(f"QToolButton{{border:none;border-radius:13px;background:transparent;}}"
                                  f"QToolButton:hover{{background:{k['hover']};}}")
        self.g_edit.clicked.connect(lambda: self.gal not in (None, ALL) and self.edit_gallery(self.gal))
        row.addWidget(self.g_edit)
        self.g_hint = text(T("두 번 누르면 갤러리 열기 · 오른쪽 버튼으로 이름 · 표지 그림 편집"), "sub")
        row.addWidget(self.g_hint)
        row.addStretch(1)
        self.g_new = pill(T("＋ 새 갤러리"), "outline")
        nm = QMenu(self.g_new)
        nm.addAction(T("새 갤러리…"), self.new_gallery)
        nm.addAction(T("하위 폴더마다 갤러리 만들기…"), self.galleries_from_subfolders)
        self.g_new.setMenu(nm)
        row.addWidget(self.g_new)
        v.addLayout(row)
        self.gview = GalleryView(self)
        self.gview.opened.connect(self.open_gallery)
        self.stack.addWidget(self.gview)
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence(Qt.Key_Backspace), self, activated=self._gal_backspace)

    MAX_TABS = 7                                        # 위 단추 줄에 바로 보일 갤러리 수 (나머지는 '더 보기 ▾')

    def _fill_kind_menu(self, m):
        from .dashboard import _kind_of
        m.clear()
        for i, name in enumerate(KINDS):
            n = sum(1 for x in self.items if _kind_of(x.ext) == i)
            a = m.addAction(f"{T(name)}  {n:,}", lambda i=i: self.switch_library(i))
            a.setCheckable(True)
            a.setChecked(i == min(self.kind, 2))

    def _gal_tabs(self):
        """위 단추 줄: '전체' + 지금 종류의 갤러리들. 누르면 그 갤러리로 바로 간다."""
        from PySide6.QtWidgets import QToolButton
        from .dashboard import LIBRARY, _kind_of
        lib = min(self.kind, 2)
        n = sum(1 for x in self.items if _kind_of(x.ext) == lib)
        self.kind_pick.setText(f"{T(KINDS[lib])}  {n:,}")
        self.kind_pick.setIcon(icons.icon(LIBRARY[lib][1], pal()["ink"], 14))
        lay = self.seg.layout()
        for b in self.gtab_btns:
            lay.removeWidget(b)
            b.deleteLater()
        self.gtab_btns = []
        gals = [g for g in load(self.st) if g["kind"] == lib]

        def tab(label, gid, tip=""):
            b = QToolButton()
            b.setText(label)
            b.setToolTip(tip or label)
            b.setCheckable(True)
            b.setChecked(self.gal == gid)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(self.gtab_style)
            b.clicked.connect(lambda _=False, gid=gid: self._tab_go(gid))
            lay.addWidget(b)
            self.gtab_btns.append(b)
            return b
        tab(T("전체"), ALL, T("{k} 전체", k=T(KINDS[lib])))
        for g in gals[:self.MAX_TABS]:
            tab(g["name"] if len(g["name"]) <= 16 else g["name"][:15] + "…", g["id"], g["name"])
        if len(gals) > self.MAX_TABS:
            more = tab(T("더 보기 ▾"), "\0")
            more.setCheckable(False)
            mm = QMenu(more)
            for g in gals[self.MAX_TABS:]:
                a = mm.addAction(g["name"], lambda gid=g["id"]: self._tab_go(gid))
                a.setCheckable(True)
                a.setChecked(self.gal == g["id"])
            more.setMenu(mm)
            more.setPopupMode(QToolButton.InstantPopup)
        self.seg.setVisible(True)

    def _tab_go(self, gid):
        if gid == "\0":
            return
        if self.gal == gid:                             # 지금 연 갤러리를 또 누르면 갤러리 카드 화면으로
            self.go_galleries()
        else:
            self.grid.clearSelection()
            self.tree.clearSelection()
            self.open_gallery(gid)

    def switch_library(self, i):
        """2D 도면 · 3D 모델 · 문서 단추: 그 종류의 갤러리 카드 화면으로."""
        self.grid.clearSelection()
        self.tree.clearSelection()
        self.gal = None
        self.q.blockSignals(True)
        self.q.clear()
        self.q.blockSignals(False)
        self.set_kind(i)
        self._gal_apply()
        self._sel_changed()

    def _gal_backspace(self):
        if self.gal is not None and not self.q.hasFocus():
            self.go_galleries()

    # 화면 바꾸기 ------------------------------------------------------------------------------
    def _gal_apply(self):
        """갤러리 카드 화면 ↔ 파일 화면에 맞게 도구를 보이고 숨긴다."""
        top = self.gal is None
        self._gal_tabs()
        for w in (self.tag_box, self.sort_box, self.b_panel, *self.view_btns):
            w.setVisible(not top)
        kname = T(KINDS[min(self.kind, 2)])
        self.g_back.setText(T("‹ {k} 갤러리", k=kname))
        self.panel.setVisible(not top and cadpreview_opt(self.st, "library/pv_panel"))
        self.g_back.setVisible(not top)
        self.g_edit.setVisible(self.gal not in (None, ALL))
        self.g_hint.setVisible(top)
        if hasattr(self, "help"):
            self.help.setVisible(not top)               # 맨 아래 파일 도움말은 파일 화면에서만
        self.g_new.setVisible(top)
        if top:
            self.g_title.setText(T("{k} 갤러리", k=kname))
        elif self.gal == ALL:
            self.g_title.setText(T("{k} 전체", k=kname))
        else:
            g = find(load(self.st), self.gal)
            self.g_title.setText(g["name"] if g else "")
        self.q.setPlaceholderText(T("갤러리 이름 · 경로 검색") if top else T("이름 · 경로 검색"))
        self.stack.setCurrentIndex(2 if top else self.view)

    def open_gallery(self, gid):
        g = find(load(self.st), gid) if gid not in (None, ALL) else None
        if g is not None and g["kind"] != self.kind:       # 갤러리는 자기 종류의 파일만 보여 준다
            self.kind = g["kind"]
            for j, b in enumerate(self.kind_btns):
                b.setChecked(j == self.kind)
        self.gal = gid
        self.q.blockSignals(True)
        self.q.clear()
        self.q.blockSignals(False)
        self._gal_apply()
        self.reload()
        self.fill()
        self._sel_changed()

    def go_galleries(self):
        self.grid.clearSelection()
        self.tree.clearSelection()
        self.open_gallery(None)

    def gal_member(self):
        """지금 보고 있는 갤러리의 Member (모든 파일 · 갤러리 화면이면 None)."""
        if self.gal in (None, ALL):
            return None
        g = find(load(self.st), self.gal)
        return Member(g) if g else None

    def scope_items(self):
        m = self.gal_member()
        return self.items if m is None else [x for x in self.items if x.path in m]

    def gal_fill(self) -> bool:
        """갤러리 카드 화면이면 카드를 채우고 True."""
        self._gal_tabs()                                # 갤러리를 만들거나 이름을 바꾸면 위 단추 줄도 새로
        if self.gal is not None:
            return False
        n = self.gview.fill(self.items, self.q.text().strip().lower(), min(self.kind, 2))
        self.count.setText(T("갤러리 {n}개", n=n))
        self.empty.setVisible(n == 0 and not self.q.text().strip())
        self.empty.setText(T("아직 {k} 갤러리가 없습니다. '＋ 새 갤러리' 로 프로젝트 · 제품별 갤러리를 만들어 보세요.",
                             k=T(KINDS[min(self.kind, 2)])))
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._place_empty)
        return True

    def gal_empty_text(self) -> str | None:
        if self.gal not in (None, ALL) and not self.scope_items():
            return T("갤러리가 비어 있습니다. 돌아가서 '{k} 전체' 에서 파일을 고르고 오른쪽 버튼 → '갤러리에 넣기' 를 누르거나, "
                     "'＋ 추가' 로 이 갤러리에 폴더를 지정하세요.", k=T(KINDS[min(self.kind, 2)]))
        return None

    # 파일 메뉴 -----------------------------------------------------------------------------
    def gal_menu(self, m: QMenu, sel):
        paths = [x.path for x in sel]
        m.addSeparator()
        sub = m.addMenu(T("갤러리에 넣기"))
        for g in [g for g in load(self.st) if g["kind"] == min(self.kind, 2)]:     # 같은 종류의 갤러리에만
            a = sub.addAction(g["name"], lambda gid=g["id"]: self._gal_add(gid, paths))
            a.setEnabled(g["id"] != self.gal)
        sub.addSeparator()
        sub.addAction(T("새 갤러리…"), lambda: self.new_gallery(paths))
        if self.gal not in (None, ALL):
            m.addAction(T("이 갤러리에서 빼기 ({n}개)", n=len(paths)), lambda: self._gal_remove(paths))
            if len(paths) == 1:
                m.addAction(T("이 그림을 갤러리 표지로"), lambda: self._gal_cover(paths[0]))

    def _gal_add(self, gid, paths):
        add_files(self.st, gid, paths)
        self.gview.gd.forget()

    def _gal_remove(self, paths):
        remove_files(self.st, self.gal, paths)
        self.changed()

    def _gal_cover(self, path):
        gals = load(self.st)
        g = find(gals, self.gal)
        if g:
            _drop_image(g)
            g["cover"] = path
            save(self.st, gals)

    # 갤러리 만들기 · 편집 -------------------------------------------------------------------------
    def new_gallery(self, paths=None):
        g = new(T("새 갤러리"), min(self.kind, 2))
        d = GalleryEditDialog(self, self.st, g, T("새 갤러리"))
        if not d.exec():
            return
        self._gal_store(d, g, created=True)
        if paths:
            add_files(self.st, g["id"], paths)
        if self.gal is None:
            self.changed()

    def edit_gallery(self, gid):
        g = find(load(self.st), gid)
        if g is None:
            return
        d = GalleryEditDialog(self, self.st, g, T("갤러리 편집"))
        if d.exec():
            self._gal_store(d, g)
            self.changed()
            self._gal_apply()

    def _gal_store(self, d: GalleryEditDialog, g: dict, created=False):
        gals = load(self.st)
        cur = find(gals, g["id"])
        if cur is None:
            cur = dict(g)
            gals.append(cur)
        cur["name"], cur["folders"], cur["kind"] = d.g["name"], d.g["folders"], d.g.get("kind", cur.get("kind", 0))
        if d.new_image == "":
            _drop_image(cur)
            cur["cover"] = ""
        elif d.new_image:
            set_image(self.st, cur, d.new_image)
        save(self.st, gals)
        self.reload(fresh=True)                         # 갤러리 폴더는 갤러리마다 따로 읽는다 (라이브러리 폴더 목록과 별개)
        self.gview.gd.forget()

    def gal_fill_add_menu(self, m) -> bool:
        if self.gal in (None, ALL):
            return False
        g = find(load(self.st), self.gal)
        if g is None:
            return False
        m.addAction(T("이 갤러리에 폴더 지정…"), self._gal_pick_folder)
        m.addAction(T("이 갤러리에 파일 넣기…"), self._gal_pick_files)
        if g["folders"]:
            m.addSeparator()
            sub = m.addMenu(T("이 갤러리 폴더 ({n})", n=len(g["folders"])))
            for d in g["folders"]:
                sub.addAction(T("지정 해제: {p}", p=d), lambda d=d: self._gal_unlink(d))
        m.addSeparator()
        m.addAction(T("편집…"), lambda: self.edit_gallery(self.gal))
        return True

    def _gal_pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, T("갤러리 폴더"), self.st.value("library/last_dir", "") or "")
        if not d:
            return
        d = os.path.normpath(d)
        self.st.setValue("library/last_dir", d)
        gals = load(self.st)
        g = find(gals, self.gal)
        if g is not None and d not in g["folders"]:
            g["folders"].append(d)
            save(self.st, gals)
            self.reload(fresh=True)
            self.changed()

    def _gal_pick_files(self):
        from .dashboard import LIBRARY
        exts = " ".join("*" + e for e in sorted(LIBRARY[min(self.kind, 2)][2]))
        paths, _ = QFileDialog.getOpenFileNames(self, T("이 갤러리에 파일 넣기…"), self.st.value("library/last_dir", "") or "",
                                                T(KINDS[min(self.kind, 2)]) + f" ({exts})")
        if paths:
            self.st.setValue("library/last_dir", os.path.dirname(paths[0]))
            add_files(self.st, self.gal, [os.path.normpath(p) for p in paths])
            self.changed()

    def _gal_unlink(self, d):
        gals = load(self.st)
        g = find(gals, self.gal)
        if g is not None:
            g["folders"] = [x for x in g["folders"] if x != d]
            save(self.st, gals)
            self.changed()

    def pick_gallery_image(self, gid):
        f, _ = QFileDialog.getOpenFileName(self, T("표지 그림"), self.st.value("library/last_img_dir", "") or "",
                                           T("그림 파일") + " (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if not f:
            return
        self.st.setValue("library/last_img_dir", os.path.dirname(f))
        gals = load(self.st)
        g = find(gals, gid)
        if g and set_image(self.st, g, f):
            save(self.st, gals)
            self.gview.gd.forget()
            self.gview.viewport().update()

    def clear_gallery_image(self, gid):
        gals = load(self.st)
        g = find(gals, gid)
        if g:
            _drop_image(g)
            g["cover"] = ""
            save(self.st, gals)
            self.gview.gd.forget()
            self.gview.viewport().update()

    def delete_gallery(self, gid):
        gals = load(self.st)
        g = find(gals, gid)
        if g and confirm_delete(self, g):
            _drop_image(g)
            save(self.st, [x for x in gals if x["id"] != gid])
            if self.gal == gid:
                self.gal = None
                self._gal_apply()
            self.changed()

    def galleries_from_subfolders(self):
        d = QFileDialog.getExistingDirectory(self, T("갤러리를 만들 하위 폴더가 있는 폴더"),
                                             self.st.value("library/last_dir", "") or "")
        if not d:
            return
        try:
            subs = sorted(e.path for e in os.scandir(d) if e.is_dir() and not e.name.startswith("."))
        except OSError:
            subs = []
        if not subs:
            QMessageBox.information(self, T("새 갤러리"), T("하위 폴더가 없습니다."))
            return
        gals = load(self.st)
        linked = {(_nc(f), g["kind"]) for g in gals for f in g["folders"]}
        made = 0
        for s in subs:
            if (_nc(s), min(self.kind, 2)) in linked:
                continue
            g = new(os.path.basename(s), min(self.kind, 2))
            g["folders"] = [os.path.normpath(s)]
            gals.append(g)
            made += 1
        save(self.st, gals)
        self.st.setValue("library/last_dir", os.path.normpath(d))
        self.reload(fresh=True)
        self.changed()
        QMessageBox.information(self, T("새 갤러리"), T("하위 폴더 {n}개로 갤러리 {m}개를 만들었습니다.", n=len(subs), m=made))


def cadpreview_opt(st, key):
    return cp.opt(st, key)


dashlang.EN.update({"갤러리 {n}개": "{n} galleries"})


dashlang.EN.update({
    "{k} 전체": "All {k}", "{k} 갤러리": "{k} galleries", "‹ {k} 갤러리": "‹ {k} galleries",
    "갤러리로 묶지 않은 것까지 모두": "Everything, grouped or not",
    "아직 {k} 갤러리가 없습니다. '＋ 새 갤러리' 로 프로젝트 · 제품별 갤러리를 만들어 보세요.":
        "No {k} galleries yet. Click '＋ New gallery' to group them by project or product.",
    "갤러리가 비어 있습니다. 돌아가서 '{k} 전체' 에서 파일을 고르고 오른쪽 버튼 → '갤러리에 넣기' 를 누르거나, '＋ 추가' 로 이 갤러리에 폴더를 지정하세요.":
        "This gallery is empty. Go back to 'All {k}', right-click files → 'Add to gallery', or assign a folder with '＋ Add'.",
})


def gallery_sources(settings) -> tuple[list[str], list[str]]:
    """모든 갤러리의 (지정 폴더, 넣은 파일) — 라이브러리 폴더 목록과 따로 읽어 라이브러리 항목에 더한다."""
    dirs, files = [], []
    for g in load(settings):
        dirs += [d for d in g["folders"] if d not in dirs]
        files += g["files"]
    return dirs, files


def _gal_menu_strings():
    dashlang.EN.update({
        "이 갤러리에 폴더 지정…": "Assign a folder to this gallery…", "이 갤러리에 파일 넣기…": "Add files to this gallery…",
        "이 갤러리 폴더 ({n})": "This gallery's folders ({n})", "지정 해제: {p}": "Unassign: {p}",
        "갤러리 폴더": "Gallery folder",
    })


_gal_menu_strings()


dashlang.EN.update({"폴더를 읽는 중…": "Reading folders…", "전체": "All", "더 보기 ▾": "More ▾", "2D 도면 · 3D 모델 · 문서 바꾸기": "Switch 2D drawings · 3D models · documents"})
