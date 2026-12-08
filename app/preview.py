"""도면 파일 미리보기 이미지 (PDF 첫 페이지, DWG 내장 썸네일, 그림 파일)."""
from __future__ import annotations

import io
import struct

from PIL import Image

DWG_SENTINEL = bytes.fromhex("1F256D07D43628289D57CA3F9D44102B")


def _png(img: Image.Image, max_px: int) -> bytes:
    img = img.convert("RGB") if img.mode not in ("RGB", "RGBA") else img
    img.thumbnail((max_px, max_px))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def pdf_preview(data: bytes, max_px: int = 520) -> bytes | None:
    try:
        import pypdfium2 as pdfium
    except Exception:
        return None
    try:
        pdf = pdfium.PdfDocument(data)
        page = pdf[0]
        w, h = page.get_size()
        scale = max_px / max(w, h, 1)
        img = page.render(scale=scale).to_pil()
        page.close()
        pdf.close()
        return _png(img, max_px)
    except Exception:
        return None


def dwg_preview(data: bytes, max_px: int = 520) -> bytes | None:
    """AutoCAD DWG(R13 이후) 파일 안에 저장된 미리보기 그림을 꺼낸다."""
    try:
        if not data.startswith(b"AC10"):
            return None
        off = struct.unpack_from("<I", data, 0x0D)[0]
        if data[off:off + 16] != DWG_SENTINEL:
            idx = data.find(DWG_SENTINEL)
            if idx < 0:
                return None
            off = idx
        p = off + 16 + 4  # sentinel + overall size
        count = data[p]
        p += 1
        best = None
        for _ in range(count):
            code = data[p]
            start, size = struct.unpack_from("<II", data, p + 1)
            p += 9
            if code == 6:  # PNG
                best = ("png", data[start:start + size])
            elif code == 2 and best is None:  # BMP (DIB)
                best = ("bmp", data[start:start + size])
        if best is None:
            return None
        kind, blob = best
        if kind == "png":
            return _png(Image.open(io.BytesIO(blob)), max_px)
        # DIB 앞에 BMP 파일 머리말을 붙인다
        hdr_size = struct.unpack_from("<I", blob, 0)[0]
        bitcount = struct.unpack_from("<H", blob, 14)[0]
        clr_used = struct.unpack_from("<I", blob, 32)[0] if hdr_size >= 36 else 0
        palette = (clr_used or (1 << bitcount)) * 4 if bitcount <= 8 else 0
        bmp = b"BM" + struct.pack("<IHHI", 14 + len(blob), 0, 0, 14 + hdr_size + palette) + blob
        img = Image.open(io.BytesIO(bmp))
        img.load()
        return _png(img, max_px)
    except Exception:
        return None


def image_preview(data: bytes, max_px: int = 520) -> bytes | None:
    try:
        return _png(Image.open(io.BytesIO(data)), max_px)
    except Exception:
        return None


def make_preview(ext: str, data: bytes, max_px: int = 520) -> bytes | None:
    ext = (ext or "").lower()
    if ext == "pdf":
        return pdf_preview(data, max_px)
    if ext == "dwg":
        return dwg_preview(data, max_px)
    if ext in ("png", "jpg", "jpeg", "bmp", "gif"):
        return image_preview(data, max_px)
    return None
