"""온라인(Supabase) 회원 계정. app.auth.Accounts 와 같은 사용법."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from PySide6.QtCore import QSettings

from .auth import AuthError, User, check_password, check_username
from .cloud import CloudError, Supabase

EMAIL_DOMAIN = "users.nexus-app.com"   # 아이디 → 로그인용 이메일 (실제 메일은 보내지 않음)
OFFLINE_DAYS = 7                       # 인터넷이 끊겼을 때 마지막 로그인 정보로 들어갈 수 있는 기간


def _email(username: str) -> str:
    return f"{username.strip().lower()}@{EMAIL_DOMAIN}"


def _user(p: dict) -> User:
    return User(p["id"], p["username"], p.get("name") or "", p["role"], p["status"],
                (p.get("created_at") or "").replace("T", " ")[:19], _local(p.get("last_login")), p.get("note") or "")


def _local(ts: str | None) -> str | None:
    if not ts:
        return None
    from datetime import datetime
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return ts[:16]


class OnlineAccounts:
    online = True

    def __init__(self, url: str, key: str):
        self.sb = Supabase(url, key)
        self.settings = QSettings("WorkManager", "WorkManager")
        self.offline_user: User | None = None

    def _wrap(self, fn, *a, **k):
        try:
            return fn(*a, **k)
        except CloudError as e:
            raise AuthError(str(e)) from None

    # 조회 -------------------------------------------------------------------
    def count(self) -> int:
        try:
            return 1 if self.sb.rpc("has_any_user") else 0
        except CloudError:
            return 1          # 연결 안 되면 로그인 화면 (오프라인 로그인 시도 가능)

    def list(self) -> list[User]:
        rows = self._wrap(self.sb.select, "profiles", "select=*&order=username.asc")
        users = [_user(r) for r in rows]
        users.sort(key=lambda u: (u.status != "pending", u.role != "admin", u.username.lower()))
        return users

    def get(self, user_id) -> User | None:
        if self.offline_user and user_id == self.offline_user.id:
            return self.offline_user
        rows = self._wrap(self.sb.select, "profiles", f"select=*&id=eq.{user_id}")
        return _user(rows[0]) if rows else None

    def pending_count(self) -> int:
        try:
            return sum(u.status == "pending" for u in self.list())
        except AuthError:
            return 0

    # 가입 / 로그인 -------------------------------------------------------------
    def create(self, username: str, password: str, name: str = "", role="member", status="pending") -> User:
        username = (username or "").strip()
        check_username(username)
        check_password(password)
        if self._wrap(self.sb.rpc, "username_taken", p_username=username):
            raise AuthError("이미 사용 중인 아이디입니다.")
        uid = self._wrap(self.sb.sign_up, _email(username), password, {"username": username, "name": name.strip()})
        if self.sb.access_token:          # 관리자가 회원 추가: 바로 사용 가능하게
            if status != "pending":
                self._wrap(self.sb.rpc, "admin_set_status", p_id=uid, p_status=status)
            if role == "admin":
                self._wrap(self.sb.rpc, "admin_set_role", p_id=uid, p_role="admin")
            return self.get(uid)
        return User(uid, username, name, role, "pending")

    def create_first_admin(self, username, password, name="") -> User:
        if self.count():
            raise AuthError("이미 계정이 있습니다. 로그인해 주세요.")
        self.create(username, password, name)
        return self.login(username, password)    # 첫 계정은 서버에서 관리자로 지정됨

    def login(self, username: str, password: str) -> User:
        username = (username or "").strip()
        try:
            self.sb.sign_in(_email(username), password)
        except CloudError as e:
            if e.offline:
                return self._offline_login(username, password, str(e))
            raise AuthError(str(e)) from None
        u = self.get(self.sb.user_id)
        if not u:
            self.sb.sign_out()
            raise AuthError("회원 정보가 없습니다. 관리자에게 문의하세요.")
        if u.status != "active":
            self.sb.sign_out()
            raise AuthError("관리자 승인 대기 중인 계정입니다.\n승인 후 로그인할 수 있습니다."
                            if u.status == "pending" else "사용이 정지된 계정입니다. 관리자에게 문의하세요.")
        try:
            self.sb.rpc("touch_login")
        except CloudError:
            pass
        self.offline_user = None
        self._remember(u, password)
        return u

    # 인터넷이 끊긴 경우: 이 PC 에서 최근 성공한 로그인으로만 허용 (회원 관리는 불가)
    def _remember(self, u: User, password: str):
        salt = secrets.token_hex(16)
        h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
        data = {"id": u.id, "username": u.username, "name": u.name, "role": u.role, "salt": salt, "hash": h,
                "at": time.time()}
        self.settings.setValue(f"offline/{u.username.lower()}", json.dumps(data))

    def _offline_login(self, username, password, reason) -> User:
        raw = self.settings.value(f"offline/{username.lower()}", "")
        if raw:
            d = json.loads(raw)
            h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(d["salt"]), 200_000).hex()
            if hmac.compare_digest(h, d["hash"]) and time.time() - d["at"] < OFFLINE_DAYS * 86400:
                self.offline_user = User(d["id"], d["username"], d["name"], "member", "active")
                return self.offline_user
        raise AuthError(reason)

    def logout(self):
        self.sb.sign_out()
        self.offline_user = None

    # 관리 (관리자 전용, 서버에서도 확인) ---------------------------------------------
    def set_status(self, actor, user_id, status):
        self._wrap(self.sb.rpc, "admin_set_status", p_id=user_id, p_status=status)

    def set_role(self, actor, user_id, role):
        self._wrap(self.sb.rpc, "admin_set_role", p_id=user_id, p_role=role)

    def set_name(self, actor, user_id, name, note=None):
        self._wrap(self.sb.rpc, "admin_set_profile", p_id=user_id, p_name=name.strip(), p_note=note)

    def reset_password(self, actor, user_id, new_password):
        check_password(new_password)
        self._wrap(self.sb.rpc, "admin_reset_password", p_id=user_id, p_password=new_password)

    def delete(self, actor, user_id):
        self._wrap(self.sb.rpc, "admin_delete_user", p_id=user_id)

    def change_own_password(self, user, old, new):
        check_password(new)
        try:
            self.sb.sign_in(_email(user.username), old)
        except CloudError as e:
            raise AuthError("현재 비밀번호가 올바르지 않습니다." if not e.offline else str(e)) from None
        self._wrap(self.sb.update_password, new)
        self._remember(user, new)


def make_accounts(conn):
    """접속 정보가 있으면 온라인 계정, 없으면 이 PC 의 로컬 계정."""
    from . import cloud_config
    if cloud_config.SUPABASE_URL and cloud_config.SUPABASE_KEY:
        return OnlineAccounts(cloud_config.SUPABASE_URL, cloud_config.SUPABASE_KEY)
    from .auth import Accounts
    return Accounts(conn)
