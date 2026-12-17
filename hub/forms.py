"""대시보드 '스킬' 구역: 정식 업무 양식(회의록 · 보고서 · 지시서 등)을 불러와 새 문서를 만든다.

- 기본 양식: 아래 FORMS 표로 엑셀(.xlsx) 양식을 만든다 (A4 세로, 결재란 · 기본 정보 · 본문 칸). 오늘 날짜 · 작성자를 미리 채운다.
- 내 양식: '양식 폴더'(문서\\Readystart 양식)에 넣은 파일(.docx · .hwp · .xlsx · .pptx · .md …)을 복사해 새 문서로 쓴다.
양식을 추가하려면 FORMS 에 한 줄을 넣거나, 회사 양식 파일을 양식 폴더에 넣으면 된다.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil

# 기본 양식 (이름, 설명, 구성). 구성 블록:
#   ("info", [[칸, 칸], [칸] ...])        기본 정보 표 (한 줄에 두 칸, 한 칸이면 줄 전체)
#   ("text", 제목, 줄 수)                  줄 쳐진 글 칸
#   ("table", 제목, [(열, 너비)...], 줄 수, 합계 열 | None)   표 (너비 합 = 10, 'No' 열은 번호를 미리 채움)
#   ("amount", 제목, 줄 수)                금액 표 (품명 · 수량 · 단가 · 금액 = 수량 × 단가, 합계)
#   ("log", 제목, [(열, 너비)...], 줄 수)  일자별 기록 (일자 · 여러 줄 내용 · 장소). 가운데 열이 여러 줄 글,
#                                          글이 길면 행을 나눠 쓰고 일자 · 장소 칸은 세로로 합친다
FORMS = [
    ("회의록", "회의 일시 · 참석자 · 안건 · 결정 사항 · 후속 조치", [
        ("info", [["회의명", "일시"], ["장소", "주관 부서"], ["작성자", "작성일"]]),
        ("table", "참석자", [("성명", 2), ("소속 · 직책", 3), ("성명", 2), ("소속 · 직책", 3)], 3, None),
        ("text", "안건", 3),
        ("text", "논의 내용", 8),
        ("text", "결정 사항", 3),
        ("table", "후속 조치", [("No", 1), ("조치 내용", 5), ("담당자", 2), ("기한", 2)], 5, None),
    ]),
    ("견적 요청서", "품목 · 사양 · 수량 · 희망 납기", [
        ("info", [["요청 번호", "요청일"], ["받는 업체", "업체 담당자"], ["요청자", "연락처"], ["희망 납기", "회신 기한"]]),
        ("table", "요청 품목", [("No", 1), ("품명", 2), ("사양 · 규격", 3), ("수량", 1), ("단위", 1), ("비고", 2)], 10, None),
        ("text", "요청 사항 (납품 · 결제 조건 등)", 4),
        ("text", "첨부 도면 · 자료", 2),
    ]),
    ("출장 보고서", "출장 목적 · 일정 · 결과 · 경비", [
        ("info", [["출장자", "소속"], ["출장지", "기간"], ["목적"], ["동행자", "작성일"]]),
        ("table", "일정 · 방문처", [("일자", 2), ("방문처", 2), ("면담자", 2), ("주요 내용", 4)], 5, None),
        ("text", "출장 결과", 6),
        ("text", "후속 조치", 3),
        ("table", "경비 내역", [("항목", 2), ("내용", 4), ("금액(원)", 2), ("비고", 2)], 5, 2),
    ]),
    ("출장 업무 보고서", "일자별 업무 내용 · 장소를 기록하는 출장 업무 보고", [
        ("info", [["출장 제목"], ["출장자", "소속"], ["출장지", "기간"], ["동행자", "작성일"]]),
        ("log", "일자별 업무", [("일자", 2), ("업무 내용", 6), ("장소", 2)], 3),
        ("text", "종합 의견 · 후속 조치", 4),
    ]),
]
OWN_EXTS = {".docx", ".doc", ".hwp", ".hwpx", ".xlsx", ".xls", ".pptx", ".md", ".txt", ".dotx", ".xltx"}


def forms_dir() -> str:
    home = os.path.expanduser("~")
    for d in (os.path.join(home, "Documents"), os.path.join(home, "문서"), home):
        if os.path.isdir(d):
            return os.path.join(d, "Readystart 양식")
    return os.path.join(home, "Readystart 양식")


def own_forms() -> list[str]:
    d = forms_dir()
    try:
        return sorted(os.path.join(d, n) for n in os.listdir(d)
                      if os.path.splitext(n)[1].lower() in OWN_EXTS and not n.startswith(("~$", ".")))
    except OSError:
        return []


def new_name(form: str, ext: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|]', "_", form)
    return f"{dt.date.today():%Y%m%d}_{safe}{ext}"


def copy_own(src: str, dst: str) -> str:
    shutil.copyfile(src, dst)
    return dst




# 엑셀(.xlsx) 쓰기 ---------------------------------------------------------------
# 설치 파일을 작게 하려고 openpyxl 을 빼고 빌드하므로, .xlsx(zip + XML)를 직접 만든다.
COLS = 10                       # A ~ J
COL_W = 9.6
DATE_KEYS = ("일시", "작성일", "지시일", "요청일", "기안일")
WRITER_KEYS = ("작성자", "기안자", "지시자", "출장자", "요청자")

# 셀 모양 번호 (styles.xml 의 cellXfs 순서)
S_TITLE, S_SUB, S_APR_H, S_APR, S_APR_L, S_LABEL, S_VALUE, S_SEC, S_LINE, S_LINE_END, S_TH, S_TD, S_TDL, \
    S_NUM, S_TOT_L, S_TOT, S_BAR, S_TDTOP = range(1, 19)
LOG_LINES = 24                  # 일자별 기록: 한 행에 넣는 줄 수 (엑셀 행 높이 한도 409pt 안쪽)

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="6">
<font><sz val="10"/><color rgb="FF1F2937"/><name val="{f}"/><family val="2"/></font>
<font><b/><sz val="20"/><color rgb="FF1F3F73"/><name val="{f}"/><family val="2"/></font>
<font><b/><sz val="9.5"/><color rgb="FF374151"/><name val="{f}"/><family val="2"/></font>
<font><b/><sz val="10.5"/><color rgb="FF1F3F73"/><name val="{f}"/><family val="2"/></font>
<font><sz val="8.5"/><color rgb="FF6B7280"/><name val="{f}"/><family val="2"/></font>
<font><b/><sz val="10"/><color rgb="FF1F2937"/><name val="{f}"/><family val="2"/></font>
</fonts>
<fills count="5">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFF2F4F7"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFDCE6F4"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF2B5EA7"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="4">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left style="thin"><color rgb="FF9AA3AF"/></left><right style="thin"><color rgb="FF9AA3AF"/></right><top style="thin"><color rgb="FF9AA3AF"/></top><bottom style="thin"><color rgb="FF9AA3AF"/></bottom><diagonal/></border>
<border><left style="thin"><color rgb="FF9AA3AF"/></left><right style="thin"><color rgb="FF9AA3AF"/></right><top/><bottom style="hair"><color rgb="FFB8BFC9"/></bottom><diagonal/></border>
<border><left style="thin"><color rgb="FF9AA3AF"/></left><right style="thin"><color rgb="FF9AA3AF"/></right><top/><bottom style="thin"><color rgb="FF9AA3AF"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="19">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf>
<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf>
<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"/>
<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1" indent="1"/></xf>
<xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="2" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1" indent="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="3" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1" indent="1"/></xf>
<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1" indent="1"/></xf>
<xf numFmtId="3" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
<xf numFmtId="0" fontId="5" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
<xf numFmtId="3" fontId="5" fillId="2" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
<xf numFmtId="0" fontId="0" fillId="4" borderId="0" xfId="0" applyFill="1"/>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="top" wrapText="1" indent="1"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


GUTTER_W = 2                     # A 열: 빈 여백 열 (너비 2). 양식 내용은 B ~ K 열에 쓴다.


def _col(c: int) -> str:
    """양식 안 열 번호(1 ~ COLS) → 엑셀 열 글자. A 열은 여백이라 1 → B."""
    return "BCDEFGHIJK"[c - 1]


def _esc(v: str) -> str:
    return (str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


class _Sheet:
    def __init__(self):
        self.cells: dict[tuple[int, int], tuple[str, object, int]] = {}   # (행, 열) → (종류, 값, 모양)
        self.merges: list[str] = []
        self.heights: dict[int, float] = {}

    def put(self, r, c, v="", style=0, span=1, rows=1, kind="s"):
        for rr in range(r, r + rows):
            for cc in range(c, c + span):
                self.cells[(rr, cc)] = ("s", "", style)
        self.cells[(r, c)] = (kind, v, style)
        if span > 1 or rows > 1:
            self.merges.append(f"{_col(c)}{r}:{_col(c + span - 1)}{r + rows - 1}")

    def xml(self) -> str:
        last = max(r for r, _ in self.cells)
        rows = []
        for r in range(1, last + 1):
            cs = []
            for c in range(1, COLS + 1):
                if (r, c) not in self.cells:
                    continue
                kind, v, st = self.cells[(r, c)]
                ref = f"{_col(c)}{r}"
                if kind == "f":
                    cs.append(f'<c r="{ref}" s="{st}"><f>{_esc(v)}</f></c>')
                elif kind == "n":
                    cs.append(f'<c r="{ref}" s="{st}"><v>{v}</v></c>')
                elif v == "":
                    cs.append(f'<c r="{ref}" s="{st}"/>')
                else:
                    cs.append(f'<c r="{ref}" s="{st}" t="inlineStr"><is><t xml:space="preserve">{_esc(v)}</t></is></c>')
            h = self.heights.get(r)
            ht = f' ht="{h}" customHeight="1"' if h else ""
            rows.append(f'<row r="{r}"{ht}>{"".join(cs)}</row>')
        cols = f'<col min="1" max="1" width="{GUTTER_W}" customWidth="1"/>' + "".join(
            f'<col min="{i}" max="{i}" width="{COL_W}" customWidth="1"/>' for i in range(2, COLS + 2))
        merges = (f'<mergeCells count="{len(self.merges)}">'
                  + "".join(f'<mergeCell ref="{m}"/>' for m in self.merges) + "</mergeCells>") if self.merges else ""
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<dimension ref="A1:K{last}"/>'
                '<sheetViews><sheetView workbookViewId="0" showGridLines="0" zoomScale="100">'
                '<selection activeCell="D6" sqref="D6"/></sheetView></sheetViews>'
                '<sheetFormatPr defaultRowHeight="16.5"/>'
                f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData>{merges}'
                '<printOptions horizontalCentered="1"/>'
                '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
                '<pageSetup paperSize="9" orientation="portrait" fitToWidth="1" fitToHeight="1"/>'
                '<headerFooter><oddFooter>&amp;C&amp;8&amp;P / &amp;N</oddFooter></headerFooter>'
                '</worksheet>')


def form_spec(form: str):
    """(이름, 설명, 구성) — FORMS 에서 이름으로 찾는다."""
    return next(f for f in FORMS if f[0] == form)


AMOUNT_COLS = [("No", 1), ("품명 · 내역", 4), ("수량", 1), ("단가", 2), ("금액", 2)]


def default_value(label: str, writer: str) -> str:
    """기본 정보 칸에 미리 채우는 값 (오늘 날짜 · 작성자)."""
    if any(k in label for k in DATE_KEYS):
        return f"{dt.date.today():%Y-%m-%d}"
    if any(k in label for k in WRITER_KEYS):
        return writer
    return ""


def _wide(ch: str) -> int:
    import unicodedata
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def wrap_lines(text: str, width: int = 86) -> list[str]:
    """글 칸 한 줄에 들어갈 만큼씩 자른다 (한글은 2칸으로 셈). 빈 줄은 그대로 둔다."""
    out = []
    for line in (text or "").splitlines():
        lead = line[:len(line) - len(line.lstrip())]
        cont = lead + "   "                       # 이어지는 줄은 원래 들여쓰기 + 3칸
        cur, w = "", 0
        for ch in line:
            cw = _wide(ch)
            if w + cw > width and cur:
                cut = cur.rfind(" ")
                if cut > len(cur) // 2:
                    out.append(cur[:cut])
                    cur = cont + cur[cut + 1:]
                else:
                    out.append(cur)
                    cur = cont
                w = sum(_wide(c) for c in cur)
            cur += ch
            w += cw
        out.append(cur)
    while out and not out[-1].strip():
        out.pop()
    return out


def _num(v):
    """숫자로 읽히면 숫자 (쉼표 · 원 허용), 아니면 None."""
    t = str(v).replace(",", "").replace("원", "").strip()
    try:
        f = float(t)
    except ValueError:
        return None
    return int(f) if f == int(f) else f


def _layout(form: str, writer: str, T, values: dict | None = None) -> _Sheet:
    """양식 한 장을 칸 단위로 배치한다.
    values: 편집 창에서 쓴 내용 {"info": {칸: 값}, "text": {제목: 글}, "table": {제목: [[칸...], ...]}}.
    없으면 빈 양식 (날짜 · 작성자만 미리 채움). 글 · 표가 칸보다 길면 줄을 늘린다."""
    vals = values or {}
    vi, vt, vb = vals.get("info", {}), vals.get("text", {}), vals.get("table", {})
    spec = form_spec(form)
    name, desc, blocks = spec
    sh = _Sheet()
    # 제목 · 설명 · 결재란
    sh.put(1, 1, T(name), S_TITLE, span=6, rows=2)
    sh.put(3, 1, T(desc), S_SUB, span=6)
    sh.put(1, 7, T("결재"), S_APR_L, rows=3)
    for i, t in enumerate(("담당", "검토", "승인")):
        sh.put(1, 8 + i, T(t), S_APR_H)
        sh.put(2, 8 + i, "", S_APR, rows=2)
    sh.heights.update({1: 21, 2: 21, 3: 21})
    for c in range(1, COLS + 1):                   # 제목 아래 파란 띠
        sh.put(4, c, "", S_BAR)
    sh.heights[4] = 3
    r = 6

    def value_for(label):
        return vi[label] if label in vi else default_value(label, writer)

    for b in blocks:
        kind = b[0]
        if kind == "info":
            for row in b[1]:
                if len(row) == 1:
                    sh.put(r, 1, T(row[0]), S_LABEL, span=2)
                    sh.put(r, 3, value_for(row[0]), S_VALUE, span=8)
                else:
                    for j, label in enumerate(row):
                        sh.put(r, 1 + j * 5, T(label), S_LABEL, span=2)
                        sh.put(r, 3 + j * 5, value_for(label), S_VALUE, span=3)
                sh.heights[r] = 24
                r += 1
        elif kind == "text":
            _t, title, n = b
            lines = wrap_lines(vt.get(title, ""))
            n = max(n, len(lines))
            sh.put(r, 1, T(title), S_SEC, span=COLS)
            sh.heights[r] = 22
            r += 1
            for i in range(n):
                sh.put(r, 1, lines[i] if i < len(lines) else "", S_LINE_END if i == n - 1 else S_LINE, span=COLS)
                sh.heights[r] = 21
                r += 1
        elif kind == "log":
            _t, title, cols, n = b
            sh.put(r, 1, T(title), S_SEC, span=COLS)
            sh.heights[r] = 22
            r += 1
            c, starts = 1, []
            for label, w in cols:
                sh.put(r, c, T(label), S_TH, span=w)
                starts.append(c)
                c += w
            sh.heights[r] = 21
            r += 1
            data = [list(row) for row in vb.get(title, [])]
            while data and not any(str(x).strip() for x in data[-1]):
                data.pop()
            n = max(n, len(data))
            mid = next(j for j, (_l, w) in enumerate(cols) if w == max(w for _l, w in cols))
            width = int(cols[mid][1] * COL_W) - 4
            for i in range(n):
                row = data[i] if i < len(data) else []
                lines = wrap_lines(str(row[mid]) if mid < len(row) else "", width)
                chunks = [lines[k:k + LOG_LINES] for k in range(0, len(lines), LOG_LINES)] or [[]]
                k = len(chunks)
                for j, (label, w) in enumerate(cols):
                    if j == mid:
                        continue
                    val = str(row[j]).strip() if j < len(row) else ""
                    sh.put(r, starts[j], val, S_TD, span=w, rows=k)
                for q, ch in enumerate(chunks):
                    sh.put(r + q, starts[mid], "\n".join(ch), S_TDTOP, span=cols[mid][1])
                    sh.heights[r + q] = max(42, min(409, 15 * len(ch) + 8))
                r += k
        elif kind in ("table", "amount"):
            if kind == "amount":
                _t, title, n = b
                cols, total = AMOUNT_COLS, 4
            else:
                _t, title, cols, n, total = b
            data = [list(row) for row in vb.get(title, [])]
            while data and not any(str(x).strip() for j, x in enumerate(data[-1]) if cols[j][0] != "No"):
                data.pop()
            n = max(n, len(data))
            sh.put(r, 1, T(title), S_SEC, span=COLS)
            sh.heights[r] = 22
            r += 1
            c = 1
            starts = []
            for label, w in cols:
                sh.put(r, c, T(label), S_TH, span=w)
                starts.append(c)
                c += w
            sh.heights[r] = 21
            r += 1
            first = r
            for i in range(n):
                row = data[i] if i < len(data) else []
                for j, (label, w) in enumerate(cols):
                    c = starts[j]
                    val = str(row[j]).strip() if j < len(row) else ""
                    if label == "No":
                        sh.put(r, c, i + 1, S_TD, span=w, kind="n")
                    elif kind == "amount" and label == "금액":
                        q, p = _col(starts[2]), _col(starts[3])
                        sh.put(r, c, f'IF(AND({q}{r}="",{p}{r}=""),"",N({q}{r})*N({p}{r}))', S_NUM, span=w, kind="f")
                    elif (total is not None and j == total) or label in ("단가",) or \
                            (kind == "amount" and label == "수량"):
                        nv = _num(val) if val else None
                        if nv is not None:
                            sh.put(r, c, nv, S_NUM, span=w, kind="n")
                        else:
                            sh.put(r, c, val, S_NUM, span=w)
                    elif w >= 3:
                        sh.put(r, c, val, S_TDL, span=w)
                    else:
                        sh.put(r, c, val, S_TD, span=w)
                sh.heights[r] = 21
                r += 1
            if total is not None:
                tc = starts[total]
                sh.put(r, 1, T("합계"), S_TOT_L, span=tc - 1)
                col = _col(tc)
                sh.put(r, tc, f"SUM({col}{first}:{col}{r - 1})", S_TOT, span=cols[total][1], kind="f")
                if tc + cols[total][1] <= COLS:
                    sh.put(r, tc + cols[total][1], "", S_TOT_L, span=COLS - tc - cols[total][1] + 1)
                sh.heights[r] = 22
                r += 1
        r += 1                                       # 블록 사이 한 줄 띄움
    return sh


def build_xlsx(form: str, dst: str, writer: str = "", T=None, values: dict | None = None) -> str:
    """기본 양식으로 엑셀 문서(.xlsx)를 만든다. T 는 글자 번역 함수 (없으면 한국어 그대로).
    values 는 편집 창에서 쓴 내용 (_layout 참고)."""
    import zipfile
    T = T or (lambda s: s)
    sh = _layout(form, writer, T, values)
    font = "Malgun Gothic" if T("회의록") != "회의록" else "맑은 고딕"
    title = re.sub(r"[\\[\]:*?/]", " ", T(form))[:31] or "Sheet1"
    files = {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            '</Types>',
        "_rels/.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
            'Target="docProps/core.xml"/>'
            '</Relationships>',
        "docProps/core.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_esc(T(form))}</dc:title><dc:creator>{_esc(writer or "Readystart Hub")}</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}</dcterms:created>'
            '</cp:coreProperties>',
        "xl/workbook.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{_esc(title)}" sheetId="1" r:id="rId1"/></sheets>'
            '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>',
        "xl/_rels/workbook.xml.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
            '</Relationships>',
        "xl/styles.xml": _STYLES.replace("{f}", font),
        "xl/worksheets/sheet1.xml": sh.xml(),
    }
    tmp = dst + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    os.replace(tmp, dst)
    return dst
