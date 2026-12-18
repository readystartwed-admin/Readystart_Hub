"""라이브러리 미리보기 그림: CAD 파일(DWG · STEP · PRT …)의 썸네일, 직접 넣은 그림, 미리보기 설정.

- DWG: 파일 안에 AutoCAD 가 저장해 둔 미리보기 그림(BMP · PNG)을 읽는다. 추가 설치가 필요 없다.
  (헤더 0x0D 의 주소 → 이미지 머리표 1F 25 6D 07 … → 항목 목록 → BMP/PNG)
- STEP · IGES: 그림이 파일 안에 없어서, 라이브러리 미리보기 칸의 3D 보기(office/cadview)가 모델을 그린 뒤
  찍은 그림을 %LOCALAPPDATA%\\Readystart Hub\\thumbs 에 남겨 카드에 쓴다 (save_snapshot).
- PRT(NX · Creo): 파일 안에 PNG · JPEG 미리보기가 들어 있으면 찾아 쓴다. 없으면 아래 Windows 썸네일.
  3D 보기: PRT 모양은 비공개 형식이라 못 읽으므로, 같은 이름의 STEP · IGES(twin_3d)가 근처에 있으면 그것을 연다.
- SolidWorks(.sldprt · .sldasm · .slddrw): 파일 안의 PreviewPNG.
- Windows 탐색기 썸네일: NX · Creo · DWG TrueView 처럼 썸네일을 그려 주는 프로그램이 깔려 있으면 그 그림을 쓴다.
- 직접 넣은 그림: 카드 오른쪽 버튼 '미리보기 그림 넣기…' 로 고른 그림을 복사해 두고 무엇보다 먼저 쓴다.

그림 만들기는 느릴 수 있어서 Loader 가 백그라운드에서 만들고, 끝나면 ready(path) 로 알린다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
import threading

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QImage

STEP_EXTS = {".step", ".stp", ".igs", ".iges"}              # 3D 보기(office/cadview)로 그리는 것
SW_EXTS = {".sldprt", ".sldasm", ".slddrw"}
IMG_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
CUSTOM_KEY = "library/custom_thumbs"                         # {파일 경로: 복사해 둔 그림 경로}

# 미리보기 설정 (QSettings 키, 기본값, 이름)
OPTS = [
    ("library/pv_on", True),          # 카드에 미리보기 그림
    ("library/pv_dwg", True),         # DWG 안의 미리보기 그림
    ("library/pv_dwg_hd", True),      # DWG 고화질: PC 에 AutoCAD 가 있으면 AutoCAD 로 다시 그림 (hub/dwghd.py)
    ("library/pv_step", True),        # STEP 3D 보기 · 3D 그림
    ("library/pv_prt", True),         # PRT · SolidWorks 안의 미리보기 그림
    ("library/pv_shell", True),       # Windows 탐색기 썸네일 (CAD 프로그램이 깔려 있으면)
    ("library/pv_doc", True),         # 그림 · PDF · 문서 첫 쪽
    ("library/pv_panel", True),       # 오른쪽 미리보기 칸
]


def opt(settings, key: str) -> bool:
    d = dict(OPTS).get(key, True)
    v = settings.value(key, d)
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes")
    return bool(v)


def lib_ext(name: str) -> str:
    """확장자 (소문자). Creo 는 'part.prt.3' 처럼 끝에 버전 번호를 붙이므로 그 번호는 건너뛴다."""
    base = os.path.basename(name).lower()
    m = re.search(r"(\.[a-z0-9_]+)\.\d+$", base)
    if m and m.group(1) in (".prt", ".asm", ".drw"):
        return m.group(1)
    return os.path.splitext(base)[1]


# PRT 의 3D 짝 파일 -----------------------------------------------------------------------
# PRT(NX · Creo) 는 회사마다 비공개 형식이라 Hub 가 모양을 직접 읽을 수 없다. 대신 같은 이름으로
# 내보낸 STEP · IGES 가 근처에 있으면 그 파일을 3D 보기로 연다 (보통 납품 · 공유용으로 같이 둔다).
TWIN_DIRS = ("", "step", "stp", "iges", "igs", "3d", "export", "..")   # PRT 폴더 기준으로 찾아보는 곳
_twin_ls: dict = {}                                                      # 폴더 → (mtime, {이름(소문자): 실제 이름})


def _listing(d: str) -> dict:
    try:
        mt = os.path.getmtime(d)
    except OSError:
        return {}
    hit = _twin_ls.get(d)
    if hit and hit[0] == mt:
        return hit[1]
    try:
        names = {n.lower(): n for n in os.listdir(d)}
    except OSError:
        names = {}
    if len(_twin_ls) > 256:
        _twin_ls.clear()
    _twin_ls[d] = (mt, names)
    return names


def model_stem(path: str) -> str:
    """'Bracket_A.prt.3' → 'bracket_a' (확장자와 Creo 버전 번호를 뗀 이름, 소문자)."""
    base = os.path.basename(path).lower()
    ext = lib_ext(base)
    i = base.rfind(ext)
    return base[:i] if i > 0 else os.path.splitext(base)[0]


def twin_3d(path: str) -> str | None:
    """PRT · ASM 과 이름이 같은 STEP · IGES 파일 (같은 폴더 → STEP 같은 하위 폴더 → 위 폴더 순). 없으면 None."""
    if lib_ext(path) not in (".prt", ".asm"):
        return None
    stem = model_stem(path)
    if not stem:
        return None
    home = os.path.dirname(os.path.abspath(path))
    here = _listing(home)
    for sub in TWIN_DIRS:
        if sub == "..":
            d = os.path.dirname(home)
        elif sub:
            real = here.get(sub)
            if real is None:
                continue
            d = os.path.join(home, real)
        else:
            d = home
        names = here if d == home else _listing(d)
        for ext in (".step", ".stp", ".igs", ".iges"):
            real = names.get(stem + ext)
            if real:
                f = os.path.join(d, real)
                if os.path.isfile(f):
                    return f
    return None


def data_dir(*parts) -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "Readystart Hub", *parts)
    os.makedirs(d, exist_ok=True)
    return d


def _key(path: str) -> str:
    return hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8", "surrogatepass")).hexdigest()[:20]


# 직접 넣은 그림 -------------------------------------------------------------------------
def _customs(settings) -> dict:
    try:
        return json.loads(settings.value(CUSTOM_KEY, "") or "{}")
    except ValueError:
        return {}


def custom_image(settings, path: str) -> str | None:
    p = _customs(settings).get(path)
    return p if p and os.path.isfile(p) else None


def set_custom_image(settings, path: str, image_file: str) -> bool:
    """고른 그림을 Hub 폴더에 복사해 두고(원본을 옮기거나 지워도 남게) 그 파일의 미리보기로 쓴다."""
    img = QImage(image_file)
    if img.isNull():
        return False
    if img.width() > 1600 or img.height() > 1600:
        img = img.scaled(QSize(1600, 1600), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    dst = os.path.join(data_dir("library_images"), _key(path) + ".png")
    if not img.save(dst, "PNG"):
        return False
    c = _customs(settings)
    c[path] = dst
    settings.setValue(CUSTOM_KEY, json.dumps(c, ensure_ascii=False))
    return True


def clear_custom_image(settings, path: str):
    c = _customs(settings)
    p = c.pop(path, None)
    settings.setValue(CUSTOM_KEY, json.dumps(c, ensure_ascii=False))
    if p:
        try:
            os.remove(p)
        except OSError:
            pass


# 3D 그림 (STEP) ---------------------------------------------------------------------------
def snapshot_path(path: str) -> str:
    return os.path.join(data_dir("thumbs"), _key(path) + ".png")


def snapshot(path: str) -> QImage | None:
    """3D 보기가 찍어 둔 그림. 모델 파일이 그 뒤에 바뀌었으면 쓰지 않는다."""
    sp = snapshot_path(path)
    try:
        if os.path.getmtime(sp) + 1 < os.path.getmtime(path):
            return None
    except OSError:
        return None
    img = QImage(sp)
    return None if img.isNull() else img


def save_snapshot(path: str, png: bytes) -> bool:
    img = QImage.fromData(png)
    if img.isNull():
        return False
    return img.save(snapshot_path(path), "PNG")


# 3D 모양 저장 (STEP) ----------------------------------------------------------------------
# 큰 STEP 은 읽는 데만 1분 가까이 걸린다. 3D 보기(office/cadview/worker.js)가 한 번 읽은 모양(삼각형 묶음, gzip)을
# %LOCALAPPDATA%\Readystart Hub\meshes 에 맡겨 두고, 다음에는 STEP 을 다시 읽지 않고 이것으로 바로 연다.
MESH_MAX = 400 * 1024 * 1024          # 한 모델 묶음 크기 한도
MESH_TOTAL = 3 * 1024 * 1024 * 1024   # 모두 합쳐 이만큼 넘으면 오래 안 쓴 것부터 지운다


def mesh_path(path: str) -> str:
    return os.path.join(data_dir("meshes"), _key(path) + ".rsm.gz")


def mesh_file(path: str) -> str | None:
    """맡겨 둔 모양 파일. 모델 파일이 그 뒤에 바뀌었으면 None (그때는 다시 읽어야 함)."""
    mp = mesh_path(path)
    try:
        if os.path.getmtime(mp) + 1 < os.path.getmtime(path):
            return None
        os.utime(mp)                  # 최근에 쓴 것: 정리할 때 남긴다
    except OSError:
        return None
    return mp


def save_mesh(path: str, stream, n: int) -> bool:
    if n <= 0 or n > MESH_MAX:
        return False
    mp = mesh_path(path)
    tmp = mp + ".part"
    try:
        with open(tmp, "wb") as f:
            left = n
            while left > 0:
                b = stream.read(min(left, 1024 * 1024))
                if not b:
                    raise OSError("short body")
                f.write(b)
                left -= len(b)
        os.replace(tmp, mp)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    _prune_meshes()
    return True


def _prune_meshes():
    d = data_dir("meshes")
    try:
        files = [(e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(d) if e.name.endswith(".rsm.gz")]
    except OSError:
        return
    total = sum(f[1] for f in files)
    for _t, size, p in sorted(files):
        if total <= MESH_TOTAL:
            break
        try:
            os.remove(p)
            total -= size
        except OSError:
            pass


# DWG ------------------------------------------------------------------------------------
DWG_SENTINEL = bytes.fromhex("1F256D07D43628289D57CA3F9D44102B")


def _bmp(dib: bytes) -> QImage | None:
    """BMP 파일 머리(14바이트)가 없는 DIB 에 머리를 붙여 읽는다."""
    if len(dib) < 40:
        return None
    hsize, = struct.unpack_from("<I", dib, 0)
    bits, = struct.unpack_from("<H", dib, 14)
    ncol, = struct.unpack_from("<I", dib, 32)
    if bits <= 8 and ncol == 0:
        ncol = 1 << bits
    off = 14 + hsize + (ncol * 4 if bits <= 8 else 0)
    head = b"BM" + struct.pack("<IHHI", 14 + len(dib), 0, 0, off)
    img = QImage.fromData(head + dib, "BMP")
    return None if img.isNull() else img


def dwg_thumbnail(path: str) -> QImage | None:
    with open(path, "rb") as f:
        head = f.read(0x20)
        if not head.startswith(b"AC10"):
            return None
        pos, = struct.unpack_from("<I", head, 0x0D)
        f.seek(pos)
        blk = f.read(16 + 4 + 1 + 9 * 8)
        if blk[:16] != DWG_SENTINEL:                     # 주소가 맞지 않으면 앞부분에서 머리표를 찾는다
            f.seek(0)
            data = f.read(4 * 1024 * 1024)
            pos = data.find(DWG_SENTINEL)
            if pos < 0:
                return None
            f.seek(pos)
            blk = f.read(16 + 4 + 1 + 9 * 8)
        n = blk[20]
        best = None
        for i in range(min(n, 8)):
            code, start, size = struct.unpack_from("<BII", blk, 21 + i * 9)
            if code not in (2, 6) or size <= 0 or size > 20_000_000:     # 2 = BMP, 6 = PNG (3 = WMF 는 건너뜀)
                continue
            f.seek(start)
            raw = f.read(size)
            img = _bmp(raw) if code == 2 else QImage.fromData(raw, "PNG")
            if img is not None and not img.isNull() and (best is None or img.width() > best.width()):
                best = img
    if best is None or _blank(best):
        return None
    return trim_margins(best)


def trim_margins(img: QImage, tol: int = 40, pad: float = 0.03) -> QImage:
    """도면 둘레의 빈 바탕(네 귀퉁이 색)을 잘라 도면이 칸에 꽉 차게 한다 (카드 · 오른쪽 미리보기 모두).
    AutoCAD 는 저장할 때 화면 그대로를 미리보기로 넣어서, 도면이 작게 보이고 둘레가 까맣게 남는 일이 많다."""
    if img is None or img.isNull() or img.width() < 16 or img.height() < 16:
        return img
    if max(img.width(), img.height()) > 640:          # 큰 그림은 작게 줄인 것으로 테두리를 찾고 원래 크기로 자른다 (빠름)
        f = 640 / max(img.width(), img.height())
        small = img.scaled(round(img.width() * f), round(img.height() * f), Qt.IgnoreAspectRatio, Qt.FastTransformation)
        t = trim_margins(small, tol, 0)
        if t.size() == small.size():
            return img
        x0, y0 = _trim_box[0], _trim_box[1]
        w0, h0 = t.width(), t.height()
        px, py = round(w0 / f * pad) + 2, round(h0 / f * pad) + 2
        X0, Y0 = max(0, int(x0 / f) - px - 2), max(0, int(y0 / f) - py - 2)
        X1 = min(img.width(), int((x0 + w0) / f) + px + 2)
        Y1 = min(img.height(), int((y0 + h0) / f) + py + 2)
        return img.copy(X0, Y0, X1 - X0, Y1 - Y0)
    im = img.convertToFormat(QImage.Format_RGB32)
    w, h, bpl = im.width(), im.height(), im.bytesPerLine()
    buf = bytes(im.constBits())[:bpl * h]
    corners = [buf[y * bpl + x * 4: y * bpl + x * 4 + 3] for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    bg = max(corners, key=corners.count)
    b0, g0, r0 = bg

    def far(i):
        return abs(buf[i] - b0) > tol or abs(buf[i + 1] - g0) > tol or abs(buf[i + 2] - r0) > tol

    def row_has(y):
        o = y * bpl
        return any(far(o + x * 4) for x in range(w))

    def col_has(x, y0, y1):
        return any(far(y * bpl + x * 4) for y in range(y0, y1))

    top = next((y for y in range(h) if row_has(y)), None)
    if top is None:
        return img
    bottom = next(y for y in range(h - 1, top - 1, -1) if row_has(y))
    left = next(x for x in range(w) if col_has(x, top, bottom + 1))
    right = next(x for x in range(w - 1, left - 1, -1) if col_has(x, top, bottom + 1))
    cw, ch = right - left + 1, bottom - top + 1
    if cw < 8 or ch < 8 or (cw > w * 0.92 and ch > h * 0.92):
        return img                                   # 이미 꽉 찼거나 너무 작은 점뿐이면 그대로
    px, py = max(2, round(cw * pad)), max(2, round(ch * pad))
    x0, y0 = max(0, left - px), max(0, top - py)
    x1, y1 = min(w, right + 1 + px), min(h, bottom + 1 + py)
    _trim_box[:] = [x0, y0]
    return img.copy(x0, y0, x1 - x0, y1 - y0)


_trim_box = [0, 0]


def mostly_blank(img: QImage) -> bool:
    """거의 한 가지 색뿐인 그림 (NX · Creo 가 넣어 둔 하얀 빈 미리보기 같은 것): 카드가 하얗게 비어 보이지 않게 쓰지 않는다."""
    s = img.scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32)
    c0 = QColor(s.pixel(0, 0))
    n = 0
    for y in range(64):
        for x in range(64):
            c = QColor(s.pixel(x, y))
            if abs(c.red() - c0.red()) + abs(c.green() - c0.green()) + abs(c.blue() - c0.blue()) > 60:
                n += 1
    return n < 12                                      # 4096 칸 중 0.3% 미만만 다름


def _blank(img: QImage) -> bool:
    """한 가지 색뿐인 그림(미리보기를 저장하지 않은 DWG 의 빈 그림)인지."""
    s = img.scaled(24, 24)
    c0 = s.pixel(0, 0)
    return all(s.pixel(x, y) == c0 for x in range(24) for y in range(24))


# PRT (NX · Creo) · SolidWorks ------------------------------------------------------------
def _embedded_images(data: bytes, limit=12) -> list[QImage]:
    out = []
    for sig, end in ((b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82"), (b"\xff\xd8\xff", b"\xff\xd9")):
        i = 0
        while len(out) < limit:
            i = data.find(sig, i)
            if i < 0:
                break
            j = data.find(end, i + 8)
            if j < 0:
                break
            j += len(end)
            if sig.startswith(b"\xff"):
                # JPEG 안에 작은 JPEG(EXIF 썸네일)가 있을 수 있어 끝 표를 몇 개 더 본다
                for _ in range(6):
                    q = QImage.fromData(data[i:j])
                    if not q.isNull():
                        break
                    k = data.find(end, j)
                    if k < 0 or k - i > 8_000_000:
                        break
                    j = k + 2
            q = QImage.fromData(data[i:j])
            if not q.isNull() and q.width() >= 40 and q.height() >= 40:
                out.append(q)
            i = j
    return out


def prt_thumbnail(path: str) -> QImage | None:
    """NX · Creo 파트 파일 안에 들어 있는 PNG · JPEG 미리보기 중 가장 큰 것 (앞 · 뒤 12MB 에서 찾음)."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size <= 24 * 1024 * 1024:
            data = f.read()
        else:
            data = f.read(12 * 1024 * 1024)
            f.seek(size - 12 * 1024 * 1024)
            data += f.read()
    imgs = _embedded_images(data)
    imgs = [q for q in imgs if not _blank(q)]
    return max(imgs, key=lambda q: q.width() * q.height()) if imgs else None


def sw_thumbnail(path: str) -> QImage | None:
    from .docpreview import ole_streams
    st = ole_streams(path, {"PreviewPNG", "Preview"})
    for k in ("PreviewPNG", "Preview"):
        if st.get(k):
            q = QImage.fromData(st[k])
            if not q.isNull():
                return q
    return None


# Windows 탐색기 썸네일 --------------------------------------------------------------------
def shell_thumbnail(path: str, size: int = 256) -> QImage | None:
    """Windows 가 그 파일에 보여 주는 썸네일 (아이콘이 아니라 내용 그림일 때만). 다른 OS 는 None."""
    if not sys.platform.startswith("win"):
        return None
    import ctypes
    from ctypes import POINTER, byref, c_void_p, wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                    ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                    ("bmBits", c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    ole32, shell32, gdi32 = ctypes.windll.ole32, ctypes.windll.shell32, ctypes.windll.gdi32
    ole32.CoInitializeEx(None, 0x2)                 # 이 스레드에서 COM 사용 (이미 했으면 그대로)
    iid = GUID(0xBCC18B79, 0xBA16, 0x442F, (ctypes.c_ubyte * 8)(0x80, 0xC4, 0x8A, 0x59, 0xC3, 0x0C, 0x46, 0x3B))
    shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, c_void_p, POINTER(GUID), POINTER(c_void_p)]
    shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
    fac = c_void_p()
    if shell32.SHCreateItemFromParsingName(os.path.abspath(path), None, byref(iid), byref(fac)) != 0 or not fac:
        return None
    vt = ctypes.cast(fac, POINTER(POINTER(c_void_p))).contents
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(vt[2])
    get_image = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, SIZE, ctypes.c_int, POINTER(wintypes.HBITMAP))(vt[3])
    hbm = wintypes.HBITMAP()
    try:
        # SIIGBF_THUMBNAILONLY(0x8): 썸네일이 없으면 아이콘 대신 실패
        if get_image(fac, SIZE(size, size), 0x8, byref(hbm)) != 0 or not hbm:
            return None
    finally:
        release(fac)
    try:
        bm = BITMAP()
        gdi32.GetObjectW.argtypes = [c_void_p, ctypes.c_int, c_void_p]
        if not gdi32.GetObjectW(hbm, ctypes.sizeof(bm), byref(bm)):
            return None
        w, h = bm.bmWidth, abs(bm.bmHeight)
        bih = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        user32 = ctypes.windll.user32
        user32.GetDC.restype = c_void_p
        gdi32.GetDIBits.argtypes = [c_void_p, c_void_p, wintypes.UINT, wintypes.UINT, c_void_p, c_void_p, wintypes.UINT]
        dc = user32.GetDC(None)
        try:
            got = gdi32.GetDIBits(dc, hbm, 0, h, buf, byref(bih), 0)
        finally:
            user32.ReleaseDC.argtypes = [c_void_p, c_void_p]
            user32.ReleaseDC(None, dc)
        if got != h:
            return None
        img = QImage(buf.raw, w, h, w * 4, QImage.Format_ARGB32).copy()
        if all(img.pixelColor(x, y).alpha() == 0 for x in (0, w // 2, w - 1) for y in (0, h // 2, h - 1)):
            img = img.convertToFormat(QImage.Format_RGB32)      # 알파가 비어 있는 썸네일은 불투명으로
        return img
    finally:
        gdi32.DeleteObject.argtypes = [c_void_p]
        gdi32.DeleteObject(hbm)


# 한데 모아 --------------------------------------------------------------------------------
def source_name(ext: str) -> str:
    """미리보기 칸에 보여 줄 '그림을 어디서 얻는지' 설명 (dashlang 키)."""
    if ext == ".dwg":
        return "DWG 파일 안의 미리보기 그림"
    if ext in STEP_EXTS:
        return "3D 보기에서 찍은 그림"
    if ext in (".prt", ".asm") or ext in SW_EXTS:
        return "파일 안의 미리보기 그림"
    return ""


def auto_thumbnail(path: str, ext: str, flags: dict, big: bool = False) -> QImage | None:
    """설정(flags: opt 키 → bool)에 따라 파일 종류별 그림 → Windows 썸네일 순으로 찾는다. 백그라운드 스레드에서 불러도 됨."""
    img = None
    try:
        if ext == ".dwg" and flags.get("library/pv_dwg", True):
            img = None
            if flags.get("library/pv_dwg_hd", True):
                from . import dwghd
                img = dwghd.cached(path, small=not big)      # 카드는 작은 그림, 오른쪽 미리보기 칸은 큰 그림
                if img is None:
                    dwghd.hd().want(path)                  # 다 되면 dwghd.hd().done → Loader 가 다시 그림
            if img is None:
                img = dwg_thumbnail(path)
        elif ext in STEP_EXTS and flags.get("library/pv_step", True):
            img = snapshot(path)
        elif ext in (".prt", ".asm") and flags.get("library/pv_prt", True):
            img = prt_thumbnail(path)
            if (img is None or mostly_blank(img)) and flags.get("library/pv_step", True):
                twin = twin_3d(path)                        # 그림이 없으면 같은 이름 STEP 의 3D 그림
                shot = snapshot(twin) if twin else None
                if shot is not None:
                    return shot
        elif ext in SW_EXTS and flags.get("library/pv_prt", True):
            img = sw_thumbnail(path)
    except Exception:
        img = None
    if img is None and flags.get("library/pv_shell", True) and ext not in IMG_EXTS:
        try:
            img = shell_thumbnail(path)
            if img is not None and ext == ".dwg":
                img = trim_margins(img)
        except Exception:
            img = None
    if img is not None and ext in ({".prt", ".asm"} | SW_EXTS) and mostly_blank(img):
        img = None                                     # 하얀 빈 그림이면 'PRT' 기본 카드를 보여 준다
    return img


class _Job(QRunnable):
    def __init__(self, loader, path, ext, flags, size):
        super().__init__()
        self.loader, self.path, self.ext, self.flags, self.size = loader, path, ext, flags, size

    def run(self):
        img = None
        try:
            img = auto_thumbnail(self.path, self.ext, self.flags)
            if img is not None and (img.width() > self.size.width() * 2 or img.height() > self.size.height() * 2):
                img = img.scaled(self.size * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except Exception:
            img = None
        try:
            self.loader._done(self.path, img)
        except RuntimeError:                # 창이 이미 닫혀 지워졌음
            pass


_POOL = None


def _pool():
    """카드 그림 일꾼은 하나를 같이 쓴다. 창마다 만들면 창을 지울 때 일이 끝날 때까지 화면이 멈춘다."""
    global _POOL
    if _POOL is None:
        _POOL = QThreadPool()
        _POOL.setMaxThreadCount(2)
    return _POOL


class Loader(QObject):
    """카드 그림을 백그라운드에서 만든다. get() 은 있으면 그림, 만드는 중이거나 없으면 None."""
    ready = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = _pool()
        self.stopped = False
        self.cache: dict[str, QImage | None] = {}
        self.busy: set[str] = set()
        self.lock = threading.Lock()
        from . import dwghd
        dwghd.hd().done.connect(self._hd_done)

    def _hd_done(self, path):
        self.forget(path)
        self.ready.emit(path)

    def stop(self):
        """창을 닫을 때: 기다리는 그림 일을 버리고 고화질 알림을 끊는다 (닫힌 창을 다시 그리지 않게)."""
        self.stopped = True
        self.pool.clear()                   # 같이 쓰는 일꾼이라 다른 창 일도 지우지만, 라이브러리 창은 하나만 열린다
        from . import dwghd
        try:
            dwghd.hd().done.disconnect(self._hd_done)
        except (RuntimeError, TypeError):
            pass

    def get(self, path: str, ext: str, flags: dict, size: QSize) -> QImage | None:
        with self.lock:
            if path in self.cache:
                return self.cache[path]
            if path in self.busy:
                return None
            self.busy.add(path)
        self.pool.start(_Job(self, path, ext, flags, size))
        return None

    def known(self, path: str) -> bool:
        with self.lock:
            return path in self.cache

    def _done(self, path, img):
        if self.stopped:
            return
        with self.lock:
            self.cache[path] = img
            self.busy.discard(path)
        self.ready.emit(path)               # 다른 스레드에서 보내면 Qt 가 화면 스레드로 넘겨 준다

    def forget(self, path: str | None = None):
        with self.lock:
            if path is None:
                self.cache.clear()
            else:
                self.cache.pop(path, None)

