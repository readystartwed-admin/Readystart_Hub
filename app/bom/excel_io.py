"""BOM 엑셀 가져오기/내보내기.

가져오기 규칙 (BOM_TEST_1207.xlsx 양식 기준)
- 'PART NAME' 글자가 있는 행을 헤더 행으로, 그 바로 위 행을 그룹 헤더로 본다.
- 'STEP' 칸(병합 C:G)에 숫자가 들어있는 행은 조립(ASS'Y) 행. 숫자 n → 트리 레벨 n-1.
- STEP 값이 없는 행은 직전 조립 행의 하위 부품(레벨 +1). 첫 조립 행 이전 행은 레벨 0(완제품).
- 'Total' 행에서 읽기를 멈춘다.
- 시트 안의 그림은 고정된 행에 맞춰 품목에 붙인다(IMAGE 열 → 이미지, 그 외 열 → 도면/참고).
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import openpyxl
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from .store import BomItem, compute_levels, convert, has_children, to_number

# 헤더 글자 → DB 키
HEADER_MAP = {
    "no.": "item_no", "no": "item_no", "step": "__step__", "type": "item_type", "code": "code",
    "part name": "part_name", "image": "__image__", "drawing": "__drawing__", "material": "material",
    "size(mm)": "size", "size": "size", "finish": "finish", "etc.": "etc", "etc": "etc",
    "category": "category", "tool": "tool", "mold code": "mold_code", "견적가": "quote_price", "cost": "quote_price",
    "qty": "qty", "q'ty": "qty", "vendor": "vendor", "others": "others", "note": "others",
    "surface": "surface", "volume": "volume",
    "density": "density", "weight": "weight", "total weight": "__total_weight__", "ccy": "currency",
    "unit": "unit_price", "set": "__set__", "set (krw)": "__set_krw__",
}
GROUP_OVERRIDES = {  # (그룹, 머리글) 이 겹치는 경우
    ("mold", "ccy"): "mold_ccy", ("mold", "cost"): "quote_price", ("mold", "견적가"): "quote_price",
    ("mold", "code"): "mold_code",
    ("price", "ccy"): "currency", ("price", "unit ccy"): "currency", ("price", "set ccy"): "set_ccy",
}


def normalize_category(v: str) -> str:
    t = (v or "").strip()
    u = t.upper()
    if t == "회로물" or u.startswith("ELEC"):
        return "ELEC (회로물)"
    if t == "기구물" or u.startswith("MECH"):
        return "MECH (기구물)"
    return t


def normalize_tool(v: str) -> str:
    t = (v or "").strip()
    if t.upper().replace(" ", "").replace("-", "") == "DIECASTING":
        return "DIE-CASTING"
    return t


def _norm(v) -> str:
    if v is None:
        return ""
    s = str(v).strip().split("\n")[0].strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def _cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v)
    # 엑셀에서 텍스트 강제용 ' 문자 제거 (줄 시작)
    s = "\n".join(line[1:] if line.startswith("'") else line for line in s.split("\n"))
    return s.strip()


def _merged_value(ws, row, col):
    for rng in ws.merged_cells.ranges:
        if rng.min_row <= row <= rng.max_row and rng.min_col <= col <= rng.max_col:
            return ws.cell(rng.min_row, rng.min_col).value
    return ws.cell(row, col).value


def _merged_span(ws, row, col) -> int:
    for rng in ws.merged_cells.ranges:
        if rng.min_row <= row <= rng.max_row and rng.min_col <= col <= rng.max_col:
            return rng.max_col - rng.min_col + 1
    return 1


def import_bom(path: str | Path, sheet_name: str | None = None):
    """엑셀 → (title, header dict, rates list, items list)"""
    wb = openpyxl.load_workbook(path)  # 수식은 문자열 그대로('=18*16') 가져와 앱에서 계산
    ws = wb[sheet_name] if sheet_name else wb.worksheets[0]

    # 1) 헤더 행 찾기
    hdr_row = None
    for r in range(1, min(ws.max_row, 40) + 1):
        for c in range(1, ws.max_column + 1):
            if _norm(ws.cell(r, c).value) == "part name":
                hdr_row = r
                for rng in ws.merged_cells.ranges:  # 두 줄 병합 머리글이면 아래 줄을 기준으로
                    if rng.min_row == r and rng.min_col <= c <= rng.max_col:
                        hdr_row = rng.max_row
                break
        if hdr_row:
            break
    if not hdr_row:
        raise ValueError("'PART NAME' 헤더를 찾지 못했습니다. BOM 양식이 맞는지 확인해 주세요.")

    colmap: dict[int, str] = {}
    step_cols: list[int] = []
    for c in range(1, ws.max_column + 1):
        sub = _norm(ws.cell(hdr_row, c).value)
        group = _norm(_merged_value(ws, hdr_row - 1, c))
        label = sub or group
        key = None
        if group.startswith("mold"):
            key = GROUP_OVERRIDES.get(("mold", label))
        elif group == "price":
            key = GROUP_OVERRIDES.get(("price", label))
        elif group in ("ccy", "total weight"):
            continue  # 계산 열
        if key is None:
            key = HEADER_MAP.get(label)
        if key is None:
            for k, v in HEADER_MAP.items():
                if label.startswith(k + " ") or label.startswith(k + "("):
                    key = v
                    break
        if key == "__step__":
            span = _merged_span(ws, hdr_row, c)
            step_cols = list(range(c, c + span))
        elif key and key not in colmap.values():
            colmap[c] = key
    image_col = next((c for c, k in colmap.items() if k == "__image__"), None)
    drawing_col = next((c for c, k in colmap.items() if k == "__drawing__"), None)

    # 2) 상단 정보 (Key : Value)
    header = {"project_name": "", "model": "", "sec_code": "", "bom_date": ""}
    keymap = {"project name": "project_name", "model": "model", "sec code": "sec_code", "date": "bom_date", "customer code": "sec_code",
              "code": "sec_code"}
    rates = []
    for r in range(1, hdr_row - 1):
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if isinstance(v, str) and ":" in v:
                k, _, val = v.partition(":")
                k2 = keymap.get(_norm(k))
                if k2 and not header[k2]:
                    header[k2] = val.strip()
            m_ccy = re.match(r"^\s*([A-Za-z]{3})\s*1\s*=\s*$", v) if isinstance(v, str) else None
            if m_ccy and to_number(ws.cell(r, c + 1).value):
                rates.append((m_ccy.group(1).upper(), to_number(ws.cell(r, c + 1).value), ""))
                continue
            if isinstance(v, str) and re.match(r"^\s*\$\s*1\s*=", v):
                num = to_number(ws.cell(r, c + 1).value)
                if num:
                    rates.append(("USD", num, "엑셀 $1= 값"))
                    nxt = to_number(ws.cell(r + 1, c + 1).value)
                    if nxt and not ws.cell(r + 1, c).value:
                        rates.append(("기타", nxt, f"엑셀 {get_column_letter(c + 1)}{r + 1} 값 (용도 확인 필요)"))

    # 3) 품목 행
    items: list[BomItem] = []
    row_to_item: dict[int, BomItem] = {}
    current_assy_level: int | None = None
    for r in range(hdr_row + 1, ws.max_row + 1):
        first = _norm(ws.cell(r, 2).value) if ws.max_column >= 2 else ""
        if first == "total" or any(_norm(ws.cell(r, c).value) == "total" for c in range(1, 4)):
            break
        vals = {}
        for c, key in colmap.items():
            if key.startswith("__"):
                continue
            vals[key] = _cell_text(ws.cell(r, c).value)
        step = None
        if len(step_cols) == 1:
            sv = to_number(ws.cell(r, step_cols[0]).value)
            step = int(sv) if sv is not None else None
        else:
            for i, sc in enumerate(step_cols):
                if ws.cell(r, sc).value not in (None, ""):
                    step = i + 1
                    break
        vals["step"] = "" if step is None else str(step)
        if "category" in vals:
            vals["category"] = normalize_category(vals["category"])
        if "tool" in vals:
            vals["tool"] = normalize_tool(vals["tool"])
        if vals.get("item_type") in ("신규", "공용"):
            vals["item_type"] = "NEW" if vals["item_type"] == "신규" else "COMMON"
        if not any(v for k, v in vals.items() if k != "step") and step is None:
            continue  # 빈 행
        it = BomItem(level=0, values=vals)
        items.append(it)
        row_to_item[r] = it

    compute_levels(items)

    # 4) 그림
    for im in getattr(ws, "_images", []):
        try:
            anchor = im.anchor._from
            r, c = anchor.row + 1, anchor.col + 1
        except AttributeError:
            continue
        it = row_to_item.get(r)
        if it is None:
            # 병합 셀 등으로 앵커가 한 칸 어긋난 경우 가까운 위쪽 행
            cand = [rr for rr in row_to_item if rr <= r]
            if not cand:
                continue
            it = row_to_item[max(cand)]
        try:
            data = im._data()
        except Exception:
            continue
        kind = "drawing" if (drawing_col is not None and c == drawing_col) or \
            (image_col is not None and c != image_col) else "image"
        it.images.append((kind, _to_png(data)))

    # Project Name 과 Model 은 하나(Model)로 통합
    pn, md = header.pop("project_name", ""), header.get("model", "")
    if pn and not md:
        header["model"] = pn
    elif pn and pn.lower() not in md.lower():
        header["model"] = f"{pn} {md}"
    title = Path(path).stem
    return title, header, rates, items


def _to_png(data: bytes) -> bytes:
    if data[:4] == b"\x89PNG":
        return data
    try:
        from PIL import Image
        buf = io.BytesIO()
        Image.open(io.BytesIO(data)).save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return data


# ---------------------------------------------------------------- 내보내기
THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)

# (그룹 또는 None, 머리글, 키, 너비)
_PI = "PRODUCT INFORMATION"
EXPORT_LAYOUT = [
    (_PI, "No.", "item_no", 5), (_PI, "STEP", "step", 6), (_PI, "TYPE", "item_type", 14), (_PI, "CODE", "code", 18),
    (_PI, "PART NAME", "part_name", 34), (_PI, "IMAGE", "__image", 16), (_PI, "DRAWING", "__drawing", 16),
    (_PI, "MATERIAL", "material", 26), (_PI, "SIZE\n(mm)", "size", 30), (_PI, "FINISH", "finish", 30),
    (_PI, "Etc.", "etc", 30),
    (None, "CATEGORY", "category", 15), (None, "Q'ty", "qty", 8), (None, "VENDOR", "vendor", 20),
    (None, "NOTE", "others", 36),
    ("MOLD MANUFACTURING", "TOOL", "tool", 14), ("MOLD MANUFACTURING", "MOLD CODE", "mold_code", 14),
    ("MOLD MANUFACTURING", "CCY", "mold_ccy", 7), ("MOLD MANUFACTURING", "COST", "quote_price", 12),
    ("PRICE", "Unit CCY", "currency", 7), ("PRICE", "Unit", "unit_price", 10),
    ("PRICE", "Set CCY", "set_ccy", 7), ("PRICE", "Set", "__set", 12),
    ("PHYSICAL PROPERTIES", "Surface\n(mm²)", "surface", 13), ("PHYSICAL PROPERTIES", "Volume\n(mm³)", "volume", 13),
    ("PHYSICAL PROPERTIES", "Density\n(g/cm³)", "density", 10), ("PHYSICAL PROPERTIES", "Weight\n(g)", "weight", 10),
    ("TOTAL WEIGHT", "(g)", "__total_weight", 13),
]
NUMERIC_KEYS = {"quote_price", "qty", "surface", "volume", "density", "weight", "unit_price", "step"}


# 화면 열 키 → 내보내기 열 키 (숨긴 열은 엑셀에서도 빠진다)
SCREEN_TO_EXPORT = {"image": ["__image"], "drawing": ["__drawing"], "quote_price": ["mold_ccy", "quote_price"],
                    "unit_price": ["currency", "unit_price"], "set_price": ["set_ccy", "__set"],
                    "total_weight": ["__total_weight"]}


def export_keys_excluded(hidden_screen_keys) -> set[str]:
    out = set()
    for k in hidden_screen_keys:
        out.update(SCREEN_TO_EXPORT.get(k, [k]))
    return out


def _num_fmt(v, suffix="", prefix="") -> str:
    """정수면 소수점 없이 (1,000 / 1,000. 처럼 점이 남지 않게)"""
    pre = f'"{prefix} "' if prefix else ""
    suf = f'"{suffix}"' if suffix else ""
    if v is None or float(v).is_integer():
        return f"{pre}#,##0{suf}"
    return f"{pre}#,##0.0##{suf}"


def file_icon_png(filename: str, w=60, h=48) -> bytes:
    """엑셀 개체 아이콘: 확장자 색 배지 + 파일 이름"""
    from PIL import Image, ImageDraw, ImageFont
    ext = filename.rsplit(".", 1)[-1].upper() if "." in filename else "FILE"
    color = {"PDF": "#D93025", "DWG": "#1A73E8", "DXF": "#0B8043"}.get(ext, "#5F6368")
    s = 3   # 고해상도로 그린 뒤 줄임
    im = Image.new("RGBA", (w * s, h * s), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)

    def font(px, bold=False):
        for name in (["malgunbd.ttf", "malgun.ttf"] if bold else ["malgun.ttf"]) + \
                ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "arial.ttf"]:
            try:
                return ImageFont.truetype(name, px)
            except OSError:
                continue
        return ImageFont.load_default()
    d.rounded_rectangle([w * s * 0.2, 2 * s, w * s * 0.8, h * s * 0.62], radius=4 * s, fill=color)
    f1 = font(11 * s, True)
    d.text((w * s / 2, h * s * 0.33), ext[:4], fill="white", font=f1, anchor="mm")
    f2 = font(8 * s)
    name = filename
    while d.textlength(name, font=f2) > w * s - 4 * s and len(name) > 4:
        name = name[:-5] + "…" if not name.endswith("…") else name[:-2] + "…"
    d.text((w * s / 2, h * s * 0.82), name, fill="#202124", font=f2, anchor="mm")
    im = im.resize((w * 2, h * 2), Image.LANCZOS)   # 2배 해상도 (선명하게)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def _disp_len(text: str) -> int:
    """엑셀 폭 기준 글자 수 (한글 등 넓은 글자 = 2)"""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


WRAP_CHARS = 20          # 20자가 넘으면 줄바꿈


def _auto_widths(layout, items) -> dict[str, float]:
    """열 폭을 내용에 맞춰 (최대 약 20자, 넘으면 줄바꿈)"""
    out = {}
    for g, h, key, w in layout:
        if key in ("__image", "__drawing"):
            out[key] = w
            continue
        need = max(_disp_len(x) for x in h.split("\n")) + 2
        for it in items:
            raw = it.get(key) if not key.startswith("__") else ""
            n = to_number(raw) if key in NUMERIC_KEYS and raw and not raw.startswith("=") else None
            txt = f"{n:,.3f}".rstrip("0").rstrip(".") if n is not None else raw
            for line in txt.split("\n"):
                need = max(need, _disp_len(line) + 2)
        mn = 14 if key == "code" else 6
        out[key] = max(mn, min(need, WRAP_CHARS + 2))
    return out


def _row_lines(it, widths) -> int:
    lines = 1
    for key, w in widths.items():
        if key.startswith("__"):
            continue
        txt = it.get(key)
        if not txt:
            continue
        per = max(int(w) - 1, 1)
        lines = max(lines, sum(max(1, -(-_disp_len(line) // per)) for line in txt.split("\n")))
    return lines


def _px_w(chars: float) -> int:
    return int(chars * 7 + 5)


def _place(ws, xi, col: int, row: int, cell_w: int, cell_h: int, max_w: int, max_h: int):
    """그림을 칸 가운데에 (비율 유지)"""
    from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, AnchorMarker
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    ratio = min(max_w / max(xi.width, 1), max_h / max(xi.height, 1))
    w, h = int(xi.width * ratio), int(xi.height * ratio)
    x, y = max((cell_w - w) // 2, 0), max((cell_h - h) // 2, 0)
    xi.width, xi.height = w, h
    mk = AnchorMarker(col=col - 1, colOff=x * 9525, row=row - 1, rowOff=y * 9525)
    xi.anchor = OneCellAnchor(_from=mk, ext=XDRPositiveSize2D(w * 9525, h * 9525))
    ws.add_image(xi)


def export_bom(path: str | Path, bom, rates, items: list[BomItem], images: dict[int, list],
               files: dict[int, list] | None = None, exclude: set[str] | None = None,
               total_ccy: str = "KRW", rate_ym: str = ""):
    """images: item_id -> [(kind, bytes)]
    files : item_id -> [(filename, bytes)]  → DRAWING 칸에 개체(더블클릭하면 열림)로 삽입
    exclude: 내보내지 않을 열 키 (EXPORT_LAYOUT 의 키)"""
    from .. import ole
    files = files or {}
    exclude = set(exclude or ()) - {"part_name"}
    layout = [e for e in EXPORT_LAYOUT if e[2] not in exclude]
    rate_map = {"KRW": 1.0}
    rate_map.update({r["currency"].upper(): r["krw_per_unit"] for r in rates})
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ((bom["bom_date"] or "BOM").replace(".", "").replace("-", "")[:31]) or "BOM"
    ws.column_dimensions["A"].width = 2
    c0 = 2
    ncol = len(layout)
    last_col = c0 + ncol - 1
    key_col = {key: c0 + i for i, (_, _, key, _) in enumerate(layout)}

    # 위쪽 정보 (Model / Customer Code / Date) - 색 없음
    for i, (label, val) in enumerate([("Model", bom["model"]), ("Customer Code", bom["sec_code"]),
                                      ("Date", bom["bom_date"])]):
        cell = ws.cell(2 + i, c0, f"{label} : {val or ''}")
        cell.font = Font(bold=True, size=11)
    # 환율 (PRICE 위쪽): USD 1 = | KRW 1,340.6
    rc = key_col.get("currency", key_col.get("unit_price", last_col - 1))
    rate_rows = [r for r in rates if r["currency"].upper() != "KRW"]
    for i, r in enumerate(rate_rows):
        ws.cell(2 + i, rc, f"{r['currency']} 1 =")
        v = ws.cell(2 + i, rc + 1, r["krw_per_unit"])
        v.number_format = _num_fmt(r["krw_per_unit"], prefix="KRW")
        v.alignment = Alignment(horizontal="left")
    if len(rate_ym) == 6:
        ws.cell(2 + len(rate_rows), rc, f"{rate_ym[:4]}년 {int(rate_ym[4:])}월 (하나은행 월 평균 기준 적용)")

    gr = 2 + max(3, len(rate_rows) + (1 if rate_ym else 0))   # 정보 3줄 바로 아래부터 표
    hr = gr + 1
    i = 0
    while i < ncol:
        g = layout[i][0]
        c = c0 + i
        if g is None:
            ws.cell(gr, c, layout[i][1])
            ws.merge_cells(start_row=gr, start_column=c, end_row=hr, end_column=c)
            i += 1
            continue
        j = i
        while j + 1 < ncol and layout[j + 1][0] == g:
            j += 1
        ws.cell(gr, c, g)
        if j > i:
            ws.merge_cells(start_row=gr, start_column=c, end_row=gr, end_column=c0 + j)
        for k in range(i, j + 1):
            ws.cell(hr, c0 + k, layout[k][1])
        i = j + 1
    n_files_max = max((len(v) for v in files.values()), default=0)
    auto_w = _auto_widths(layout, items)
    for i, (g, h, key, w) in enumerate(layout):
        c = c0 + i
        w = auto_w.get(key, w)
        if key == "__drawing" and n_files_max > 1:
            w = max(w, min(8 * n_files_max + 2, 40))
        ws.column_dimensions[get_column_letter(c)].width = w
        for r in (gr, hr):
            cell = ws.cell(r, c)
            cell.font = Font(bold=True)
            cell.alignment = CENTER
            cell.border = BORDER
    ws.row_dimensions[gr].height = 24
    ws.row_dimensions[hr].height = 34
    ws.freeze_panes = ws.cell(hr + 1, key_col.get("__image", key_col["part_name"]))

    r = hr + 1
    first_row = r
    ole_objects = []
    set_ccys = set()
    set_total_conv = 0.0
    weight_total = 0.0
    for it in items:
        uccy = (it.get("currency") or "").upper()
        sccy = (it.get("set_ccy") or "").upper() or uccy
        set_val = convert(it.set_price(), uccy or "KRW", sccy or "KRW", rate_map)
        if it.set_price() is not None:
            set_ccys.add(sccy or "KRW")
            v = convert(it.set_price(), uccy or "KRW", total_ccy, rate_map)
            set_total_conv += v or 0
        tw = it.total_weight()
        weight_total += tw or 0
        for key, c in key_col.items():
            cell = ws.cell(r, c)
            cell.border = BORDER
            cell.alignment = CENTER
            if key == "__image":
                continue
            if key == "__drawing":
                if not files.get(it.id):
                    continue
                if not isinstance(files[it.id][0], (tuple, list)):   # 이름만 받은 경우
                    cell.value = "\n".join(files[it.id])
                continue
            if key == "__total_weight":
                if "weight" in key_col and "qty" in key_col and to_number(it.values.get("weight")) is not None \
                        and it.qty_num() is not None:
                    cell.value = f"={get_column_letter(key_col['weight'])}{r}*{get_column_letter(key_col['qty'])}{r}"
                else:
                    cell.value = tw
                cell.number_format = _num_fmt(tw)
                continue
            if key == "__set":
                if it.set_price() is None:
                    continue
                if sccy != uccy or "unit_price" not in key_col or "qty" not in key_col:
                    cell.value = set_val
                else:
                    cell.value = f"={get_column_letter(key_col['unit_price'])}{r}*{get_column_letter(key_col['qty'])}{r}"
                cell.number_format = _num_fmt(set_val)
                continue
            raw = it.get(key)
            if key in NUMERIC_KEYS:
                if raw.startswith("="):
                    cell.value = raw
                    cell.number_format = "#,##0.###" if key not in ("qty", "step") else "General"
                else:
                    num = to_number(raw) if re.fullmatch(r"[\d,.\s-]+", raw or "x") else None
                    cell.value = num if num is not None else (raw or None)
                    if num is not None and key not in ("step",):
                        cell.number_format = _num_fmt(num)
            else:
                cell.value = raw or None
        if it.get("step"):
            ws.cell(r, key_col["part_name"]).font = Font(bold=True)
        imgs = images.get(it.id, [])
        has_media = bool(imgs) or bool(files.get(it.id))
        # 행 높이: 줄 수에 맞춰 (사진/도면이 있으면 최소 100px)
        text_px = _row_lines(it, {k: ws.column_dimensions[get_column_letter(c)].width for k, c in key_col.items()}) \
            * 20 + 12
        row_h_px = max(100 if has_media else 40, text_px)
        ws.row_dimensions[r].height = row_h_px * 0.75
        for kind, data in imgs:
            target = key_col.get("__image" if kind == "image" else "__drawing")
            if target is None:
                continue
            try:
                xi = XLImage(io.BytesIO(data))
                cw = _px_w(ws.column_dimensions[get_column_letter(target)].width)
                _place(ws, xi, target, r, cw, row_h_px, cw - 8, row_h_px - 8)
            except Exception:
                pass
        dc = key_col.get("__drawing")
        fl = [f for f in files.get(it.id, []) if isinstance(f, (tuple, list))]
        if dc and fl:
            cw = _px_w(ws.column_dimensions[get_column_letter(dc)].width)
            n = len(fl)
            iw = min(60, (cw - 6) // n - 4)
            ih = int(iw * 0.8)
            x = max((cw - (n * iw + (n - 1) * 4)) // 2, 2)
            for name, data in fl:
                ole_objects.append(dict(col=dc - 1, row=r - 1, x=x, y=max((row_h_px - ih) // 2, 2), w=iw, h=ih,
                                        filename=name, data=data, icon_png=file_icon_png(name)))
                x += iw + 4
        r += 1
    last_row = r - 1

    # Total 행 (색 없음, 합계 앞에 통화 / 무게 뒤에 g)
    end_merge = max(c for k, c in key_col.items() if c <= key_col.get("vendor", key_col["part_name"]))
    ws.cell(r, c0, "Total")
    if end_merge > c0:
        ws.merge_cells(start_row=r, start_column=c0, end_row=r, end_column=end_merge)
    for c in range(c0, last_col + 1):
        cell = ws.cell(r, c)
        cell.font = Font(bold=True)
        cell.border = BORDER
        cell.alignment = CENTER
    ws.row_dimensions[r].height = 24
    if last_row >= first_row:
        if "__total_weight" in key_col:
            col = get_column_letter(key_col["__total_weight"])
            cell = ws.cell(r, key_col["__total_weight"], f"=SUM({col}{first_row}:{col}{last_row})")
            cell.number_format = _num_fmt(weight_total, suffix="g")
        if "__set" in key_col and set_ccys:
            col = get_column_letter(key_col["__set"])
            if len(set_ccys) == 1:
                ccy = next(iter(set_ccys))
                total = sum((convert(it.set_price(), (it.get("currency") or "KRW").upper(), ccy, rate_map) or 0)
                            for it in items if it.set_price() is not None)
                cell = ws.cell(r, key_col["__set"], f"=SUM({col}{first_row}:{col}{last_row})")
            else:   # 통화가 섞여 있으면 화면의 환산 통화로 합계
                ccy, total = total_ccy, set_total_conv
                cell = ws.cell(r, key_col["__set"], round(total, 4))
            cell.number_format = _num_fmt(total, prefix=ccy)
    ws.sheet_view.zoomScale = 85
    ws.page_setup.orientation = "landscape"        # 인쇄: 가로, 폭 1페이지
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    if ole_objects:
        ole.embed_into_xlsx(path, ole_objects)
