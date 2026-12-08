"""BOM 데이터 접근 + 계산 로직 (UI와 분리)."""
from __future__ import annotations

import ast
import re
import operator
import sqlite3
from dataclasses import dataclass, field

# (DB 키, 아래 머리글, 위 그룹 머리글(None=두 줄 병합), 숫자 여부)
PI = "PRODUCT INFORMATION"
MOLD = "MOLD MANUFACTURING"
PHYS = "PHYSICAL PROPERTIES"
COLUMNS: list[tuple[str, str, str | None, bool]] = [
    ("item_no", "No.", PI, False),
    ("step", "STEP", PI, False),
    ("item_type", "TYPE", PI, False),
    ("code", "CODE", PI, False),
    ("part_name", "PART NAME", PI, False),
    ("image", "IMAGE", PI, False),
    ("drawing", "DRAWING", PI, False),
    ("material", "MATERIAL", PI, False),
    ("size", "SIZE\n(mm)", PI, False),
    ("finish", "FINISH", PI, False),
    ("etc", "Etc.", PI, False),
    ("category", "CATEGORY", None, False),
    ("qty", "Q'ty", None, True),
    ("vendor", "VENDOR", None, False),
    ("others", "NOTE", None, False),
    ("tool", "TOOL", MOLD, False),
    ("mold_code", "MOLD CODE", MOLD, False),
    ("quote_price", "COST", MOLD, True),
    ("unit_price", "Unit", "PRICE", True),
    ("set_price", "Set", "PRICE", True),
    ("set_price_conv", "(KRW) ▾", "CCY", True),     # 환산 금액, 머리글 클릭으로 통화 선택
    ("surface", "Surface\n(mm²)", PHYS, True),
    ("volume", "Volume\n(mm³)", PHYS, True),
    ("density", "Density\n(g/cm³)", PHYS, True),
    ("weight", "Weight\n(g)", PHYS, True),
    ("total_weight", "(g)", "TOTAL WEIGHT", True),
]
CALC_KEYS = {"total_weight", "set_price_conv", "image", "drawing"}
# set_price 는 계산값이지만 통화(set_ccy)는 편집 가능
TEXT_KEYS = [c[0] for c in COLUMNS if c[0] not in CALC_KEYS and c[0] != "set_price"] + \
    ["mold_ccy", "currency", "set_ccy"]
CURRENCIES = ["USD", "KRW", "CNY"]
TOOLS = ["PRESS", "DIE-CASTING"]
CATEGORIES = ["ELEC (회로물)", "MECH (기구물)"]
FINISHES = [   # 기본 FINISH 목록 (프로그램에서 'FINISH 목록'으로 수정 가능)
    "POWDER COATING(POLYESTER_TEXTURED) AFTER CHROMATE(W) / (PAINTING THICKNESS : 55µm~250µm [EPOXY PRIMER : "
    "20~30µm, [KCC / PX4332(S)-TX-URBAN GRAY OR EQUIVALENT MATERIALS, SEMI GLOSS, Ag PLATING 1µm(MIN) AFTER "
    "Cu PLATING 7µm(MIN) AFTER ELECTROLESS Ni STRIKE 0.3µm(MIN)",
    "SEMI GLOSS, Ag PLATING 1µm(MIN) AFTER Cu PLATING 7µm(MIN) AFTER ELECTROLESS Ni STRIKE 1µm(MIN)",
    "SEMI GLOSS, Ag PLATING 1µm(MIN) AFTER Cu PLATING 2µm(MIN)",
    "CHROMATE TREATMENT",
    "PASSIVITY",
]
STEPS = [str(i) for i in range(0, 20)]
TYPES = ["NEW", "COMMON"]


def convert(amount: float | None, src: str, dst: str, rates: dict) -> float | None:
    """rates: 통화 → 1단위당 KRW"""
    if amount is None:
        return None
    src, dst = (src or "KRW").upper(), (dst or "KRW").upper()
    if src == dst:
        return amount
    a, b = rates.get(src), rates.get(dst)
    if not a or not b:
        return None
    return amount * a / b


ITEM_FIELDS = ["level", "sort_order"] + TEXT_KEYS


def natural_key(text: str):
    """알파벳 먼저, 그다음 숫자 순서 (Al < Al 5052 < Al 6061 < ALDC 12.1)."""
    parts = re.split(r"(\d+(?:\.\d+)?)", text.lower())
    return [(1, float(p), "") if re.fullmatch(r"\d+(?:\.\d+)?", p) else (0, 0, p) for p in parts if p != ""]


# ---------------------------------------------------------------- 수식/숫자
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported")


def to_number(value) -> float | None:
    """'1,234', '=18*16', '12.5' 같은 텍스트를 숫자로. 실패하면 None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s in ("-", "－"):
        return None
    if s.startswith("="):
        s = s[1:]
    s = s.replace(",", "").replace("x", "*").replace("X", "*").replace("×", "*")
    try:
        return float(_eval(ast.parse(s, mode="eval")))
    except Exception:
        return None


def fmt_number(v: float | None, digits: int = 2) -> str:
    if v is None:
        return ""
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}"
    return f"{v:,.{digits}f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- 모델
@dataclass
class BomItem:
    id: int | None = None
    bom_id: int | None = None
    level: int = 0
    sort_order: int = 0
    values: dict = field(default_factory=dict)
    images: list[tuple[str, bytes]] = field(default_factory=list)  # (kind, png bytes) - import 시에만 사용

    def get(self, key: str) -> str:
        v = self.values.get(key)
        return "" if v is None else str(v)

    # 계산값
    def qty_num(self):
        return to_number(self.values.get("qty"))

    def weight_num(self):
        w = to_number(self.values.get("weight"))
        if w is None:
            vol = to_number(self.values.get("volume"))
            dens = to_number(self.values.get("density"))
            if vol is not None and dens is not None:
                w = vol * dens / 1000.0  # ㎣ × g/㎤ ÷ 1000 = g
        return w

    def total_weight(self):
        w, q = self.weight_num(), self.qty_num()
        return None if w is None or q is None else w * q

    def set_price(self):
        u, q = to_number(self.values.get("unit_price")), self.qty_num()
        return None if u is None or q is None else u * q


class BomStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # --- BOM 헤더 ---------------------------------------------------
    def list_boms(self):
        return self.conn.execute(
            "SELECT id, title, model, bom_date, updated_at, locked FROM boms WHERE deleted_at IS NULL "
            "ORDER BY updated_at DESC, id DESC").fetchall()

    def list_trash(self):
        return self.conn.execute(
            "SELECT id, title, model, bom_date, deleted_at FROM boms WHERE deleted_at IS NOT NULL "
            "ORDER BY deleted_at DESC").fetchall()

    def set_locked(self, bom_id: int, locked: bool):
        self.conn.execute("UPDATE boms SET locked=? WHERE id=?", (1 if locked else 0, bom_id))
        self.conn.commit()

    def move_to_trash(self, bom_id: int):
        self.conn.execute("UPDATE boms SET deleted_at=datetime('now','localtime') WHERE id=? AND locked=0", (bom_id,))
        self.conn.commit()

    def restore_bom(self, bom_id: int):
        self.conn.execute("UPDATE boms SET deleted_at=NULL, updated_at=datetime('now','localtime') WHERE id=?",
                          (bom_id,))
        self.conn.commit()

    # --- 하나은행 월평균 환율 보관 --------------------------------------
    def save_fx(self, ym: str, rates: dict[str, float]):
        self.conn.executemany(
            "INSERT OR REPLACE INTO fx_monthly (ym, currency, base_rate, fetched_at) "
            "VALUES (?,?,?,datetime('now','localtime'))", [(ym, c, v) for c, v in rates.items()])
        self.conn.commit()

    def get_fx(self, ym: str) -> dict[str, float]:
        return {r[0]: r[1] for r in self.conn.execute("SELECT currency, base_rate FROM fx_monthly WHERE ym=?", (ym,))}

    def apply_fx_to_bom(self, bom_id: int, ym: str, rates: dict[str, float], currencies=("USD", "CNY")):
        """BOM 환율 중 USD/CNY 를 해당 월 값으로 바꾸고 기준월을 기록"""
        rows = [(r["currency"], r["krw_per_unit"], r["note"]) for r in self.get_rates(bom_id)
                if r["currency"].upper() not in currencies]
        note = f"하나은행 월 평균 기준 적용 ({ym[:4]}.{ym[4:]})"
        new = [(c, rates[c], note) for c in currencies if c in rates]
        self.replace_rates(bom_id, new + rows)
        self.conn.execute("UPDATE boms SET rate_ym=? WHERE id=?", (ym, bom_id))
        self.conn.commit()

    def get_bom(self, bom_id: int):
        return self.conn.execute("SELECT * FROM boms WHERE id=?", (bom_id,)).fetchone()

    def create_bom(self, title: str, **header) -> int:
        cols = ["title"] + list(header)
        cur = self.conn.execute(
            f"INSERT INTO boms ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [title] + list(header.values()),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_bom(self, bom_id: int, **header):
        if not header:
            return
        sets = ",".join(f"{k}=?" for k in header)
        self.conn.execute(
            f"UPDATE boms SET {sets}, updated_at=datetime('now','localtime') WHERE id=?",
            list(header.values()) + [bom_id],
        )
        self.conn.commit()

    def touch(self, bom_id: int):
        self.conn.execute("UPDATE boms SET updated_at=datetime('now','localtime') WHERE id=?", (bom_id,))

    def delete_bom(self, bom_id: int):
        """영구 삭제 (휴지통에서만 사용)"""
        self.conn.execute("DELETE FROM boms WHERE id=?", (bom_id,))
        self.conn.commit()

    def duplicate_bom(self, bom_id: int, new_title: str) -> int:
        src = self.get_bom(bom_id)
        new_id = self.create_bom(new_title, project_name=src["project_name"], model=src["model"],
                                 sec_code=src["sec_code"], bom_date=src["bom_date"], note=src["note"])
        for r in self.get_rates(bom_id):
            self.add_rate(new_id, r["currency"], r["krw_per_unit"], r["note"])
        for it in self.load_items(bom_id):
            imgs = self.get_images(it.id)
            files = self.get_files(it.id, with_data=True)
            it.id, it.bom_id = None, new_id
            nid = self.insert_item(it, commit=False)
            for im in imgs:
                self.add_image(nid, im["data"], im["kind"], commit=False)
            for f in files:
                self.add_file(nid, f["filename"], f["data"], commit=False)
        self.conn.commit()
        return new_id

    # --- 환율 ---------------------------------------------------------
    def get_rates(self, bom_id: int):
        return self.conn.execute("SELECT * FROM bom_rates WHERE bom_id=? ORDER BY id", (bom_id,)).fetchall()

    def rate_map(self, bom_id: int) -> dict[str, float]:
        m = {"KRW": 1.0, "": 1.0}
        for r in self.get_rates(bom_id):
            m[r["currency"].upper()] = r["krw_per_unit"]
        return m

    def add_rate(self, bom_id, currency, krw, note=""):
        self.conn.execute("INSERT INTO bom_rates (bom_id, currency, krw_per_unit, note) VALUES (?,?,?,?)",
                          (bom_id, currency, krw, note))
        self.conn.commit()

    def replace_rates(self, bom_id, rows: list[tuple[str, float, str]]):
        self.conn.execute("DELETE FROM bom_rates WHERE bom_id=?", (bom_id,))
        self.conn.executemany("INSERT INTO bom_rates (bom_id, currency, krw_per_unit, note) VALUES (?,?,?,?)",
                              [(bom_id, c, k, n) for c, k, n in rows])
        self.touch(bom_id)
        self.conn.commit()

    # --- 품목 ---------------------------------------------------------
    def load_items(self, bom_id: int) -> list[BomItem]:
        rows = self.conn.execute(
            "SELECT * FROM bom_items WHERE bom_id=? ORDER BY sort_order, id", (bom_id,)
        ).fetchall()
        out = []
        for r in rows:
            out.append(BomItem(id=r["id"], bom_id=r["bom_id"], level=r["level"], sort_order=r["sort_order"],
                               values={k: (r[k] or "") for k in TEXT_KEYS}))
        compute_levels(out)
        return out

    def insert_item(self, it: BomItem, commit=True, item_id: int | None = None) -> int:
        cols = ["bom_id", "level", "sort_order"] + TEXT_KEYS
        vals = [it.bom_id, it.level, it.sort_order] + [it.get(k) for k in TEXT_KEYS]
        if item_id is not None:  # 되돌리기(Ctrl+Z)로 삭제한 행을 같은 id 로 복원
            cols, vals = ["id"] + cols, [item_id] + vals
        cur = self.conn.execute(
            f"INSERT INTO bom_items ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
        it.id = cur.lastrowid
        if commit:
            self.conn.commit()
        return it.id

    def update_item_field(self, item_id: int, key: str, value):
        assert key in ITEM_FIELDS
        self.conn.execute(f"UPDATE bom_items SET {key}=? WHERE id=?", (value, item_id))
        self.conn.commit()

    def save_order(self, items: list[BomItem]):
        self.conn.executemany("UPDATE bom_items SET sort_order=?, level=? WHERE id=?",
                              [(i, it.level, it.id) for i, it in enumerate(items)])
        self.conn.commit()

    def delete_items(self, ids: list[int]):
        self.conn.executemany("DELETE FROM bom_items WHERE id=?", [(i,) for i in ids])
        self.conn.commit()

    # --- FINISH 목록 (적용 부품 포함) -----------------------------------
    def finish_rows(self):
        return self.conn.execute("SELECT name, parts FROM finish_list ORDER BY sort_order, id").fetchall()

    def finish_names(self) -> list[str]:
        return [r["name"] for r in self.finish_rows()]

    def finish_parts(self) -> dict[str, str]:
        return {r["name"]: r["parts"] or "" for r in self.finish_rows()}

    def replace_finishes(self, rows: list[tuple[str, str]]):
        self.conn.execute("DELETE FROM finish_list")
        self.conn.executemany("INSERT OR IGNORE INTO finish_list (name, parts, sort_order) VALUES (?,?,?)",
                              [(n, p, i) for i, (n, p) in enumerate(rows) if n.strip()])
        self.conn.commit()

    def rename_file(self, file_id: int, filename: str):
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        self.conn.execute("UPDATE bom_item_files SET filename=?, ext=? WHERE id=?", (filename, ext, file_id))
        self.conn.commit()

    def set_single_image(self, item_id: int, data: bytes):
        """사진은 한 개만: 기존 사진을 지우고 새 사진으로 교체"""
        self.conn.execute("DELETE FROM bom_item_images WHERE item_id=? AND kind='image'", (item_id,))
        self.add_image(item_id, data, "image")

    # --- 되돌리기(Ctrl+Z) 용 스냅숏 ------------------------------------
    def item_media(self, item_id: int) -> tuple[list, list]:
        imgs = [(r["kind"], bytes(r["data"])) for r in self.get_images(item_id)]
        files = [(r["filename"], bytes(r["data"])) for r in self.get_files(item_id, with_data=True)]
        return imgs, files

    def restore_items(self, bom_id: int, snap: list[tuple[int, dict]], media: dict[int, tuple] | None = None):
        """snap: [(item_id, values)] 순서대로. 없는 행은 같은 id 로 다시 만들고, 스냅숏에 없는 행은 지운다."""
        media = media or {}
        cur = {r["id"]: r for r in self.conn.execute("SELECT * FROM bom_items WHERE bom_id=?", (bom_id,))}
        keep = {iid for iid, _ in snap}
        for iid in set(cur) - keep:
            self.conn.execute("DELETE FROM bom_items WHERE id=?", (iid,))
        for order, (iid, values) in enumerate(snap):
            it = BomItem(bom_id=bom_id, values=dict(values), sort_order=order)
            if iid in cur:
                sets = [k for k in TEXT_KEYS if ("" if cur[iid][k] is None else str(cur[iid][k])) != it.get(k)]
                if sets:
                    self.conn.execute(f"UPDATE bom_items SET {','.join(k + '=?' for k in sets)} WHERE id=?",
                                      [it.get(k) for k in sets] + [iid])
            else:
                self.insert_item(it, commit=False, item_id=iid)
                imgs, files = media.get(iid, ([], []))
                for kind, data in imgs:
                    self.add_image(iid, data, kind, commit=False)
                for name, data in files:
                    self.add_file(iid, name, data, commit=False)
        self.conn.commit()

    # --- 이미지 -------------------------------------------------------
    def get_images(self, item_id: int):
        return self.conn.execute(
            "SELECT id, kind, data FROM bom_item_images WHERE item_id=? ORDER BY kind, sort_order, id",
            (item_id,)).fetchall()

    def first_image_map(self, bom_id: int) -> dict[int, bytes]:
        rows = self.conn.execute(
            """SELECT i.item_id, i.data FROM bom_item_images i JOIN bom_items b ON b.id=i.item_id
               WHERE b.bom_id=? AND i.kind='image' ORDER BY i.sort_order DESC, i.id DESC""", (bom_id,)).fetchall()
        return {r["item_id"]: r["data"] for r in rows}

    def image_counts(self, bom_id: int) -> dict[int, int]:
        rows = self.conn.execute(
            """SELECT i.item_id, COUNT(*) c FROM bom_item_images i JOIN bom_items b ON b.id=i.item_id
               WHERE b.bom_id=? GROUP BY i.item_id""", (bom_id,)).fetchall()
        return {r["item_id"]: r["c"] for r in rows}

    def add_image(self, item_id: int, data: bytes, kind="image", commit=True):
        n = self.conn.execute("SELECT COUNT(*) FROM bom_item_images WHERE item_id=?", (item_id,)).fetchone()[0]
        self.conn.execute("INSERT INTO bom_item_images (item_id, kind, sort_order, data) VALUES (?,?,?,?)",
                          (item_id, kind, n, sqlite3.Binary(data)))
        if commit:
            self.conn.commit()

    def reorder_images(self, ids: list[int]):
        self.conn.executemany("UPDATE bom_item_images SET sort_order=? WHERE id=?", [(i, x) for i, x in enumerate(ids)])
        self.conn.commit()

    def delete_image(self, image_id: int):
        self.conn.execute("DELETE FROM bom_item_images WHERE id=?", (image_id,))
        self.conn.commit()

    # --- 도면 파일 (DWG/PDF 등 개체) ---------------------------------
    def get_files(self, item_id: int, with_data=False):
        cols = "id, filename, ext, added_at" + (", data" if with_data else "")
        return self.conn.execute(f"SELECT {cols} FROM bom_item_files WHERE item_id=? ORDER BY sort_order, id",
                                 (item_id,)).fetchall()

    def file_map(self, bom_id: int) -> dict[int, list]:
        rows = self.conn.execute(
            """SELECT f.item_id, f.id, f.filename, f.ext FROM bom_item_files f JOIN bom_items b ON b.id=f.item_id
               WHERE b.bom_id=? ORDER BY f.sort_order, f.id""", (bom_id,)).fetchall()
        out: dict[int, list] = {}
        for r in rows:
            out.setdefault(r["item_id"], []).append(r)
        return out

    def get_file_data(self, file_id: int):
        return self.conn.execute("SELECT filename, data FROM bom_item_files WHERE id=?", (file_id,)).fetchone()

    def add_file(self, item_id: int, filename: str, data: bytes, commit=True):
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        n = self.conn.execute("SELECT COUNT(*) FROM bom_item_files WHERE item_id=?", (item_id,)).fetchone()[0]
        self.conn.execute("INSERT INTO bom_item_files (item_id, filename, ext, sort_order, data) VALUES (?,?,?,?,?)",
                          (item_id, filename, ext, n, sqlite3.Binary(data)))
        if commit:
            self.conn.commit()

    def delete_file(self, file_id: int):
        self.conn.execute("DELETE FROM bom_item_files WHERE id=?", (file_id,))
        self.conn.commit()

    # --- 마스터 (업체/재질) ---------------------------------------------
    def sync_vendors(self, names):
        for n in names:
            for part in str(n).replace("\n", "/").split("/"):
                p = " ".join(part.split())
                if p and p != "-" and "검토중" not in p and not p.startswith("("):
                    self.conn.execute("INSERT OR IGNORE INTO vendors (name) VALUES (?)", (p,))
        self.conn.commit()

    def vendor_names(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT name FROM vendors ORDER BY name")]

    def distinct_values(self, key: str) -> list[str]:
        assert key in TEXT_KEYS
        return [r[0] for r in self.conn.execute(
            f"SELECT DISTINCT {key} FROM bom_items WHERE {key} NOT IN ('', '-') ORDER BY {key}")]

    def material_names(self) -> list[str]:
        names = [r[0] for r in self.conn.execute("SELECT name FROM materials")]
        return sorted(names, key=natural_key)

    def material_density(self, name: str) -> float | None:
        r = self.conn.execute("SELECT density FROM materials WHERE name=? COLLATE NOCASE", (name.strip(),)).fetchone()
        return r[0] if r else None

    # --- import 결과 저장 ----------------------------------------------
    def save_imported(self, title: str, header: dict, rates: list, items: list[BomItem]) -> int:
        bom_id = self.create_bom(title, **header)
        self.conn.executemany("INSERT INTO bom_rates (bom_id, currency, krw_per_unit, note) VALUES (?,?,?,?)",
                              [(bom_id, c, k, n) for c, k, n in rates])
        for i, it in enumerate(items):
            it.bom_id, it.sort_order = bom_id, i
            iid = self.insert_item(it, commit=False)
            n_dwg = 0
            for kind, data in it.images:
                if kind == "drawing":
                    n_dwg += 1
                    self.add_file(iid, f"drawing_{n_dwg}.png", data, commit=False)
                else:
                    self.add_image(iid, data, kind, commit=False)
        self.conn.commit()
        self.sync_vendors(it.get("vendor") for it in items)
        return bom_id


def compute_levels(items: list[BomItem]) -> None:
    """STEP 값으로 트리 레벨을 정한다 (엑셀 BOM 규칙).

    - STEP 값이 있는 행 = 조립(ASS'Y) 행. 자기보다 STEP 이 작은 가장 가까운 조립 행의 하위.
    - STEP 값이 없는 행 = 바로 위 조립 행의 하위 부품. 조립 행이 아직 없으면 최상위.
    """
    stack: list[tuple[float, int]] = []  # (step, level)
    for it in items:
        st = to_number(it.values.get("step"))
        if st is None:
            it.level = (stack[-1][1] + 1) if stack else 0
        else:
            while stack and stack[-1][0] >= st:
                stack.pop()
            it.level = (stack[-1][1] + 1) if stack else 0
            stack.append((st, it.level))


def code_prefix(it: "BomItem") -> str:
    c = it.get("code").strip().upper()
    return c[0] if len(c) > 1 and c[0] in "TSM" else ""


def _step_num(it: "BomItem") -> float:
    n = to_number(it.get("step"))
    return n if n is not None else 1e9


def code_order(items: list["BomItem"]) -> list["BomItem"]:
    """CODE 첫 글자 규칙으로 정렬
    T: 맨 위 (여러 개면 번호 순)   S: T 아래, STEP 순   M: T/S 아래 맨 끝
    단, M 의 STEP 이 어떤 T/S 의 STEP 과 같으면 그 T/S 바로 아래에 둔다. 그 외 행은 원래 순서대로 S 다음."""
    t = sorted([it for it in items if code_prefix(it) == "T"], key=lambda it: natural_key(it.get("code")))
    s = sorted([it for it in items if code_prefix(it) == "S"],
               key=lambda it: (_step_num(it), natural_key(it.get("code"))))
    heads = t + s
    under: dict[int, list] = {id(h): [] for h in heads}
    loose = []
    for m in (it for it in items if code_prefix(it) == "M"):
        st = m.get("step").strip()
        h = next((h for h in heads if st and h.get("step").strip() == st), None)
        (under[id(h)] if h is not None else loose).append(m)
    out = []
    for h in heads:
        out.append(h)
        out += under[id(h)]
    others = [it for it in items if not code_prefix(it)]
    return out + others + loose


def pin_t_codes(items: list["BomItem"]) -> list["BomItem"]:
    """T 코드 행은 항상 맨 위 (번호 순), 나머지는 순서 유지"""
    t = sorted([it for it in items if code_prefix(it) == "T"], key=lambda it: natural_key(it.get("code")))
    return t + [it for it in items if code_prefix(it) != "T"]


def renumber(items: list["BomItem"]) -> list["BomItem"]:
    """No. 가 숫자인 행만 위에서부터 다시 번호 매김. 바뀐 행 목록을 돌려준다."""
    numbered = [it for it in items if re.fullmatch(r"\s*\d+\s*", it.get("item_no"))]
    if not numbered:
        return []
    n = 0 if min(int(it.get("item_no")) for it in numbered) == 0 else 1
    changed = []
    for it in numbered:
        if it.get("item_no").strip() != str(n):
            it.values["item_no"] = str(n)
            changed.append(it)
        n += 1
    return changed


def tree_parents(items: list[BomItem]) -> list[int | None]:
    """평면 리스트(level 포함)에서 각 행의 부모 인덱스를 구한다."""
    parents: list[int | None] = []
    stack: list[int] = []
    for i, it in enumerate(items):
        while stack and items[stack[-1]].level >= it.level:
            stack.pop()
        parents.append(stack[-1] if stack else None)
        stack.append(i)
    return parents


def has_children(items: list[BomItem], idx: int) -> bool:
    return idx + 1 < len(items) and items[idx + 1].level > items[idx].level


def subtree_end(items: list[BomItem], idx: int) -> int:
    """idx 행과 그 하위 행의 끝(배타) 인덱스."""
    lvl = items[idx].level
    j = idx + 1
    while j < len(items) and items[j].level > lvl:
        j += 1
    return j
