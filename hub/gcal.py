"""대시보드 캘린더 ↔ 구글 캘린더 연동.

- 구글 캘린더 설정의 'iCal 형식의 비공개 주소'(.ics)를 넣으면 그 일정을 읽어 온다. 여러 캘린더는 한 줄에 하나씩.
  로그인 · 앱 등록이 필요 없고, 구글 캘린더를 바꾸지 않는다 (읽기만).
- 주소는 비밀번호처럼 다룬다: Windows 계정으로 암호화(DPAPI)해서 이 PC 의 QSettings 'gcal/urls' 에만 저장.
- 마지막으로 받은 일정은 'gcal/cache' 에 두어, 인터넷이 없을 때도 보인다.
- 또는 'Google 로그인' (gcal_google.py): 구글 계정으로 허용하면 캘린더 목록이 나오고, 체크한 캘린더만 읽는다.
  refresh token 은 DPAPI 로 암호화해 'gcal/google', 고른 캘린더는 'gcal/gcals'. 두 방식을 같이 써도 된다.
- 달력에서 날짜를 눌러 일정 추가 (add_event): 'Google 로그인' 으로 쓰기 권한이 있으면 고른 구글 캘린더에 넣고,
  아니면 'Hub 내 일정' 으로 이 PC 의 QSettings 'gcal/local' 에만 저장한다 (iCal 주소 방식은 읽기만 되므로).
- 반복 일정(RRULE: 매일 · 매주(요일) · 매월(날짜 · n째 요일) · 매년, INTERVAL · COUNT · UNTIL · EXDATE)은 오늘 앞뒤로 펼친다.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import ssl
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass

from PySide6.QtCore import QObject, QSettings, Signal

from . import gcal_google as gg
from .dashlang import T
from .mailbox import _protect, _unprotect

KEY = "gcal/"
SETTINGS_URL = "https://calendar.google.com/calendar/r/settings"
WEB_URL = "https://calendar.google.com/calendar/r"
LOCAL = "hub-local"            # Hub 에만 저장한 내 일정의 캘린더 id
LOCAL_COLOR = "#7b61ff"
BACK, AHEAD = 62, 120          # 오늘 기준 앞뒤로 펼칠 날 수


@dataclass
class Event:
    uid: str
    title: str
    start: str                 # "YYYY-MM-DD" (종일) 또는 "YYYY-MM-DDTHH:MM" (내 PC 시간)
    end: str = ""
    all_day: bool = False
    where: str = ""
    note: str = ""             # 설명
    cal: str = ""              # 캘린더 이름 (예: 대한민국의 휴일)
    color: str = ""            # 캘린더 색
    cid: str = ""              # 캘린더 id (보일지 말지 고를 때). Hub 내 일정은 LOCAL
    gid: str = ""              # 구글 일정 id (지울 때)

    @property
    def day(self) -> str:
        return self.start[:10]

    @property
    def days(self) -> list[str]:
        """이 일정이 걸쳐 있는 날 전부 (여러 날 일정은 시작일 ~ 마지막 날). 종일 일정의 끝 날짜는 다음 날이라 뺀다."""
        try:
            s = dt.date.fromisoformat(self.start[:10])
            if not self.end:
                return [self.day]
            e = dt.date.fromisoformat(self.end[:10])
            if self.all_day or self.end[11:16] in ("", "00:00"):
                e -= dt.timedelta(days=1)
        except ValueError:
            return [self.day]
        n = min(max((e - s).days, 0), 366)
        return [(s + dt.timedelta(days=i)).isoformat() for i in range(n + 1)]

    @property
    def hm(self) -> str:
        return "" if self.all_day else self.start[11:16]

    @property
    def key(self) -> str:      # 체크(끝냄) 표시용
        return f"{self.uid}|{self.start}"


# iCal 읽기 ---------------------------------------------------------------------
def _lines(text: str) -> list[str]:
    out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        elif raw:
            out.append(raw)
    return out


def _unescape(v: str) -> str:
    return v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _when(value: str, params: dict) -> tuple[dt.datetime | dt.date, bool]:
    """DTSTART 값 → (내 PC 시간 datetime 또는 date, 종일 여부)."""
    v = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        return dt.date(int(v[:4]), int(v[4:6]), int(v[6:8])), True
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        return d.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None), False
    tz = params.get("TZID")
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return d.replace(tzinfo=ZoneInfo(tz)).astimezone().replace(tzinfo=None), False
        except Exception:
            pass                       # 시간대 자료가 없으면 내 PC 시간으로 본다
    return d, False


_DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _nth_weekday(y, m, wd, n):
    """y년 m월의 n째(음수면 끝에서) wd 요일."""
    import calendar
    days = [d for d in calendar.Calendar().itermonthdates(y, m) if d.month == m and d.weekday() == wd]
    try:
        return days[n - 1] if n > 0 else days[n]
    except IndexError:
        return None


def _expand(start, rule: str, lo: dt.date, hi: dt.date, ex: set) -> list:
    """반복 규칙을 lo ~ hi 사이 날짜(또는 시각)로 펼친다."""
    r = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    freq = r.get("FREQ", "")
    step = max(1, int(r.get("INTERVAL", "1") or 1))
    count = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else None
    until = None
    if r.get("UNTIL"):
        u, _ = _when(r["UNTIL"], {})
        until = u if isinstance(u, dt.date) and not isinstance(u, dt.datetime) else u.date()
    byday = [x for x in r.get("BYDAY", "").split(",") if x]
    bymd = [int(x) for x in r.get("BYMONTHDAY", "").split(",") if x.lstrip("-").isdigit()]
    d0 = start.date() if isinstance(start, dt.datetime) else start
    tm = start.time() if isinstance(start, dt.datetime) else None

    def mk(d):
        return dt.datetime.combine(d, tm) if tm is not None else d

    out, n = [], 0
    cands_by_period = []
    if freq == "DAILY":
        def gen():
            d = d0
            while True:
                yield [d]
                d += dt.timedelta(days=step)
    elif freq == "WEEKLY":
        wds = sorted(_DAYS.index(x[-2:]) for x in byday) or [d0.weekday()]

        def gen():
            wk = d0 - dt.timedelta(days=d0.weekday())
            while True:
                yield [wk + dt.timedelta(days=w) for w in wds]
                wk += dt.timedelta(weeks=step)
    elif freq == "MONTHLY":
        def gen():
            y, m = d0.year, d0.month
            while True:
                ds = []
                if byday:
                    for x in byday:
                        mm = re.fullmatch(r"([+-]?\d*)([A-Z]{2})", x)
                        if mm:
                            k = int(mm.group(1) or 1)
                            d = _nth_weekday(y, m, _DAYS.index(mm.group(2)), k)
                            if d:
                                ds.append(d)
                else:
                    import calendar
                    last = calendar.monthrange(y, m)[1]
                    for md in (bymd or [d0.day]):
                        day = md if md > 0 else last + md + 1
                        if 1 <= day <= last:
                            ds.append(dt.date(y, m, day))
                yield sorted(ds)
                m += step
                y += (m - 1) // 12
                m = (m - 1) % 12 + 1
    elif freq == "YEARLY":
        def gen():
            y = d0.year
            while True:
                try:
                    yield [d0.replace(year=y)]
                except ValueError:
                    yield []
                y += step
    else:
        return [start] if lo <= d0 <= hi else []
    for period in gen():
        stop = False
        for d in period:
            if d < d0:
                continue
            if (until and d > until) or d > hi:
                stop = True
                break
            n += 1
            if count is not None and n > count:
                stop = True
                break
            if d >= lo and d not in ex:
                out.append(mk(d))
        if stop or len(out) > 500:
            break
        cands_by_period.append(1)
        if len(cands_by_period) > 5000:
            break
    return out


def parse_ics(text: str, today: dt.date | None = None) -> list[Event]:
    today = today or dt.date.today()
    lo, hi = today - dt.timedelta(days=BACK), today + dt.timedelta(days=AHEAD)
    raw_events, cur = [], None
    cal_name = ""
    for line in _lines(text):
        if cur is None and line.startswith("X-WR-CALNAME:"):
            cal_name = _unescape(line.split(":", 1)[1])
        if line == "BEGIN:VEVENT":
            cur = {"EXDATE": []}
            continue
        if line == "END:VEVENT":
            if cur is not None:
                raw_events.append(cur)
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        head, value = line.split(":", 1)
        name, *ps = head.split(";")
        params = dict(p.split("=", 1) for p in ps if "=" in p)
        if name == "EXDATE":
            for v in value.split(","):
                try:
                    w, _ = _when(v, params)
                    cur["EXDATE"].append(w.date() if isinstance(w, dt.datetime) else w)
                except ValueError:
                    pass
        elif name in ("DTSTART", "DTEND", "RECURRENCE-ID"):
            cur[name] = (value, params)
        else:
            cur[name] = value
    # 반복 일정 중 따로 고친 회차(RECURRENCE-ID)는 원래 회차를 빼고 고친 것만 쓴다
    moved: dict[str, set] = {}
    for e in raw_events:
        if "RECURRENCE-ID" in e:
            try:
                w, _ = _when(*e["RECURRENCE-ID"])
                moved.setdefault(e.get("UID", ""), set()).add(w.date() if isinstance(w, dt.datetime) else w)
            except ValueError:
                pass
    out: list[Event] = []
    for e in raw_events:
        if e.get("STATUS", "").upper() == "CANCELLED" or "DTSTART" not in e:
            continue
        try:
            start, all_day = _when(*e["DTSTART"])
            end = _when(*e["DTEND"])[0] if "DTEND" in e else None
        except ValueError:
            continue
        dur = (end - start) if end is not None else None
        uid = e.get("UID", "")
        title = _unescape(e.get("SUMMARY", "")) or T("(제목 없음)")
        where = _unescape(e.get("LOCATION", ""))
        note = _unescape(e.get("DESCRIPTION", ""))
        if "RRULE" in e and "RECURRENCE-ID" not in e:
            starts = _expand(start, e["RRULE"], lo, hi, set(e["EXDATE"]) | moved.get(uid, set()))
        else:
            d = start.date() if isinstance(start, dt.datetime) else start
            starts = [start] if lo <= d <= hi else []
        for s in starts:
            fmt = "%Y-%m-%d" if all_day else "%Y-%m-%dT%H:%M"
            en = (s + dur).strftime(fmt) if dur is not None else ""
            out.append(Event(uid, title, s.strftime(fmt), en, all_day, where, note, cal_name))
    out.sort(key=lambda x: (x.start, x.title))
    return out


# 받기 ---------------------------------------------------------------------------
def _ctx():
    try:
        import truststore                       # 회사망 인증서도 믿도록
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def clean_url(u: str) -> str:
    u = u.strip()
    if u.startswith("webcal://"):
        u = "https://" + u[len("webcal://"):]
    return u


def download(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ReadystartHub-Calendar"})
    with urllib.request.urlopen(req, timeout=20, context=_ctx()) as r:
        return r.read(8 * 1024 * 1024).decode("utf-8", errors="replace")


class GCal(QObject):
    updated = Signal()
    saved = Signal(str)        # 일정 추가 · 삭제 결과: "" = 성공, 아니면 오류 글 (예: "write" = 쓰기 권한 없음)

    def __init__(self):
        super().__init__()
        self.st = QSettings("WorkManager", "NexusHub")
        self.error = ""
        self.busy = False
        self.checked = 0.0
        try:
            self.events = [Event(**{k: v for k, v in x.items() if k in Event.__dataclass_fields__}) for x in json.loads(self.st.value(KEY + "cache", "[]") or "[]")]
        except (ValueError, TypeError):
            self.events = []

    def urls(self) -> list[str]:
        s = self.st.value(KEY + "urls", "") or ""
        if not s:
            return []
        try:
            return [u for u in _unprotect(s).decode().split("\n") if u.strip()]
        except Exception:
            return []

    # Google 로그인 ----------------------------------------------------------
    def _gacct(self) -> dict:
        s = self.st.value(KEY + "google", "") or ""
        if not s:
            return {}
        try:
            return json.loads(_unprotect(s).decode())
        except Exception:
            return {}

    def google_email(self) -> str:
        return self._gacct().get("email", "")

    def google_connected(self) -> bool:
        return bool(self._gacct().get("refresh_token"))

    def google_expired(self) -> bool:
        return bool(self._gacct().get("expired"))

    def google_calendars(self) -> list[dict]:
        """고른 캘린더 [{'id', 'name', 'color'}]."""
        try:
            return json.loads(self.st.value(KEY + "gcals", "[]") or "[]")
        except (ValueError, TypeError):
            return []

    def google_save(self, tok: dict, email: str = ""):
        self._access = (tok.get("access_token", ""), tok.get("expires", 0.0))
        acct = {"refresh_token": tok["refresh_token"], "email": email, "scope": tok.get("scope", "")}
        self.st.setValue(KEY + "google", _protect(json.dumps(acct).encode()))
        self.error = ""

    def google_set_calendars(self, cals: list[dict]):
        keep = [{"id": c["id"], "name": c.get("name", ""), "color": c.get("color", ""), "write": c.get("write", True)}
                for c in cals]
        self.st.setValue(KEY + "gcals", json.dumps(keep, ensure_ascii=False))

    def google_token(self) -> str:
        """쓸 수 있는 access token (필요하면 refresh). 만료 · 취소면 gg.AuthExpired."""
        tok, exp = getattr(self, "_access", ("", 0.0))
        if tok and time.time() < exp:
            return tok
        acct = self._gacct()
        if not acct.get("refresh_token"):
            raise gg.AuthExpired("not signed in")
        try:
            tok, exp = gg.refresh(acct["refresh_token"])
        except gg.AuthExpired:
            acct["expired"] = True
            self.st.setValue(KEY + "google", _protect(json.dumps(acct).encode()))
            raise
        if acct.pop("expired", None):
            self.st.setValue(KEY + "google", _protect(json.dumps(acct).encode()))
        self._access = (tok, exp)
        return tok

    def google_disconnect(self):
        acct = self._gacct()
        if acct.get("refresh_token"):
            threading.Thread(target=gg.revoke, args=(acct["refresh_token"],), daemon=True).start()
        for k in ("google", "gcals"):
            self.st.remove(KEY + k)
        self._access = ("", 0.0)

    def google_can_write(self) -> bool:
        """일정을 넣을 권한까지 받은 로그인인지 (2.9.12 이전 로그인은 읽기 전용)."""
        a = self._gacct()
        return bool(a.get("refresh_token")) and not a.get("expired") and gg.WRITE_SCOPE in a.get("scope", "")

    def writable_calendars(self) -> list[dict]:
        """일정을 넣을 수 있는 고른 구글 캘린더 (휴일 · 생일 · 남의 읽기 전용 캘린더는 뺀다)."""
        if not self.google_can_write():
            return []
        return [c for c in self.google_calendars()
                if c.get("write", "#holiday@" not in c["id"] and "#contacts@" not in c["id"])]

    # Hub 내 일정 (이 PC) -------------------------------------------------------
    def local_events(self) -> list[Event]:
        try:
            raw = json.loads(self.st.value(KEY + "local", "[]") or "[]")
            return [Event(**{k: v for k, v in x.items() if k in Event.__dataclass_fields__}) for x in raw]
        except (ValueError, TypeError):
            return []

    def _set_local(self, evs: list[Event]):
        self.st.setValue(KEY + "local", json.dumps([asdict(x) for x in evs], ensure_ascii=False))

    # 일정 추가 · 삭제 -----------------------------------------------------------
    def add_event(self, cal_id: str, title: str, start, end, all_day: bool, where="", note="", cal_name="", color=""):
        """일정 추가. start/end 는 종일이면 date (end = 마지막 날), 아니면 datetime. 끝나면 saved 신호."""
        fmt = (lambda d: d.isoformat()) if all_day else (lambda d: d.strftime("%Y-%m-%dT%H:%M"))
        # Event.end 는 구글처럼: 종일이면 마지막 날 다음 날
        end_s = (end + dt.timedelta(days=1)).isoformat() if all_day else fmt(end)
        if cal_id == LOCAL:
            ev = Event(uid="hub-" + secrets.token_hex(8), title=title, start=fmt(start), end=end_s, all_day=all_day,
                       where=where, note=note, cal=cal_name, color=color or LOCAL_COLOR, cid=LOCAL)
            self._set_local(self.local_events() + [ev])
            self.saved.emit("")
            self.updated.emit()
            return

        def work():
            try:
                tok = self.google_token()
                r = gg.insert_event(tok, cal_id, gg.event_body(title, start, end, all_day, where, note))
                ev = Event(uid=r.get("iCalUID") or r.get("id", ""), gid=r.get("id", ""), title=title, start=fmt(start),
                           end=end_s, all_day=all_day, where=where, note=note, cal=cal_name, color=color, cid=cal_id)
                self.events = sorted(self.events + [ev], key=lambda x: (x.start, x.title))
                self.st.setValue(KEY + "cache", json.dumps([asdict(x) for x in self.events], ensure_ascii=False))
                self.saved.emit("")
                self.updated.emit()
            except gg.NoWriteAccess:
                self._drop_write_scope()
                self.saved.emit("write")
            except gg.AuthExpired:
                self.saved.emit(T("구글 로그인이 만료되었습니다. '구글 캘린더 연결' 에서 다시 로그인해 주세요."))
            except Exception as e:
                self.saved.emit(T("일정을 넣지 못했습니다: {e}", e=e))

        threading.Thread(target=work, daemon=True).start()

    def can_delete(self, e: Event) -> bool:
        if e.cid == LOCAL:
            return True
        return bool(e.gid) and any(c["id"] == e.cid for c in self.writable_calendars())

    def delete_event(self, e: Event):
        if e.cid == LOCAL:
            self._set_local([x for x in self.local_events() if x.uid != e.uid])
            self.saved.emit("")
            self.updated.emit()
            return

        def work():
            try:
                gg.delete_event(self.google_token(), e.cid, e.gid)
                self.events = [x for x in self.events if not (x.gid == e.gid and x.cid == e.cid)]
                self.st.setValue(KEY + "cache", json.dumps([asdict(x) for x in self.events], ensure_ascii=False))
                self.saved.emit("")
                self.updated.emit()
            except gg.NoWriteAccess:
                self._drop_write_scope()
                self.saved.emit("write")
            except Exception as ex:
                self.saved.emit(T("일정을 지우지 못했습니다: {e}", e=ex))

        threading.Thread(target=work, daemon=True).start()

    def _drop_write_scope(self):
        acct = self._gacct()
        if acct:
            acct["scope"] = gg.READ_SCOPE
            self.st.setValue(KEY + "google", _protect(json.dumps(acct).encode()))

    # 공통 ------------------------------------------------------------------
    def connected(self) -> bool:
        return bool(self.urls()) or self.google_connected()

    def save(self, urls: list[str]):
        urls = [clean_url(u) for u in urls if u.strip()]
        if urls:
            self.st.setValue(KEY + "urls", _protect("\n".join(urls).encode()))
        else:
            self.st.remove(KEY + "urls")
        self.error = ""

    def disconnect(self):
        self.google_disconnect()
        for k in ("urls", "cache"):
            self.st.remove(KEY + k)
        self.events, self.error = [], ""
        self.updated.emit()

    @staticmethod
    def test(urls: list[str]) -> str:
        """연결 확인: 틀리면 오류 글, 맞으면 ""."""
        for u in urls:
            u = clean_url(u)
            if not u.startswith("https://"):
                return T("주소는 https:// 로 시작해야 합니다: {u}", u=u[:60])
            try:
                text = download(u)
            except Exception as e:
                return T("캘린더 주소를 읽지 못했습니다: {e}", e=e)
            if "BEGIN:VCALENDAR" not in text:
                return T("캘린더(iCal) 주소가 아닙니다. 'iCal 형식의 비공개 주소' 를 복사해 넣으세요.")
        return ""

    def fetch(self):
        if self.busy or not self.connected():
            return
        self.busy = True
        urls = self.urls()
        gcals = self.google_calendars() if self.google_connected() else []

        def work():
            evs, err = [], ""
            for u in urls:
                try:
                    evs += parse_ics(download(u))
                except Exception as e:
                    err = T("구글 캘린더를 받지 못했습니다: {e}", e=e)
            if gcals:
                today = dt.date.today()
                lo, hi = today - dt.timedelta(days=BACK), today + dt.timedelta(days=AHEAD)
                try:
                    tok = self.google_token()
                    for c in gcals:
                        for x in gg.events(tok, c["id"], lo, hi):
                            x["title"] = x["title"] or T("(제목 없음)")
                            x["cal"], x["color"], x["cid"] = c.get("name", ""), c.get("color", ""), c["id"]
                            evs.append(Event(**x))
                except gg.AuthExpired:
                    err = T("구글 로그인이 만료되었습니다. '구글 캘린더 연결' 에서 다시 로그인해 주세요.")
                except Exception as e:
                    err = T("구글 캘린더를 받지 못했습니다: {e}", e=e)
            if evs or not err:
                seen, uniq = set(), []          # 같은 캘린더를 두 방식으로 넣었을 때 한 번만
                for x in evs:
                    if (x.key, x.title) not in seen:
                        seen.add((x.key, x.title))
                        uniq.append(x)
                evs = uniq
                evs.sort(key=lambda x: (x.start, x.title))
                self.events = evs
                self.st.setValue(KEY + "cache", json.dumps([asdict(x) for x in evs], ensure_ascii=False))
            self.error = err
            self.busy = False
            self.checked = time.time()
            self.updated.emit()

        threading.Thread(target=work, daemon=True).start()

    def hidden(self) -> set[str]:
        """보이지 않게 끈 캘린더 id."""
        try:
            return set(json.loads(self.st.value(KEY + "hidden", "[]") or "[]"))
        except (ValueError, TypeError):
            return set()

    def set_hidden(self, cid: str, hide: bool):
        h = self.hidden()
        (h.add if hide else h.discard)(cid)
        self.st.setValue(KEY + "hidden", json.dumps(sorted(h)))
        self.updated.emit()

    def set_hidden_many(self, hide: dict):
        """{캘린더 id: 숨길지} 를 한 번에 (메뉴에서 여러 개를 끄고 켠 뒤)."""
        h = self.hidden()
        for cid, off in hide.items():
            (h.add if off else h.discard)(cid)
        self.st.setValue(KEY + "hidden", json.dumps(sorted(h)))
        self.updated.emit()

    def shown(self) -> list[Event]:
        h = self.hidden()
        evs = [e for e in self.events if not (e.cid and e.cid in h)]
        loc = [] if LOCAL in h else self.local_events()
        if loc:
            evs = sorted(evs + loc, key=lambda x: (x.start, x.title))
        return evs

    def on(self, day: str) -> list[Event]:
        return [e for e in self.shown() if e.day == day or (e.end and day in e.days)]
