"""세컨드 브레인 미리보기: 문서 파일(PDF · Word · Excel · PowerPoint · 한글)의 첫 쪽 그림과 본문 글.

- PDF: pypdfium2 로 첫 쪽을 그림으로 그리고 글도 뽑는다 (없으면 글만 없이 넘어감).
- Word(.docx): 본문을 서식(굵게 · 크기 · 색 · 제목 · 번호 · 표 · 글상자)과 그림까지 HTML 로 바꾸고 쪽으로 나눈다.
- PowerPoint(.pptx) · Excel(.xlsx) · 한글(.hwpx): zip 안의 XML 에서 글 · 표를 읽고,
  파일에 저장된 미리보기 그림(docProps/thumbnail · Preview/PrvImage)이 있으면 같이 보여 준다.
- 여러 쪽(PDF 쪽 · Word 쪽 · 슬라이드 · 시트)은 page 로 골라 본다.
- 한글(.hwp): 파일 안의 미리보기 그림(PrvImage) · 미리보기 글(PrvText)을 읽는다 (OLE 복합 문서).
- 옛 형식(.doc · .xls · .ppt)은 미리보기가 없다.
결과: Preview(image: QImage | None, html: str, pages: int, page: int, images: {html 그림 이름: QImage})
"""
from __future__ import annotations

import os
import html
import re
import struct
import zipfile
from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from .dashlang import T

DOC_EXTS = {".pdf", ".docx", ".pptx", ".xlsx", ".xlsm", ".xls", ".hwpx", ".hwp"}
MAX_TEXT = 6000


@dataclass
class Preview:
    image: QImage | None = None
    html: str = ""
    pages: int = 0
    page: int = 0                                          # 지금 보여 주는 쪽 (0부터)
    images: dict = field(default_factory=dict)             # html 안 <img src=이름> 에 쓸 그림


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
def _pdf(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    try:
        pv = Preview(pages=len(doc))
        if not len(doc):
            return pv
        pv.page = max(0, min(page, len(doc) - 1))
        page = doc[pv.page]
        w, _h = page.get_size()
        bm = page.render(scale=max(0.5, min(4.0, 1300 / max(1.0, w))), prefer_bgrx=True)   # 확대해도 또렷하게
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


def _blank(img: QImage) -> bool:
    """거의 한 가지 색뿐인 그림 (프로그램이 만든 빈 미리보기 그림) 인가."""
    s = img.scaled(24, 24).convertToFormat(QImage.Format_RGB32)
    base = s.pixel(0, 0)
    br, bg, bb = (base >> 16) & 255, (base >> 8) & 255, base & 255
    for y in range(s.height()):
        for x in range(s.width()):
            c = s.pixel(x, y)
            if abs(((c >> 16) & 255) - br) + abs(((c >> 8) & 255) - bg) + abs((c & 255) - bb) > 30:
                return False
    return True


def _thumb(z: zipfile.ZipFile, names) -> QImage | None:
    for n in names:
        if n in z.namelist():
            img = QImage.fromData(z.read(n))
            if not img.isNull() and not _blank(img):       # 빈 그림이면 글 · 표 미리보기를 쓴다
                return img
    return None


# Word .docx -----------------------------------------------------------------------
# document.xml 을 읽어 쪽마다 HTML 로 바꾼다: 글자 서식(굵게 · 기울임 · 밑줄 · 크기 · 색), 제목, 번호 · 글머리표,
# 가운데 · 오른쪽 맞춤, 표, 글상자, 그림(본문에 들어 있는 png · jpg · gif · bmp; emf · wmf 는 [그림] 자리 표시).
# 쪽 나누기: Word 가 저장할 때 남긴 쪽 경계(lastRenderedPageBreak)와 직접 넣은 쪽 나누기를 쓴다.
_NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "v": "urn:schemas-microsoft-com:vml",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
_W = "{%s}" % _NS["w"]
_R = "{%s}" % _NS["r"]
_PANEL_PX = 270            # 미리보기 판의 글 너비 (확대 1배일 때)
_PAGE_PX = 624             # Word 기본 글 너비 6.5인치 (96dpi)
_MAX_IMGS = 60
_MAX_PAGE_TEXT = 12000
_HL = {"yellow": "#ffff00", "green": "#00ff00", "cyan": "#00ffff", "magenta": "#ff00ff", "blue": "#4f81ff",
       "red": "#ff4040", "darkBlue": "#5a6fd0", "darkCyan": "#30a0a0", "darkGreen": "#40a040",
       "darkMagenta": "#a040a0", "darkRed": "#c04040", "darkYellow": "#c0c040", "lightGray": "#d0d0d0",
       "darkGray": "#909090"}


def _roman(n: int) -> str:
    out = ""
    for v, s in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"),
                 (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out, n = out + s, n - v
    return out


def _num_text(fmt: str, n: int) -> str:
    if fmt == "lowerLetter":
        return chr(96 + (n - 1) % 26 + 1)
    if fmt == "upperLetter":
        return chr(64 + (n - 1) % 26 + 1)
    if fmt == "lowerRoman":
        return _roman(n)
    if fmt == "upperRoman":
        return _roman(n).upper()
    if fmt in ("ganada", "chosung"):
        return "가나다라마바사아자차카타파하"[(n - 1) % 14] if fmt == "ganada" else "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"[(n - 1) % 14]
    if fmt in ("decimalEnclosedCircle",) and 1 <= n <= 20:
        return chr(0x2460 + n - 1)
    return str(n)


def _is_plain_gray(hexcol: str) -> bool:
    """검정 · 회색 · 흰색 글자는 화면(라이트 · 다크) 기본 글자색을 따른다."""
    try:
        r, g, b = int(hexcol[0:2], 16), int(hexcol[2:4], 16), int(hexcol[4:6], 16)
    except ValueError:
        return True
    return max(r, g, b) - min(r, g, b) < 40


class _DocxReader:
    def __init__(self, z: zipfile.ZipFile, key: str):
        import xml.etree.ElementTree as ET
        self.ET = ET
        self.z = z
        self.key = key
        self.names = set(z.namelist())
        self.root = ET.fromstring(z.read("word/document.xml"))
        self.rels = self._rels("word/_rels/document.xml.rels")
        self.styles = self._styles()
        self.nums = self._numbering()
        self.counters: dict[tuple, int] = {}
        self.images: dict[str, QImage] = {}
        self.img_cache: dict[str, tuple[str, int, int] | None] = {}
        self.pages: list[list[str]] = [[]]
        self.page_len = 0

    # 준비 ------------------------------------------------------------------------
    def _rels(self, name: str) -> dict[str, str]:
        if name not in self.names:
            return {}
        out = {}
        for rel in self.ET.fromstring(self.z.read(name)):
            if rel.get("TargetMode") == "External":
                continue
            t = rel.get("Target", "")
            t = t.lstrip("/") if t.startswith("/") else "word/" + t
            parts = []
            for p in t.split("/"):
                if p == "..":
                    parts and parts.pop()
                elif p and p != ".":
                    parts.append(p)
            out[rel.get("Id")] = "/".join(parts)
        return out

    def _styles(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        if "word/styles.xml" not in self.names:
            return out
        root = self.ET.fromstring(self.z.read("word/styles.xml"))
        raw, nums = {}, {}
        for st in root.iter(_W + "style"):
            sid = st.get(_W + "styleId")
            nm = st.find(_W + "name")
            name = (nm.get(_W + "val") if nm is not None else "") or ""
            based = st.find(_W + "basedOn")
            lvl = st.find(f"{_W}pPr/{_W}outlineLvl")
            ni = st.find(f"{_W}pPr/{_W}numPr/{_W}numId")
            il = st.find(f"{_W}pPr/{_W}numPr/{_W}ilvl")
            raw[sid] = (name.lower(), based.get(_W + "val") if based is not None else None,
                        int(lvl.get(_W + "val")) if lvl is not None and (lvl.get(_W + "val") or "").isdigit() else None)
            if ni is not None:                      # 글머리표 · 번호를 스타일에 넣어 둔 경우 (List Bullet 등)
                nums[sid] = (ni.get(_W + "val"), int(il.get(_W + "val", "0")) if il is not None else 0)
        for sid in raw:
            level, s, seen = None, sid, set()
            while s in raw and s not in seen:
                seen.add(s)
                name, based, lvl = raw[s]
                m = re.fullmatch(r"(?:heading|제목)\s*(\d)", name)
                if name == "title":
                    level = 0
                elif m:
                    level = int(m.group(1))
                elif lvl is not None and lvl < 9:
                    level = lvl + 1
                if level is not None:
                    break
                s = based
            num, s, seen = None, sid, set()
            while s in raw and s not in seen and num is None:
                seen.add(s)
                num = nums.get(s)
                s = raw[s][1]
            out[sid] = {"heading": level, "num": num}
        return out

    def _numbering(self) -> dict[str, dict[int, tuple[str, str, int]]]:
        if "word/numbering.xml" not in self.names:
            return {}
        root = self.ET.fromstring(self.z.read("word/numbering.xml"))
        absn = {}
        for an in root.iter(_W + "abstractNum"):
            lv = {}
            for l in an.iter(_W + "lvl"):
                il = int(l.get(_W + "ilvl", "0"))
                fmt = l.find(_W + "numFmt")
                txt = l.find(_W + "lvlText")
                start = l.find(_W + "start")
                lv[il] = (fmt.get(_W + "val") if fmt is not None else "decimal",
                          txt.get(_W + "val") if txt is not None else "",
                          int(start.get(_W + "val", "1")) if start is not None else 1)
            absn[an.get(_W + "abstractNumId")] = lv
        out = {}
        for n in root.iter(_W + "num"):
            a = n.find(_W + "abstractNumId")
            if a is not None:
                out[n.get(_W + "numId")] = absn.get(a.get(_W + "val"), {})
        return out

    # 쪽 ---------------------------------------------------------------------------
    def emit(self, s: str, n: int = 0):
        self.pages[-1].append(s)
        self.page_len += n

    def new_page(self):
        if self.pages[-1]:
            self.pages.append([])
            self.page_len = 0

    # 그림 --------------------------------------------------------------------------
    def image(self, rid: str | None, cx: int = 0, cy: int = 0) -> str:
        target = self.rels.get(rid or "")
        if not target or target not in self.names:
            return ""
        if len(self.images) >= _MAX_IMGS and target not in self.img_cache:
            return f"<span style='color:#888'>[{_esc(T('그림'))}]</span>"
        if target not in self.img_cache:
            img = QImage.fromData(self.z.read(target))
            if img.isNull():
                self.img_cache[target] = None
            else:
                name = f"docx-img://{self.key}/{len(self.images)}"
                if img.width() > 1400:
                    img = img.scaledToWidth(1400, Qt.SmoothTransformation)
                self.images[name] = img
                self.img_cache[target] = (name, img.width(), img.height())
        got = self.img_cache[target]
        if got is None:
            return f"<span style='color:#888'>[{_esc(T('그림'))}]</span>"
        name, iw, ih = got
        if cx > 0 and cy > 0:
            w, h = cx / 9525 * _PANEL_PX / _PAGE_PX, cy / 9525 * _PANEL_PX / _PAGE_PX
        else:
            w, h = iw * _PANEL_PX / _PAGE_PX, ih * _PANEL_PX / _PAGE_PX
        if w > _PANEL_PX:
            h, w = h * _PANEL_PX / w, _PANEL_PX
        w, h = max(8, round(w)), max(8, round(h))
        return f"<img src='{name}' width='{w}' height='{h}'>"

    # 본문 ---------------------------------------------------------------------------
    def body(self):
        b = self.root.find(_W + "body")
        self.blocks(b if b is not None else self.root, top=True)

    def blocks(self, parent, top=False, out=None):
        """문단 · 표를 차례로. top 이면 쪽에 바로 넣고, 아니면 out 목록에 모은다 (표 칸 · 글상자)."""
        for el in parent:
            tag = el.tag
            if tag == _W + "p":
                self.para(el, top, out)
            elif tag == _W + "tbl":
                h = self.table(el)
                if top:
                    self.emit(h)
                else:
                    out.append(h)
            elif tag in (_W + "sdt", _W + "customXml", _W + "sdtContent", _W + "ins", _W + "smartTag"):
                self.blocks(el, top, out)
            elif tag == "{%s}AlternateContent" % _NS["mc"]:
                ch = el.find("mc:Choice", _NS)
                if ch is None:
                    ch = el.find("mc:Fallback", _NS)
                if ch is not None:
                    self.blocks(ch, top, out)
            if top and self.page_len > _MAX_PAGE_TEXT * 8:
                self.emit("<p>…</p>")
                return

    def para(self, p, top: bool, out: list | None):
        ppr = p.find(_W + "pPr")
        style, align, num, indent = None, "", "", 0
        if ppr is not None:
            ps = ppr.find(_W + "pStyle")
            style = self.styles.get(ps.get(_W + "val")) if ps is not None else None
            jc = ppr.find(_W + "jc")
            if jc is not None and jc.get(_W + "val") in ("center", "right", "end", "both", "distribute"):
                align = {"end": "right", "both": "justify", "distribute": "justify"}.get(jc.get(_W + "val"),
                                                                                          jc.get(_W + "val"))
            if top and ppr.find(_W + "pageBreakBefore") is not None:
                self.new_page()
            npr = ppr.find(_W + "numPr")
            snum = style.get("num") if style else None
            if npr is not None or snum:
                ni = npr.find(_W + "numId") if npr is not None else None
                il = npr.find(_W + "ilvl") if npr is not None else None
                nid = ni.get(_W + "val") if ni is not None else (snum[0] if snum else None)
                ilvl = int(il.get(_W + "val", "0")) if il is not None else (snum[1] if snum else 0)
                lv = self.nums.get(nid, {}).get(ilvl)
                if lv and nid != "0":
                    fmt, txt, start = lv
                    key = (nid, ilvl)
                    self.counters[key] = self.counters.get(key, start - 1) + 1
                    for k in list(self.counters):
                        if k[0] == nid and k[1] > ilvl:
                            del self.counters[k]
                    if fmt == "bullet":
                        num = "•" if not txt or ord(txt[0]) >= 0xF000 or txt in ("o", "§") else txt
                    elif fmt == "none":
                        num = ""
                    else:
                        def rep(m, nid=nid):
                            lvl = int(m.group(1)) - 1
                            f2 = self.nums.get(nid, {}).get(lvl, ("decimal", "", 1))[0]
                            return _num_text(f2, self.counters.get((nid, lvl), self.nums.get(nid, {}).get(lvl, ("", "", 1))[2]))
                        num = re.sub(r"%(\d)", rep, txt)
                    indent = 14 * ilvl + 4
        heading = style.get("heading") if style else None
        parts: list[str] = []
        extra: list[str] = []
        plen = [0]

        def flush(final=False):
            txt = "".join(parts)
            if not txt.strip() and not final:
                parts.clear()
                return
            if txt.strip() or "<img" in txt:
                pre = f"{_esc(num)}&nbsp;&nbsp;" if num else ""
                st = ["margin:0 0 6px 0"]
                if align:
                    st.append(f"text-align:{align}")
                if indent:
                    st.append(f"margin-left:{indent}px")
                if heading is not None:
                    size = {0: 13.5, 1: 12.5, 2: 11, 3: 10}.get(heading, 9.5)
                    st[0] = "margin:8px 0 4px 0"
                    h = f"<p style='{';'.join(st)}'><span style='font-size:{size}pt;font-weight:bold'>{pre}{txt}</span></p>"
                else:
                    h = f"<p style='{';'.join(st)}'>{pre}{txt}</p>"
                if top:
                    self.emit(h, plen[0])
                else:
                    out.append(h)
            parts.clear()
            plen[0] = 0

        def page_break():
            if not top:
                return
            flush()
            self.new_page()

        self.inline(p, parts, extra, plen, page_break)
        flush(final=True)
        for h in extra:
            if top:
                self.emit(h)
            else:
                out.append(h)

    def inline(self, el, parts, extra, plen, page_break, link=False):
        for ch in el:
            tag = ch.tag
            if tag == _W + "r":
                self.run(ch, parts, extra, plen, page_break, link)
            elif tag == _W + "hyperlink":
                self.inline(ch, parts, extra, plen, page_break, link=True)
            elif tag in (_W + "ins", _W + "smartTag", _W + "sdt", _W + "sdtContent", _W + "fldSimple",
                         _W + "customXml", _W + "bdo", _W + "dir"):
                self.inline(ch, parts, extra, plen, page_break, link)
            elif tag == "{%s}AlternateContent" % _NS["mc"]:
                c = ch.find("mc:Choice", _NS)
                if c is None:
                    c = ch.find("mc:Fallback", _NS)
                if c is not None:
                    self.inline(c, parts, extra, plen, page_break, link)

    def run(self, r, parts, extra, plen, page_break, link):
        rpr = r.find(_W + "rPr")
        css = []
        if rpr is not None:
            def on(tag):
                e = rpr.find(_W + tag)
                return e is not None and e.get(_W + "val", "true") not in ("0", "false", "none")
            if on("b"):
                css.append("font-weight:bold")
            if on("i"):
                css.append("font-style:italic")
            deco = []
            if on("u"):
                deco.append("underline")
            if on("strike") or on("dstrike"):
                deco.append("line-through")
            if deco:
                css.append("text-decoration:" + " ".join(deco))
            if on("vanish"):
                return
            sz = rpr.find(_W + "sz")
            if sz is not None and (sz.get(_W + "val") or "").isdigit():
                pt = int(sz.get(_W + "val")) / 2
                if abs(pt - 11) > 0.6 and abs(pt - 10) > 0.6:
                    css.append(f"font-size:{max(6.5, min(20.0, pt * 0.8)):.1f}pt")
            va = rpr.find(_W + "vertAlign")
            if va is not None and va.get(_W + "val") in ("superscript", "subscript"):
                css.append("vertical-align:" + ("super" if va.get(_W + "val") == "superscript" else "sub"))
            hl = rpr.find(_W + "highlight")
            if hl is not None and hl.get(_W + "val") in _HL:
                css.append(f"background-color:{_HL[hl.get(_W + 'val')]};color:#000")
            else:
                col = rpr.find(_W + "color")
                cv = col.get(_W + "val", "") if col is not None else ""
                if re.fullmatch(r"[0-9A-Fa-f]{6}", cv) and not _is_plain_gray(cv):
                    css.append(f"color:#{cv}")
        if link:
            css.append("color:#4b8bff;text-decoration:underline")
        buf = []
        for ch in r:
            tag = ch.tag
            if tag == _W + "t":
                t = ch.text or ""
                buf.append(_esc(t))
                plen[0] += len(t)
                self.page_len += len(t)
            elif tag == _W + "tab":
                buf.append("&nbsp;&nbsp;&nbsp;&nbsp;")
            elif tag in (_W + "br", _W + "cr"):
                if ch.get(_W + "type") == "page":
                    self._put(parts, buf, css)
                    page_break()
                elif ch.get(_W + "type") != "column":
                    buf.append("<br>")
            elif tag == _W + "lastRenderedPageBreak":
                self._put(parts, buf, css)
                page_break()
            elif tag == _W + "noBreakHyphen":
                buf.append("-")
            elif tag == _W + "softHyphen":
                pass
            elif tag in (_W + "drawing", _W + "pict", _W + "object") or tag == "{%s}AlternateContent" % _NS["mc"]:
                self._put(parts, buf, css)
                self.drawing(ch, parts, extra)
        self._put(parts, buf, css)

    @staticmethod
    def _put(parts, buf, css):
        if buf:
            s = "".join(buf)
            parts.append(f"<span style='{';'.join(css)}'>{s}</span>" if css else s)
            buf.clear()

    def drawing(self, el, parts, extra):
        """그림(본문 자리에) · 글상자(문단 뒤에). 글상자 안의 그림은 글상자를 읽을 때 나온다."""
        boxes, pics = [], []
        mc_alt = "{%s}AlternateContent" % _NS["mc"]

        def scan(e, ext):
            for ch in e:
                t = ch.tag
                if t == _W + "txbxContent":
                    boxes.append(ch)
                elif t == mc_alt:
                    c = ch.find("mc:Choice", _NS)
                    if c is None:
                        c = ch.find("mc:Fallback", _NS)
                    if c is not None:
                        scan(c, ext)
                elif t in ("{%s}inline" % _NS["wp"], "{%s}anchor" % _NS["wp"]):
                    x = ch.find("wp:extent", _NS)
                    scan(ch, (int(x.get("cx", "0")), int(x.get("cy", "0"))) if x is not None else ext)
                elif t == "{%s}blip" % _NS["a"]:
                    pics.append((ch.get(_R + "embed"), ext))
                elif t == "{%s}imagedata" % _NS["v"]:
                    pics.append((ch.get(_R + "id"), None))
                else:
                    scan(ch, ext)

        scan([el], None)
        for rid, ext in pics:
            h = self.image(rid, *(ext or (0, 0)))
            if h:
                parts.append(h)
        for tb in boxes:
            sub: list[str] = []
            self.blocks(tb, top=False, out=sub)
            if sub:
                extra.append("<table border='0' cellpadding='4' width='100%' style='margin:2px 0 6px 0;"
                             "border:1px solid #777777'><tr><td>" + "".join(sub) + "</td></tr></table>")

    # 표 ------------------------------------------------------------------------------
    def table(self, tbl) -> str:
        rows = []
        for tr in tbl.findall(_W + "tr")[:80]:
            cells = []
            for tc in tr:
                if tc.tag == _W + "sdt":
                    tcs = tc.findall(f"{_W}sdtContent/{_W}tc")
                else:
                    tcs = [tc] if tc.tag == _W + "tc" else []
                for c in tcs:
                    span = c.find(f"{_W}tcPr/{_W}gridSpan")
                    cs = int(span.get(_W + "val", "1")) if span is not None else 1
                    sub: list[str] = []
                    self.blocks(c, top=False, out=sub)
                    inner = "".join(sub).replace("margin:0 0 6px 0", "margin:0")
                    cells.append(f"<td{f' colspan={cs}' if cs > 1 else ''}>{inner}</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        return ("<table border='1' cellspacing='0' cellpadding='3' width='100%' style='border-color:#777777;"
                " margin:4px 0 8px 0'>" + "".join(rows) + "</table>")


def _docx_simple(path: str) -> Preview:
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
            out.append("<table border='1' cellspacing='0' cellpadding='3' style='border-color:#777777;"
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


_docx_cache: dict[tuple, tuple] = {}


def _docx_parse(path: str, mtime: float):
    key = (path, mtime)
    if key in _docx_cache:
        return _docx_cache[key]
    import hashlib
    with zipfile.ZipFile(path) as z:
        rd = _DocxReader(z, hashlib.md5(f"{path}|{mtime}".encode()).hexdigest()[:10])
        rd.body()
        img = _thumb(z, ("docProps/thumbnail.jpeg", "docProps/thumbnail.png"))
    pages = [p for p in rd.pages if p] or [[]]
    res = (pages, rd.images, img)
    if len(_docx_cache) > 4:
        _docx_cache.clear()
    _docx_cache[key] = res
    return res


def _docx(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
    pages, images, thumb = _docx_parse(path, mtime)
    page = max(0, min(page, len(pages) - 1))
    h = "".join(pages[page])
    used = {k: v for k, v in images.items() if k in h}
    if not h:
        h = f"<p style='color:#888'>{_esc(T('보여 줄 글이나 그림이 없습니다.'))}</p>"
    return Preview(thumb if (page == 0 and not used and thumb is not None) else None, h, len(pages), page, used)


def _pptx(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
    """슬라이드 하나씩: 글 + 슬라이드에 넣은 그림."""
    import hashlib
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                        key=lambda n: int(re.findall(r"\d+", n)[-1]))
        if not slides:
            return Preview(_thumb(z, ("docProps/thumbnail.jpeg", "docProps/thumbnail.png")), "")
        page = max(0, min(page, len(slides) - 1))
        img = _thumb(z, ("docProps/thumbnail.jpeg", "docProps/thumbnail.png")) if page == 0 else None
        s = slides[page]
        xml = z.read(s).decode("utf-8", errors="replace")
        rels = {}
        rp = s.replace("slides/", "slides/_rels/") + ".rels"
        if rp in names:
            for m in re.finditer(r'<Relationship [^>]*?Id="([^"]+)"[^>]*?Target="([^"]+)"',
                                 z.read(rp).decode("utf-8", errors="replace")):
                rels[m.group(1)] = m.group(2)
        paras = ["".join(_xml_text(p, "a:t")) for p in re.findall(r"<a:p>.*?</a:p>", xml, re.S)]
        out = [f"<p style='margin:0 0 3px 0'>{_esc(p)}</p>" for p in paras if p.strip()][:60]
        images = {}
        key = hashlib.md5(f"{path}|{mtime}|{page}".encode()).hexdigest()[:10]
        for rid in re.findall(r'<a:blip [^>]*?r:embed="([^"]+)"', xml)[:12]:
            t = rels.get(rid, "")
            t = ("ppt/" + t[3:]) if t.startswith("../") else t.lstrip("/")
            if t not in names:
                continue
            q = QImage.fromData(z.read(t))
            if q.isNull():
                continue
            if q.width() > 1400:
                q = q.scaledToWidth(1400, Qt.SmoothTransformation)
            name = f"pptx-img://{key}/{len(images)}"
            images[name] = q
            w = min(_PANEL_PX, q.width())
            out.append(f"<p style='margin:4px 0'><img src='{name}' width='{w}' height='{max(4, round(q.height() * w / q.width()))}'></p>")
    head = f"<p style='margin:0 0 6px 0'><b>{_esc(T('슬라이드 {n}', n=page + 1))}</b></p>"
    return Preview(img, head + "".join(out), len(slides), page, images)


def _col_index(ref: str) -> int:
    c = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        c = c * 26 + ord(ch) - 64
    return c - 1


def _xlsx(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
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
        page = max(0, min(page, len(sheets) - 1))
        if page:
            img = None
        with z.open(sheets[page]) as fh:                # 앞 30줄만 쓰므로 큰 시트도 앞부분만 읽는다
            xml = fh.read(3_000_000).decode("utf-8", errors="replace")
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
    return _grid_preview(img, grid, sheet_names[page] if page < len(sheet_names) else "", len(sheets), page)


def _grid_preview(img, grid: dict, title: str, n: int, page: int) -> Preview:
    if not grid:
        return Preview(img, f"<p>{_esc(T('빈 시트입니다.'))}</p>", n, page)
    used_r = sorted({r for r, _ in grid})          # 빈 줄 · 빈 열(병합 칸 자리)은 빼고 보여 준다
    used_c = sorted({c for _, c in grid})
    rows = []
    for r in used_r:
        cells = "".join(f"<td style='white-space:nowrap'>{_esc(grid.get((r, c), ''))}</td>" for c in used_c)
        rows.append(f"<tr>{cells}</tr>")
    title = f"<p style='margin:0 0 4px 0'><b>{_esc(title)}</b></p>"
    return Preview(img, title + "<table border='1' cellspacing='0' cellpadding='3' style='border-color:#777777'>"
                   + "".join(rows) + "</table>", n, page)


def _xls(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
    """예전 엑셀 .xls (Excel 97-2003): xlrd 로 시트 앞 30줄 · 10열."""
    import xlrd
    book = xlrd.open_workbook(path, on_demand=True)
    try:
        n = book.nsheets
        if not n:
            return Preview(None, "")
        page = max(0, min(page, n - 1))
        sh = book.sheet_by_index(page)
        grid: dict[tuple[int, int], str] = {}
        for r in range(min(sh.nrows, 30)):
            for c in range(min(sh.ncols, 10)):
                cell = sh.cell(r, c)
                v = cell.value
                if cell.ctype == xlrd.XL_CELL_NUMBER:
                    v = f"{int(v):,}" if float(v).is_integer() else f"{v:,.4f}".rstrip("0").rstrip(".")
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        v = xlrd.xldate.xldate_as_datetime(v, book.datemode).strftime("%Y-%m-%d")
                    except Exception:
                        v = str(v)
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
                    v = ""
                v = str(v).strip()
                if v:
                    grid[(r, c)] = v
        return _grid_preview(None, grid, sh.name, n, page)
    finally:
        book.release_resources()


def _hwpx(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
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


def _hwp(path: str, page: int = 0, mtime: float = 0.0) -> Preview:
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


def preview(path: str, ext: str, mtime: float = 0.0, page: int = 0) -> Preview | None:
    """미리보기를 만든다 (page: 보여 줄 쪽 · 슬라이드 · 시트, 0부터). 못 만들면 None."""
    key = (path, mtime, page)
    if key in _cache:
        return _cache[key]
    fn = {".pdf": _pdf, ".docx": _docx, ".pptx": _pptx, ".xlsx": _xlsx, ".xlsm": _xlsx, ".xls": _xls,
          ".hwpx": _hwpx, ".hwp": _hwp}.get(ext)
    if fn is None:
        return None
    try:
        pv = fn(path, page, mtime)
    except Exception:
        pv = None
        if ext == ".docx":                  # 새 방식이 못 읽으면 글만이라도
            try:
                pv = _docx_simple(path)
            except Exception:
                pv = None
    if pv is not None and pv.image is None and not pv.html:
        pv = None
    if len(_cache) > 40:
        _cache.clear()
    _cache[key] = pv
    return pv


# 라이브러리 카드 그림 ------------------------------------------------------------------------
# 워드 · 피피티 · 엑셀 · 한글은 미리보기가 글(HTML)이라 카드에 그림이 없었다. 첫 쪽(슬라이드 · 시트)을
# 흰 종이에 그려 PDF 카드처럼 보이게 한다. 파일 안에 미리보기 그림이 있으면 그것이 먼저.
_PAGE = {".docx": (560, 792), ".hwpx": (560, 792), ".hwp": (560, 792),          # 세로 A4
         ".pptx": (640, 360),                                                     # 16:9 슬라이드
         ".xlsx": (560, 360), ".xlsm": (560, 360), ".xls": (560, 360)}                                # 시트 왼쪽 위
_card_cache: dict[tuple, QImage | None] = {}


def render_html(h: str, images: dict | None, w: int, ht: int, pad: int = 26, px: int = 13) -> QImage | None:
    """HTML 한 쪽을 흰 종이(w × ht) 위에 그린다. 넘치는 부분은 잘린다."""
    from PySide6.QtCore import QRectF, QUrl
    from PySide6.QtGui import QColor, QFont, QPainter, QTextDocument
    doc = QTextDocument()
    f = QFont("Malgun Gothic")
    f.setPixelSize(px)
    doc.setDefaultFont(f)
    doc.setDocumentMargin(0)
    for name, img in (images or {}).items():
        doc.addResource(QTextDocument.ImageResource, QUrl(name), img)
    doc.setDefaultStyleSheet("body{color:#1f1f1f} td{color:#1f1f1f}")
    doc.setHtml(h)
    doc.setTextWidth(w - pad * 2)
    if doc.isEmpty():
        return None
    dpr = 2
    img = QImage(w * dpr, ht * dpr, QImage.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.scale(dpr, dpr)
    p.translate(pad, pad)
    from PySide6.QtGui import QAbstractTextDocumentLayout, QPalette
    ctx = QAbstractTextDocumentLayout.PaintContext()     # 어두운 테마여도 종이 위 글자는 검게
    ctx.palette.setColor(QPalette.Text, QColor("#1f1f1f"))
    ctx.clip = QRectF(0, 0, w - pad * 2, ht - pad * 2)
    p.setClipRect(ctx.clip)
    doc.documentLayout().draw(p, ctx)
    p.end()
    return img


def card_image(path: str, ext: str, mtime: float = 0.0) -> QImage | None:
    """라이브러리 카드에 쓸 첫 쪽 그림. PDF · 파일 안 미리보기 그림은 그대로, 글뿐인 문서는 종이에 그려서."""
    key = (path, mtime)
    if key in _card_cache:
        return _card_cache[key]
    img = None
    try:
        if ext != ".pdf" and os.path.getsize(path) > 30_000_000:   # 아주 큰 오피스 파일은 카드 그림을 만들지 않는다 (창이 멈추지 않게)
            pv = None
        else:
            pv = preview(path, ext, mtime)
        if pv is not None:
            if pv.image is not None and not pv.image.isNull():
                img = pv.image
            elif pv.html and ext in _PAGE:
                w, ht = _PAGE[ext]
                h, px = pv.html, 13
                if ext == ".pptx":                      # 슬라이드처럼: '슬라이드 1' 머리는 빼고 첫 줄을 제목으로 크게
                    h = re.sub(r"^<p style='margin:0 0 6px 0'><b>.*?</b></p>", "", h, count=1)
                    h = h.replace("<p style='margin:0 0 3px 0'>",
                                  "<p style='margin:0 0 18px 0;font-size:34px;font-weight:bold'>", 1)
                    px = 21
                img = render_html(h, pv.images, w, ht, pad=36 if ext == ".pptx" else 26, px=px)
    except Exception:
        img = None
    if len(_card_cache) > 300:
        _card_cache.clear()
    _card_cache[key] = img
    return img
