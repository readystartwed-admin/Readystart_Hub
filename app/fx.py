"""하나은행 월평균 환율 조회.

하나은행 '평균환율' 화면(https://www.kebhana.com/cont/mall/mall15/mall1502/index.jsp)이
내부적으로 호출하는 주소에 조회구분=월평균, 고시회차=최종(pbldDvCd=0, 1 은 최초) 으로 요청해
'매매기준율' 값을 읽는다. 사이트 구조가 바뀌면 이 파일만 고치면 된다.
"""
from __future__ import annotations

import calendar
import html
import re
import ssl
import urllib.parse
import urllib.request
from datetime import date

URL = "https://www.kebhana.com/cms/rate/wpfxd651_06i_01.do"
REFERER = "https://www.kebhana.com/cms/rate/wpfxd651_06i.do"
# 표 열 순서: 통화, 현찰(사실 때, 파실 때), 송금(보낼 때, 받을 때), 외화수표 파실 때, 매매기준율, 연환가료율, 대미환산율
BASE_RATE_COL = 6


class FxError(Exception):
    pass


def _ssl_context() -> ssl.SSLContext:
    """인증서 검증은 그대로 두고, Windows 인증서 저장소로 검증한다.

    Python 3.13 부터는 엄격 모드(VERIFY_X509_STRICT)가 기본이라 일부 회사 보안 프로그램/
    인증서 체인에서 'Missing Authority Key Identifier' 오류가 난다. Windows 가 신뢰하는
    인증서 저장소(truststore)를 쓰면 브라우저와 같은 기준으로 검증된다.
    """
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        ctx = ssl.create_default_context()
        # 엄격 모드만 해제(검증 자체는 유지)
        if hasattr(ssl, "VERIFY_X509_STRICT"):
            ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
        return ctx


def _cells(tr_html: str) -> list[str]:
    cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr_html, flags=re.S | re.I)
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]


def parse_rates(page: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, flags=re.S | re.I):
        cells = _cells(tr)
        if len(cells) <= BASE_RATE_COL:
            continue
        m = re.search(r"\b([A-Z]{3})\b", cells[0])
        if not m:
            continue
        try:
            out[m.group(1)] = float(cells[BASE_RATE_COL].replace(",", ""))
        except ValueError:
            continue
    return out


def fetch_month(year: int, month: int, timeout=15) -> dict[str, float]:
    """해당 년/월의 월평균 매매기준율 (통화 → 1단위당 원화). JPY 는 100엔 기준."""
    today = date.today()
    if (year, month) > (today.year, today.month):
        raise FxError("미래 월은 조회할 수 없습니다.")
    last = today.day if (year, month) == (today.year, today.month) else calendar.monthrange(year, month)[1]
    ym = f"{year:04d}{month:02d}"
    data = urllib.parse.urlencode({
        "inqDvCd": "2", "tmpInqStrDtY_m": f"{year:04d}", "tmpInqStrDtM_m": f"{month:02d}",
        "tmpPbldDvCd": "0", "inqStrDt": ym + "01", "inqEndDt": f"{ym}{last:02d}", "pbldDvCd": "0",
    }).encode()
    req = urllib.request.Request(URL, data=data, headers={
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Referer": REFERER,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
            page = r.read().decode("utf-8", "replace")
    except Exception as e:  # 네트워크/보안 프로그램 등
        raise FxError(f"하나은행 사이트에 연결하지 못했습니다: {e}") from e
    rates = parse_rates(page)
    if not rates:
        raise FxError("환율 표를 찾지 못했습니다. (사이트 구조 변경 또는 해당 월 자료 없음)")
    return rates
