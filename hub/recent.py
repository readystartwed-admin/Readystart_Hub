"""'최근 파일' 패널용: Windows 최근 문서 목록에서 업무 파일(엑셀 · PDF · 도면 등)만 골라 온다."""
from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass

KINDS = {   # 확장자 → (분류, 배지 글자, 배지 색)
    ".xlsx": ("엑셀", "XLS", "#1d7a45"), ".xls": ("엑셀", "XLS", "#1d7a45"), ".xlsm": ("엑셀", "XLS", "#1d7a45"),
    ".csv": ("엑셀", "CSV", "#1d7a45"),
    ".pdf": ("PDF", "PDF", "#c4291c"),
    ".dwg": ("도면", "DWG", "#0f6cbd"), ".dxf": ("도면", "DXF", "#0f6cbd"),
    ".docx": ("문서", "DOC", "#2b579a"), ".hwp": ("문서", "HWP", "#1f8ad6"), ".hwpx": ("문서", "HWP", "#1f8ad6"),
    ".pptx": ("문서", "PPT", "#c43e1c"),
}
FILTERS = ["모두", "엑셀", "PDF", "도면", "문서"]


@dataclass
class RecentFile:
    name: str           # 확장자 포함 파일 이름
    path: str           # 열 때 쓰는 경로 (Windows 는 바로가기 .lnk)
    kind: str
    badge: str
    color: str
    mtime: float

    def when(self) -> str:
        d = time.time() - self.mtime
        if d < 3600:
            return f"{max(1, int(d // 60))}분 전"
        if d < 86400:
            return f"{int(d // 3600)}시간 전"
        if d < 86400 * 7:
            return f"{int(d // 86400)}일 전"
        return time.strftime("%Y-%m-%d", time.localtime(self.mtime))


def _make(name: str, path: str, mtime: float) -> RecentFile | None:
    ext = os.path.splitext(name)[1].lower()
    if ext not in KINDS:
        return None
    kind, badge, color = KINDS[ext]
    return RecentFile(name, path, kind, badge, color, mtime)


def recent_files(limit=12) -> list[RecentFile]:
    out: list[RecentFile] = []
    if sys.platform.startswith("win"):
        d = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
        try:
            names = os.listdir(d)
        except OSError:
            names = []
        for n in names:
            if not n.lower().endswith(".lnk"):
                continue
            full = os.path.join(d, n)
            try:
                mt = os.path.getmtime(full)
            except OSError:
                continue
            f = _make(n[:-4], full, mt)
            if f:
                out.append(f)
    else:   # 개발용 (Windows 아님): NEXUS_FAKE_RECENT="견적서.xlsx,도면.dwg"
        now = time.time()
        for i, n in enumerate(x for x in os.environ.get("NEXUS_FAKE_RECENT", "").split(",") if x):
            f = _make(n, "", now - 2400 * (i + 1) ** 2)
            if f:
                out.append(f)
    out.sort(key=lambda f: f.mtime, reverse=True)
    return out[:limit]


def documents_dir() -> str:
    home = os.path.expanduser("~")
    for c in (os.path.join(home, "Documents"), os.path.join(home, "문서"), home):
        if os.path.isdir(c):
            return c
    return home
