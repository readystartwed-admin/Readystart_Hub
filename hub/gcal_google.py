"""구글 캘린더 'Google 로그인' 연결 (설치형 앱 OAuth).

- 브라우저에서 구글 계정으로 허용 → 이 PC 의 127.0.0.1:임시포트 로 돌아온 코드를 토큰으로 바꾼다 (PKCE S256).
- 권한: calendar.readonly (캘린더 목록 · 일정 읽기) + calendar.events (대시보드 달력에서 일정 추가 · Hub 에서 넣은 일정 지우기).
  2.9.12 까지는 읽기 권한만 받았으므로, 예전 로그인은 일정을 넣을 때 '다시 로그인' 으로 쓰기 권한을 한 번 더 받는다.
- 오래 쓰는 refresh token 은 Windows 계정으로 암호화(DPAPI)해 이 PC 의 QSettings 'gcal/google' 에만 저장.
- CLIENT_ID / CLIENT_SECRET 은 Google Cloud 의 'OAuth 클라이언트 (데스크톱 앱)' 값.
  설치형 앱의 client secret 은 구글 문서대로 비밀이 아니다 (앱 안에 넣어 배포해도 됨).
  둘 중 하나라도 비어 있으면 'Google 로그인' 단추를 숨기고 iCal 주소 방식만 보인다.
  개발용: 환경 변수 RSH_GCAL_CLIENT_ID / RSH_GCAL_CLIENT_SECRET 이 있으면 그것을 쓴다.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import http.server
import json
import os
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# Google Cloud 프로젝트 'Nexus' (conductive-set-517312-t6) 의 데스크톱 OAuth 클라이언트 'Nexus Desktop'.
CLIENT_ID = "760810661108-27f8r2i95kv6mku3ggut7ja67deq53nn.apps.googleusercontent.com"
# client secret 은 저장소(공개)에 두지 않는다: 빌드할 때 GitHub Actions Secret GCAL_CLIENT_SECRET 으로
# hub/_gcal_secret.py 를 만들어 exe 안에 넣는다 (.gitignore). 없으면 Google 로그인 단추가 숨는다.
try:
    from ._gcal_secret import CLIENT_SECRET
except ImportError:
    CLIENT_SECRET = ""

READ_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
WRITE_SCOPE = "https://www.googleapis.com/auth/calendar.events"
SCOPE = READ_SCOPE + " " + WRITE_SCOPE
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"
LOGIN_TIMEOUT = 300     # 브라우저에서 허용을 기다리는 시간(초)


class AuthExpired(Exception):
    """refresh token 이 만료 · 취소됨 → 다시 로그인해야 함."""


class NoWriteAccess(Exception):
    """예전(읽기 전용) 로그인이라 일정을 넣을 권한이 없음 → 다시 로그인."""


def client() -> tuple[str, str]:
    return (os.environ.get("RSH_GCAL_CLIENT_ID") or CLIENT_ID,
            os.environ.get("RSH_GCAL_CLIENT_SECRET") or CLIENT_SECRET)


def available() -> bool:
    cid, csec = client()
    return bool(cid and csec)


def _ctx():
    from .gcal import _ctx as c
    return c()


def _post(url: str, data: dict) -> dict:
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=_ctx()) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            info = json.loads(e.read().decode() or "{}")
        except ValueError:
            info = {}
        if info.get("error") in ("invalid_grant", "unauthorized_client"):
            raise AuthExpired(info.get("error_description") or info["error"]) from None
        raise RuntimeError(info.get("error_description") or info.get("error") or str(e)) from None


def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": "ReadystartHub-Calendar"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=_ctx()) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise AuthExpired("401") from None
        try:
            msg = json.loads(e.read().decode() or "{}").get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            msg = ""
        raise RuntimeError(msg or str(e)) from None


def _send(method: str, url: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "User-Agent": "ReadystartHub-Calendar",
                                          "Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=_ctx()) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise AuthExpired("401") from None
        try:
            msg = json.loads(e.read().decode() or "{}").get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            msg = ""
        if e.code == 403 and "insufficient" in msg.lower():
            raise NoWriteAccess(msg) from None
        if e.code == 410 and method == "DELETE":        # 이미 지워진 일정
            return {}
        raise RuntimeError(msg or str(e)) from None


# 로그인 -------------------------------------------------------------------------
_DONE_HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>Readystart Hub</title>
<style>body{{font-family:'Segoe UI','Malgun Gothic',sans-serif;background:#f5f5f5;display:flex;align-items:center;
justify-content:center;height:100vh;margin:0}}div{{background:#fff;padding:36px 44px;border-radius:14px;
box-shadow:0 4px 24px rgba(0,0,0,.08);text-align:center}}h1{{font-size:20px;margin:0 0 10px}}p{{color:#555;margin:0}}</style>
</head><body><div><h1>{title}</h1><p>{msg}</p></div></body></html>"""


def login(cancel: threading.Event | None = None, open_url=None) -> dict:
    """브라우저로 구글 로그인 → {'refresh_token', 'access_token', 'expires'} . 실패하면 RuntimeError.

    open_url(url) 로 브라우저를 연다 (기본: webbrowser.open). cancel 이 set 되면 멈춘다.
    """
    cid, csec = client()
    if not cid:
        raise RuntimeError("Google OAuth client id is not set")
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    got: dict = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in q and "error" not in q:          # favicon 등
                self.send_response(404)
                self.end_headers()
                return
            ok = q.get("state", [""])[0] == state and "code" in q
            if ok:
                got["code"] = q["code"][0]
                title, msg = "구글 캘린더가 연결되었습니다", "이 창을 닫고 Readystart Hub 로 돌아가세요."
            else:
                got["error"] = q.get("error", ["state"])[0]
                title, msg = "연결하지 못했습니다", "Readystart Hub 로 돌아가 다시 시도해 주세요."
            page = _DONE_HTML.format(title=title, msg=msg).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    srv.timeout = 0.5
    redirect = f"http://127.0.0.1:{srv.server_address[1]}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
        "access_type": "offline", "prompt": "consent select_account",
    })
    try:
        if open_url is None:
            import webbrowser
            webbrowser.open(url)
        else:
            open_url(url)
        end = time.time() + LOGIN_TIMEOUT
        while not got and time.time() < end and not (cancel and cancel.is_set()):
            try:
                srv.handle_request()
            except (OSError, socket.timeout):
                pass
    finally:
        srv.server_close()
    if cancel and cancel.is_set():
        raise RuntimeError("cancelled")
    if "code" not in got:
        raise RuntimeError(got.get("error") or "timeout")
    data = {"code": got["code"], "client_id": cid, "code_verifier": verifier,
            "redirect_uri": redirect, "grant_type": "authorization_code"}
    if csec:
        data["client_secret"] = csec
    tok = _post(TOKEN_URL, data)
    if not tok.get("refresh_token"):
        raise RuntimeError("no refresh token")
    return {"refresh_token": tok["refresh_token"], "access_token": tok.get("access_token", ""),
            "expires": time.time() + int(tok.get("expires_in", 3600)) - 60, "scope": tok.get("scope", "")}


def refresh(refresh_token: str) -> tuple[str, float]:
    cid, csec = client()
    data = {"refresh_token": refresh_token, "client_id": cid, "grant_type": "refresh_token"}
    if csec:
        data["client_secret"] = csec
    tok = _post(TOKEN_URL, data)
    return tok["access_token"], time.time() + int(tok.get("expires_in", 3600)) - 60


def revoke(token: str):
    try:
        _post(REVOKE_URL, {"token": token})
    except Exception:
        pass


# 캘린더 API ----------------------------------------------------------------------
def calendars(token: str) -> list[dict]:
    """[{'id', 'name', 'color', 'primary'}] — 내 캘린더 먼저, 그다음 이름 순."""
    out, page = [], ""
    while True:
        q = {"maxResults": 250, "minAccessRole": "reader"}
        if page:
            q["pageToken"] = page
        r = _get(f"{API}/users/me/calendarList?" + urllib.parse.urlencode(q), token)
        for c in r.get("items", []):
            out.append({"id": c["id"], "name": c.get("summaryOverride") or c.get("summary") or c["id"],
                        "color": c.get("backgroundColor", ""), "primary": bool(c.get("primary")),
                        "owner": c.get("accessRole") == "owner", "selected": bool(c.get("selected")),
                        "write": c.get("accessRole") in ("owner", "writer")})
        page = r.get("nextPageToken", "")
        if not page:
            break
    out.sort(key=lambda c: (not c["primary"], not c["owner"], c["name"].lower()))
    return out


def _local(v: dict) -> tuple[dt.datetime | dt.date, bool]:
    if "date" in v:
        return dt.date.fromisoformat(v["date"]), True
    s = v["dateTime"].replace("Z", "+00:00")
    return dt.datetime.fromisoformat(s).astimezone().replace(tzinfo=None), False


def events(token: str, cal_id: str, lo: dt.date, hi: dt.date) -> list[dict]:
    """lo ~ hi 사이 일정 (반복 일정은 구글이 회차별로 펼쳐 줌)."""
    tmin = dt.datetime.combine(lo, dt.time()).astimezone().isoformat()
    tmax = dt.datetime.combine(hi + dt.timedelta(days=1), dt.time()).astimezone().isoformat()
    out, page = [], ""
    while True:
        q = {"timeMin": tmin, "timeMax": tmax, "singleEvents": "true", "orderBy": "startTime", "maxResults": 2500}
        if page:
            q["pageToken"] = page
        r = _get(f"{API}/calendars/{urllib.parse.quote(cal_id, safe='')}/events?" + urllib.parse.urlencode(q), token)
        for e in r.get("items", []):
            if e.get("status") == "cancelled" or "start" not in e:
                continue
            try:
                s, all_day = _local(e["start"])
                en = _local(e["end"])[0] if "end" in e else None
            except (KeyError, ValueError):
                continue
            fmt = "%Y-%m-%d" if all_day else "%Y-%m-%dT%H:%M"
            out.append({"uid": e.get("iCalUID") or e.get("id", ""), "gid": e.get("id", ""), "title": e.get("summary", ""),
                        "start": s.strftime(fmt), "end": en.strftime(fmt) if en else "",
                        "all_day": all_day, "where": e.get("location", ""),
                        "note": e.get("description", "")})
        page = r.get("nextPageToken", "")
        if not page or len(out) > 5000:
            break
    return out


def event_body(title: str, start, end, all_day: bool, where: str = "", note: str = "") -> dict:
    """구글 일정 JSON. 종일이면 start · end 는 date (end 는 마지막 날), 아니면 내 PC 시간의 datetime."""
    b = {"summary": title}
    if where:
        b["location"] = where
    if note:
        b["description"] = note
    if all_day:
        b["start"] = {"date": start.isoformat()}
        b["end"] = {"date": (end + dt.timedelta(days=1)).isoformat()}      # 구글은 끝 날짜를 다음 날로 받는다
    else:
        b["start"] = {"dateTime": start.astimezone().isoformat()}
        b["end"] = {"dateTime": end.astimezone().isoformat()}
    return b


def insert_event(token: str, cal_id: str, body: dict) -> dict:
    """일정 추가 → 구글이 돌려준 일정 (id, iCalUID …)."""
    return _send("POST", f"{API}/calendars/{urllib.parse.quote(cal_id, safe='')}/events", token, body)


def delete_event(token: str, cal_id: str, event_id: str):
    _send("DELETE", f"{API}/calendars/{urllib.parse.quote(cal_id, safe='')}/events/"
                    f"{urllib.parse.quote(event_id, safe='')}", token)
