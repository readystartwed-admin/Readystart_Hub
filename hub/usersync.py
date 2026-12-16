"""작업 내용을 로그인한 계정에 온라인 저장 (v2.6.0) — 다른 PC 에서 로그인해도 그대로 보이게.

Supabase 에 저장한다 (supabase/user_sync.sql 을 SQL Editor 에서 한 번 실행해 두어야 함):
- 표 user_kv: 회원별 작은 값 (key → 글자). 설계사무소 · 사옥 3D 의 카드 · 일정 · 설정 등.
  'blob:...' key 는 큰 파일의 버전 표시이고, 파일 자체는 Storage 버킷 user-files 의 <회원 id>/<이름> 에 있다.
- 3D 모델 · 명함 사진 (설계사무소 IndexedDB) 과 프로필 사진이 큰 파일.

이 모듈은 Hub 창이 로그인하면 set_cloud(sb) 로 연결되고, 로그아웃하면 set_cloud(None).
설계사무소 페이지(office/sync.js)는 hub/office.py 의 작은 웹 서버를 거쳐 여기를 부른다.
표가 아직 없으면(SQL 실행 전) 'setup' 상태로 알리고, 페이지는 예전처럼 이 PC 에만 저장한다.
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import urllib.parse

from app.cloud import CloudError
from .dashlang import T

BUCKET = "user-files"
AVATAR_KEY = "blob:avatar"
_sb = None
_lock = threading.Lock()


def set_cloud(sb) -> None:
    """로그인한 Supabase 연결 (OnlineAccounts.sb). 로그아웃 · 로컬 계정이면 None."""
    global _sb
    with _lock:
        _sb = sb if sb is not None and getattr(sb, "user_id", None) else None


def _cur():
    with _lock:
        return _sb


def user_id() -> str | None:
    sb = _cur()
    return sb.user_id if sb else None


def _file_name(key: str) -> str:
    """'blob:rs-hq-models/photo:h3' → 'rs-hq-models_photo_h3-1a2b3c4d' (Storage 경로로 쓸 수 있게)."""
    k = key[5:] if key.startswith("blob:") else key
    safe = re.sub(r"[^\w.-]", "_", k)[:80]
    return f"{safe}-{hashlib.sha1(k.encode()).hexdigest()[:8]}"


def _path(sb, key: str) -> str:
    return f"{sb.user_id}/{_file_name(key)}"


def _missing_table(e: CloudError) -> bool:
    t = str(e)
    return e.status == 404 or "PGRST205" in t or ("user_kv" in t and "does not exist" in t)


# ---------------------------------------------------------------- 작은 값

def state() -> dict:
    """{'online': True, 'user': id, 'kv': {key: value}} 또는 {'online': False, 'reason': ...}."""
    sb = _cur()
    if sb is None:
        return {"online": False, "reason": "local"}
    try:
        rows = sb._req("GET", f"/rest/v1/user_kv?select=key,value&user_id=eq.{sb.user_id}", timeout=8) or []
    except CloudError as e:
        if e.offline:
            return {"online": False, "reason": "offline"}
        if _missing_table(e):
            return {"online": False, "reason": "setup"}
        return {"online": False, "reason": f"error {e.status}: {e}"}
    return {"online": True, "user": sb.user_id, "kv": {r["key"]: r["value"] for r in rows}}


def kv_put(set_: dict, delete: list) -> None:
    sb = _cur()
    if sb is None:
        raise CloudError(T("로그인되어 있지 않습니다."), 401)
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    rows = [{"user_id": sb.user_id, "key": str(k), "value": str(v), "updated_at": now}
            for k, v in (set_ or {}).items()]
    if rows:
        sb._req("POST", "/rest/v1/user_kv?on_conflict=user_id,key", rows,
                headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
    keys = [str(k) for k in (delete or [])]
    if keys:
        inn = ",".join('"' + k.replace('\\', '\\\\').replace('"', '\\"') + '"' for k in keys)
        sb._req("DELETE", f"/rest/v1/user_kv?user_id=eq.{sb.user_id}&key=in.({urllib.parse.quote(inn)})",
                headers={"Prefer": "return=minimal"})


# ---------------------------------------------------------------- 큰 파일

def blob_put(key: str, ver: str, data: bytes) -> None:
    sb = _cur()
    if sb is None:
        raise CloudError(T("로그인되어 있지 않습니다."), 401)
    sb._raw("POST", f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(_path(sb, key))}", data,
            ctype="application/octet-stream", headers={"x-upsert": "true"}, timeout=120)
    kv_put({key: ver}, [])


def blob_get(key: str) -> bytes:
    sb = _cur()
    if sb is None:
        raise CloudError(T("로그인되어 있지 않습니다."), 401)
    return sb._raw("GET", f"/storage/v1/object/authenticated/{BUCKET}/{urllib.parse.quote(_path(sb, key))}",
                   timeout=120)


def blob_delete(key: str) -> None:
    sb = _cur()
    if sb is None:
        raise CloudError(T("로그인되어 있지 않습니다."), 401)
    try:
        sb._raw("DELETE", f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(_path(sb, key))}")
    except CloudError as e:
        if e.status not in (400, 404):
            raise
    kv_put({}, [key])


# ---------------------------------------------------------------- 프로필 사진

def _avatar_ver_key(uid: str) -> str:
    return f"sync/avatar_ver/{uid}"


def avatar_pull(path: str, settings) -> bool:
    """로그인할 때: 계정의 프로필 사진을 이 PC 에 맞춘다. 사진이 바뀌었으면 True.
    계정에 없고 이 PC 에만 있는 사진(예전 버전에서 고른 것)은 계정에 올린다."""
    sb = _cur()
    if sb is None:
        return False
    st = state()
    if not st.get("online"):
        return False
    remote = st["kv"].get(AVATAR_KEY)
    vk = _avatar_ver_key(sb.user_id)
    known = settings.value(vk, "") or ""
    if remote and remote != known:
        data = blob_get(AVATAR_KEY)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        settings.setValue(vk, remote)
        return True
    if not remote:
        if known and os.path.exists(path):              # 다른 PC 에서 기본 이미지로 되돌림
            os.remove(path)
            settings.remove(vk)
            return True
        if os.path.exists(path):                        # 처음: 이 PC 의 사진을 계정에 올림
            avatar_push(path, settings)
    return False


def avatar_push(path: str, settings) -> None:
    """프로필 사진을 바꾸거나 지운 뒤: 계정에도 반영."""
    sb = _cur()
    if sb is None:
        return
    import time
    vk = _avatar_ver_key(sb.user_id)
    if os.path.exists(path):
        with open(path, "rb") as f:
            data = f.read()
        ver = f"{int(time.time() * 1000):x}"
        blob_put(AVATAR_KEY, ver, data)
        settings.setValue(vk, ver)
    else:
        blob_delete(AVATAR_KEY)
        settings.remove(vk)
