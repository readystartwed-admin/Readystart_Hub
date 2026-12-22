"""Supabase(온라인 회원 DB) 연결: Auth + REST(PostgREST) 를 urllib 로 직접 호출."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

from .fx import _ssl_context
from hub.dashlang import T


class CloudError(Exception):
    def __init__(self, msg: str, status: int = 0, offline=False):
        super().__init__(msg)
        self.status, self.offline = status, offline


_MESSAGES = {
    "Invalid login credentials": "아이디 또는 비밀번호가 올바르지 않습니다.",
    "User already registered": "이미 사용 중인 아이디입니다.",
    "Email not confirmed": "이메일 확인이 필요한 계정입니다. 관리자에게 문의하세요.",
    "Signups not allowed for this instance": "현재 회원가입이 막혀 있습니다. 관리자에게 문의하세요.",
}


class Supabase:
    def __init__(self, url: str, key: str):
        self.url, self.key = url.rstrip("/"), key
        self.ctx = _ssl_context()
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.expires_at = 0.0
        self.user_id: str | None = None
        self.on_tokens = None          # 토큰이 바뀔 때 호출 (공용 세션 파일 갱신)
        self.shared_refresh = None     # 다른 앱이 더 새 토큰으로 바꿔 놓았으면 그것을 돌려줌
        self._lock = threading.RLock() # 권한 확인(백그라운드)과 화면 작업이 토큰을 동시에 갱신하지 않게

    # 저수준 -----------------------------------------------------------------
    def _req(self, method: str, path: str, body=None, auth=True, headers=None, timeout=12):
        data = json.dumps(body).encode() if body is not None else None
        raw = self._raw(method, path, data, auth=auth, headers=headers, timeout=timeout)
        return json.loads(raw) if raw else None

    def _raw(self, method: str, path: str, data: bytes | None = None, auth=True, headers=None,
             ctype="application/json", timeout=12) -> bytes:
        h = {"apikey": self.key, "Content-Type": ctype, "Accept": "application/json"}
        if auth and self.access_token:
            with self._lock:
                self._ensure_fresh()
                tok = self.access_token
            if tok:
                h["Authorization"] = f"Bearer {tok}"
        h.update(headers or {})
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise CloudError(self._err_text(e.read()), e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise CloudError(T("온라인 회원 서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요."), offline=True) from e

    @staticmethod
    def _err_text(raw: bytes) -> str:
        try:
            j = json.loads(raw)
        except Exception:
            return raw.decode("utf-8", "replace")[:200] or T("서버 오류")
        msg = j.get("msg") or j.get("message") or j.get("error_description") or j.get("error") or str(j)
        if "duplicate key" in msg or "Database error saving new user" in msg:
            return T("이미 사용 중인 아이디입니다.")
        return T(_MESSAGES.get(msg, msg))

    def _ensure_fresh(self):
        if self.refresh_token and time.time() > self.expires_at - 60:
            tok, self.access_token = self.access_token, None
            cands = [self.refresh_token]
            shared = self.shared_refresh() if self.shared_refresh else None
            if shared and shared != self.refresh_token:
                cands.insert(0, shared)      # 다른 앱이 먼저 갱신했으면 그 토큰부터
            err = None
            for rt in cands:
                try:
                    self._store(self._req("POST", "/auth/v1/token?grant_type=refresh_token",
                                          {"refresh_token": rt}, auth=False))
                    return
                except CloudError as e:
                    err = e
                    if e.offline:
                        break
            self.access_token = tok
            raise err

    def restore(self, refresh_token: str):
        """저장된 로그인 유지 토큰으로 로그인 상태를 이어받는다."""
        self._store(self._req("POST", "/auth/v1/token?grant_type=refresh_token",
                              {"refresh_token": refresh_token}, auth=False))

    def _store(self, j):
        self.access_token = j["access_token"]
        self.refresh_token = j.get("refresh_token")
        self.expires_at = time.time() + int(j.get("expires_in", 3600))
        self.user_id = j["user"]["id"]
        if self.on_tokens:
            self.on_tokens(self.user_id, self.refresh_token)

    # Auth ------------------------------------------------------------------
    def sign_in(self, email: str, password: str):
        self._store(self._req("POST", "/auth/v1/token?grant_type=password",
                              {"email": email, "password": password}, auth=False))

    def sign_up(self, email: str, password: str, meta: dict) -> str:
        """계정 생성. 현재 로그인 상태(관리자 세션)는 바꾸지 않는다."""
        j = self._req("POST", "/auth/v1/signup", {"email": email, "password": password, "data": meta}, auth=False)
        uid = (j.get("user") or j).get("id")
        if not uid:
            raise CloudError(T("가입에 실패했습니다."))
        return uid

    def update_password(self, password: str):
        self._req("PUT", "/auth/v1/user", {"password": password})

    def sign_out(self):
        if self.access_token:
            try:
                self._req("POST", "/auth/v1/logout")
            except CloudError:
                pass
        self.access_token = self.refresh_token = self.user_id = None

    # REST ------------------------------------------------------------------
    def rpc(self, fn: str, _timeout: float = 12, **args):
        return self._req("POST", f"/rest/v1/rpc/{fn}", args, auth=bool(self.access_token), timeout=_timeout)

    def select(self, table: str, query: str):
        return self._req("GET", f"/rest/v1/{table}?{query}")
