"""온라인(Supabase) 회원 계정. app.auth.Accounts 와 같은 사용법."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time

from PySide6.QtCore import QSettings

from . import session
from .auth import AuthError, User, check_password, check_username
from .cloud import CloudError, Supabase
from hub.dashlang import T

EMAIL_DOMAIN = "users.nexus-app.com"   # 아이디 → 로그인용 이메일 (실제 메일은 보내지 않음)
OFFLINE_DAYS = 7                       # 인터넷이 끊겼을 때 마지막 로그인 정보로 들어갈 수 있는 기간


def _email(username: str) -> str:
    return f"{username.strip().lower()}@{EMAIL_DOMAIN}"


def _user(p: dict) -> User:
    return User(p["id"], p["username"], p.get("name") or "", p["role"], p["status"],
                (p.get("created_at") or "").replace("T", " ")[:19], _local(p.get("last_login")), p.get("note") or "",
                p.get("phone") or "", p.get("birth_date") or "", p.get("dept") or "")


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

    def __init__(self, url: str, key: str, app_id: str = "nexus"):
        self.sb = Supabase(url, key)
        self.sb.on_tokens = session.update_token
        self.sb.shared_refresh = lambda: session.read().get("refresh_token")
        self.app_id = app_id                 # 이 프로그램의 앱 id ('hub' 는 승인 없이 사용)
        self.settings = QSettings("WorkManager", "WorkManager")
        self.offline_user: User | None = None
        self.apps: set[str] | None = None    # 이 계정이 쓸 수 있는 앱 (None = 모두)
        self.requested: set[str] = set()     # 관리자에게 승인 요청해 둔 앱
        self.requests_ok = True              # 서버에 승인 요청 기능(app_requests)이 있는지
        self._device = secrets.token_hex(8)  # 이번 실행을 구분하는 값 (같은 계정을 여러 PC 에서 쓸 때)
        self._beat_lock = threading.Lock()
        self._beating = False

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
    def create(self, username: str, password: str, name: str = "", role="member", status="pending",
               profile: dict | None = None) -> User:
        username = (username or "").strip()
        check_username(username)
        check_password(password)
        if self._wrap(self.sb.rpc, "username_taken", p_username=username):
            raise AuthError(T("이미 사용 중인 아이디입니다."))
        meta = {"username": username, "name": name.strip()}
        if profile:     # 휴대폰 번호 · 생년월일 · 부서 (본인과 관리자만 볼 수 있음)
            meta.update({"phone": profile["phone"], "birth_date": profile["birth"], "dept": profile["dept"]})
        uid = self._wrap(self.sb.sign_up, _email(username), password, meta)
        if self.sb.access_token:          # 관리자가 회원 추가: 바로 사용 가능하게
            if status != "pending":
                self._wrap(self.sb.rpc, "admin_set_status", p_id=uid, p_status=status)
            if role == "admin":
                self._wrap(self.sb.rpc, "admin_set_role", p_id=uid, p_role="admin")
            return self.get(uid)
        return User(uid, username, name, role, "pending")

    def create_first_admin(self, username, password, name="", profile: dict | None = None) -> User:
        if self.count():
            raise AuthError(T("이미 계정이 있습니다. 로그인해 주세요."))
        self.create(username, password, name, profile=profile)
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
            raise AuthError(T("회원 정보가 없습니다. 관리자에게 문의하세요."))
        if u.status != "active":
            self.sb.sign_out()
            raise AuthError(T("관리자 승인 대기 중인 계정입니다.\n승인 후 로그인할 수 있습니다.")
                            if u.status == "pending" else T("사용이 정지된 계정입니다. 관리자에게 문의하세요."))
        self._check_app(u)
        try:
            self.sb.rpc("touch_login")
        except CloudError:
            pass
        self.offline_user = None
        self._remember(u, password)
        session.save(u.id, u.username, self.sb.refresh_token)   # 다른 앱도 로그인 없이 사용
        return u

    # 한 번 로그인 (Readystart Hub 공용 세션) ----------------------------------------
    def resume(self) -> User | None:
        """다른 앱(또는 지난번)에서 로그인한 상태를 이어받는다. 없거나 만료되면 None.

        계정은 있지만 이 앱 사용 승인이 없으면 AuthError.
        """
        d = session.read()
        rt = d.get("refresh_token")
        if not rt:
            return None
        try:
            self.sb.restore(rt)
        except CloudError as e:
            if not e.offline:          # 만료·로그아웃된 토큰
                session.clear()
            return None
        try:
            u = self.get(self.sb.user_id)
        except AuthError:
            return None
        if not u or u.status != "active":
            self.sb.access_token = self.sb.refresh_token = None
            session.clear()
            return None
        try:
            self._check_app(u)
        except AuthError:
            self.sb.access_token = self.sb.refresh_token = None   # 세션 파일은 그대로 (다른 앱은 계속 사용)
            raise
        try:
            self.sb.rpc("touch_login")
        except CloudError:
            pass
        self.offline_user = None
        return u

    def _load_apps(self, u: User | None = None):
        try:
            apps = self.sb.rpc("my_apps") or []
        except CloudError as e:
            if e.status == 404 or "my_apps" in str(e):
                # 서버에 앱 권한 기능이 아직 없음 → 관리자만 모든 앱, 회원은 승인 전까지 사용 불가 (사용자 결정 2026-12-10)
                self.apps = None if (u is not None and u.role == "admin") else set()
                return
            raise AuthError(str(e)) from None
        self.apps = None if "*" in apps else set(apps)

    # 승인 요청 (회원) · 승인 즉시 반영 -------------------------------------------------
    def _fetch_requested(self) -> set[str] | None:
        """내가 요청해 둔 앱. 서버에 기능이 없으면 None."""
        if not self.sb.user_id:
            return set()
        try:
            rows = self.sb.select("app_requests", f"select=app&user_id=eq.{self.sb.user_id}")
        except CloudError as e:
            if e.status == 404 or "app_requests" in str(e):
                return None
            raise
        return {r["app"] for r in rows or []}

    def _load_requests(self):
        try:
            req = self._fetch_requested()
        except CloudError:
            return
        self.requests_ok = req is not None
        self.requested = req or set()

    def fetch_access(self):
        """서버에서 지금 권한을 읽는다 (백그라운드 스레드에서 호출). (apps, requested) 를 돌려준다."""
        apps = self.sb.rpc("my_apps") or []
        return (None if "*" in apps else set(apps)), self._fetch_requested()

    def apply_access(self, apps, requested) -> list[str]:
        """fetch_access 결과를 반영하고, 새로 사용할 수 있게 된 앱 id 목록을 돌려준다."""
        before = self.apps
        self.apps = apps
        self.requests_ok = requested is not None
        self.requested = (requested or set()) - (apps or set())
        if apps is None:
            return [] if before is None else ["*"]
        return sorted(apps - (before or set())) if before is not None else []

    def is_requested(self, app_id: str) -> bool | None:
        """None = 요청 기능 없음, True = 요청함(대기 중), False = 아직 요청 안 함."""
        if not self.requests_ok:
            return None
        return app_id in self.requested

    def request_app(self, app_id: str):
        self._wrap(self.sb.rpc, "request_app", p_app=app_id)
        self.requested.add(app_id)

    def can_use(self, app_id: str) -> bool:
        return app_id == "hub" or self.apps is None or app_id in self.apps

    def _check_app(self, u: User):
        self._load_apps(u)
        self._load_requests()
        if not self.can_use(self.app_id):
            from .products import by_id
            p = by_id(self.app_id)
            name = p.name if p else self.app_id
            raise AuthError(T("{name} 사용 승인이 필요합니다.\n관리자에게 {name} 사용 권한을 요청해 주세요.", name=name))

    # 앱별 사용 권한 (관리자) -----------------------------------------------------------
    def grants(self) -> dict | None:
        """회원별 허용된 앱 {user_id: {app, ...}}. 서버에 기능이 없으면 None."""
        try:
            rows = self.sb.select("app_grants", "select=user_id,app")
        except CloudError as e:
            if e.status == 404:
                return None
            raise AuthError(str(e)) from None
        out: dict = {}
        for r in rows or []:
            out.setdefault(r["user_id"], set()).add(r["app"])
        return out

    def set_app_grant(self, actor, user_id, app: str, on: bool):
        self._wrap(self.sb.rpc, "admin_set_app_grant", p_id=user_id, p_app=app, p_on=on)

    def app_requests(self) -> list[dict] | None:
        """회원들의 앱 사용 승인 요청 [{user_id, app, requested_at}] (오래된 순). 서버에 기능이 없으면 None."""
        try:
            rows = self.sb.select("app_requests", "select=user_id,app,requested_at&order=requested_at.asc")
        except CloudError as e:
            if e.status == 404 or "app_requests" in str(e):
                return None
            raise AuthError(str(e)) from None
        for r in rows or []:
            r["requested_at"] = _local(r.get("requested_at")) or ""
        return rows or []

    # 실행 중 표시 (회원 관리의 '사용 중 / 로그아웃') ---------------------------------------
    def beat(self):
        """'Hub 실행 중' 신호 (1분마다 백그라운드 스레드에서). 실패하면 다음 번에 다시."""
        with self._beat_lock:
            if self.sb.access_token and self._beating:
                try:
                    self.sb.rpc("hub_beat", p_device=self._device, p_on=True)
                except CloudError:
                    pass

    def start_beat(self):
        self._beating = True

    def stop_beat(self):
        """Hub 를 닫거나 로그아웃할 때: 바로 로그아웃으로 보이게. 오래 기다리지 않는다 (실패해도 서버에서 곧 만료)."""
        if not self._beating:
            return
        self._beating = False
        got = self._beat_lock.acquire(timeout=2)     # 보내는 중인 신호가 종료 신호보다 늦게 도착하지 않게
        try:
            if self.sb.access_token:
                self.sb.rpc("hub_beat", _timeout=3, p_device=self._device, p_on=False)
        except CloudError:
            pass
        finally:
            if got:
                self._beat_lock.release()

    def online_ids(self) -> set | None:
        """지금 Hub 를 실행 중인 회원 id (관리자). 서버에 기능이 없으면 None."""
        try:
            return set(self.sb.rpc("admin_hub_online") or [])
        except CloudError as e:
            if e.status == 404 or "admin_hub_online" in str(e):
                return None
            raise AuthError(str(e)) from None

    def dismiss_request(self, actor, user_id, app: str):
        self._wrap(self.sb.rpc, "admin_dismiss_app_request", p_id=user_id, p_app=app)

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
        """모든 Readystart 앱에서 함께 로그아웃."""
        self.sb.sign_out()
        session.clear()
        self.offline_user = None
        self.apps = None
        self.requested = set()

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
            raise AuthError(T("현재 비밀번호가 올바르지 않습니다.") if not e.offline else str(e)) from None
        self._wrap(self.sb.update_password, new)
        self._remember(user, new)


def make_accounts(conn, app_id: str = "nexus"):
    """접속 정보가 있으면 온라인 계정, 없으면 이 PC 의 로컬 계정."""
    from . import cloud_config
    if cloud_config.SUPABASE_URL and cloud_config.SUPABASE_KEY:
        return OnlineAccounts(cloud_config.SUPABASE_URL, cloud_config.SUPABASE_KEY, app_id)
    from .auth import Accounts
    return Accounts(conn)
