"""라이브러리 창의 오른쪽 미리보기 칸 · 폴더 지정 창 · 미리보기 설정 창.

- CadPanel: 고른 파일 하나를 크게 보여 준다.
    · STEP · IGES: 3D 보기 (office/cadview, Windows 는 Hub 창 안 WebView2 · 그 밖에는 '3D 창으로 보기' 별도 창)
    · DWG · PRT · SolidWorks: 파일 안의 미리보기 그림 (hub/cadpreview.py) — 확대 · 축소 · 끌어서 보기
    · 그림 · PDF · Word · Excel · PowerPoint · 한글: 세컨드 브레인 미리보기와 같은 그림 · 쪽 넘기기
    · 직접 넣은 그림이 있으면 그것을 먼저 보여 준다
- LibFoldersDialog: 라이브러리에 보일 폴더를 고르고 빼는 창 (지정한 폴더 안의 파일만 라이브러리에 나옴).
- PreviewSettingsDialog: 미리보기 켜기 · 끄기 (종류별), STEP 3D 그림 한꺼번에 만들기.
영어 문구는 여기서 dashlang.EN 에 더한다 (다른 작업과 dashlang.py 가 겹치지 않게).
"""
from __future__ import annotations

import json
import os
import time

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout,
                               QWidget)

from app import theme

from . import cadpreview as cp
from . import dashlang, docpreview
from .dashlang import T
from .foldermap import ZOOMS, ZoomImage, ago, human_size, reveal
from .widgets import pal, pill, text

dashlang.EN.update({
    # 폴더 지정
    "라이브러리 폴더": "Library folders",
    "라이브러리에 보일 폴더": "Folders shown in the library",
    "여기에 넣은 폴더(와 그 안의 하위 폴더)에 있는 도면 · 3D 모델 · 문서만 라이브러리에 보입니다.":
        "Only drawings, 3D models and documents inside these folders (and their subfolders) appear in the library.",
    "폴더 추가…": "Add folder…", "빼기": "Remove", "완료": "Done",
    "아직 지정한 폴더가 없습니다. '폴더 추가…' 를 눌러 도면 · 문서가 있는 폴더를 고르세요.":
        "No folders yet. Click 'Add folder…' and pick a folder with your drawings and documents.",
    "세컨드 브레인이 읽은 업무 폴더도 같이 보기": "Also include the work folders read by Second Brain",
    "파일 {n}개": "{n} files", "폴더를 찾을 수 없음": "Folder not found",
    "보일 폴더 고르기": "Choose folders", "폴더 지정": "Folders",
    "라이브러리에 보일 폴더 고르기 · 빼기": "Choose which folders appear in the library",
    "라이브러리에 보일 폴더를 아직 고르지 않았습니다.": "You haven't chosen any library folders yet.",
    "폴더를 고르면 그 안의 도면 · 3D 모델 · 문서만 여기에 모입니다.":
        "Pick folders and only the drawings, 3D models and documents inside them are gathered here.",
    "직접 추가한 파일 {n}개": "{n} files added by hand",
    # 미리보기 설정
    "미리보기 설정": "Preview settings",
    "카드에 미리보기 그림 보이기": "Show preview pictures on cards",
    "DWG — 파일 안에 저장된 미리보기 그림": "DWG — preview picture saved inside the file",
    "STEP · IGES — 3D 보기 (돌리기 · 확대), 카드에는 3D 그림": "STEP · IGES — 3D view (rotate, zoom); 3D picture on cards",
    "PRT · SolidWorks — 파일 안에 들어 있는 미리보기 그림": "PRT · SolidWorks — preview picture inside the file",
    "Windows 탐색기 썸네일도 쓰기 (NX · Creo · DWG TrueView 등이 깔려 있으면)":
        "Also use Windows Explorer thumbnails (if NX, Creo, DWG TrueView etc. are installed)",
    "그림 · PDF · 문서 첫 쪽": "Pictures, PDF and document first pages",
    "오른쪽 미리보기 칸 보이기": "Show the preview panel on the right",
    "STEP 3D 그림 한꺼번에 만들기": "Make all STEP 3D pictures now",
    "카드 그림이 없는 STEP · IGES {n}개를 3D 보기로 한 번씩 열어 카드 그림을 만듭니다.":
        "Opens each of the {n} STEP / IGES files without a card picture in the 3D view once to make one.",
    "3D 그림 만드는 중 {i} / {n}…": "Making 3D pictures {i} / {n}…", "3D 그림 {n}개를 만들었습니다.": "Made {n} 3D pictures.",
    "모든 STEP · IGES 파일에 카드 그림이 있습니다.": "Every STEP / IGES file already has a card picture.",
    "직접 넣은 그림이 늘 먼저 보입니다 (카드 오른쪽 버튼 → '미리보기 그림 넣기…').":
        "Pictures you set yourself always come first (right-click a card → 'Set preview picture…').",
    # 미리보기 칸
    "미리보기": "Preview", "미리보기 칸 보이기 · 숨기기": "Show / hide the preview panel",
    "파일을 하나 고르면 여기에 미리보기가 보입니다.": "Pick a file to preview it here.",
    "미리보기 그림 넣기…": "Set preview picture…", "미리보기 그림 지우기": "Remove preview picture",
    "미리보기 그림 고르기": "Choose a preview picture", "그림": "Images",
    "그림을 읽을 수 없습니다.": "Couldn't read that picture.",
    "직접 넣은 그림": "Picture set by you", "3D 창으로 보기": "Open 3D in a window",
    "이 파일에는 미리보기 그림이 없습니다.": "This file has no preview picture.",
    "DWG 파일 안의 미리보기 그림": "Preview picture inside the DWG file",
    "3D 보기에서 찍은 그림": "Picture taken in the 3D view",
    "같은 이름의 STEP 파일로 3D 보기": "3D view from the STEP file with the same name",
    "이 3D 모델은 미리보기로 열 수 없습니다.": "This 3D model can't be opened in the preview.",
    "구분할 수 있게 그림(제품 사진 · 캡처)을 넣어 두면 카드와 미리보기에 그 그림이 보입니다.":
        "Add a picture (product photo or screenshot) so you can tell it apart; it shows on the card and in the preview.",
    "직접 넣은 그림 · 3D 는 '3D 창으로 보기' 로 열 수 있습니다": "Picture set by you · open 3D with 'Open 3D in a window'",
    "3D 로 보려면 같은 이름의 STEP 파일을 같은 폴더나 'STEP' 하위 폴더에 두세요 (CAD 에서 STEP 으로 내보내기).":
        "To see it in 3D, put a STEP file with the same name in the same folder or a 'STEP' subfolder (export STEP from your CAD).", "파일 안의 미리보기 그림": "Preview picture inside the file",
    "Windows 썸네일": "Windows thumbnail",
    "AutoCAD 로 그린 고화질 그림": "High-quality picture drawn by AutoCAD",
    "ODA 로 다시 그린 고화질 도면": "High-quality drawing redrawn with ODA",
    "고화질 도면을 그리는 중… (지금은 파일 안의 작은 그림)":
        "Drawing a high-quality preview… (showing the small picture inside the file for now)",
    "DWG — 고화질 (ODA File Converter 또는 AutoCAD 로 도면을 또렷하게 다시 그림)":
        "DWG — high quality (redraws the drawing sharply with ODA File Converter or AutoCAD)",
    "DWG — 고화질 (무료 ODA File Converter 를 설치하면 켜짐)": "DWG — high quality (install the free ODA File Converter to enable)",
    "파일 안의 작은 그림이라 흐립니다. 무료 ODA File Converter 를 설치하면 도면을 또렷하게 다시 그립니다.":
        "This small picture inside the file is blurry. Install the free ODA File Converter to redraw drawings sharply.",
    "ODA File Converter 받기": "Get ODA File Converter",
    "3D 카드 그림 만드는 중 {i} / {n}… (파일을 고르면 멈춤)": "Making 3D card pictures {i} / {n}… (stops when you pick a file)",
    "미리보기가 꺼져 있습니다 (⚙ 미리보기 설정).": "Previews are turned off (⚙ Preview settings).",
    "저장할 때 미리보기 그림을 넣지 않은 파일일 수 있습니다. 오른쪽 버튼 → '미리보기 그림 넣기…' 로 직접 넣을 수 있습니다.":
        "The file may have been saved without a preview. Right-click → 'Set preview picture…' to add one yourself.",
    "3D 보기는 Windows 의 Microsoft Edge WebView2 로 Hub 창 안에 열립니다. 여기서는 '3D 창으로 보기' 를 눌러 주세요.":
        "The 3D view opens inside Hub on Windows (Microsoft Edge WebView2). Here, click 'Open 3D in a window'.",
    "3D 보기를 준비하는 중…": "Preparing the 3D viewer…",
    "라이브러리에 보일 폴더를 아직 고르지 않았습니다. 막대를 누른 뒤 '폴더 지정' 에서 고르세요.":
        "No library folders yet. Click a bar, then 'Folders' to choose them.",
    "지정한 폴더에 {kind} 파일이 없습니다.": "No {kind} files in your library folders.",
    "직접 입력…": "Custom…", "상태 직접 입력": "Custom status", "상태 이름": "Status name",
    "이전": "Previous", "다음": "Next", "축소": "Zoom out", "확대": "Zoom in", "맞춤": "Fit",
})


# 미리보기 그림 직접 넣기 ----------------------------------------------------------------------
def pick_custom_image(parent, settings, path: str) -> bool:
    start = settings.value("library/last_img_dir", "") or os.path.dirname(path)
    f, _ = QFileDialog.getOpenFileName(parent, T("미리보기 그림 고르기"), start,
                                       T("그림") + " (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
    if not f:
        return False
    settings.setValue("library/last_img_dir", os.path.dirname(f))
    if not cp.set_custom_image(settings, path, f):
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(parent, T("미리보기"), T("그림을 읽을 수 없습니다."))
        return False
    return True


def flags(settings) -> dict:
    return {k: cp.opt(settings, k) for k, _d in cp.OPTS}


PIC_HINT = "구분할 수 있게 그림(제품 사진 · 캡처)을 넣어 두면 카드와 미리보기에 그 그림이 보입니다."
PRT_HINT = "3D 로 보려면 같은 이름의 STEP 파일을 같은 폴더나 'STEP' 하위 폴더에 두세요 (CAD 에서 STEP 으로 내보내기)."


# 3D 보기 (Hub 창 안 WebView2) -----------------------------------------------------------------
class Web3D(QWidget):
    """office/cadview 페이지를 담는 자리. Windows + WebView2 가 있으면 창 안에, 아니면 None 을 돌려주는 make() 로 만든다."""
    state = Signal(dict)

    @staticmethod
    def available() -> bool:
        from . import office
        try:
            return office.embed_ok()
        except Exception:
            return False

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.web = None
        self.path = ""
        self.loaded = False
        self.asked_at = 0.0           # 대답을 기다리는 물음을 처음 보낸 때 (페이지가 죽으면 대답이 영영 안 옴)
        v = QVBoxLayout(self)
        self.wait = QLabel(T("3D 보기를 준비하는 중…"), self)
        self.wait.setAlignment(Qt.AlignCenter)
        v.addWidget(self.wait)

    def _make(self):
        if self.web is not None:
            return
        from PySide6.QtWebView import QWebView, QWebViewSettings
        self.winId()
        self.web = QWebView(self.windowHandle())
        st = self.web.settings()
        st.setAttribute(QWebViewSettings.WebAttribute.JavaScriptEnabled, True)
        st.setAttribute(QWebViewSettings.WebAttribute.LocalStorageEnabled, True)
        self.web.setGeometry(0, 0, self.width(), self.height())
        self.web.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.web is not None:
            self.web.setGeometry(0, 0, self.width(), self.height())

    def showEvent(self, e):
        # 라이브러리 창을 닫았다 다시 열면(같은 창을 다시 씀) WebView2 창이 숨은 채 남아
        # '3D 보기를 준비하는 중…' 글자만 보이는 일이 있었다. 보일 때마다 다시 띄운다.
        super().showEvent(e)
        self._reshow()

    def _reshow(self):
        if self.web is not None:
            try:
                self.web.setGeometry(0, 0, self.width(), self.height())
                self.web.show()
            except RuntimeError:
                self.web, self.loaded = None, False

    def open(self, path: str):
        from PySide6.QtCore import QUrl

        from . import office
        self._make()
        self._reshow()
        self.path = path
        if not self.loaded:
            self.loaded = True
            self.web.setUrl(QUrl(office.cad_url(path, "en" if dashlang.en() else "ko", not theme.dark_mode)))
        else:
            self.web.runJavaScript(f"rsOpen({json.dumps(path)})", lambda _r: None)   # 이 PySide 는 콜백이 꼭 있어야 함

    def shutdown(self):
        """WebView2 를 바로 없앤다. 남겨 두면 보이지 않아도 계속 그려 Hub 전체가 느려진다."""
        w, self.web, self.loaded, self.asked_at = self.web, None, False, 0.0
        if w is None:
            return
        try:
            from PySide6.QtCore import QUrl
            w.setUrl(QUrl("about:blank"))
        except Exception:
            pass
        try:
            w.hide()
            w.deleteLater()
        except Exception:
            pass

    def ask(self, cb):
        """3D 보기 상태 (status: loading · ok · error, snap: saved …)."""
        if self.web is None:
            cb({})
            return
        if not self.asked_at:
            self.asked_at = time.time()

        def got(r):
            self.asked_at = 0.0
            try:
                cb(json.loads(r) if isinstance(r, str) else (r or {}))
            except ValueError:
                cb({})
        self.web.runJavaScript("JSON.stringify(window.rsState || {})", got)


# 오른쪽 미리보기 칸 --------------------------------------------------------------------------
class CadPanel(QFrame):
    changed = Signal(str)             # 직접 넣은 그림 · 3D 그림이 바뀜 (경로)
    snapped = Signal(str)             # 3D 보기가 카드 그림을 저장함 (웹 서버 스레드에서 보냄 → 화면 스레드로 넘어옴)

    def __init__(self, settings, opener, parent=None):
        super().__init__(parent)
        self.st, self.opener = settings, opener
        self.item = None
        self.zoom, self.page, self.pages = 1.0, 0, 0
        self.batching, self.batch_cancel = False, False
        from . import dwghd
        dwghd.hd().done.connect(self._hd_done)
        k = pal()
        self.setObjectName("cadpanel")
        self.setMinimumWidth(320)
        self.setStyleSheet(f"QFrame#cadpanel {{ background:{k['card']}; border:1px solid {k['line']}; border-radius:12px; }}"
                           f"QLabel {{ background:transparent; }}"
                           f"QTextBrowser {{ background:{k['card2']}; color:{k['ink']}; border:1px solid {k['line']};"
                           f" border-radius:10px; padding:6px; font-size:9pt; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(6)
        self.name = text("", "h3", wrap=True)
        self.name.setStyleSheet("font-size:10.5pt; font-weight:bold;")
        v.addWidget(self.name)
        self.meta = text("", "sub", wrap=True)
        v.addWidget(self.meta)
        acts = QHBoxLayout()
        acts.setSpacing(6)
        self.b_open = pill(T("열기"), "primary")
        self.b_open.clicked.connect(lambda: self.item and self.opener(self.item.path))
        self.b_reveal = pill(T("폴더에서 보기"))
        self.b_reveal.clicked.connect(lambda: self.item and reveal(self.item.path))
        self.b_win = pill(T("3D 창으로 보기"))
        self.b_win.clicked.connect(self._open_window)
        for b in (self.b_open, self.b_reveal, self.b_win):
            acts.addWidget(b)
        acts.addStretch(1)
        v.addLayout(acts)
        v.addWidget(self._bar())
        self.stack = QStackedWidget()
        self.empty = text(T("파일을 하나 고르면 여기에 미리보기가 보입니다."), "sub", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        page0 = QWidget()
        ev = QVBoxLayout(page0)
        ev.addStretch(1)
        ev.addWidget(self.empty)
        self.b_pic_big = pill(T("미리보기 그림 넣기…"), "primary")   # 미리보기가 없을 때 바로 그림을 넣는 큰 단추
        self.b_pic_big.clicked.connect(self._pick)
        bh = QHBoxLayout()
        bh.addStretch(1)
        bh.addWidget(self.b_pic_big)
        bh.addStretch(1)
        ev.addLayout(bh)
        ev.addStretch(1)
        self.b_pic_big.hide()
        self.stack.addWidget(page0)                                # 0
        self.image = ZoomImage()
        self.image.setStyleSheet(f"QScrollArea {{ background:{k['card2']}; border:1px solid {k['line']}; border-radius:10px; }}"
                                 f"QScrollArea > QWidget > QWidget {{ background:{k['card2']}; }}")
        self.image.zoom_wheel.connect(lambda d: self._step_zoom(d))
        self.image.reset.connect(lambda: self._set_zoom(1.0))
        self.stack.addWidget(self.image)                           # 1
        self.body = QTextBrowser()
        self.body.setOpenLinks(False)
        self.stack.addWidget(self.body)                            # 2
        self.web = Web3D() if Web3D.available() else None
        from . import office
        office.on_cad_thumb = self.snapped.emit           # '3D 창으로 보기' 별도 창에서 찍은 그림도 같이 받는다
        self.snapped.connect(self.changed.emit)
        self.snapped.connect(self._twin_snapped)          # PRT 의 짝 STEP 그림이 찍히면 PRT 카드도 다시 그린다
        self.model = None
        self.watch = QTimer(self)                         # 3D 보기가 열리지 못하면 '그림 넣기' 안내로 바꾼다
        self.watch.setInterval(1000)
        self.watch.timeout.connect(self._watch_3d)
        self.watch_t = 0.0
        self.watch_fixed = False
        if self.web is not None:
            self.stack.addWidget(self.web)                         # 3
        v.addWidget(self.stack, 1)
        self.src = text("", "sub", wrap=True)
        v.addWidget(self.src)
        row = QHBoxLayout()
        self.b_pic = pill(T("미리보기 그림 넣기…"), "chip")
        self.b_pic.clicked.connect(self._pick)
        self.b_unpic = pill(T("미리보기 그림 지우기"), "chip")
        self.b_unpic.clicked.connect(self._unpick)
        self.b_oda = pill(T("ODA File Converter 받기"), "chip")      # DWG 고화질용 무료 변환기 (hub/dwghd.py)
        self.b_oda.clicked.connect(self._get_oda)
        row.addWidget(self.b_pic)
        row.addWidget(self.b_unpic)
        row.addWidget(self.b_oda)
        row.addStretch(1)
        v.addLayout(row)
        self.show_item(None)

    # 확대 · 쪽 넘기기 막대 (세컨드 브레인 미리보기와 같은 모양) ------------------------------------
    def _bar(self):
        self.vbar = QFrame()
        h = QHBoxLayout(self.vbar)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        k = pal()
        css = (f"QToolButton {{ background:transparent; color:{k['mut']}; border:1px solid {k['line']}; border-radius:7px;"
               f" padding:1px 8px; font-size:9pt; }} QToolButton:hover {{ color:{k['ink']}; }}"
               f" QToolButton:disabled {{ color:{k['line']}; }}")

        def b(t, tip, fn):
            x = QToolButton()
            x.setText(t)
            x.setToolTip(tip)
            x.setCursor(Qt.PointingHandCursor)
            x.setStyleSheet(css)
            x.clicked.connect(fn)
            h.addWidget(x)
            return x
        self.b_prev = b("‹", T("이전"), lambda: self._go_page(self.page - 1))
        self.page_l = QLabel()
        self.page_l.setStyleSheet(f"color:{k['sub']}; font-size:8.5pt; padding:0 4px;")
        h.addWidget(self.page_l)
        self.b_next = b("›", T("다음"), lambda: self._go_page(self.page + 1))
        h.addStretch(1)
        b("−", T("축소"), lambda: self._step_zoom(-1))
        self.zoom_l = QLabel("100%")
        self.zoom_l.setStyleSheet(f"color:{k['sub']}; font-size:8.5pt; min-width:38px;")
        self.zoom_l.setAlignment(Qt.AlignCenter)
        h.addWidget(self.zoom_l)
        b("+", T("확대"), lambda: self._step_zoom(1))
        b(T("맞춤"), T("맞춤"), lambda: self._set_zoom(1.0))
        return self.vbar

    def _step_zoom(self, d):
        i = min(range(len(ZOOMS)), key=lambda j: abs(ZOOMS[j] - self.zoom))
        self._set_zoom(ZOOMS[max(0, min(len(ZOOMS) - 1, i + d))] if d else 1.0)

    def _set_zoom(self, z):
        self.zoom = z
        self.zoom_l.setText(f"{round(z * 100)}%")
        self.image.set_zoom(z)

    def _go_page(self, p):
        if self.item is None or not (0 <= p < self.pages):
            return
        self.page = p
        self._show_doc(self.item, p)

    def _paging(self):
        multi = self.pages > 1
        for w in (self.b_prev, self.page_l, self.b_next):
            w.setVisible(multi)
        if multi:
            self.page_l.setText(f"{self.page + 1} / {self.pages}")
            self.b_prev.setEnabled(self.page > 0)
            self.b_next.setEnabled(self.page < self.pages - 1)

    # 보여 주기 -------------------------------------------------------------------------------
    def _set_image(self, img: QImage | None, source: str = ""):
        if img is None or img.isNull():
            return False
        self.stack.setCurrentIndex(1)
        self.zoom = 1.0
        self.zoom_l.setText("100%")
        self.image.set_image(img, 1.0)
        self.vbar.show()
        self.src.setText(T(source) if source else "")
        return True

    def show_item(self, it):
        self.item = it
        self.pages, self.page = 0, 0
        self._paging()
        self.vbar.hide()
        self.src.setText("")
        on = it is not None
        for w in (self.b_open, self.b_reveal, self.b_pic):
            w.setVisible(on)
        self.b_win.setVisible(False)
        self.b_unpic.setVisible(False)
        self.b_oda.setVisible(False)
        self.b_pic_big.hide()
        if not on:
            self.name.setText(T("미리보기"))
            self.meta.setText("")
            self.stack.setCurrentIndex(0)
            self.empty.setText(T("파일을 하나 고르면 여기에 미리보기가 보입니다."))
            return
        self.name.setText(it.name)
        self.name.setToolTip(it.path)
        self.meta.setText(f"{ago(it.mtime)}  ·  {human_size(it.size)}\n{os.path.dirname(it.path)}")
        f = flags(self.st)
        ext = it.ext
        is3d = ext in cp.STEP_EXTS and f.get("library/pv_step", True)
        self.model = it.path if is3d else None             # 3D 보기로 여는 파일 (PRT 면 같은 이름 STEP)
        if not is3d and ext in (".prt", ".asm") and f.get("library/pv_step", True) and f.get("library/pv_prt", True):
            self.model = cp.twin_3d(it.path)
        twin = bool(self.model) and not is3d
        self.b_win.setVisible(bool(self.model))
        custom = cp.custom_image(self.st, it.path)
        self.b_unpic.setVisible(bool(custom))
        self.watch.stop()
        if custom:
            self._set_image(QImage(custom), "직접 넣은 그림" if not self.model else
                            "직접 넣은 그림 · 3D 는 '3D 창으로 보기' 로 열 수 있습니다")
            return
        if self.model:
            note = (T("같은 이름의 STEP 파일로 3D 보기") + f": {os.path.basename(self.model)}") if twin else ""
            if self.web is not None:
                self.stack.setCurrentIndex(3)
                self.src.setText(note or (T("3D 보기에서 찍은 그림") if cp.snapshot(it.path) else ""))
                self.web.open(self.model)
                self.watch_t = time.time()
                self.watch_fixed = False
                self.watch.start()
                return
            img = QImage(custom) if custom else cp.snapshot(self.model)
            if not self._set_image(img, "직접 넣은 그림" if custom else "3D 보기에서 찍은 그림"):
                self._empty(T("3D 보기는 Windows 의 Microsoft Edge WebView2 로 Hub 창 안에 열립니다. 여기서는 '3D 창으로 보기' 를 눌러 주세요."))
            return
        if ext in cp.IMG_EXTS:
            if self._set_image(QImage(it.path)):
                return
        elif ext in docpreview.DOC_EXTS and f.get("library/pv_doc", True):
            if self._show_doc(it, 0):
                return
        else:
            img = cp.auto_thumbnail(it.path, ext, f, big=True)
            if img is not None and ext == ".dwg" and f.get("library/pv_dwg_hd", True):
                from . import dwghd
                if dwghd.has(it.path):
                    self._set_image(img, dwghd.method())
                    return
                if dwghd.hd().want(it.path, first=True):
                    self._set_image(img, "고화질 도면을 그리는 중… (지금은 파일 안의 작은 그림)")
                    return
                if not dwghd.available():
                    self._set_image(img, "파일 안의 작은 그림이라 흐립니다. 무료 ODA File Converter 를 설치하면 도면을 또렷하게 다시 그립니다.")
                    self.b_oda.setVisible(True)
                    return
            if img is not None:
                src = cp.source_name(ext)
                if ext not in (".dwg",) and ext not in cp.STEP_EXTS and img is not None and src == "":
                    src = "Windows 썸네일"
                self._set_image(img, src or "Windows 썸네일")
                if ext in (".prt", ".asm"):
                    self.src.setText(self.src.text() + "\n" + T(PRT_HINT))
                return
        if not f.get("library/pv_on", True):
            self._empty(T("미리보기가 꺼져 있습니다 (⚙ 미리보기 설정)."))
            return
        if ext in (".prt", ".asm"):
            self._empty(T("이 파일에는 미리보기 그림이 없습니다.") + "\n\n" + T(PRT_HINT) + "\n" + T(PIC_HINT), pic=True)
            return
        self._empty(T("이 파일에는 미리보기 그림이 없습니다.") + "\n\n" +
                    T("저장할 때 미리보기 그림을 넣지 않은 파일일 수 있습니다. 오른쪽 버튼 → '미리보기 그림 넣기…' 로 직접 넣을 수 있습니다."),
                    pic=True)

    def _get_oda(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from . import dwghd
        QDesktopServices.openUrl(QUrl(dwghd.ODA_PAGE))

    def close_3d(self):
        """창을 닫을 때: 3D 그림 만들기를 멈추고 WebView2 와 고화질 알림 연결을 정리한다."""
        self.batch_cancel = True
        self.batching = False
        from . import dwghd
        try:
            dwghd.hd().done.disconnect(self._hd_done)
        except (RuntimeError, TypeError):
            pass
        if self.web is not None:
            self.web.shutdown()

    def _hd_done(self, path):
        if self.item is not None and self.item.path == path:
            self.show_item(self.item)                    # 고화질 그림이 다 됐으면 바로 바꿔 보여 준다

    def _empty(self, msg, pic: bool = False):
        self.stack.setCurrentIndex(0)
        self.empty.setText(msg)
        self.b_pic_big.setVisible(pic and self.item is not None)

    def _show_doc(self, it, page) -> bool:
        try:
            pv = docpreview.preview(it.path, it.ext, it.mtime, page=page)
        except Exception:
            pv = None
        if pv is None:
            return False
        self.pages, self.page = pv.pages, pv.page
        if pv.image is not None:
            self._set_image(pv.image)
        else:
            for name, img in (pv.images or {}).items():
                self.body.document().addResource(2, name, img)      # QTextDocument.ImageResource
            self.body.setHtml(pv.html)
            self.stack.setCurrentIndex(2)
            self.vbar.show()
        self._paging()
        return True

    # 버튼 ------------------------------------------------------------------------------------
    def _watch_3d(self):
        """3D 보기 상태를 1초마다 본다. 'error' 면 그림 넣기 안내로 바꾼다 (열리면 · 다른 파일이면 그만 봄)."""
        it, model = self.item, self.model
        if it is None or not model or self.web is None or time.time() - self.watch_t > 600:
            self.watch.stop()
            return
        w = self.web
        if w.asked_at and time.time() - w.asked_at > 12 and not self.watch_fixed:
            # 3D 보기 페이지가 대답하지 않음 (WebView2 가 죽었음): 한 번 새로 만든다
            from . import office
            self.watch_fixed = True
            office.log("cad: 3d view not answering, recreating", os.path.basename(model))
            w.shutdown()
            w.open(model)
            self.watch_t = time.time()
            return
        if w.asked_at:
            return                                          # 앞 물음의 대답을 아직 기다림

        def got(s):
            if self.item is not it or self.model != model:
                return
            s = s or {}
            st = s.get("status")
            from . import office
            if st == "ok":
                self.watch.stop()
                office.log("cad: 3d ok", os.path.basename(model), s.get("tris"), "tris",
                           "cached" if s.get("cached") else f"read {s.get('ms')}ms")
            elif st == "error":
                self.watch.stop()
                office.log("cad: 3d error", os.path.basename(model), s.get("msg", ""))
                self._no_3d(s.get("msg", ""))
        self.web.ask(got)

    def _no_3d(self, why: str = ""):
        msg = T("이 3D 모델은 미리보기로 열 수 없습니다.")
        if why:
            msg += f"\n({why[:160]})"
        self._empty(msg + "\n\n" + T(PIC_HINT), pic=True)

    def _twin_snapped(self, path):
        it = self.item
        if it is not None and self.model and it.path != self.model and \
                os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(self.model)):
            self.changed.emit(it.path)

    def _open_window(self):
        if self.item is None:
            return
        from . import office
        err = office.open_app_window(office.cad_url(self.model or self.item.path, "en" if dashlang.en() else "ko",
                                                    not theme.dark_mode))
        if err:
            self.src.setText(err)

    def _pick(self):
        if self.item and pick_custom_image(self, self.st, self.item.path):
            self.changed.emit(self.item.path)
            self.show_item(self.item)

    def _unpick(self):
        if self.item:
            cp.clear_custom_image(self.st, self.item.path)
            self.changed.emit(self.item.path)
            self.show_item(self.item)

    # STEP 3D 그림 한꺼번에 -------------------------------------------------------------------
    def batch_snapshots(self, paths: list[str], progress, done):
        """paths 를 3D 보기로 하나씩 열어 카드 그림을 만든다. progress(i, n), done(n_ok)."""
        if self.web is None or not paths:
            done(0)
            return
        state = {"i": 0, "ok": 0, "t": 0.0}
        self.batching, self.batch_cancel = True, False

        def step():
            if state["i"] >= len(paths) or self.batch_cancel:
                self.batching = False
                done(state["ok"])
                return
            progress(state["i"] + 1, len(paths))
            self.stack.setCurrentIndex(3)
            self.web.open(paths[state["i"]])
            state["t"] = time.time()
            QTimer.singleShot(700, poll)

        def poll():
            if self.batch_cancel:                        # 사용자가 다른 파일을 골랐음: 거기서 멈춤
                step()
                return

            def got(s):
                st, snap = s.get("status"), s.get("snap", "")
                if st == "ok" and snap == "saved":
                    state["ok"] += 1
                if (st == "ok" and snap and snap != "saving") or st == "error" or time.time() - state["t"] > 300:
                    state["i"] += 1
                    step()
                else:
                    QTimer.singleShot(500, poll)
            self.web.ask(got)
        step()


# 폴더 지정 창 --------------------------------------------------------------------------------
class LibFoldersDialog(QDialog):
    """라이브러리에 보일 폴더 목록. 넣은 폴더(하위 폴더 포함) 안의 도면 · 3D 모델 · 문서만 라이브러리에 나온다."""

    def __init__(self, parent, settings, dirs_key, brain_key, count_fn=None):
        super().__init__(parent)
        self.st, self.key, self.brain_key = settings, dirs_key, brain_key
        self.count_fn = count_fn
        k = pal()
        self.setWindowTitle(T("라이브러리 폴더"))
        self.resize(620, 440)
        self.setStyleSheet(f"QDialog {{ background:{k['stage']}; }}"
                           f"QListWidget {{ background:{k['card']}; color:{k['ink']}; border:1px solid {k['line']};"
                           f" border-radius:10px; font-size:9pt; outline:0; }}"
                           f"QListWidget::item {{ padding:6px; border-bottom:1px solid {k['line']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(10)
        v.addWidget(text(T("라이브러리에 보일 폴더"), "h2"))
        v.addWidget(text(T("여기에 넣은 폴더(와 그 안의 하위 폴더)에 있는 도면 · 3D 모델 · 문서만 라이브러리에 보입니다."),
                         "sub", wrap=True))
        self.list = QListWidget()
        v.addWidget(self.list, 1)
        self.none = text(T("아직 지정한 폴더가 없습니다. '폴더 추가…' 를 눌러 도면 · 문서가 있는 폴더를 고르세요."), "sub", wrap=True)
        v.addWidget(self.none)
        self.brain = QCheckBox(T("세컨드 브레인이 읽은 업무 폴더도 같이 보기"))
        self.brain.setChecked(cp.opt(settings, brain_key) if brain_key in dict(cp.OPTS) else
                              str(settings.value(brain_key, "false")).lower() in ("1", "true"))
        self.brain.toggled.connect(lambda on: self.st.setValue(self.brain_key, on))
        v.addWidget(self.brain)
        row = QHBoxLayout()
        add = pill(T("폴더 추가…"), "primary")
        add.clicked.connect(self.add)
        row.addWidget(add)
        row.addStretch(1)
        ok = pill(T("완료"))
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        v.addLayout(row)
        self.fill()

    def dirs(self) -> list[str]:
        try:
            return json.loads(self.st.value(self.key, "") or "[]")
        except ValueError:
            return []

    def fill(self):
        self.list.clear()
        k = pal()
        ds = self.dirs()
        for d in ds:
            it = QListWidgetItem()
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(8, 2, 6, 2)
            col = QVBoxLayout()
            col.setSpacing(0)
            nm = QLabel(os.path.basename(d.rstrip("\\/")) or d)
            nm.setStyleSheet(f"color:{k['ink']}; font-weight:bold; font-size:9pt;")
            col.addWidget(nm)
            sub = QLabel(d + ("" if os.path.isdir(d) else "   ·   " + T("폴더를 찾을 수 없음")))
            sub.setStyleSheet(f"color:{'#d9534f' if not os.path.isdir(d) else k['sub']}; font-size:8pt;")
            col.addWidget(sub)
            h.addLayout(col, 1)
            if self.count_fn is not None and os.path.isdir(d):
                h.addWidget(text(T("파일 {n}개", n=f"{self.count_fn(d):,}"), "sub"))
            rm = QPushButton(T("빼기"))
            rm.setCursor(Qt.PointingHandCursor)
            rm.setProperty("kind", "ghost")
            rm.clicked.connect(lambda _=False, d=d: self.remove(d))
            h.addWidget(rm)
            it.setSizeHint(QSize(100, 50))
            self.list.addItem(it)
            self.list.setItemWidget(it, w)
        self.none.setVisible(not ds)

    def add(self):
        d = QFileDialog.getExistingDirectory(self, T("폴더 추가…"), self.st.value("library/last_dir", "") or "")
        if not d:
            return
        d = os.path.normpath(d)
        ds = self.dirs()
        if d not in ds:
            ds.append(d)
        self.st.setValue(self.key, json.dumps(ds, ensure_ascii=False))
        self.st.setValue("library/last_dir", d)
        self.fill()

    def remove(self, d):
        self.st.setValue(self.key, json.dumps([x for x in self.dirs() if x != d], ensure_ascii=False))
        self.fill()


# 미리보기 설정 창 ----------------------------------------------------------------------------
class PreviewSettingsDialog(QDialog):
    def __init__(self, parent, settings, step_missing=None, panel: CadPanel | None = None):
        super().__init__(parent)
        self.st, self.panel = settings, panel
        self.step_missing = step_missing or (lambda: [])
        k = pal()
        self.setWindowTitle(T("미리보기 설정"))
        self.resize(560, 450)
        self.setStyleSheet(f"QDialog {{ background:{k['stage']}; }} QCheckBox {{ font-size:9pt; padding:3px 0; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(6)
        v.addWidget(text(T("미리보기 설정"), "h2"))
        v.addSpacing(4)
        names = {"library/pv_on": "카드에 미리보기 그림 보이기",
                 "library/pv_dwg": "DWG — 파일 안에 저장된 미리보기 그림",
                 "library/pv_dwg_hd": "DWG — 고화질 (ODA File Converter 또는 AutoCAD 로 도면을 또렷하게 다시 그림)",
                 "library/pv_step": "STEP · IGES — 3D 보기 (돌리기 · 확대), 카드에는 3D 그림",
                 "library/pv_prt": "PRT · SolidWorks — 파일 안에 들어 있는 미리보기 그림",
                 "library/pv_shell": "Windows 탐색기 썸네일도 쓰기 (NX · Creo · DWG TrueView 등이 깔려 있으면)",
                 "library/pv_doc": "그림 · PDF · 문서 첫 쪽",
                 "library/pv_panel": "오른쪽 미리보기 칸 보이기"}
        self.boxes = {}
        for key, _d in cp.OPTS:
            label = names[key]
            if key == "library/pv_dwg_hd":
                from . import dwghd
                if not dwghd.available():
                    label = "DWG — 고화질 (무료 ODA File Converter 를 설치하면 켜짐)"
            cb = QCheckBox(T(label))
            cb.setChecked(cp.opt(settings, key))
            cb.toggled.connect(lambda on, key=key: self._set(key, on))
            if key not in ("library/pv_on", "library/pv_panel"):
                cb.setStyleSheet("margin-left:36px;" if key == "library/pv_dwg_hd" else "margin-left:18px;")
            v.addWidget(cb)
            self.boxes[key] = cb
        self._sync()
        v.addSpacing(6)
        v.addWidget(text(T("직접 넣은 그림이 늘 먼저 보입니다 (카드 오른쪽 버튼 → '미리보기 그림 넣기…')."), "sub", wrap=True))
        v.addSpacing(8)
        row = QHBoxLayout()
        self.b_batch = pill(T("STEP 3D 그림 한꺼번에 만들기"))
        self.b_batch.clicked.connect(self._batch)
        self.b_batch.setVisible(panel is not None and panel.web is not None)
        row.addWidget(self.b_batch)
        self.prog = text("", "sub")
        row.addWidget(self.prog, 1)
        v.addLayout(row)
        v.addStretch(1)
        ok = pill(T("완료"))
        ok.clicked.connect(self.accept)
        v.addWidget(ok, 0, Qt.AlignRight)
        self.changed = False

    def _set(self, key, on):
        self.st.setValue(key, on)
        self.changed = True
        self._sync()

    def _sync(self):
        on = self.boxes["library/pv_on"].isChecked()
        for key in ("library/pv_dwg", "library/pv_prt", "library/pv_shell", "library/pv_doc"):
            self.boxes[key].setEnabled(on)
        from . import dwghd
        self.boxes["library/pv_dwg_hd"].setEnabled(on and self.boxes["library/pv_dwg"].isChecked() and dwghd.available())

    def _batch(self):
        paths = self.step_missing()
        if not paths:
            self.prog.setText(T("모든 STEP · IGES 파일에 카드 그림이 있습니다."))
            return
        self.b_batch.setEnabled(False)
        self.prog.setText(T("카드 그림이 없는 STEP · IGES {n}개를 3D 보기로 한 번씩 열어 카드 그림을 만듭니다.", n=len(paths)))

        def progress(i, n):
            self.prog.setText(T("3D 그림 만드는 중 {i} / {n}…", i=i, n=n))

        def done(n):
            self.prog.setText(T("3D 그림 {n}개를 만들었습니다.", n=n))
            self.b_batch.setEnabled(True)
            self.changed = True
        self.panel.batch_snapshots(paths, progress, done)


# CI 확인용 ------------------------------------------------------------------------------------
def smoke(folder: str, out_png: str) -> int:
    """ReadystartHub --library-smoke 폴더 결과.png : 그 폴더를 라이브러리 폴더로 지정한 라이브러리 창을 띄워
    DWG 카드 그림 · STEP 3D 보기(WebView2) · Windows 썸네일을 확인하고 화면을 찍어 결과.png.log 에 남긴다."""
    import base64
    import traceback

    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSettings
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    theme.apply(app, True)
    logf = out_png + ".log"

    def log(*a):
        with open(logf, "a", encoding="utf-8") as f:
            f.write(" ".join(str(x) for x in a) + "\n")
    st = QSettings(os.path.join(os.path.dirname(out_png) or ".", "smoke_settings.ini"), QSettings.IniFormat)
    st.clear()
    st.setValue("library/folders", json.dumps([folder], ensure_ascii=False))
    from . import dashboard as D

    class Page:
        settings = st
        standalone = False

        def refresh_section(self, _n):
            pass

    class Win(QWidget):
        def open_path(self, p):
            log("open", p)
    res = {"code": 1}
    try:
        w = Win()
        dlg = D.LibraryDialog(w, 3, Page())
        dlg.resize(1400, 820)
        dlg.move(10, 10)
        dlg.show()
        dlg.open_gallery("__all__")                # 갤러리 카드 화면 → '모든 파일'
        log("items", len(dlg.items), "web3d", dlg.panel.web is not None)
        for extra in os.environ.get("LIB_SMOKE_SHELL", "").split(";"):
            if extra:
                img = cp.shell_thumbnail(extra)
                log("shell extra", os.path.basename(extra), None if img is None else img.size().toTuple())
        for it in dlg.items:
            if it.ext in (".jpg", ".png", ".pdf", ".dwg"):
                t0 = time.time()
                img = cp.shell_thumbnail(it.path)
                log("shell", it.name, None if img is None else img.size().toTuple(), f"{time.time() - t0:.2f}s")
            if it.ext == ".dwg":
                img = cp.dwg_thumbnail(it.path)
                log("dwg", it.name, None if img is None else img.size().toTuple())
    except Exception:
        log("EXCEPTION", traceback.format_exc().replace("\n", " / "))
        return 1

    def shot(tag):
        try:
            g = dlg.frameGeometry()
            pm = dlg.screen().grabWindow(0, g.x(), g.y(), g.width(), g.height()).scaledToWidth(900)
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.save(buf, "JPG", 45)
            b = base64.b64encode(bytes(ba)).decode()
            log(f"IMG {tag} {len(b)}")
            for i in range(0, len(b), 3900):
                log(f"IMGPART {tag} {i // 3900}: {b[i:i + 3900]}")
        except Exception as e:
            log("screenshot failed", e)

    def pick_step():
        dlg.set_kind(1)
        for r in range(dlg.grid.count()):
            it = dlg.grid.item(r).data(Qt.UserRole)
            if it.ext in cp.STEP_EXTS and "assembly" in it.name.lower():
                dlg.grid.setCurrentRow(r)
                log("picked", it.name)
                break
        QTimer.singleShot(25000, check)

    def check():
        def got(s):
            log("state", s)
            res["code"] = 0 if s.get("status") == "ok" else 1
            shot("step")
            QTimer.singleShot(500, dwg)
        if dlg.panel.web is None:
            log("no web view")
            shot("step")
            QTimer.singleShot(500, dwg)
        else:
            dlg.panel.web.ask(got)

    def dwg():
        dlg.delegate.forget()
        dlg.set_kind(0)
        dlg.grid.setCurrentRow(0)
        QTimer.singleShot(4000, lambda: (shot("dwg"), app.exit(res["code"])))

    QTimer.singleShot(2500, pick_step)
    QTimer.singleShot(90000, lambda: (log("timeout"), app.exit(1)))
    return app.exec()
