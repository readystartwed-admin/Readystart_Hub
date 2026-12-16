"""로그인 계정 관리.

비밀번호는 PBKDF2-SHA256 (+ 계정별 salt) 로 저장하고 원문은 저장하지 않는다.
role: admin(관리자) / member(회원),  status: pending(승인 대기) / active(사용 중) / suspended(정지)
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from dataclasses import dataclass
from hub.dashlang import T

ITERATIONS = 200_000
ROLE_LABEL = {"admin": "관리자", "member": "회원"}
STATUS_LABEL = {"pending": "승인 대기", "active": "사용 중", "suspended": "정지"}
USERNAME_RE = re.compile(r"^[A-Za-z0-9._@-]{3,32}$")


class AuthError(Exception):
    pass


@dataclass
class User:
    id: int
    username: str
    name: str
    role: str
    status: str
    created_at: str = ""
    last_login: str | None = None
    note: str = ""
    phone: str = ""
    birth: str = ""
    dept: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "admin" and self.status == "active"

    @property
    def display(self) -> str:
        return self.name or self.username


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS).hex()


def _row(r) -> User:
    return User(r["id"], r["username"], r["name"], r["role"], r["status"], r["created_at"] or "",
                r["last_login"], r["note"] or "")


def check_username(username: str):
    if not USERNAME_RE.match(username or ""):
        raise AuthError(T("아이디는 영문/숫자/._@- 로 3~32자여야 합니다."))


def check_profile(phone: str, birth: str, dept: str) -> dict:
    """가입 정보(휴대폰 번호·생년월일·부서) 확인 후 정리한 값을 돌려준다."""
    import datetime
    digits = re.sub(r"\D", "", phone or "")
    if not 9 <= len(digits) <= 12:
        raise AuthError(T("휴대폰 번호를 정확히 입력하세요. (예: 010-1234-5678)"))
    if len(digits) == 11:
        phone = f"{digits[:3]}-{digits[3:7]}-{digits[7:]}"
    elif len(digits) == 10:
        phone = f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
    else:
        phone = digits
    b = re.sub(r"\D", "", birth or "")
    try:
        d = datetime.date(int(b[:4]), int(b[4:6]), int(b[6:8])) if len(b) == 8 else None
    except ValueError:
        d = None
    if d is None or not 1900 <= d.year <= datetime.date.today().year:
        raise AuthError(T("생년월일을 정확히 입력하세요. (예: 1990-01-31)"))
    dept = (dept or "").strip()
    if not dept:
        raise AuthError(T("부서명을 입력하세요."))
    if len(dept) > 40:
        raise AuthError(T("부서명은 40자 이내로 입력하세요."))
    return {"phone": phone, "birth": d.isoformat(), "dept": dept}


def check_password(password: str):
    if len(password or "") < 6:
        raise AuthError(T("비밀번호는 6자 이상이어야 합니다."))


class Accounts:
    online = False

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    apps = None   # 이 PC 계정은 앱 권한 구분이 없다 (모든 앱 사용)

    def logout(self):
        pass

    def resume(self):
        return None

    def can_use(self, app_id: str) -> bool:
        return True

    def grants(self):
        return None

    # 조회 -------------------------------------------------------------------
    def count(self) -> int:
        return self.conn.execute("SELECT count(*) FROM users").fetchone()[0]

    def has_admin(self) -> bool:
        return self.conn.execute(
            "SELECT count(*) FROM users WHERE role='admin' AND status='active'").fetchone()[0] > 0

    def list(self) -> list[User]:
        rows = self.conn.execute(
            "SELECT * FROM users ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, "
            "CASE role WHEN 'admin' THEN 0 ELSE 1 END, username COLLATE NOCASE").fetchall()
        return [_row(r) for r in rows]

    def get(self, user_id: int) -> User | None:
        r = self.conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return _row(r) if r else None

    def pending_count(self) -> int:
        return self.conn.execute("SELECT count(*) FROM users WHERE status='pending'").fetchone()[0]

    # 가입 / 로그인 -------------------------------------------------------------
    def create(self, username: str, password: str, name: str = "", role="member", status="pending",
               profile: dict | None = None) -> User:   # profile: 이 PC 계정에는 저장하지 않음
        username = (username or "").strip()
        check_username(username)
        check_password(password)
        if self.conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise AuthError(T("이미 사용 중인 아이디입니다."))
        salt = secrets.token_hex(16)
        cur = self.conn.execute(
            "INSERT INTO users (username, name, pw_hash, salt, role, status) VALUES (?,?,?,?,?,?)",
            (username, (name or "").strip(), _hash(password, salt), salt, role, status))
        self.conn.commit()
        return self.get(cur.lastrowid)

    def create_first_admin(self, username, password, name="", profile: dict | None = None) -> User:
        if self.count():
            raise AuthError(T("이미 계정이 있습니다. 로그인해 주세요."))
        return self.create(username, password, name, role="admin", status="active")

    def login(self, username: str, password: str) -> User:
        r = self.conn.execute("SELECT * FROM users WHERE username=?", ((username or "").strip(),)).fetchone()
        if not r or not hmac.compare_digest(_hash(password or "", r["salt"]), r["pw_hash"]):
            raise AuthError(T("아이디 또는 비밀번호가 올바르지 않습니다."))
        if r["status"] == "pending":
            raise AuthError(T("관리자 승인 대기 중인 계정입니다.\n승인 후 로그인할 수 있습니다."))
        if r["status"] == "suspended":
            raise AuthError(T("사용이 정지된 계정입니다. 관리자에게 문의하세요."))
        self.conn.execute("UPDATE users SET last_login=datetime('now','localtime') WHERE id=?", (r["id"],))
        self.conn.commit()
        return self.get(r["id"])

    # 관리 (관리자 전용) ---------------------------------------------------------
    def _active_admins(self) -> int:
        return self.conn.execute(
            "SELECT count(*) FROM users WHERE role='admin' AND status='active'").fetchone()[0]

    def _guard_last_admin(self, target: User):
        if target.role == "admin" and target.status == "active" and self._active_admins() <= 1:
            raise AuthError(T("마지막 관리자 계정은 변경/정지/삭제할 수 없습니다."))

    def _require_admin(self, actor: User):
        cur = self.get(actor.id)
        if not cur or not cur.is_admin:
            raise AuthError(T("관리자만 사용할 수 있습니다."))

    def set_status(self, actor: User, user_id: int, status: str):
        self._require_admin(actor)
        target = self.get(user_id)
        if status != "active":
            if target.id == actor.id:
                raise AuthError(T("자기 계정은 정지할 수 없습니다."))
            self._guard_last_admin(target)
        self.conn.execute("UPDATE users SET status=? WHERE id=?", (status, user_id))
        self.conn.commit()

    def set_role(self, actor: User, user_id: int, role: str):
        self._require_admin(actor)
        target = self.get(user_id)
        if role != "admin":
            if target.id == actor.id:
                raise AuthError(T("자기 계정의 관리자 권한은 해제할 수 없습니다."))
            self._guard_last_admin(target)
        self.conn.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
        self.conn.commit()

    def set_name(self, actor: User, user_id: int, name: str, note: str | None = None):
        self._require_admin(actor)
        self.conn.execute("UPDATE users SET name=? WHERE id=?", (name.strip(), user_id))
        if note is not None:
            self.conn.execute("UPDATE users SET note=? WHERE id=?", (note, user_id))
        self.conn.commit()

    def reset_password(self, actor: User, user_id: int, new_password: str):
        self._require_admin(actor)
        check_password(new_password)
        salt = secrets.token_hex(16)
        self.conn.execute("UPDATE users SET pw_hash=?, salt=? WHERE id=?", (_hash(new_password, salt), salt, user_id))
        self.conn.commit()

    def delete(self, actor: User, user_id: int):
        self._require_admin(actor)
        target = self.get(user_id)
        if target.id == actor.id:
            raise AuthError(T("자기 계정은 삭제할 수 없습니다."))
        self._guard_last_admin(target)
        self.conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        self.conn.commit()

    # 본인 -------------------------------------------------------------------
    def change_own_password(self, user: User, old: str, new: str):
        r = self.conn.execute("SELECT * FROM users WHERE id=?", (user.id,)).fetchone()
        if not hmac.compare_digest(_hash(old or "", r["salt"]), r["pw_hash"]):
            raise AuthError(T("현재 비밀번호가 올바르지 않습니다."))
        check_password(new)
        salt = secrets.token_hex(16)
        self.conn.execute("UPDATE users SET pw_hash=?, salt=? WHERE id=?", (_hash(new, salt), salt, user.id))
        self.conn.commit()


def generate_temp_password() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(10))
