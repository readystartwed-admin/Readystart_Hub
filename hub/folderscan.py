"""업무 폴더 길잡이 맵의 데이터: 폴더를 훑어 노드(분류 · 폴더 · 파일)를 만들고, 지도/계층 배치와 길잡이 문서를 만든다.

- 분류 = 등록한 업무 폴더 바로 아래의 폴더 하나 (색 하나). 등록 폴더 바로 아래 파일은 '<폴더> 낱개 파일' 분류로 모은다.
- 숨김 · 시스템 폴더, 프로그램 폴더(node_modules, .git 등)와 바로가기 연결(정션)은 건너뛴다.
- 화면을 멈추지 않도록 scan() 은 백그라운드 스레드에서 부른다.
"""
from __future__ import annotations

import math
import os
import random
import sys
import time
import weakref
from dataclasses import dataclass, field
from .dashlang import T

MAX_FILES = 100_000       # 이보다 많으면 나머지는 세기만 하고 그리지 않는다 (지도는 그래픽카드로 그려서 수만 개도 괜찮음)
MAX_DEPTH = 9            # 더 깊은 폴더는 미리보기에서 디스크를 바로 읽어 보여 준다
MAX_PER_DIR = 5000
MAX_DIRS = 50_000         # 폴더도 이만큼까지만 (드라이브 통째로 넣어도 지도 · 메모리가 끝없이 커지지 않게)
BODY_EXTS = {".md", ".txt", ".csv", ".json", ".log"}
BODY_MAX = 200_000        # 본문 검색용으로 읽는 파일 크기 한도 (바이트)
BODY_FILES = 1500
GUIDE_NAMES = ("길잡이.md", "readme.md", "agents.md", "claude.md", "index.md", "안내.md", "readme.txt")

SKIP = {"node_modules", "__pycache__", ".git", ".svn", ".venv", "venv", "env", "$recycle.bin", "appdata",
        "system volume information", "my music", "my pictures", "my videos", "내 음악", "내 사진", "내 비디오",
        ".idea", ".vscode", ".cache", "site-packages", "windowspowershell"}

# 분류 색 (어두운 바탕에서 잘 보이는 밝은 색 12가지, 이웃한 색끼리 겹치지 않게 순서를 섞음)
PALETTE = ["#5ab0ff", "#f2a65a", "#4fd1a5", "#ff7a85", "#a98bff", "#f5d061",
           "#5fd4e8", "#ff9ed2", "#9fdc6a", "#ffb38a", "#8ea3ff", "#d6a8ff"]
_COLORS = list(PALETTE)


def _lab(hexs: str) -> tuple[float, float, float]:
    """sRGB → CIE Lab (색 차이를 사람 눈에 가깝게 재기 위해)."""
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(int(hexs[i:i + 2], 16) / 255) for i in (1, 3, 5))
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


_CANDS: list[tuple[str, tuple]] = []


def cat_color(ci: int) -> str:
    """분류 색. 12가지 기본 색 다음부터는 이미 쓴 색들과 눈으로 봐서 가장 다른 색(Lab 거리)을 골라 만든다
    → 분류가 수십 개여도 서로 다른 색 (색상 · 밝기 · 진하기를 함께 바꿈). 늘 같은 순서로 나온다."""
    import colorsys
    if not _CANDS:
        for h in range(0, 360, 5):
            for light in (0.62, 0.71, 0.80):          # 기본 12색처럼 밝은 파스텔 범위 (어두운 바탕에서 잘 보이게)
                for sat in (0.55, 0.80):
                    r, g, b = colorsys.hls_to_rgb(h / 360, light, sat)
                    hx = "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))
                    _CANDS.append((hx, _lab(hx)))
    while len(_COLORS) <= ci:
        used = [_lab(c) for c in _COLORS]
        best, bd = None, -1.0
        for hx, lab in _CANDS:
            d = min((lab[0] - u[0]) ** 2 + (lab[1] - u[1]) ** 2 + (lab[2] - u[2]) ** 2 for u in used)
            if d > bd:
                best, bd = hx, d
        _COLORS.append(best)
    return _COLORS[ci]


ROOT_COLOR = "#2b5ea7"

KIND_NAMES = {
    ".xlsx": "엑셀", ".xls": "엑셀", ".xlsm": "엑셀", ".csv": "CSV", ".pdf": "PDF", ".dwg": "도면", ".dxf": "도면",
    ".docx": "워드", ".doc": "워드", ".hwp": "한글", ".hwpx": "한글", ".pptx": "PPT", ".ppt": "PPT",
    ".md": "MD 파일", ".txt": "텍스트", ".json": "JSON", ".png": "이미지", ".jpg": "이미지", ".jpeg": "이미지",
    ".gif": "이미지", ".bmp": "이미지", ".webp": "이미지", ".mp4": "영상", ".mov": "영상", ".avi": "영상",
    ".zip": "압축", ".7z": "압축", ".step": "3D", ".stp": "3D", ".igs": "3D", ".sldprt": "3D", ".sldasm": "3D",
    ".py": "코드", ".js": "코드", ".html": "웹 문서",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
TEXT_EXTS = {".md", ".txt", ".csv", ".json", ".log", ".py", ".js", ".html", ".css", ".ini", ".yaml", ".yml"}


@dataclass
class Node:
    id: int
    name: str
    path: str
    kind: str                 # root / cat / dir / file
    parent: int | None
    cat: int                  # 분류 번호 (root 는 -1)
    depth: int
    size: int = 0
    mtime: float = 0.0
    children: list[int] = field(default_factory=list)
    files: int = 0            # 아래에 든 파일 수 (하위 폴더 포함)
    more: int = 0             # 파일이 많아 지도에 그리지 않았지만 실제로 있는 파일 수 (개수에는 넣는다)
    x: float = 0.0            # 지도 위치 (화면에 그릴 때의 2D 좌표: 3D 회전 · 원근을 반영해 매번 바뀜)
    y: float = 0.0
    bx: float = 0.0           # 3D 기본 위치 (회전 전)
    by: float = 0.0
    bz: float = 0.0
    body: str = ""            # 본문 검색용 (소문자)
    depth: float = 0.0        # 지도에서 앞뒤 (회전 후, 클수록 앞)

    @property
    def ext(self) -> str:
        return os.path.splitext(self.name)[1].lower() if self.kind == "file" else ""

    @property
    def is_dir(self) -> bool:
        return self.kind != "file"

    def type_name(self) -> str:
        if self.kind == "root":
            return T("길잡이")
        if self.kind == "cat":
            return T("분류 폴더")
        if self.kind == "dir":
            return T("폴더")
        return T(KIND_NAMES[self.ext]) if self.ext in KIND_NAMES else \
            ((self.ext[1:].upper() + T(" 파일")) if self.ext else T("파일"))


@dataclass
class Category:
    name: str
    color: str
    node: int                 # 분류 노드 id
    count: int = 0            # 파일 수
    radius: float = 0.0


LIVE_DATA = [0]          # 메모리에 남아 있는 지도 데이터 개수 (진단 기록용)


def _data_gone():
    LIVE_DATA[0] -= 1


@dataclass
class FolderData:
    roots: list[str]
    nodes: list[Node]
    cats: list[Category]
    skipped: int = 0          # 한도를 넘어 그리지 않은 파일 수
    scanned_at: float = 0.0
    partial: bool = False     # 한도에 닿아 나머지 폴더는 열어 보지도 않음 (skipped 는 '최소' 개수)
    scan_secs: float = 0.0    # 살펴보는 데 걸린 시간
    proj_for: int = 0         # 노드의 x, y 를 마지막으로 계산한 지도 (foldermap.MapCanvas._own)
    links: list = field(default_factory=list)     # 이름이 같은 파일로 이어진 분류들 [(분류, 분류, 개수)]

    @property
    def root(self) -> Node:
        return self.nodes[0]

    def rel(self, n: Node) -> str:
        """등록 폴더 기준 경로 (화면 표시용)."""
        for r in self.roots:
            if n.path.startswith(r):
                base = os.path.basename(r.rstrip("\\/")) or r
                tail = n.path[len(r):].lstrip("\\/")
                return base + ("/" + tail.replace("\\", "/") if tail else "")
        return n.path

    def search(self, q: str, limit=60) -> list[Node]:
        """이름 · 경로 · 본문(.md · .txt 등) 검색. 이름이 맞는 것을 먼저."""
        q = q.strip().lower()
        if not q:
            return []
        words = q.split()
        by_name, by_path, by_body = [], [], []
        for n in self.nodes[1:]:
            nm = n.name.lower()
            if all(w in nm for w in words):
                by_name.append(n)
            elif all(w in n.path.lower() for w in words):
                by_path.append(n)
            elif n.body and all(w in n.body for w in words):
                by_body.append(n)
        by_name.sort(key=lambda n: (n.kind == "file", len(n.name)))
        return (by_name + by_body + by_path)[:limit]

    def guide_file(self, n: Node) -> Node | None:
        """폴더 안의 길잡이 문서 (README.md · AGENTS.md 등)."""
        for c in n.children:
            m = self.nodes[c]
            if m.kind == "file" and m.name.lower() in GUIDE_NAMES:
                return m
        return None


def nat_key(name: str):
    """사람이 보는 순서: '2. 폴더' 가 '10. 폴더' 보다 앞 (숫자는 수로, 글자는 대소문자 없이)."""
    import re
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", name.strip()) if t != ""]


# 폴더 고르기 ------------------------------------------------------------------
def default_roots() -> list[str]:
    """처음 열 때 보여 줄 업무 폴더: 문서 · 바탕 화면 (OneDrive 로 옮겨진 경우 포함)."""
    home = os.path.expanduser("~")
    cands = [os.path.join(home, "OneDrive", n) for n in ("문서", "Documents", "바탕 화면", "Desktop")]
    cands += [os.path.join(home, n) for n in ("Documents", "문서", "Desktop", "바탕 화면")]
    out, seen = [], set()
    for c in cands:
        try:
            real = os.path.realpath(c)
            if os.path.isdir(c) and real.lower() not in seen and any(True for _ in os.scandir(c)):
                seen.add(real.lower())
                out.append(c)
        except OSError:
            pass
    return out[:3] or [home]


def _hidden(entry: os.DirEntry) -> bool:
    n = entry.name
    if n.startswith((".", "~$", "$")) or n.lower() in ("desktop.ini", "thumbs.db"):
        return True
    try:
        if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
            return True                                   # 바로가기 연결 (같은 폴더를 두 번 세지 않게)
    except OSError:
        return False
    if sys.platform.startswith("win"):
        try:
            a = entry.stat(follow_symlinks=False).st_file_attributes
            # 숨김 · 시스템만 뺀다. OneDrive '온라인 전용' 파일 · 폴더는 재분석 지점(0x400)이라
            # 예전처럼 0x400 으로 거르면 실제로 있는 폴더가 통째로 빠졌다.
            return bool(a & 0x2 or a & 0x4)
        except (OSError, AttributeError):
            return False
    return False


def files_key(root: str) -> str:
    """등록 폴더 바로 아래 '낱개 파일' 분류를 가리키는 키 (분류 설정에서 끌 때)."""
    return os.path.normcase(os.path.normpath(root)) + "|files"


def norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def list_categories(root: str) -> list[tuple[str, str]]:
    """등록 폴더 하나에서 분류가 될 항목 (이름, 키). 분류 설정 창에서 켜고 끄는 목록."""
    try:
        with os.scandir(root) as it:
            es = [e for e in it if not _hidden(e)]
    except OSError:
        return []
    dirs = sorted((e for e in es if e.is_dir(follow_symlinks=False) and e.name.lower() not in SKIP),
                  key=lambda e: nat_key(e.name))
    out = [(e.name, norm(e.path)) for e in dirs]
    if any(e.is_file(follow_symlinks=False) for e in es):
        base = os.path.basename(root.rstrip("\\/")) or root
        out.append((T("{base} 낱개 파일", base=base), files_key(root)))
    return out


def scan(roots: list[str], progress=None, exclude: set[str] | frozenset = frozenset()) -> FolderData:
    """exclude: 분류 설정에서 끈 분류 (폴더 경로는 norm(), 낱개 파일은 files_key())."""
    nodes: list[Node] = [Node(0, T("내 업무 폴더"), "", "root", None, -1, 0)]
    cats: list[Category] = []
    state = {"files": 0, "skipped": 0, "body": 0, "dirs": 0, "partial": False}
    t_start = time.time()

    def add(name, path, kind, parent, cat, depth, size=0, mtime=0.0) -> Node:
        n = Node(len(nodes), name, path, kind, parent, cat, depth, size, mtime)
        nodes.append(n)
        if parent is not None:
            nodes[parent].children.append(n.id)
        return n

    def entries(path):
        try:
            with os.scandir(path) as it:
                es = [e for e in it if not _hidden(e)]
        except OSError:
            return [], []
        dirs = sorted((e for e in es if e.is_dir(follow_symlinks=False) and e.name.lower() not in SKIP),
                      key=lambda e: nat_key(e.name))
        files = sorted((e for e in es if e.is_file(follow_symlinks=False)), key=lambda e: nat_key(e.name))
        return dirs, files

    def add_file(e, parent, cat, depth):
        if state["files"] >= MAX_FILES:
            state["skipped"] += 1
            nodes[parent].more += 1
            return
        try:
            st = e.stat(follow_symlinks=False)
            size, mtime = st.st_size, st.st_mtime
        except OSError:
            size, mtime = 0, 0.0
        n = add(e.name, e.path, "file", parent, cat, depth, size, mtime)
        state["files"] += 1
        if n.ext in BODY_EXTS and size <= BODY_MAX and state["body"] < BODY_FILES:
            try:
                with open(e.path, "r", encoding="utf-8", errors="ignore") as f:
                    n.body = f.read().lower()
                state["body"] += 1
            except OSError:
                pass
        if state["files"] % 200 == 0:
            time.sleep(0.002)                    # 뒤에서 읽는 동안에도 화면이 먼저 움직이게 잠깐씩 양보
            if progress and state["files"] % 1000 == 0:
                progress(state["files"])

    def full() -> bool:
        return state["files"] >= MAX_FILES or state["dirs"] >= MAX_DIRS

    def walk(path, parent, cat, depth):
        if full():
            # 한도에 닿으면 더 내려가지 않는다. 예전에는 드라이브 전체를 끝까지 돌며 개수만 셌는데,
            # 큰 드라이브(F:\ 전체 등)에서는 몇 분씩 걸려 그동안 화면이 버벅였다 (2026-12-18).
            state["partial"] = True
            return
        dirs, files = entries(path)
        for e in files[:MAX_PER_DIR]:
            add_file(e, parent, cat, depth)
        state["skipped"] += max(0, len(files) - MAX_PER_DIR)
        nodes[parent].more += max(0, len(files) - MAX_PER_DIR)
        if depth >= MAX_DEPTH:
            return
        for e in dirs:
            try:
                mt = e.stat(follow_symlinks=False).st_mtime
            except OSError:
                mt = 0.0
            if full():
                state["partial"] = True
                break
            d = add(e.name, e.path, "dir", parent, cat, depth, 0, mt)
            state["dirs"] += 1
            walk(e.path, d.id, cat, depth + 1)

    for r in roots:
        dirs, files = entries(r)
        base = os.path.basename(r.rstrip("\\/")) or r
        for e in dirs:
            if norm(e.path) in exclude:
                continue
            ci = len(cats)
            try:
                mt = e.stat(follow_symlinks=False).st_mtime
            except OSError:
                mt = 0.0
            c = add(e.name, e.path, "cat", 0, ci, 1, 0, mt)
            cats.append(Category(e.name, cat_color(ci), c.id))
            walk(e.path, c.id, ci, 2)
        if files and files_key(r) not in exclude:
            ci = len(cats)
            c = add(T("{base} 낱개 파일", base=base), r, "cat", 0, ci, 1)
            cats.append(Category(c.name, cat_color(ci), c.id))
            for e in files[:MAX_PER_DIR]:
                add_file(e, c.id, ci, 2)
            state["skipped"] += max(0, len(files) - MAX_PER_DIR)
            c.more += max(0, len(files) - MAX_PER_DIR)

    # 파일 수 · 최근 수정 시각을 위로 모은다 (뒤에서부터: 자식 id 가 항상 부모보다 큼)
    for n in reversed(nodes):
        if n.kind == "file":
            n.files = 1
        else:
            n.files += n.more
        if n.parent is not None:
            p = nodes[n.parent]
            p.files += n.files
            p.mtime = max(p.mtime, n.mtime)
            p.size += n.size
    for c in cats:
        c.count = nodes[c.node].files
    # 빈 분류(파일 0개)는 뒤로
    data = FolderData(list(roots), nodes, cats, state["skipped"], time.time(), state["partial"], time.time() - t_start)
    LIVE_DATA[0] += 1
    weakref.finalize(data, _data_gone)
    layout_map(data)
    return data


# 지도 배치 --------------------------------------------------------------------
GOLDEN = math.pi * (3 - math.sqrt(5))


def _descendants(data: FolderData, nid: int) -> list[int]:
    out, stack = [], list(reversed(data.nodes[nid].children))
    while stack:
        i = stack.pop()
        out.append(i)
        stack.extend(reversed(data.nodes[i].children))
    return out


def _basis(c):
    """단위 벡터 c 에 수직인 두 방향."""
    x, y, z = c
    if abs(y) < 0.9:
        l = math.hypot(x, z)
        u = (z / l, 0.0, -x / l)
    else:
        l = math.hypot(y, z)
        u = (0.0, -z / l, y / l)
    return u, (y * u[2] - z * u[1], z * u[0] - x * u[2], x * u[1] - y * u[0])


def _off(c, basis, ang, az):
    """구 위의 점 c 에서 방향 az 로 각도 ang 만큼 떨어진 점 (단위 벡터)."""
    u, v = basis
    ca, sa = math.cos(ang), math.sin(ang)
    p, q = sa * math.cos(az), sa * math.sin(az)
    return (c[0] * ca + u[0] * p + v[0] * q, c[1] * ca + u[1] * p + v[1] * q, c[2] * ca + u[2] * p + v[2] * q)


def _centers(caps: list[float]) -> list[tuple]:
    """분류 중심을 구 위에 고르게 놓는다. 넓은 분류끼리는 더 멀리 밀어낸다. 늘 같은 모양."""
    n = len(caps)
    pts = []
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        rr = math.sqrt(max(0.0, 1 - y * y))
        a = i * GOLDEN
        pts.append((rr * math.cos(a), y, rr * math.sin(a)))
    if n < 2 or n > 80:
        return pts
    for _ in range(60):
        new = []
        for i, (x, y, z) in enumerate(pts):
            fx = fy = fz = 0.0
            for j, (a, b, c) in enumerate(pts):
                if i == j:
                    continue
                dx, dy, dz = x - a, y - b, z - c
                d = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-6
                over = (caps[i] + caps[j]) * 1.05 - d
                if over > 0:
                    k = over * 0.25 / d
                    fx, fy, fz = fx + dx * k, fy + dy * k, fz + dz * k
            x, y, z = x + fx, y + fy, z + fz
            l = math.sqrt(x * x + y * y + z * z) or 1.0
            new.append((x / l, y / l, z / l))
        pts = new
    return pts


def layout_map(data: FolderData):
    """모든 폴더 · 파일을 하나의 지구본(구) 겉면에 별처럼 놓는다.
    분류마다 파일 수에 맞는 넓이의 구역을 갖고, 폴더는 구역 안에 고르게, 파일은 제 폴더 둘레에 흩어진다."""
    if not data.cats:
        return
    nodes = data.nodes
    rng = random.Random(7)                      # 늘 같은 모양이 나오게 고정
    groups = [_descendants(data, c.node) for c in data.cats]
    w = [math.sqrt(len(g) + 4) for g in groups]           # 큰 분류가 판을 다 차지하지 않게 제곱근으로
    R = min(1500.0, max(260.0, 8.5 * math.sqrt(len(nodes))))
    caps = [math.acos(max(-1.0, 1 - 2 * 0.86 * x / sum(w))) for x in w]     # 구역 반지름(각도), 모두 더하면 구의 86%
    for c, ids, cap, cen in zip(data.cats, groups, caps, _centers(caps)):
        c.radius = R * math.sin(min(cap, math.pi / 2))
        hub = nodes[c.node]
        hub.bx, hub.by, hub.bz = (R * v for v in cen)
        at = {c.node: (cen, _basis(cen))}
        dirs = [i for i in ids if nodes[i].kind != "file"]
        for k, i in enumerate(dirs):
            q = math.sqrt((k + 0.7) / (len(dirs) + 0.7))
            u = _off(cen, at[c.node][1], cap * 0.94 * q, k * GOLDEN + rng.uniform(-0.25, 0.25))
            at[i] = (u, _basis(u))
            n = nodes[i]
            n.bx, n.by, n.bz = (R * v for v in u)
        near = cap * min(0.55, 1.5 / math.sqrt(len(dirs) + 1))   # 파일이 제 폴더에서 흩어지는 정도
        for i in ids:
            n = nodes[i]
            if n.kind != "file":
                continue
            u0, bs = at[n.parent]
            ang = cap * math.sqrt(rng.random()) if n.parent == c.node else min(cap, abs(rng.gauss(0, near)))
            u = _off(u0, bs, ang, rng.uniform(0, 2 * math.pi))
            rr = R * (1 + rng.gauss(0, 0.012))               # 겉면에 살짝 두께
            n.bx, n.by, n.bz = (rr * v for v in u)
    for n in nodes:
        n.x, n.y = n.bx, n.by
    data.links = _links(data)


COMMON = {"readme", "index", "license", "untitled", "새 문서", "제목 없음", "image", "thumbs", "desktop", "document",
          "agents", "claude", "길잡이", "안내", "memo", "메모", "test", "data"}


def _links(data: FolderData, limit=18) -> list[tuple[int, int, int]]:
    """이름이 같은 파일이 함께 들어 있는 분류끼리 잇는다 (도면 ↔ 그 PDF · 견적처럼 이어진 일). [(분류, 분류, 개수)]"""
    where: dict[str, set[int]] = {}
    for n in data.nodes:
        if n.kind == "file" and n.cat >= 0:
            stem = os.path.splitext(n.name)[0].strip().lower()
            if len(stem) >= 4 and stem not in COMMON and not stem.isdigit():
                where.setdefault(stem, set()).add(n.cat)
    cnt: dict[tuple[int, int], int] = {}
    for cs in where.values():
        if 2 <= len(cs) <= 4:                    # 어디에나 있는 이름은 관계로 보지 않는다
            cs = sorted(cs)
            for i, a in enumerate(cs):
                for b in cs[i + 1:]:
                    cnt[(a, b)] = cnt.get((a, b), 0) + 1
    return [(a, b, k) for (a, b), k in sorted(cnt.items(), key=lambda t: (-t[1], t[0]))[:limit]]


# 계층 배치 --------------------------------------------------------------------
def layout_tree(data: FolderData, expanded: set[int], w=150.0, h=110.0) -> dict[int, tuple[float, float]]:
    """폴더만으로 만든 위→아래 나무. expanded 에 든 폴더만 펼친다. 결과: 노드 id → (가운데 x, 위 y)."""
    pos: dict[int, tuple[float, float]] = {}
    nodes = data.nodes
    cursor = [0.0]

    def place(i, depth):
        kids = [c for c in nodes[i].children if nodes[c].kind != "file"] if i in expanded else []
        if not kids:
            x = cursor[0]
            cursor[0] += w
        else:
            xs = [place(c, depth + 1) for c in kids]
            x = (xs[0] + xs[-1]) / 2
        pos[i] = (x, depth * h)
        return x

    place(0, 0)
    return pos


# 길잡이 문서 ------------------------------------------------------------------
def _when(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(t)) if t else "-"


def guide_markdown(data: FolderData, depth=3) -> str:
    """'업무 폴더 길잡이' 문서 (마크다운): 분류별 폴더 구조 · 파일 수 · 최근 수정 · 최근 파일."""
    nodes = data.nodes
    out = [T("# 업무 폴더 길잡이"), "",
           T("Readystart Hub 대시보드가 {t}에 만든 문서입니다. 자료를 찾을 때 이 문서를 먼저 보고, 해당 분류 폴더로 이동하세요.",
             t=time.strftime('%Y-%m-%d %H:%M')), "",
           T("## 등록한 업무 폴더"), ""]
    out += [f"- `{r}`" for r in data.roots]
    out += ["", T("## 분류 한눈에 보기"), "", T("| 분류 | 파일 수 | 최근 수정 | 위치 |"), "|---|---:|---|---|"]
    for c in sorted(data.cats, key=lambda c: nat_key(c.name)):
        n = nodes[c.node]
        out.append(f"| {c.name} | {c.count:,} | {_when(n.mtime)} | `{n.path}` |")
    out += ["", T("## 분류별 폴더 구조"), ""]

    def tree(i, lvl):
        n = nodes[i]
        dirs = [c for c in n.children if nodes[c].kind != "file"]
        for d in dirs:
            m = nodes[d]
            out.append("  " * lvl + T("- **{name}/** — 파일 {n}개, 최근 {when}", name=m.name, n=f"{m.files:,}", when=_when(m.mtime)))
            if lvl + 1 < depth:
                tree(d, lvl + 1)

    for c in sorted(data.cats, key=lambda c: nat_key(c.name)):
        n = nodes[c.node]
        out += [f"### {c.name}", "", T("위치: `{p}` · 파일 {n}개", p=n.path, n=f"{c.count:,}"), ""]
        g = data.guide_file(n)
        if g:
            out.append(T("이 분류의 안내 문서: `{name}`", name=g.name))
            out.append("")
        tree(c.node, 0)
        recent = sorted((nodes[i] for i in _descendants(data, c.node) if nodes[i].kind == "file"),
                        key=lambda m: -m.mtime)[:5]
        if recent:
            out += ["", T("최근 파일:")]
            out += [f"- {m.name} ({_when(m.mtime)})" for m in recent]
        out.append("")
    if data.skipped:
        out.append(T("> 파일이 많아 {n}개는 이 문서와 맵에서 생략했습니다.", n=f"{data.skipped:,}"))
    return "\n".join(out) + "\n"
