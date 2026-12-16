"""대시보드 'E-Mail' 구역: 메일 계정(IMAP)을 연결해 받은편지함의 안 읽은 메일 수와 최근 메일을 보여 준다.

- Gmail · 네이버 · 다음(카카오) · 직접 입력(IMAP 서버) 지원. 비밀번호 대신 각 메일의 '앱 비밀번호'를 쓴다.
- 비밀번호는 Windows 에서는 DPAPI(이 PC · 이 Windows 사용자만 풀 수 있음)로 암호화해 QSettings 에 저장한다.
- 받은편지함은 읽기 전용으로 연다 (메일을 읽음으로 바꾸거나 지우지 않음). 읽음 표시만 사용자가 누를 때 바꾼다.
"""
from __future__ import annotations

import base64
import email
import imaplib
import ssl
import sys
import threading
import time
from dataclasses import dataclass
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from PySide6.QtCore import QObject, QSettings, Signal
from .dashlang import T

PROVIDERS = {   # 이름: (IMAP 서버, 웹메일 주소, 앱 비밀번호 안내 주소)
    "Gmail": ("imap.gmail.com", "https://mail.google.com/mail/u/0/#inbox", "https://myaccount.google.com/apppasswords"),
    "네이버": ("imap.naver.com", "https://mail.naver.com/", "https://help.naver.com/service/5640/contents/10044"),
    "다음 · 카카오": ("imap.daum.net", "https://mail.daum.net/", "https://cs.daum.net/faq/43/11328.html"),
    "직접 입력": ("", "", ""),
}
KEY = "mail/"


# 비밀번호 보관 -----------------------------------------------------------------
def _protect(raw: bytes) -> str:
    if sys.platform.startswith("win"):
        try:
            return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
        except OSError:
            pass
    return "b64:" + base64.b64encode(raw).decode()


def _unprotect(s: str) -> bytes:
    kind, _, data = s.partition(":")
    raw = base64.b64decode(data or "")
    if kind == "dpapi":
        return _dpapi(raw, False)
    return raw


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    inp = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError(T("DPAPI 실패"))
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


# 메일 ----------------------------------------------------------------------
# 보낸 곳 주소(도메인) → 알아보기 쉬운 이름 (이름만으로 구분이 안 될 때 옆에 붙임)
BRANDS = {"github.com": "GitHub", "saramin.co.kr": "사람인", "rememberapp.co.kr": "리멤버", "remember.co.kr": "리멤버",
          "google.com": "Google", "accounts.google.com": "Google", "jobkorea.co.kr": "잡코리아", "naver.com": "네이버",
          "kakao.com": "카카오", "daum.net": "다음", "linkedin.com": "LinkedIn", "microsoft.com": "Microsoft",
          "notion.so": "Notion", "slack.com": "Slack", "anthropic.com": "Anthropic", "wordpress.com": "WordPress",
          "coupang.com": "쿠팡", "toss.im": "토스"}


def brand(addr: str) -> str:
    dom = addr.rsplit("@", 1)[-1].lower() if "@" in addr else ""
    parts = dom.split(".")
    for i in range(len(parts) - 1):
        b = BRANDS.get(".".join(parts[i:]))
        if b:
            return T(b)
    if len(parts) >= 2:                      # mail.example.co.kr → Example
        core = parts[-3] if parts[-2] in ("co", "or", "ac", "go", "ne", "com") and len(parts) >= 3 else parts[-2]
        return core[:1].upper() + core[1:]
    return ""


def _html_text(h: str) -> str:
    import html
    import re
    h = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    return html.unescape(h)


def body_text(msg) -> str:
    """메일 본문을 읽기 좋은 글로 (text/plain 우선, 없으면 HTML 에서 글만)."""
    import re
    plain, htm = "", ""
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        try:
            raw = part.get_payload(decode=True) or b""
            txt = raw.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if part.get_content_type() == "text/plain" and not plain:
            plain = txt
        elif part.get_content_type() == "text/html" and not htm:
            htm = txt
    t = plain or _html_text(htm)
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t)
    return t.strip()


@dataclass
class Mail:
    uid: str
    sender: str
    subject: str
    when: float
    seen: bool
    addr: str = ""
    primary: bool = True

    @property
    def via(self) -> str:
        """이름 옆에 붙일 보낸 곳 (이름과 같으면 생략)."""
        b = brand(self.addr)
        return "" if not b or b.lower() in self.sender.lower() else b

    @property
    def tag(self) -> tuple[str, str]:
        """제목 앞의 [owner/repo] 같은 묶음 표시를 떼어 (표시, 나머지 제목)."""
        import re
        m = re.match(r"\s*\[([^\]]{1,60})\]\s*(.*)", self.subject)
        if not m:
            return "", self.subject
        return m.group(1).split("/")[-1], m.group(2) or self.subject

    def ago(self) -> str:
        d = time.time() - self.when
        if d < 3600:
            return T("{n}분 전", n=max(1, int(d // 60)))
        if d < 86400:
            return time.strftime("%H:%M", time.localtime(self.when))
        return time.strftime("%m/%d", time.localtime(self.when))


def _dec(v) -> str:
    try:
        return str(make_header(decode_header(v or ""))).strip()
    except Exception:
        return (v or "").strip()


class Mailbox(QObject):
    updated = Signal()
    body_ready = Signal(str)                 # uid (본문을 받아 self.bodies 에 넣음)

    def __init__(self):
        super().__init__()
        self.st = QSettings("WorkManager", "NexusHub")
        self.mails: list[Mail] = []
        self.unread = 0
        self.error = ""
        self.busy = False
        self.checked = 0.0
        self.bodies: dict[str, str] = {}
        self._body_busy: set[str] = set()

    # 계정 -----------------------------------------------------------------
    @property
    def address(self) -> str:
        return self.st.value(KEY + "address", "") or ""

    @property
    def provider(self) -> str:
        return self.st.value(KEY + "provider", "Gmail") or "Gmail"

    @property
    def host(self) -> str:
        return self.st.value(KEY + "host", "") or PROVIDERS.get(self.provider, ("",))[0]

    @property
    def webmail(self) -> str:
        return self.st.value(KEY + "web", "") or PROVIDERS.get(self.provider, ("", ""))[1]

    @property
    def is_gmail(self) -> bool:
        return "gmail" in self.host

    @property
    def primary_only(self) -> bool:
        """Gmail 에서 '기본(Primary)' 탭 메일만 볼지 (기본 켬)."""
        return self.is_gmail and self.st.value(KEY + "primary", "1") != "0"

    def set_primary_only(self, on: bool):
        self.st.setValue(KEY + "primary", "1" if on else "0")
        self.mails, self.unread = [], 0
        self.fetch()

    def connected(self) -> bool:
        return bool(self.address and self.st.value(KEY + "secret", ""))

    def save(self, provider, address, password, host="", web=""):
        self.st.setValue(KEY + "provider", provider)
        self.st.setValue(KEY + "address", address.strip())
        self.st.setValue(KEY + "host", host.strip())
        self.st.setValue(KEY + "web", web.strip())
        self.st.setValue(KEY + "secret", _protect(password.encode()))
        self.mails, self.unread, self.error = [], 0, ""

    def disconnect(self):
        for k in ("address", "secret", "host", "web"):
            self.st.remove(KEY + k)
        self.mails, self.unread, self.error = [], 0, ""
        self.updated.emit()

    # 받기 -----------------------------------------------------------------
    def _login(self) -> imaplib.IMAP4_SSL:
        pw = _unprotect(self.st.value(KEY + "secret", "")).decode()
        ctx = ssl.create_default_context()
        try:
            import truststore                   # 회사망 인증서도 믿도록 (Hub 가 이미 쓰는 패키지)
            ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        except Exception:
            pass
        m = imaplib.IMAP4_SSL(self.host, 993, ssl_context=ctx, timeout=20)
        m.login(self.address, pw)
        return m

    def test(self, provider, address, password, host="") -> str:
        """연결 시험. 성공하면 빈 문자열, 실패하면 이유."""
        host = host or PROVIDERS.get(provider, ("",))[0]
        try:
            m = imaplib.IMAP4_SSL(host, 993, ssl_context=ssl.create_default_context(), timeout=20)
            m.login(address.strip(), password)
            m.logout()
            return ""
        except imaplib.IMAP4.error as e:
            return T("로그인하지 못했습니다. 주소와 앱 비밀번호, IMAP 사용 설정을 확인하세요. ({e})", e=e)
        except OSError as e:
            return T("서버({host})에 연결하지 못했습니다: {e}", host=host, e=e)

    def fetch(self, limit=8):
        if self.busy or not self.connected():
            return
        self.busy = True

        def work():
            try:
                m = self._login()
                m.select("INBOX", readonly=True)
                prim_only = self.primary_only
                if prim_only:                       # Gmail 의 '기본' 탭: X-GM-RAW 로 찾기
                    crit = ("X-GM-RAW", '"category:primary"')
                    typ, d = m.uid("search", None, *crit)
                    if typ != "OK":
                        prim_only, crit = False, ("ALL",)
                else:
                    crit = ("ALL",)
                typ, d = m.uid("search", None, *crit) if not prim_only else (typ, d)
                uids = d[0].split()[-limit:] if typ == "OK" and d and d[0] else []
                typ, d = m.uid("search", None, "UNSEEN", *([] if crit == ("ALL",) else crit))
                unseen = set(d[0].split()) if typ == "OK" and d and d[0] else set()
                mails = []
                if uids:
                    typ, data = m.uid("fetch", b",".join(uids),
                                      "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                    for part in data:
                        if not isinstance(part, tuple):
                            continue
                        meta = part[0].decode(errors="ignore")
                        uid = meta.split("UID ")[1].split()[0].strip(")") if "UID " in meta else ""
                        msg = email.message_from_bytes(part[1])
                        name, addr = parseaddr(_dec(msg.get("From")))
                        try:
                            when = parsedate_to_datetime(msg.get("Date")).timestamp()
                        except Exception:
                            when = time.time()
                        mails.append(Mail(uid, name or addr, _dec(msg.get("Subject")) or T("(제목 없음)"), when,
                                          uid.encode() not in unseen, addr))
                m.logout()
                mails.sort(key=lambda x: -x.when)
                self.mails, self.unread, self.error = mails, len(unseen), ""
            except imaplib.IMAP4.error as e:
                self.error = T("로그인 실패 — 앱 비밀번호를 확인하세요 ({e})", e=e)
            except Exception as e:
                self.error = T("메일을 받지 못했습니다: {e}", e=e)
            self.busy = False
            self.checked = time.time()
            self.updated.emit()

        threading.Thread(target=work, daemon=True).start()

    def load_body(self, uid: str):
        """미리보기 본문 받기 (읽음으로 바뀌지 않게 읽기 전용 + PEEK). 받으면 body_ready."""
        if uid in self.bodies or uid in self._body_busy or not self.connected():
            return
        self._body_busy.add(uid)

        def work():
            try:
                m = self._login()
                m.select("INBOX", readonly=True)
                typ, data = m.uid("fetch", uid, "(BODY.PEEK[])")
                m.logout()
                raw = next((p[1] for p in data if isinstance(p, tuple)), b"")
                txt = body_text(email.message_from_bytes(raw)) if raw else ""
                self.bodies[uid] = txt[:4000] or T("(본문 없음)")
            except Exception as e:
                self.bodies[uid] = T("본문을 불러오지 못했습니다: {e}", e=e)
            self._body_busy.discard(uid)
            self.body_ready.emit(uid)

        threading.Thread(target=work, daemon=True).start()

    def mark_seen(self, uid: str):
        def work():
            try:
                m = self._login()
                m.select("INBOX")
                m.uid("store", uid, "+FLAGS", "(\\Seen)")
                m.logout()
            except Exception:
                return
            for x in self.mails:
                if x.uid == uid and not x.seen:
                    x.seen = True
                    self.unread = max(0, self.unread - 1)
            self.updated.emit()

        threading.Thread(target=work, daemon=True).start()
