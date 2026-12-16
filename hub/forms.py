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

# (이름, 설명, 기본 정보 칸, 본문 칸 (제목, 줄 수))
FORMS = [
    ("회의록", "회의 일시 · 참석자 · 안건 · 결정 사항 · 후속 조치",
     ["회의명", "일시", "장소", "주관", "참석자", "작성자"],
     [("안건", 4), ("논의 내용", 10), ("결정 사항", 5), ("후속 조치 (담당 / 기한)", 5)]),
    ("업무 보고서", "주간 · 월간 업무 실적과 다음 계획",
     ["보고 기간", "부서", "작성자", "작성일"],
     [("주요 실적", 8), ("진행 중 업무", 6), ("문제점 · 건의 사항", 4), ("다음 계획", 6)]),
    ("작업 지시서", "작업 내용 · 도면 번호 · 납기 · 확인",
     ["지시 번호", "지시일", "작업명", "도면 번호", "수량", "납기", "지시자", "작업자"],
     [("작업 내용", 8), ("주의 사항", 4), ("작업 결과 · 확인", 4)]),
    ("견적 요청서", "품목 · 사양 · 수량 · 희망 납기",
     ["요청 번호", "요청일", "업체명", "담당자", "연락처", "희망 납기"],
     [("품목 · 사양 · 수량", 10), ("요청 사항", 4), ("첨부 도면 · 자료", 3)]),
    ("출장 보고서", "출장 목적 · 일정 · 결과 · 경비",
     ["출장자", "출장지", "기간", "목적", "작성일"],
     [("일정 · 방문처", 6), ("출장 결과", 8), ("후속 조치", 4), ("경비 내역", 4)]),
    ("품의서", "구매 · 지출 · 업무 승인 요청",
     ["문서 번호", "기안일", "기안자", "부서", "제목"],
     [("품의 내용", 8), ("사유 · 기대 효과", 5), ("금액 · 예산", 3), ("첨부", 2)]),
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


def build_xlsx(form: str, dst: str, writer: str = "") -> str:
    """기본 양식으로 엑셀 문서를 만든다."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    spec = next(f for f in FORMS if f[0] == form)
    _name, _desc, fields, sections = spec
    wb = Workbook()
    ws = wb.active
    ws.title = form
    thin = Side(style="thin", color="9AA0A6")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head = PatternFill("solid", fgColor="F3F4F6")
    accent = PatternFill("solid", fgColor="FFE9DF")
    widths = [14, 16, 14, 16, 14, 16]
    for i, w in enumerate(widths):
        ws.column_dimensions["ABCDEF"[i]].width = w
    font = "맑은 고딕"

    def cell(r, c, v="", bold=False, fill=None, size=10, align="left", span=1):
        ws.cell(r, c, v)
        if span > 1:
            ws.merge_cells(start_row=r, start_column=c, end_row=r, end_column=c + span - 1)
        for cc in range(c, c + span):
            x = ws.cell(r, cc)
            x.border = box
            if fill:
                x.fill = fill
        x = ws.cell(r, c)
        x.font = Font(name=font, bold=bold, size=size)
        x.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)

    # 제목 + 결재란
    ws.merge_cells("A1:C3")
    ws["A1"] = form
    ws["A1"].font = Font(name=font, bold=True, size=20)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    for i, t in enumerate(("담당", "검토", "승인")):
        cell(1, 4 + i, t, bold=True, fill=head, align="center")
        ws.merge_cells(start_row=2, start_column=4 + i, end_row=3, end_column=4 + i)
        for r in (2, 3):
            ws.cell(r, 4 + i).border = box
    ws.row_dimensions[2].height = 22
    ws.row_dimensions[3].height = 22
    r = 5
    today = f"{dt.date.today():%Y-%m-%d}"
    for i in range(0, len(fields), 2):
        for j, f in enumerate(fields[i:i + 2]):
            val = today if any(k in f for k in ("작성일", "지시일", "요청일", "기안일", "일시")) else \
                (writer if any(k in f for k in ("작성자", "기안자", "지시자", "출장자")) else "")
            cell(r, 1 + j * 3, f, bold=True, fill=head, align="center")
            cell(r, 2 + j * 3, val, span=2)
        if len(fields[i:i + 2]) == 1:
            cell(r, 4, "", fill=head)
            cell(r, 5, "", span=2)
        ws.row_dimensions[r].height = 22
        r += 1
    for title, lines in sections:
        r += 1
        cell(r, 1, title, bold=True, fill=accent, span=6)
        ws.row_dimensions[r].height = 22
        r += 1
        for _ in range(lines):
            cell(r, 1, "", span=6)
            ws.row_dimensions[r].height = 20
            r += 1
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    wb.save(dst)
    return dst
