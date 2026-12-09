"""재질 물성표. 기본 라이브러리(data/materials.json) + 사용자가 추가한 재질(%APPDATA%\\Readystart\\VectorFlow).

재질 이름만 고르면 탄성계수 · 포아송비 · 밀도 · 항복/인장강도 · 연신율 · 경도 · 열 물성이 한꺼번에 따라온다.
"""
from __future__ import annotations

import json
import os
import sys

FIELDS = [
    # 키, 화면 이름, 단위, 쉬운 설명
    ("E", "탄성계수", "GPa", "얼마나 잘 안 휘는지 (클수록 단단함)"),
    ("nu", "포아송비", "", "당기면 옆으로 얼마나 홀쭉해지는지"),
    ("density", "밀도", "g/cm³", "무게 계산 · 중력 · 진동에 사용"),
    ("yield", "항복강도", "MPa", "이 응력을 넘으면 원래대로 안 돌아옴 (영구 변형)"),
    ("tensile", "인장강도", "MPa", "이 응력을 넘으면 끊어짐"),
    ("elongation", "연신율", "%", "끊어지기 전까지 늘어나는 정도 (작으면 깨지기 쉬움)"),
    ("hardness", "경도", "", "표면이 긁히거나 눌리는 데 버티는 정도"),
    ("k", "열전도율", "W/(m·K)", "열이 얼마나 잘 퍼지는지"),
    ("cp", "비열", "J/(kg·K)", "온도를 1도 올리는 데 드는 열"),
    ("alpha", "열팽창계수", "10⁻⁶/K", "뜨거워지면 얼마나 늘어나는지"),
]


def _base_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def user_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "Readystart", "VectorFlow")


def _user_file():
    return os.path.join(user_dir(), "materials_user.json")


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


_cache = None


def library(reload=False) -> dict:
    global _cache
    if _cache is None or reload:
        d = _load_json(os.path.join(_base_dir(), "vectorflow", "data", "materials.json"))
        mats = [dict(m, builtin=True) for m in d["materials"]]
        try:
            mats += [dict(m, builtin=False) for m in _load_json(_user_file())]
        except (OSError, ValueError):
            pass
        _cache = {"materials": mats, "fluids": d["fluids"], "note": d["_note"]}
    return _cache


def materials() -> list:
    return library()["materials"]


def fluids() -> list:
    return library()["fluids"]


def get(mid: str) -> dict | None:
    for m in materials() + fluids():
        if m["id"] == mid:
            return m
    return None


def categories() -> list:
    seen = []
    for m in materials():
        if m["category"] not in seen:
            seen.append(m["category"])
    return seen


def save_user(mat: dict):
    """사용자 재질 추가/수정 (같은 id 면 덮어씀)"""
    try:
        items = _load_json(_user_file())
    except (OSError, ValueError):
        items = []
    mat = {k: v for k, v in mat.items() if k != "builtin"}
    items = [m for m in items if m["id"] != mat["id"]] + [mat]
    os.makedirs(user_dir(), exist_ok=True)
    with open(_user_file(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    library(reload=True)


def delete_user(mid: str):
    try:
        items = [m for m in _load_json(_user_file()) if m["id"] != mid]
    except (OSError, ValueError):
        return
    with open(_user_file(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    library(reload=True)


def allowable(m: dict) -> tuple[float | None, str]:
    """안전율 계산에 쓸 기준 강도와 그 이름. 연성 재료는 항복강도, 취성 재료는 인장강도."""
    if m.get("brittle") or not m.get("yield"):
        return m.get("tensile"), "인장강도"
    return m.get("yield"), "항복강도"
