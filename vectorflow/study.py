"""해석 종류 정의, 해석 한 건(Study)의 데이터, 저장 · 불러오기, 실행."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

import numpy as np

from . import explain, geometry
from . import materials as M

# 조건 종류: 이름, 색, 입력 값 [(키, 이름, 단위, 기본값)], 쉬운 설명
CONDITIONS = {
    # 구조
    "fixed": ("고정 지지", "#3b82f6", [], "이 면은 전혀 움직이지 않아요. 볼트로 꽉 조인 자리 · 용접된 면에 씁니다."),
    "frictionless": ("미끄럼 지지", "#06b6d4", [], "면을 뚫고 들어가지는 못하지만 면을 따라 미끄러질 수는 있어요. 바닥에 놓인 면 · 대칭면에 씁니다."),
    "pin": ("핀 지지 (구멍)", "#8b5cf6", [], "핀이나 축이 끼워진 구멍. 구멍을 중심으로 돌 수는 있지만 밀리지는 않아요. 원통면(구멍)을 고르세요."),
    "force": ("힘", "#ef4444", [("fx", "X 방향", "N", 0.0), ("fy", "Y 방향", "N", 0.0), ("fz", "Z 방향", "N", -1000.0)],
              "고른 면 전체에 나눠서 거는 힘. 1 kgf ≈ 9.8 N, 무게 100 kg 를 얹으면 약 -981 N (Z 아래 방향)."),
    "pressure": ("압력", "#f97316", [("value", "압력", "MPa", 0.1)],
                 "면을 수직으로 누르는 압력. 1 MPa = 10 bar ≈ 10 kgf/cm². 음수면 당기는 압력."),
    "gravity": ("중력 (자중)", "#a16207", [("gz", "Z 방향 가속도", "g", -1.0)],
                "부품 자체 무게. 보통 -1 g (Z 아래 방향). 면을 고를 필요가 없어요."),
    # 열
    "temperature": ("온도 고정", "#dc2626", [("value", "온도", "°C", 80.0)], "이 면의 온도를 정해 둡니다. 히터 표면 · 냉각판에 닿는 면 등."),
    "heat_flow": ("열 들어옴 (W)", "#f59e0b", [("value", "열량", "W", 10.0)], "이 면으로 들어오는 전체 열량. 부품(칩 · 모터)의 발열 W 를 넣으세요."),
    "convection": ("대류 (공기 · 물 냉각)", "#0ea5e9", [("h", "열전달계수 h", "W/(m²·K)", 10.0), ("t_inf", "주변 온도", "°C", 25.0)],
                   "주변 공기나 물로 열이 빠져나가는 면. 팬 없는 공기 h≈10, 팬 h≈50, 수냉 h≈1000."),
    "heat_gen": ("몸체 발열 (W)", "#b45309", [("value", "발열량", "W", 5.0)], "부품 전체에서 고르게 나는 열 (코일 · 배터리 등). 면을 고를 필요가 없어요."),
    # 유동
    "inlet": ("입구", "#16a34a", [("velocity", "들어오는 속도", "m/s", 1.0)], "유체가 들어오는 면과 평균 속도."),
    "outlet": ("출구", "#64748b", [], "유체가 나가는 면 (대기 또는 기준 압력)."),
}
NO_FACE = {"gravity", "heat_gen"}

# 해석 종류: 이름, 초보자 질문, 대표 색, 쓸 수 있는 조건, 결과 종류
ANALYSES = {
    "static": dict(name="정적 구조", question="부품이 휘거나 부러질까?", color="#3b82f6",
                   supports=["fixed", "frictionless", "pin"], loads=["force", "pressure", "gravity"],
                   results=[("von_mises", "응력 (von Mises)", "MPa"), ("safety", "안전율", ""),
                            ("disp_mag", "변형량 (전체)", "mm"), ("ux", "변형 X", "mm"), ("uy", "변형 Y", "mm"),
                            ("uz", "변형 Z", "mm"), ("p1", "최대 주응력", "MPa")],
                   steps=["형상", "재질", "메시", "지지 조건", "하중", "해석", "결과"]),
    "modal": dict(name="진동 (모달)", question="떨림 · 공진이 생길까?", color="#8b5cf6",
                  supports=["fixed", "frictionless", "pin"], loads=[],
                  results=[("mode", "모드 모양", "")],
                  steps=["형상", "재질", "메시", "지지 조건", "해석", "결과"]),
    "thermal": dict(name="열전달", question="얼마나 뜨거워질까?", color="#f97316",
                    supports=["temperature", "convection"], loads=["heat_flow", "heat_gen"],
                    results=[("temperature", "온도", "°C"), ("flux_mag", "열 흐름 세기", "W/m²")],
                    steps=["형상", "재질", "메시", "냉각 조건", "열원", "해석", "결과"]),
    "flow": dict(name="유동 (미리보기)", question="유체가 어떻게 흐를까?", color="#06b6d4",
                 supports=["outlet"], loads=["inlet"],
                 results=[("speed", "속도", "m/s"), ("pressure", "압력 (출구 기준)", "Pa")],
                 steps=["형상(유체 영역)", "유체", "메시", "출구", "입구", "해석", "결과"]),
}
ORDER = ["static", "modal", "thermal", "flow"]


@dataclass
class Study:
    kind: str
    model_path: str = ""
    materials: dict = field(default_factory=dict)        # 몸체 tag(str) → 재질 id
    fluid: str = "water"
    fineness: str = "보통"
    conditions: list = field(default_factory=list)        # {'kind','name','faces',...값}
    rpm: float = 0.0                                      # 모달: 운전 속도 (공진 확인)
    transient: bool = False                               # 열: 과도 해석
    t_end: float = 600.0
    t0: float = 25.0
    n_modes: int = 6

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=1)

    @staticmethod
    def from_json(s: str) -> "Study":
        d = json.loads(s)
        return Study(**{k: v for k, v in d.items() if k in Study.__dataclass_fields__})

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())

    @staticmethod
    def load(path: str) -> "Study":
        with open(path, encoding="utf-8") as f:
            st = Study.from_json(f.read())
        if st.model_path and not os.path.isabs(st.model_path):
            st.model_path = os.path.join(os.path.dirname(path), st.model_path)
        return st

    def new_name(self, kind: str) -> str:
        base = CONDITIONS[kind][0]
        n = sum(1 for c in self.conditions if c["kind"] == kind) + 1
        return f"{base} {n}"

    def material_dicts(self, bodies) -> dict:
        out = {}
        for b in bodies:
            mid = self.materials.get(str(b))
            m = M.get(mid) if mid else None
            if m:
                out[int(b)] = m
        return out


def solver_conditions(study: Study, geo: geometry.Geometry) -> list:
    """화면용 조건 → 해석기 입력 (단위 · 방향 정리)"""
    out = []
    for c in study.conditions:
        k = c["kind"]
        d = {"kind": k, "name": c["name"], "faces": [int(f) for f in c.get("faces", [])]}
        if k == "force":
            d["vector"] = [c.get("fx", 0.0), c.get("fy", 0.0), c.get("fz", 0.0)]
        elif k == "gravity":
            from .fem.elastic import G_MM
            d["vector"] = [0.0, 0.0, c.get("gz", -1.0) * G_MM]
        elif k == "pin":
            axes = [geo.faces[f].axis for f in d["faces"] if f in geo.faces and geo.faces[f].axis]
            d["axis"] = axes[0] if axes else None
        for key in ("value", "h", "t_inf", "velocity"):
            if key in c:
                d[key] = c[key]
        out.append(d)
    return out


def validate(study: Study, geo: geometry.Geometry | None) -> list:
    """해석 전에 빠진 것을 쉬운 말로 알려 준다. 빈 목록이면 해석 가능."""
    a = ANALYSES[study.kind]
    todo = []
    if geo is None:
        return ["3D 모델을 불러오세요. (파일 → 모델 불러오기, 또는 예제)"]
    if study.kind != "flow":
        miss = [b for b in geo.volumes if str(b) not in study.materials]
        if miss:
            todo.append("재질을 지정하세요." if len(geo.volumes) == 1 else f"재질이 없는 몸체가 있어요: {miss}")
    kinds = [c["kind"] for c in study.conditions]
    for c in study.conditions:
        if c["kind"] not in NO_FACE and not c.get("faces"):
            todo.append(f"'{c['name']}' 에 면이 선택되지 않았어요. 3D 화면에서 면을 클릭하고 '선택한 면 적용' 을 누르세요.")
    if study.kind in ("static", "modal") and not set(kinds) & set(a["supports"]):
        if study.kind == "static":
            todo.append("지지 조건이 없어요. 부품을 붙잡는 면(볼트 자리 · 바닥)에 '고정 지지' 를 거세요.")
    if study.kind == "static" and not set(kinds) & set(a["loads"]):
        todo.append("하중이 없어요. '힘' · '압력' · '중력' 중 하나를 거세요.")
    if study.kind == "thermal":
        if not set(kinds) & {"temperature", "convection"}:
            todo.append("열이 빠져나갈 곳이 없어요. '대류' 나 '온도 고정' 을 한 면 이상 거세요.")
        if not set(kinds) & {"heat_flow", "heat_gen", "temperature"}:
            todo.append("열원이 없어요. '열 들어옴' 이나 '몸체 발열' 을 거세요.")
    if study.kind == "flow":
        if "inlet" not in kinds or "outlet" not in kinds:
            todo.append("'입구' 와 '출구' 를 각각 한 면 이상 고르세요.")
    return todo


def run(study: Study, geo: geometry.Geometry, progress=None, mesh=None):
    """메시 → 해석 → 설명. 돌려주는 값: (mesh, result, explanation)"""
    from .fem import elastic, thermal
    if mesh is None:
        if progress:
            progress("메시 만드는 중…")
        mesh = geometry.make_mesh(study.model_path, study.fineness, progress=progress)
    conds = solver_conditions(study, geo)
    mats = study.material_dicts(geo.volumes)
    if study.kind == "static":
        res = elastic.solve_static(mesh, mats, conds, progress)
        res["ux"], res["uy"], res["uz"] = res["displacement"].T
        res["p1"] = res["principal"][:, 0]
        ex = explain.static(res, mesh, mats, conds)
    elif study.kind == "modal":
        res = elastic.solve_modal(mesh, mats, conds, study.n_modes, progress)
        ex = explain.modal(res, study.rpm or None)
    elif study.kind == "thermal":
        if study.transient:
            res = thermal.solve_transient(mesh, mats, conds, study.t_end, 40, study.t0, progress)
            ex = explain.transient(res)
        else:
            res = thermal.solve_thermal(mesh, mats, conds, progress)
            ex = explain.thermal(res)
    elif study.kind == "flow":
        fl = M.get(study.fluid) or {"rho": 1000, "mu": 1e-3, "name": "물"}
        res = thermal.solve_potential_flow(mesh, fl, conds, progress)
        from .fem import core
        inlet = [f for c in conds if c["kind"] == "inlet" for f in c["faces"]]
        area = sum(core.face_area(mesh.nodes, mesh.tris[f]) for f in inlet if f in mesh.tris)
        ex = explain.flow(res, area)
    else:
        raise ValueError(study.kind)
    res["mesh_info"] = f"절점 {mesh.n_nodes:,}개 · 요소 {mesh.n_elems:,}개 · 요소 크기 약 {mesh.elem_size:.3g} mm"
    return mesh, res, ex


def surface_tris(mesh) -> tuple[np.ndarray, np.ndarray]:
    """결과 표시용 표면 삼각형 (2차 삼각형 1개 → 1차 삼각형 4개)과 각 삼각형의 면 tag"""
    tris, owner = [], []
    for f, t in mesh.tris.items():
        sub = np.concatenate([t[:, [0, 3, 5]], t[:, [3, 1, 4]], t[:, [5, 4, 2]], t[:, [3, 4, 5]]])
        tris.append(sub)
        owner.append(np.full(len(sub), f))
    return np.vstack(tris), np.concatenate(owner)
