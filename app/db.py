"""SQLite 데이터 저장소.

모든 탭(BOM, 원자재 단가, 물성표, 규격, 업체, 문서, 계산 양식, 일정)이 하나의 DB 파일을 공유한다.
스키마 변경은 MIGRATIONS 리스트에 순서대로 추가하면 앱 실행 시 자동 적용된다.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

APP_NAME = "WorkManager"


def data_dir() -> Path:
    """DB 저장 폴더.

    exe 옆에 'data' 폴더가 있으면(포터블 모드) 그곳을, 없으면
    %LOCALAPPDATA%\\WorkManager 를 사용한다.
    """
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    portable = base / "data"
    if portable.is_dir():
        return portable
    root = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".local", "share")
    p = Path(root) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return data_dir() / "workmanager.db"


MIGRATIONS: list[str] = [
    # v1 : BOM + 앞으로 쓸 공용 마스터 테이블(업체, 재질)
    """
    CREATE TABLE boms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL DEFAULT '',
        project_name TEXT DEFAULT '',
        model TEXT DEFAULT '',
        sec_code TEXT DEFAULT '',
        bom_date TEXT DEFAULT '',
        note TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now','localtime')),
        updated_at TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE bom_rates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bom_id INTEGER NOT NULL REFERENCES boms(id) ON DELETE CASCADE,
        currency TEXT NOT NULL,
        krw_per_unit REAL NOT NULL DEFAULT 1,
        note TEXT DEFAULT ''
    );
    CREATE TABLE bom_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bom_id INTEGER NOT NULL REFERENCES boms(id) ON DELETE CASCADE,
        sort_order INTEGER NOT NULL DEFAULT 0,
        level INTEGER NOT NULL DEFAULT 0,
        item_no TEXT DEFAULT '',
        item_type TEXT DEFAULT '',
        code TEXT DEFAULT '',
        part_name TEXT DEFAULT '',
        drawing TEXT DEFAULT '',
        material TEXT DEFAULT '',
        size TEXT DEFAULT '',
        finish TEXT DEFAULT '',
        etc TEXT DEFAULT '',
        category TEXT DEFAULT '',
        tool TEXT DEFAULT '',
        mold_code TEXT DEFAULT '',
        quote_price TEXT DEFAULT '',
        qty TEXT DEFAULT '',
        vendor TEXT DEFAULT '',
        others TEXT DEFAULT '',
        surface TEXT DEFAULT '',
        volume TEXT DEFAULT '',
        density TEXT DEFAULT '',
        weight TEXT DEFAULT '',
        currency TEXT DEFAULT '',
        unit_price TEXT DEFAULT ''
    );
    CREATE INDEX ix_bom_items_bom ON bom_items(bom_id, sort_order);
    CREATE TABLE bom_item_images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER NOT NULL REFERENCES bom_items(id) ON DELETE CASCADE,
        kind TEXT NOT NULL DEFAULT 'image',
        sort_order INTEGER NOT NULL DEFAULT 0,
        data BLOB NOT NULL
    );
    CREATE INDEX ix_bom_item_images_item ON bom_item_images(item_id);

    -- 업체 리스트 탭에서 사용 예정 (BOM VENDOR 자동완성에도 사용)
    CREATE TABLE vendors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        country TEXT DEFAULT '',
        contact TEXT DEFAULT '',
        phone TEXT DEFAULT '',
        email TEXT DEFAULT '',
        items TEXT DEFAULT '',
        note TEXT DEFAULT ''
    );
    -- 재질별 물성표 탭에서 사용 예정 (BOM 밀도 자동입력에도 사용)
    CREATE TABLE materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        density REAL,
        properties TEXT DEFAULT '{}',
        standard TEXT DEFAULT '',
        note TEXT DEFAULT ''
    );
    -- 원자재 월별 단가 탭에서 사용 예정
    CREATE TABLE material_prices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        material TEXT NOT NULL,
        ym TEXT NOT NULL,
        price REAL,
        currency TEXT DEFAULT 'KRW',
        unit TEXT DEFAULT 'kg',
        source TEXT DEFAULT '',
        UNIQUE(material, ym, currency, unit)
    );
    """,
    # v2 : STEP/금형 통화 열, 도면 파일 테이블, 재질 기본 목록, 구분 값 변경
    lambda conn: _migrate_v2(conn),
    # v3 : Set 통화 열
    "ALTER TABLE bom_items ADD COLUMN set_ccy TEXT DEFAULT ''",
    # v4 : BOM 잠금/휴지통, 환율 기준월, 하나은행 월평균 환율 보관
    """
    ALTER TABLE boms ADD COLUMN locked INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE boms ADD COLUMN deleted_at TEXT;
    ALTER TABLE boms ADD COLUMN rate_ym TEXT DEFAULT '';
    CREATE TABLE fx_monthly (
        ym TEXT NOT NULL,
        currency TEXT NOT NULL,
        base_rate REAL,
        source TEXT DEFAULT '하나은행 월평균 매매기준율',
        fetched_at TEXT DEFAULT (datetime('now','localtime')),
        PRIMARY KEY (ym, currency)
    );
    UPDATE bom_items SET item_type='NEW' WHERE item_type='신규';
    UPDATE bom_items SET item_type='COMMON' WHERE item_type='공용';
    """,
    # v5 : FINISH 목록(적용 부품) 테이블, 환율 보관값 초기화(고시회차 '최종' 기준으로 다시 조회)
    lambda conn: _migrate_v5(conn),
    # v6 : 회원(로그인) 계정
    """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        name TEXT NOT NULL DEFAULT '',
        pw_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member',
        status TEXT NOT NULL DEFAULT 'pending',
        note TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now','localtime')),
        last_login TEXT
    );
    """,
]


# 예전 DB(v5) 마이그레이션용 기본 FINISH 목록. Nexus 와 같은 로컬 DB 파일을 쓰므로 그대로 둔다.
_FINISHES = [
    "POWDER COATING(POLYESTER_TEXTURED) AFTER CHROMATE(W) / (PAINTING THICKNESS : 55µm~250µm [EPOXY PRIMER : "
    "20~30µm, [KCC / PX4332(S)-TX-URBAN GRAY OR EQUIVALENT MATERIALS, SEMI GLOSS, Ag PLATING 1µm(MIN) AFTER "
    "Cu PLATING 7µm(MIN) AFTER ELECTROLESS Ni STRIKE 0.3µm(MIN)",
    "SEMI GLOSS, Ag PLATING 1µm(MIN) AFTER Cu PLATING 7µm(MIN) AFTER ELECTROLESS Ni STRIKE 1µm(MIN)",
    "SEMI GLOSS, Ag PLATING 1µm(MIN) AFTER Cu PLATING 2µm(MIN)",
    "CHROMATE TREATMENT",
    "PASSIVITY",
]


def _migrate_v5(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE finish_list (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        parts TEXT DEFAULT '',
        sort_order INTEGER DEFAULT 0)""")
    conn.executemany("INSERT INTO finish_list (name, parts, sort_order) VALUES (?,?,?)",
                     [(n, "", i) for i, n in enumerate(_FINISHES)])
    conn.execute("DELETE FROM fx_monthly")

DEFAULT_MATERIALS = [
    "Fe", "Al", "Al 6061", "Al 5052", "Cu", "Zn", "Mg", "Be", "Au", "Ag", "Sn", "STS", "ALDC 12.1", "AlSi10Mg",
    "SPCC", "WHITE PET", "PTFE", "P.E FOAM (E.S.D)", "SILICAGEL", "APET", "SW(KLB*S*KLB)", "DW(KLB*K*S*K*KLB)",
    "C3604", "FEP (HEAT SHRINKABLE TUBE)", "C2680", "EIW", "STS 303", "STS 304", "SILICONE RUBBER", "PC", "EPOXY",
    "PVC", "3M VHB TAPE UNIVERSAL PRIMER UV", "PC-835", "SHEET",
]


def _migrate_v2(conn: sqlite3.Connection) -> None:
    conn.execute("ALTER TABLE bom_items ADD COLUMN step TEXT DEFAULT ''")
    conn.execute("ALTER TABLE bom_items ADD COLUMN mold_ccy TEXT DEFAULT ''")
    conn.execute("""CREATE TABLE bom_item_files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER NOT NULL REFERENCES bom_items(id) ON DELETE CASCADE,
        filename TEXT NOT NULL,
        ext TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        data BLOB NOT NULL,
        added_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE INDEX ix_bom_item_files_item ON bom_item_files(item_id)")
    # 엑셀에서 가져온 '도면' 그림 → 도면 파일로 이동
    rows = conn.execute("SELECT id, item_id, data FROM bom_item_images WHERE kind='drawing' ORDER BY id").fetchall()
    for n, r in enumerate(rows, 1):
        conn.execute("INSERT INTO bom_item_files (item_id, filename, ext, data) VALUES (?,?,?,?)",
                     (r[1], f"drawing_{n}.png", "png", r[2]))
    conn.execute("DELETE FROM bom_item_images WHERE kind='drawing'")
    # 구분/툴 값 표준화
    conn.execute("UPDATE bom_items SET category='MECH (기구물)' WHERE category='기구물'")
    conn.execute("UPDATE bom_items SET category='ELEC (회로물)' WHERE category='회로물'")
    conn.execute("UPDATE bom_items SET tool='DIE-CASTING' WHERE upper(replace(tool,' ',''))='DIECASTING'")
    # Model 하나로 통합 (Project Name 이 다르면 앞에 붙임)
    conn.execute("""UPDATE boms SET model = CASE
        WHEN project_name<>'' AND model='' THEN project_name
        WHEN project_name<>'' AND project_name<>model AND instr(model, project_name)=0 THEN project_name || ' ' || model
        ELSE model END""")
    # level → STEP (하위 품목이 있는 행 = 조립 행)
    for (bom_id,) in conn.execute("SELECT id FROM boms").fetchall():
        items = conn.execute("SELECT id, level FROM bom_items WHERE bom_id=? ORDER BY sort_order, id",
                             (bom_id,)).fetchall()
        for i, (iid, lvl) in enumerate(items):
            if i + 1 < len(items) and items[i + 1][1] > lvl:
                conn.execute("UPDATE bom_items SET step=? WHERE id=?", (str(lvl + 1), iid))
    for m in DEFAULT_MATERIALS:
        conn.execute("INSERT OR IGNORE INTO materials (name) VALUES (?)", (m,))


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    ver = conn.execute("PRAGMA user_version").fetchone()[0]
    for i, step in enumerate(MIGRATIONS[ver:], start=ver + 1):
        if callable(step):
            conn.execute("BEGIN")
            step(conn)
            conn.execute(f"PRAGMA user_version = {i}")
            conn.commit()
        else:
            conn.executescript("BEGIN;" + step + f"; PRAGMA user_version = {i}; COMMIT;")


def backup(conn: sqlite3.Connection, dest: Path | None = None) -> Path:
    if dest is None:
        bdir = data_dir() / "backup"
        bdir.mkdir(exist_ok=True)
        dest = bdir / f"workmanager_{datetime.now():%Y%m%d_%H%M%S}.db"
    out = sqlite3.connect(str(dest))
    with out:
        conn.backup(out)
    out.close()
    return dest


def restore(src: Path) -> None:
    shutil.copyfile(src, db_path())
