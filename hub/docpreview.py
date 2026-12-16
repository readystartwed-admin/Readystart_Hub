"""세컨드 브레인 미리보기: 문서 파일(PDF · Word · Excel · PowerPoint · 한글)의 첫 쪽 그림과 본문 글.

- PDF: pypdfium2 로 첫 쪽을 그림으로 그리고 글도 뽑는다 (없으면 글만 없이 넘어감).
- Word(.docx) · PowerPoint(.pptx) · Excel(.xlsx) · 한글(.hwpx): zip 안의 XML 에서 글 · 표를 읽고,
  파일에 저장된 미리보기 그림(docProps/thumbnail · Preview/PrvImage)이 있으면 같이 보여 준다.
- 한글(.hwp): 파일 안의 미리보기 그림(PrvImage) · 미리보기 글(PrvText)을 읽는다 (OLE 복합 문서).
- 옛 형식(.doc · .xls · .ppt)은 미리보기가 없다.
결과: Preview(image: QImage | None, html: str, pages: int)
"""
from __future__ import annotations

import html
import re
import struct
import zipfile
from dataclasses import dataclass

from PySide6.QtGui import QImage

from .dashlang import T

DOC_EXTS = {".pdf", ".docx", ".pptx", ".xlsx", ".xlsm", ".hwpx", ".hwp"}
MAX_TEXT = 6000


@dataclass
class Preview:
    image: QImage | None = None
    html: str = ""
    pages: int = 0


def _esc(s: str) -> str:
    return html.escape(s, quote=False)


def _paras(lines: list[str]) -> str:
    out, n = [], 0
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        out.append(f"<p style='margin:0 0 6px 0'>{_esc(ln)}</p>")
        n += len(ln)
        if n > MAX_TEXT:
            out.append("<p>…</p>")
            break
    return "".join(out)


# PDF -----------------------------------------------------------------------------
def _pdf(path: str) -> Preview:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    try:
        pv = Preview(pages=len(doc))
        if not len(doc):
            return pv
        page = doc[0]
        w, _h = page.get_size()
        bm = page.render(scale=max(0.5, min(3.0, 640 / max(1.0, w))), prefer_bgrx=True)
        buf = bytes(bm.buffer)
        fmt = QImage.Format_RGB32 if bm.n_channels == 4 else QImage.Format_BGR888
        pv.image = QImage(buf, bm.width, bm.height, bm.stride, fmt).copy()
        try:
            txt = page.get_textpage().get_text_bounded()
        except Exception:
            txt = ""
        pv.html = _paras(txt.splitlines())
        return pv
    finally:
        doc.close()


# zip + XML 문서 ---------------------------------------------------------------------
def _xml_text(xml: str, tag: str) -> list[str]:
    return [html.unescape(m) for m in re.findall(rf"<{tag}(?:\s[^>]*)?>([^<]*)</{tag}>", xml)]


def _thumb(z: zipfile.ZipFile, names) -> QImage | None:
    for n in names:
        if n in z.namelist():
            img = QImage.fromData(z.read(n))
            if not img.isNull():
                return img
    return None


def _docx(path: str) -> Preview:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        img = _thumb(z, ("docProps/thumbnail.jpeg", "docProps/thumbnail.png", "docProps/thumbnail.emf"))
    out, n = [], 0
    body = re.search(r"<w:body>(.*)</w:body>", xml, re.S)
    for m in re.finditer(r"<w:tbl>.*?</w:tbl>|<w:p[ >].*?</w:p>", body.group(1) if body else xml, re.S):
        blk = m.group(0)
        if blk.startswith("<w:tbl>"):
            rows = []
            for tr in re.findall(r"<w:tr[ >].*?</w:tr>", blk, re.S)[:20]:
                cells = ["".join(_xml_text(tc, "w:t")) for tc in re.findall(r"<w:tc>.*?</w:tc>", tr, re.S)]
                rows.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in cells) + "</tr>")
            out.append("<table border='1' cellspacing='0' cellpadding='3' style='border-color:#8888;"
                       " margin:4px 0 8px 0'>" + "".join(rows) + "</table>")
            continue
        t = "".join(_xml_text(blk, "w:t")).strip()
        if not t:
            continue
        style = re.search(r'<w:pStyle w:val="([^"]+)"', blk)
        st = style.group(1).lower() if style else ""
        if "title" in st or "heading" in st or st.startswith(("제목", "1", "2")) and len(t) < 80:
            out.append(f"<p style='margin:6px 0 4px 0'><b>{_esc(t)}</b></p>")
        else:
            out.append(f"<p style='margin:0 0 6px 0'>{_esc(t)}</p>")
        n += len(t)
        if n > MAX_TEXT:
            out.append("<p>…</p>")
            break
    return Preview(img, "".join(out))


def _pptx(path: str) -> Preview:
    with zipfile.ZipFile(path) as z:
        slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                        key=lambda n: int(re.findall(r"\d+", n)[-1]))
        img = _thumb(z, ("docProps/thumbnail.jpeg", "docProps/thumbnail.png"))
        out, n = [], 0
        for i, s in enumerate(slides, 1):
            xml = z.read(s).decode("utf-8", errors="replace")
            paras = ["".join(_xml_text(p, "a:t")) for p in re.findall(r"<a:p>.*?</a:p>", xml, re.S)]
            paras = [p for p in paras if p.strip()]
            out.append(f"<p style='margin:8px 0 3px 0'><b>{_esc(T('슬라이드 {n}', n=i))}</b></p>")
            out += [f"<p style='margin:0 0 3px 8px'>{_esc(p)}</p>" for p in paras[:12]]
            n += sum(len(p) for p in paras)
            if n > MAX_TEXT or i >= 30:
                break
    return Preview(img, "".join(out), len(slides))


def _col_index(ref: str) -> int:
    c = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        c = c * 26 + ord(ch) - 64
    return c - 1


def _xlsx(path: str) -> Preview:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            sx = z.read("xl/sharedStrings.xml").decode("utf-8", errors="replace")
            shared = ["".join(_xml_text(si, "t")) for si in re.findall(r"<si>.*?</si>", sx, re.S)]
        wb = z.read("xl/workbook.xml").decode("utf-8", errors="replace")
        sheet_names = [html.unescape(x) for x in re.findall(r'<sheet [^>]*name="([^"]*)"', wb)]
        sheets = sorted((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                        key=lambda n: int(re.findall(r"\d+", n)[-1]))
        img = _thumb(z, ("docProps/thumbnail.jpeg", "docProps/thumbnail.png"))
        if not sheets:
            return Preview(img, "")
        xml = z.read(sheets[0]).decode("utf-8", errors="replace")
    grid: dict[tuple[int, int], str] = {}
    for m in re.finditer(r"<c ([^>]*?)(?:/>|>(.*?)</c>)", xml, re.S):
        attrs, inner = m.group(1), m.group(2) or ""
        ref = re.search(r'r="([A-Z]+)(\d+)"', attrs)
        if not ref:
            continue
        r, c = int(ref.group(2)) - 1, _col_index(ref.group(1))
        if r >= 30 or c >= 10:
            continue
        typ = re.search(r't="(\w+)"', attrs)
        typ = typ.group(1) if typ else ""
        v = re.search(r"<v>([^<]*)</v>", inner)
        if typ == "s" and v:
            val = shared[int(v.group(1))] if int(v.group(1)) < len(shared) else ""
        elif typ == "inlineStr":
            val = "".join(_xml_text(inner, "t"))
        else:
            val = html.unescape(v.group(1)) if v else ""
            if val and re.fullmatch(r"-?\d+\.\d{6,}", val):
                val = f"{float(val):,.4g}"
        if val:
            grid[(r, c)] = val
    if not grid:
        return Preview(img, f"<p>{_esc(T('빈 시트입니다.'))}</p>")
    used_r = sorted({r for r, _ in grid})          # 빈 줄 · 빈 열(병합 칸 자리)은 빼고 보여 준다
    used_c = sorted({c for _, c in grid})
    rows = []
    for r in used_r:
        cells = "".join(f"<td style='white-space:nowrap'>{_esc(grid.get((r, c), ''))}</td>" for c in used_c)
        rows.append(f"<tr>{cells}</tr>")
    title = f"<p style='margin:0 0 4px 0'><b>{_esc(sheet_names[0] if sheet_names else '')}</b>" + \
        (f"  <span style='color:#888'>({_esc(T('시트 {n}개', n=len(sheets)))})</span>" if len(sheets) > 1 else "") + "</p>"
    return Preview(img, title + "<table border='1' cellspacing='0' cellpadding='3' style='border-color:#8888'>"
                   + "".join(rows) + "</table>", len(sheets))


def _hwpx(path: str) -> Preview:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        img = _thumb(z, ("Preview/PrvImage.png", "Preview/PrvImage.jpg", "Preview/PrvImage.bmp"))
        secs = sorted((n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)),
                      key=lambda n: int(re.findall(r"\d+", n)[-1]))
        lines = []
        for s in secs[:5]:
            xml = z.read(s).decode("utf-8", errors="replace")
            for p in re.findall(r"<hp:p[ >].*?</hp:p>", xml, re.S):
                lines.append("".join(_xml_text(p, "hp:t")))
        if not any(lines) and "Preview/PrvText.txt" in names:
            lines = z.read("Preview/PrvText.txt").decode("utf-8", errors="replace").splitlines()
    return Preview(img, _paras(lines))


# 한글 .hwp (OLE 복합 문서) ----------------------------------------------------------
def ole_streams(path: str, want: set[str]) -> dict[str, bytes]:
    """OLE 복합 문서에서 이름이 want 에 있는 스트림만 읽는다 (아주 작은 읽기 도구)."""
    with open(path, "rb") as f:
        data = f.read(64 * 1024 * 1024)
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return {}
    ss = 1 << struct.unpack_from("<H", data, 0x1E)[0]
    mss = 1 << struct.unpack_from("<H", data, 0x20)[0]
    dir_start, = struct.unpack_from("<I", data, 0x30)
    cutoff, minifat_start, _n_minifat, difat_start, n_difat = struct.unpack_from("<IIIII", data, 0x38)

    def sector(i):
        o = (i + 1) * ss
        return data[o:o + ss]

    fat_secs = [x for x in struct.unpack_from("<109I", data, 0x4C) if x < 0xFFFFFFFA]
    d = difat_start
    for _ in range(n_difat):
        if d >= 0xFFFFFFFA:
            break
        vals = struct.unpack(f"<{ss // 4}I", sector(d))
        fat_secs += [x for x in vals[:-1] if x < 0xFFFFFFFA]
        d = vals[-1]
    fat = []
    for s in fat_secs:
        fat += struct.unpack(f"<{ss // 4}I", sector(s))

    def chain(start):
        out, seen = [], set()
        while start < 0xFFFFFFFA and start not in seen and start < len(fat):
            seen.add(start)
            out.append(start)
            start = fat[start]
        return out

    def read(start, size=None):
        b = b"".join(sector(s) for s in chain(start))
        return b[:size] if size is not None else b

    dirs = read(dir_start)
    entries = []
    for o in range(0, len(dirs) - 127, 128):
        nl, = struct.unpack_from("<H", dirs, o + 0x40)
        name = dirs[o:o + max(0, nl - 2)].decode("utf-16-le", errors="ignore")
        typ = dirs[o + 0x42]
        start, size = struct.unpack_from("<II", dirs, o + 0x74)
        entries.append((name, typ, start, size))
    if not entries:
        return {}
    root_start = entries[0][2]
    ministream = read(root_start)
    minifat = []
    for s in chain(minifat_start):
        minifat += struct.unpack(f"<{ss // 4}I", sector(s))
    out = {}
    for name, typ, start, size in entries:
        if typ != 2 or name not in want:
            continue
        if size < cutoff:
            parts, s, seen = [], start, set()
            while s < 0xFFFFFFFA and s not in seen and s < len(minifat):
                seen.add(s)
                parts.append(ministream[s * mss:(s + 1) * mss])
                s = minifat[s]
            out[name] = b"".join(parts)[:size]
        else:
            out[name] = read(start, size)
    return out


def _hwp(path: str) -> Preview:
    st = ole_streams(path, {"PrvImage", "PrvText"})
    img = None
    if st.get("PrvImage"):
        q = QImage.fromData(st["PrvImage"])
        img = q if not q.isNull() else None
    txt = st.get("PrvText", b"").decode("utf-16-le", errors="ignore")
    txt = re.sub(r"<([^<>]*)>", r"\1  ", txt)            # PrvText 는 표 칸을 <…> 로 감싼다
    return Preview(img, _paras(txt.splitlines()))


# 입구 --------------------------------------------------------------------------------
_cache: dict[tuple, Preview] = {}


def preview(path: str, ext: str, mtime: float = 0.0) -> Preview | None:
    """미리보기를 만든다. 못 만들면 None."""
    key = (path, mtime)
    if key in _cache:
        return _cache[key]
    fn = {".pdf": _pdf, ".docx": _docx, ".pptx": _pptx, ".xlsx": _xlsx, ".xlsm": _xlsx,
          ".hwpx": _hwpx, ".hwp": _hwp}.get(ext)
    if fn is None:
        return None
    try:
        pv = fn(path)
    except Exception:
        pv = None
    if pv is not None and pv.image is None and not pv.html:
        pv = None
    if len(_cache) > 40:
        _cache.clear()
    _cache[key] = pv
    return pv
