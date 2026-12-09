"""Readystart 공용 로그인 세션 (한 번 로그인 → 다른 앱도 바로 사용).

Readystart Hub 나 Nexus 에서 로그인하면 로그인 유지용 토큰(refresh token)을 이 PC 의 사용자 폴더에 저장한다.
다른 앱은 시작할 때 이 토큰으로 로그인 상태를 이어받는다. 로그아웃하면 모든 앱에서 함께 로그아웃된다.
Windows 에서는 토큰을 DPAPI 로 암호화해서 같은 Windows 사용자만 풀 수 있다. 비밀번호는 저장하지 않는다.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time

FILE_NAME = "session.dat"


def _dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "Readystart")


def path() -> str:
    return os.path.join(_dir(), FILE_NAME)


# Windows DPAPI ----------------------------------------------------------------
if sys.platform.startswith("win"):
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _crypt(data: bytes, protect: bool) -> bytes:
        buf = ctypes.create_string_buffer(data, len(data))
        src, out = _Blob(len(data), buf), _Blob()
        fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
        if protect:
            ok = fn(ctypes.byref(src), "Readystart", None, None, None, 0x1, ctypes.byref(out))
        else:
            ok = fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out))
        if not ok:
            raise OSError("DPAPI")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
else:
    def _crypt(data: bytes, protect: bool) -> bytes:
        return data


def read() -> dict:
    try:
        with open(path(), "rb") as f:
            raw = base64.b64decode(f.read())
        return json.loads(_crypt(raw, False).decode("utf-8"))
    except Exception:
        return {}


def write(data: dict):
    try:
        os.makedirs(_dir(), exist_ok=True)
        raw = _crypt(json.dumps(data).encode("utf-8"), True)
        tmp = path() + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(base64.b64encode(raw))
        os.replace(tmp, path())
    except Exception:
        pass


def save(user_id: str, username: str, refresh_token: str | None):
    if not refresh_token:
        return
    write({"user_id": user_id, "username": username, "refresh_token": refresh_token, "at": time.time()})


def update_token(user_id: str | None, refresh_token: str | None):
    """토큰이 새로 바뀌면(자동 갱신) 같은 사용자 세션일 때만 덮어쓴다."""
    d = read()
    if d and refresh_token and d.get("user_id") == user_id and d.get("refresh_token") != refresh_token:
        d["refresh_token"], d["at"] = refresh_token, time.time()
        write(d)


def clear():
    try:
        os.remove(path())
    except OSError:
        pass
