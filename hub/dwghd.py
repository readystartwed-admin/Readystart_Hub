"""DWG 고화질 미리보기: 도면을 실제 선 · 글자로 다시 그려 큰 그림(긴 쪽 3000px)으로 남겨 둔다.

방법 (앞의 것이 있으면 그것):
1. ODA File Converter (무료, Open Design Alliance) 로 DWG → DXF 로 바꾸고, ezdxf 로 AutoCAD 화면처럼
   검은 바탕 · 도면 색 그대로 그린다. AutoCAD LT 만 있어도, AutoCAD 가 없어도 된다.
2. AutoCAD Core Console(accoreconsole.exe, 정식 AutoCAD 에 들어 있음)로 PDF 출력 → 그림 (흰 바탕 흑백).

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

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage

LONG_SIDE = 3000                # 그림 긴 쪽 픽셀
TIMEOUT = 120                   # 파일 하나에 기다리는 최대 초
ODA_PAGE = "https://www.opendesign.com/guestfiles/oda_file_converter"
_console: list[str | None] = []
_oda: list[str] = []


def _program_dirs() -> list[str]:
    return [d for d in {os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", "")} if d]


def oda() -> str | None:
    """ODA File Converter 실행 파일 (설치 폴더 이름에 버전이 붙음: 'ODAFileConverter 26.4.0'). 환경 변수 READYSTART_ODAFC 가 먼저."""
    if _oda:
        return _oda[0]
    env = os.environ.get("READYSTART_ODAFC")
    found = env if env and os.path.isfile(env) else None
    if found is None and sys.platform.startswith("win"):
        cands = []
        for root in _program_dirs():
            cands += glob.glob(os.path.join(root, "ODA", "*", "ODAFileConverter.exe"))
        cands.sort(reverse=True)
        found = cands[0] if cands else None
    if found:
        _oda.append(found)                       # 없으면 저장하지 않음: 나중에 설치해도 Hub 를 다시 켜지 않고 바로 씀
    return found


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
        for root in _program_dirs():
            cands += glob.glob(os.path.join(root, "Autodesk", "*", "accoreconsole.exe"))
        cands.sort(key=lambda p: os.path.basename(os.path.dirname(p)), reverse=True)   # 'AutoCAD 2026' > 'AutoCAD 2024'
        found = cands[0] if cands else None
    _console.append(found)
    return found


def available() -> bool:
    return oda() is not None or console() is not None


def method() -> str:
    """미리보기 칸에 보여 줄 '어떻게 그렸는지' (dashlang 키)."""
    return "ODA 로 다시 그린 고화질 도면" if oda() else "AutoCAD 로 그린 고화질 그림"


# 1) ODA File Converter + ezdxf --------------------------------------------------------------------
def _hidden():
    if not sys.platform.startswith("win"):
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0                                # SW_HIDE: ODA 창이 잠깐 뜨지 않게
    return {"startupinfo": si, "creationflags": 0x08000000}


def _oda_to_dxf(exe: str, src: str, work: str) -> str | None:
    """ODAFileConverter "입력 폴더" "출력 폴더" 버전 형식 하위폴더 검사 [거르개]"""
    din, dout = os.path.join(work, "in"), os.path.join(work, "out")
    os.makedirs(din)
    os.makedirs(dout)
    shutil.copy2(src, os.path.join(din, "drawing.dwg"))
    try:
        subprocess.run([exe, din, dout, "ACAD2018", "DXF", "0", "1", "*.DWG"], timeout=TIMEOUT,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_hidden())
    except subprocess.TimeoutExpired:
        pass
    dxf = os.path.join(dout, "drawing.dxf")
    return dxf if os.path.isfile(dxf) and os.path.getsize(dxf) > 0 else None


_fonts_ready: list[bool] = []
last_error: list[str] = []                     # 마지막 실패 이유 (확인용)


def _cad_fonts():
    """AutoCAD(LT) · ODA 의 SHX 글꼴 폴더를 ezdxf 에 알려 도면 글자를 AutoCAD 와 같은 글꼴로 그린다."""
    if _fonts_ready:
        return
    _fonts_ready.append(True)
    try:
        from ezdxf.fonts import fonts
        dirs = []
        for root in _program_dirs():
            dirs += [d for d in glob.glob(os.path.join(root, "Autodesk", "*", "Fonts")) if os.path.isdir(d)]
        if dirs:
            fonts.font_manager.build(dirs, support_dirs=False)
    except Exception:
        pass


KO_FONTS = ["malgun.ttf", "NanumGothic.ttf", "gulim.ttc", "NotoSansCJK-Regular.ttc", "NotoSansKR-Regular.ttf"]


def _ko_font() -> str | None:
    try:
        from ezdxf.fonts import fonts
        for name in KO_FONTS:
            if fonts.font_manager.has_font(name):
                return name
    except Exception:
        pass
    return None


def _korean_text(doc):
    """한글 글자가 든 TEXT · MTEXT · 속성은 한글이 있는 글꼴로 그린다.
    (도면은 보통 SHX 큰 글꼴 whgtxt.shx 같은 것으로 한글을 쓰는데 ezdxf 는 그것을 못 읽어 네모로 나온다)"""
    font = _ko_font()
    if not font:
        return
    if "RS_KO" not in doc.styles:
        doc.styles.add("RS_KO", font=font)
    def ko(t):
        return any(ord(c) >= 0x2E80 for c in t or "")
    for lay in [*doc.layouts, *doc.blocks]:
        for e in lay.query("TEXT MTEXT ATTRIB ATTDEF"):
            try:
                txt = e.text if e.dxftype() == "MTEXT" else e.dxf.text
                if ko(txt):
                    e.dxf.style = "RS_KO"
                    if e.dxftype() == "MTEXT":
                        import re
                        e.text = re.sub(r"\\[Ff][^;]*;", "", e.text)     # 글 안에 박힌 글꼴 지정(\f…;)을 빼서 한글 글꼴이 쓰이게
            except Exception:
                pass
        for ins in lay.query("INSERT"):
            for a in getattr(ins, "attribs", []):
                try:
                    if ko(a.dxf.text):
                        a.dxf.style = "RS_KO"
                except Exception:
                    pass


def dxf_to_image(dxf: str) -> QImage | None:
    """ezdxf 로 모형 공간을 AutoCAD 화면처럼 (검은 바탕, 도면 색) 그린다. 백그라운드 스레드에서 불러도 됨."""
    import ezdxf
    from ezdxf import recover
    from ezdxf.addons.drawing import Frontend, RenderContext, config, layout, svg
    from PySide6.QtCore import QByteArray, QRectF
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtSvg import QSvgRenderer
    _cad_fonts()
    try:
        doc = ezdxf.readfile(dxf)
    except Exception:
        doc, _auditor = recover.readfile(dxf)
    msp = doc.modelspace()
    if not len(msp):
        return None
    _korean_text(doc)
    be = svg.SVGBackend()
    cfg = config.Configuration(background_policy=config.BackgroundPolicy.BLACK,
                               color_policy=config.ColorPolicy.COLOR,
                               min_lineweight=0.18)
    Frontend(RenderContext(doc), be, config=cfg).draw_layout(msp, finalize=True)
    s = be.get_string(layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(2)),
                      settings=layout.Settings(fit_page=True))
    r = QSvgRenderer(QByteArray(s.encode("utf-8")))
    sz = r.defaultSize()
    if not r.isValid() or sz.width() <= 0 or sz.height() <= 0:
        return None
    sc = LONG_SIDE / max(sz.width(), sz.height())
    img = QImage(max(1, round(sz.width() * sc)), max(1, round(sz.height() * sc)), QImage.Format_RGB32)
    img.fill(QColor("black"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, img.width(), img.height()))
    p.end()
    return img


# 2) AutoCAD Core Console ----------------------------------------------------------------------


def _cache(path: str) -> str | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    from .cadpreview import data_dir
    k = f"{os.path.normcase(os.path.abspath(path))}|{int(st.st_mtime)}|{st.st_size}"
    return os.path.join(data_dir("dwg_hd"), hashlib.sha1(k.encode("utf-8", "surrogatepass")).hexdigest()[:24] + ".png")


CARD_SIDE = 520                 # 카드용 작은 그림 긴 쪽 픽셀 (카드마다 3000px 그림을 풀지 않게)


def has(path: str) -> bool:
    c = _cache(path)
    return bool(c) and os.path.isfile(c)


def cached(path: str, small: bool = False) -> QImage | None:
    """이미 만들어 둔 고화질 그림 (없으면 None). small=True 면 카드용 작은 그림."""
    c = _cache(path)
    if not c:
        return None
    if small and os.path.isfile(c[:-4] + "_s.png"):
        c = c[:-4] + "_s.png"
    if os.path.isfile(c):
        img = QImage(c)
        return None if img.isNull() else img
    return None


def _tools() -> str:
    return f"{bool(oda())}|{bool(console())}"


def failed(path: str) -> bool:
    """이 PC 의 지금 도구들로 이미 실패한 파일 (ODA 를 새로 설치하는 등 도구가 바뀌면 다시 시도)."""
    c = _cache(path)
    try:
        with open(c + ".fail", encoding="utf-8") as f:
            return f.read().strip() == _tools()
    except (OSError, TypeError):
        return False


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
    """ODA 또는 AutoCAD 로 그려 캐시에 남기고 돌려준다. 느리다 (몇 초): 백그라운드에서 부를 것."""
    out = _cache(path)
    if not out or not available():
        return None
    from .cadpreview import _blank, trim_margins
    img = None
    for kind, exe in (("oda", oda()), ("acad", console())):
        if not exe:
            continue
        work = tempfile.mkdtemp(prefix="rs_dwg_")
        try:
            if kind == "oda":
                dxf = _oda_to_dxf(exe, path, work)
                img = dxf_to_image(dxf) if dxf else None
            else:
                pdf = _plot_pdf(exe, path, work)
                img = pdf_to_image(pdf) if pdf else None
            if img is not None and _blank(img):
                img = None                               # 모형 공간이 비어 있음 (배치에만 그린 도면) → 파일 안 그림을 씀
        except Exception:
            import traceback
            last_error[:] = [f"{kind}: {traceback.format_exc()}"]
            img = None
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if img is not None:
            img = trim_margins(img, pad=0.02)
            img.scaled(CARD_SIDE, CARD_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(out[:-4] + "_s.png", "PNG")
            img.save(out, "PNG")                         # 큰 그림을 나중에 저장: 이것이 있으면 '다 됨'
            break
    if img is None:
        try:
            with open(out + ".fail", "w", encoding="utf-8") as f:     # 같은 파일을 계속 다시 시도하지 않게
                f.write(_tools())
        except OSError:
            pass
    return img


def _child(path: str) -> bool:
    """다른 프로세스(ProcessPoolExecutor)에서 도는 일: Hub 화면과 Python 을 나눠 쓰지 않아 화면이 버벅이지 않는다."""
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.instance() is None:
        _child_app.append(QGuiApplication(["dwghd"]))        # 글자를 그리려면 Qt 앱이 하나 있어야 함 (창은 안 띄움)
    try:
        return render(path) is not None
    except Exception:
        return False


_child_app: list = []


class DwgHD(QObject):
    """고화질 그림 만들기 줄. want(path) 로 부탁하면 따로 도는 프로세스 WORKERS 개가 나눠 만들고 done(path) 를 보낸다.
    오른쪽 미리보기 칸에서 고른 파일(first=True)이 줄 맨 앞."""
    done = Signal(str)
    WORKERS = 2

    def __init__(self):
        super().__init__()
        self.busy: set[str] = set()                 # 줄에 있거나 만드는 중
        self.queue: list[tuple[int, int, str]] = []  # (우선순위, 순번, 경로) — 작은 것이 먼저
        self.running = 0
        self.seq = 0
        self.lock = threading.Lock()
        self.pool = None
        from PySide6.QtCore import QCoreApplication
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)       # Hub 를 끄면 그리던 프로세스도 기다리지 않고 정리

    def _pool(self):
        if self.pool is None:
            import multiprocessing
            from concurrent.futures import ProcessPoolExecutor
            n = max(1, min(self.WORKERS, (os.cpu_count() or 2) // 2))
            self.WORKERS = n
            self.pool = ProcessPoolExecutor(max_workers=n, mp_context=multiprocessing.get_context("spawn"))
        return self.pool

    def want(self, path: str, first: bool = False) -> bool:
        """만들어야 하면 줄에 넣는다."""
        if not available() or has(path) or failed(path):
            return False
        with self.lock:
            if path in self.busy:
                if first:                            # 이미 줄에 있으면 맨 앞으로
                    for i, (_p, n, q) in enumerate(self.queue):
                        if q == path:
                            self.queue[i] = (-1, n, q)
                            self.queue.sort()
                            break
                return True
            self.busy.add(path)
            self.seq += 1
            self.queue.append((-1 if first else 0, self.seq, path))
            self.queue.sort()
        self._pump()
        return True

    def _pump(self):
        while True:
            with self.lock:
                if self.running >= self.WORKERS or not self.queue:
                    return
                _p, _n, path = self.queue.pop(0)
                self.running += 1
            try:
                fut = self._pool().submit(_child, path)
            except Exception:
                self._finish(path, False)
                continue
            fut.add_done_callback(lambda f, path=path: self._finish(path, not f.cancelled() and f.exception() is None
                                                                    and bool(f.result())))

    def pending(self, path: str) -> bool:
        with self.lock:
            return path in self.busy

    def _finish(self, path, ok):
        with self.lock:
            self.busy.discard(path)
            self.running = max(0, self.running - 1)
        if ok:
            self.done.emit(path)                         # 다른 스레드에서 보내도 Qt 가 화면 스레드로 넘겨 준다
        self._pump()

    def shutdown(self):
        if self.pool is not None:
            self.pool.shutdown(wait=False, cancel_futures=True)


_hd: list[DwgHD] = []


def hd() -> DwgHD:
    if not _hd:
        _hd.append(DwgHD())
    return _hd[0]


def smoke(dwg: str, out_png: str) -> int:
    """ReadystartHub --dwg-hd-smoke 도면.dwg 결과.png : 고화질 그림을 만들어 저장 (결과.png.log 에 도구 · 크기 · 시간)."""
    import time
    t = time.time()
    with open(out_png + ".log", "w", encoding="utf-8") as f:
        f.write(f"oda={oda()} acad={console()}\n")
        try:
            if os.environ.get("DWG_HD_POOL"):              # 실제 Hub 처럼 따로 도는 프로세스로 만들기
                from PySide6.QtCore import QEventLoop, QTimer
                loop = QEventLoop()
                hd().done.connect(lambda _p: loop.quit())
                QTimer.singleShot(TIMEOUT * 1000, loop.quit)
                f.write(f"want={hd().want(dwg, first=True)}\n")
                loop.exec()
                img = cached(dwg)
                f.write(f"small={None if cached(dwg, small=True) is None else cached(dwg, small=True).size().toTuple()}\n")
                hd().shutdown()
            else:
                img = render(dwg)
        except Exception as e:
            import traceback
            f.write("EXCEPTION " + traceback.format_exc() + "\n")
            img = None
        f.write(f"img={None if img is None else (img.width(), img.height())} sec={time.time() - t:.1f}\n")
        f.write("".join(last_error))
    if img is None:
        return 1
    img.save(out_png)
    return 0
