"""DWG 고화질 미리보기: PC 에 AutoCAD 가 깔려 있으면 AutoCAD Core Console(accoreconsole.exe, 창 없이 도는 AutoCAD)로
도면을 PDF 로 출력하고, 그 PDF 를 큰 그림(긴 쪽 3000px)으로 그려 둔다.

- DWG 파일 안의 미리보기 그림은 AutoCAD 가 저장할 때 넣는 작은 그림(보통 수백 px)이라 키우면 흐리다.
  여기서는 도면 전체(Extents)를 실제 선 · 글자로 다시 그리므로 캡처 도구로 찍은 것처럼 또렷하다.
- 원본 DWG 는 건드리지 않는다: 임시 폴더에 복사한 것을 열고, 저장하지 않고 닫는다.
- 만든 그림은 %LOCALAPPDATA%\\Readystart Hub\\dwg_hd 에 (경로 + 수정 시각 + 크기) 로 남겨 두고, 파일이 바뀌면 다시 만든다.
- 한 번에 하나씩 백그라운드에서 만든다 (파일 하나에 몇 초). 끝나면 HD.done(path) 를 보낸다.
- AutoCAD 가 없거나 실패하면 지금처럼 파일 안의 미리보기 그림을 쓴다.
"""
from __future__ import annotations

import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage

LONG_SIDE = 3000                # 그림 긴 쪽 픽셀
TIMEOUT = 120                   # 파일 하나에 기다리는 최대 초
_console: list[str | None] = []


def console() -> str | None:
    """가장 새 AutoCAD(또는 AutoCAD 기반 제품)의 accoreconsole.exe. 환경 변수 READYSTART_ACCORECONSOLE 이 있으면 그것."""
    if _console:
        return _console[0]
    found = None
    env = os.environ.get("READYSTART_ACCORECONSOLE")
    if env and os.path.isfile(env):
        found = env
    elif sys.platform.startswith("win"):
        cands = []
        for root in {os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", "")}:
            if root:
                cands += glob.glob(os.path.join(root, "Autodesk", "*", "accoreconsole.exe"))
        cands.sort(key=lambda p: os.path.basename(os.path.dirname(p)), reverse=True)   # 'AutoCAD 2026' > 'AutoCAD 2024'
        found = cands[0] if cands else None
    _console.append(found)
    return found


def available() -> bool:
    return console() is not None


def _cache(path: str) -> str | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    from .cadpreview import data_dir
    k = f"{os.path.normcase(os.path.abspath(path))}|{int(st.st_mtime)}|{st.st_size}"
    return os.path.join(data_dir("dwg_hd"), hashlib.sha1(k.encode("utf-8", "surrogatepass")).hexdigest()[:24] + ".png")


def cached(path: str) -> QImage | None:
    """이미 만들어 둔 고화질 그림 (없으면 None)."""
    c = _cache(path)
    if c and os.path.isfile(c):
        img = QImage(c)
        return None if img.isNull() else img
    return None


def failed(path: str) -> bool:
    c = _cache(path)
    return bool(c) and os.path.isfile(c + ".fail")


# AutoCAD 명령 줄에 그대로 넣는 스크립트. 한 줄 = Enter. 빈 줄 = 기본값.
# 밑줄(_) 붙은 명령 · 옵션은 한국어 AutoCAD 에서도 그대로 통한다.
SCRIPT = """FILEDIA
0
CMDDIA
0
_-PLOT
_Y
Model
DWG To PDF.pc3


_L
_N
_E
_F
_C
_Y
monochrome.ctb
_Y
_A
"{pdf}"
_N
_Y
_.QUIT
_Y
"""


def _plot_pdf(exe: str, src: str, work: str) -> str | None:
    dwg = os.path.join(work, "in.dwg")
    shutil.copy2(src, dwg)
    pdf = os.path.join(work, "out.pdf")
    scr = os.path.join(work, "plot.scr")
    with open(scr, "w", encoding="utf-8") as f:
        f.write(SCRIPT.format(pdf=pdf))
    flags = 0x08000000 if sys.platform.startswith("win") else 0          # CREATE_NO_WINDOW
    try:
        subprocess.run([exe, "/i", dwg, "/s", scr], cwd=work, timeout=TIMEOUT, creationflags=flags,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pass
    return pdf if os.path.isfile(pdf) and os.path.getsize(pdf) > 0 else None


def pdf_to_image(pdf: str) -> QImage | None:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf)
    try:
        if not len(doc):
            return None
        page = doc[0]
        w, h = page.get_size()
        bm = page.render(scale=LONG_SIDE / max(1.0, w, h), prefer_bgrx=True)
        fmt = QImage.Format_RGB32 if bm.n_channels == 4 else QImage.Format_BGR888
        return QImage(bytes(bm.buffer), bm.width, bm.height, bm.stride, fmt).copy()
    finally:
        doc.close()


def render(path: str) -> QImage | None:
    """AutoCAD 로 그려 캐시에 남기고 돌려준다. 느리다 (몇 초): 백그라운드에서 부를 것."""
    exe = console()
    out = _cache(path)
    if not exe or not out:
        return None
    from .cadpreview import _blank, trim_margins
    work = tempfile.mkdtemp(prefix="rs_dwg_")
    img = None
    try:
        pdf = _plot_pdf(exe, path, work)
        if pdf:
            img = pdf_to_image(pdf)
            if img is not None and _blank(img):
                img = None                               # 모형 공간이 비어 있음 (배치에만 그린 도면) → 파일 안 그림을 씀
            if img is not None:
                img = trim_margins(img, pad=0.02)
                img.save(out, "PNG")
    except Exception:
        img = None
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if img is None:
        try:
            open(out + ".fail", "w").close()              # 같은 파일을 계속 다시 시도하지 않게
        except OSError:
            pass
    return img


class _Job(QRunnable):
    def __init__(self, hd, path):
        super().__init__()
        self.hd, self.path = hd, path

    def run(self):
        ok = False
        try:
            ok = render(self.path) is not None
        except Exception:
            ok = False
        self.hd._finish(self.path, ok)


class DwgHD(QObject):
    """고화질 그림 만들기 줄. want(path) 로 부탁하면 한 번에 하나씩 만들고 done(path) 를 보낸다."""
    done = Signal(str)

    def __init__(self):
        super().__init__()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.busy: set[str] = set()
        self.lock = threading.Lock()

    def want(self, path: str, first: bool = False) -> bool:
        """만들어야 하면 줄에 넣는다. first=True 면 줄 맨 앞 (오른쪽 미리보기 칸에서 고른 파일)."""
        if not available() or cached(path) is not None or failed(path):
            return False
        with self.lock:
            if path in self.busy:
                return True
            self.busy.add(path)
        self.pool.start(_Job(self, path), 10 if first else 0)
        return True

    def pending(self, path: str) -> bool:
        with self.lock:
            return path in self.busy

    def _finish(self, path, ok):
        with self.lock:
            self.busy.discard(path)
        if ok:
            self.done.emit(path)                         # 다른 스레드에서 보내도 Qt 가 화면 스레드로 넘겨 준다


_hd: list[DwgHD] = []


def hd() -> DwgHD:
    if not _hd:
        _hd.append(DwgHD())
    return _hd[0]
