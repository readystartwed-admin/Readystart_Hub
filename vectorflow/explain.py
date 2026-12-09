"""해석 결과를 쉬운 말로 풀어 주는 설명 (초보자용).

숫자만 보여 주지 않고 '그래서 괜찮은지', '무엇을 조심해야 하는지', '이 결과를 얼마나 믿을 수 있는지' 를 함께 말한다.
"""
from __future__ import annotations

import numpy as np

from . import materials as M
from .checks import verdict

H_GUIDE = [("자연 대류 · 공기 (팬 없음)", "5 ~ 25"), ("강제 대류 · 공기 (팬)", "25 ~ 250"),
           ("자연 대류 · 물", "100 ~ 1,000"), ("강제 대류 · 물 (수냉)", "500 ~ 10,000")]


def _near_faces(mesh, node: int, faces) -> bool:
    for f in faces:
        t = mesh.tris.get(f)
        if t is not None and node in t:
            return True
    return False


def static(res, mesh, materials: dict, conditions: list) -> dict:
    vm = res["von_mises"]
    lines, warn = [], []
    # 몸체별 안전율 (연성: 항복/von Mises, 취성: 인장/최대 주응력)
    sf = np.full(mesh.n_nodes, np.inf)
    worst = None
    for body, mat in materials.items():
        nodes = np.unique(mesh.tets[mesh.tet_body == body])
        allow, allow_name = M.allowable(mat)
        if not allow:
            continue
        s = np.maximum(res["principal"][nodes, 0], 0) if (mat.get("brittle") or not mat.get("yield")) else vm[nodes]
        sf[nodes] = np.minimum(sf[nodes], allow / np.maximum(s, 1e-12))
        i = nodes[np.argmax(s)]
        n_min = allow / max(s.max(), 1e-12)
        if worst is None or n_min < worst[0]:
            worst = (n_min, mat, allow, allow_name, float(s.max()), int(i))
    res["safety"] = np.minimum(sf, 15.0)
    imax = int(np.argmax(vm))
    umax = float(res["disp_mag"].max())
    size = float(np.linalg.norm(mesh.nodes.max(0) - mesh.nodes.min(0)))
    head = "결과를 확인할 수 없어요"
    level = "info"
    if worst:
        n, mat, allow, allow_name, smax, inode = worst
        v = verdict(n)
        level = {"안전": "ok", "주의": "warn", "위험": "bad"}[v]
        head = {"안전": f"버틸 수 있어요 (안전율 {n:.2f})", "주의": f"아슬아슬해요 (안전율 {n:.2f})",
                "위험": f"버티지 못해요 (안전율 {n:.2f})"}[v]
        lines.append(f"가장 힘을 많이 받는 곳의 응력은 {smax:.1f} MPa 입니다. ({mat['name']} {allow_name}: {allow:g} MPa)")
        lines.append(f"→ 지금 하중의 {n:.2f} 배까지 견딜 수 있다는 뜻이에요. 일반 기계 부품은 1.5 ~ 3 이상, "
                     "사람이 타거나 다칠 수 있는 곳은 3 ~ 5 이상을 권장합니다.")
        if n < 1:
            warn.append("응력이 재질 강도를 넘었습니다. 실제로는 영구적으로 휘거나 부러집니다. 이 해석은 '선형' 이라서 "
                        "강도를 넘은 뒤의 숫자는 정확하지 않아요. 두께를 늘리거나 더 강한 재질을 고르세요.")
    lines.append(f"가장 많이 움직인 곳은 {umax:.4g} mm 움직였습니다. (모델 크기의 {umax / size * 100:.3g}%)")
    if umax > size * 0.05:
        warn.append("변형이 모델 크기의 5% 를 넘습니다. 작은 변형을 가정한 계산이라 오차가 커질 수 있어요.")
    # 힘의 균형 확인
    applied = res["applied"]
    react = sum(res["reactions"].values()) if res["reactions"] else np.zeros(3)
    if np.linalg.norm(applied) > 0:
        err = np.linalg.norm(applied + react) / np.linalg.norm(applied)
        lines.append(f"힘의 균형 확인: 걸어 준 힘 {np.linalg.norm(applied):,.1f} N = 지지 반력 {np.linalg.norm(react):,.1f} N "
                     + ("✓" if err < 0.01 else f"(차이 {err * 100:.1f}%)"))
    # 응력 특이점 경고
    fixed_faces = [f for c in conditions if c["kind"] == "fixed" for f in c["faces"]]
    if _near_faces(mesh, imax, fixed_faces):
        warn.append("최대 응력이 '고정 지지' 면의 모서리에 있습니다. 완전히 고정된 모서리는 실제보다 응력이 과장되어 나오는 "
                    "경우가 많아요(응력 특이점). 그 부분을 빼고 다음으로 큰 응력을 보거나, 메시를 '촘촘하게' 로 다시 풀어서 "
                    "값이 계속 커지는지 확인하세요. 계속 커지면 특이점입니다.")
    lines.append("가정: 재질은 선형 탄성, 변형은 작음, 여러 몸체는 서로 붙어 있음(용접처럼). 접촉 · 마찰 · 볼트 체결력은 "
                 "들어가 있지 않아요.")
    return {"headline": head, "level": level, "lines": lines, "warnings": warn}


def modal(res, rpm: float | None = None) -> dict:
    f = res["freqs"]
    lines = [f"{i + 1}차 고유진동수: {x:,.1f} Hz  ({x * 60:,.0f} rpm 에 해당)" for i, x in enumerate(f)]
    lines.insert(0, "고유진동수는 물체가 '가장 잘 떨리는' 빠르기입니다. 모터 · 펌프 · 팬의 회전 속도나 진동이 이 값과 "
                    "겹치면 작은 힘으로도 크게 흔들리는 공진이 생겨요.")
    warn = []
    level, head = "info", f"가장 낮은 고유진동수 {f[0]:,.1f} Hz"
    if res.get("free_free"):
        warn.append("지지 조건이 없어서 '공중에 떠 있는' 상태의 진동수를 계산했어요. 실제 설치 상태와 다를 수 있습니다.")
    if rpm:
        hz = rpm / 60
        close = [i for i, x in enumerate(f) if abs(x / hz - 1) < 0.2 or abs(x / (2 * hz) - 1) < 0.2]
        if close:
            level, head = "bad", f"공진 위험: {', '.join(str(i + 1) for i in close)}차 모드가 운전 속도와 가까워요"
            warn.append(f"운전 속도 {rpm:g} rpm = {hz:.1f} Hz (2배 성분 {2 * hz:.1f} Hz). 고유진동수와 20% 이상 떨어뜨리세요: "
                        "보강판(리브) 추가 → 진동수 올라감, 무게 추가 → 진동수 내려감.")
        elif f[0] > 1.2 * 2 * hz:
            level, head = "ok", f"공진 걱정 없어요 (1차 {f[0]:,.0f} Hz > 운전 {hz:.0f} Hz)"
        else:
            level, head = "warn", "운전 속도보다 낮은 고유진동수가 있어요 (기동 · 정지 때 지나감)"
    lines.append("모드 모양의 크기는 '모양' 만 보여 주는 것이라 실제 진폭(mm)이 아닙니다.")
    return {"headline": head, "level": level, "lines": lines, "warnings": warn}


def thermal(res, mat_names=()) -> dict:
    T = res["temperature"]
    lines = [f"가장 뜨거운 곳 {T.max():.1f} °C, 가장 차가운 곳 {T.min():.1f} °C (차이 {T.max() - T.min():.1f} °C)",
             f"가장 많이 흐르는 열 흐름 세기: {res['flux_mag'].max():,.0f} W/m²"]
    lines.append("대류 열전달계수(h) 대략값: " + ", ".join(f"{a} {b}" for a, b in H_GUIDE) + " W/(m²·K)")
    lines.append("가정: 정상 상태(충분히 시간이 지난 뒤), 전도 + 표면 대류만 계산. 복사와 공기 흐름 자체는 계산하지 않아요.")
    return {"headline": f"최고 온도 {T.max():.1f} °C", "level": "info", "lines": lines, "warnings": []}


def transient(res) -> dict:
    t, Ts = res["times"], res["temps"]
    lines = [f"{t[-1]:g} 초 뒤 최고 온도 {Ts[-1].max():.1f} °C, 최저 {Ts[-1].min():.1f} °C"]
    mx = Ts.max(1)
    target = mx[0] + 0.632 * (mx[-1] - mx[0])
    k = int(np.argmax(mx >= target)) if mx[-1] != mx[0] else 0
    if k:
        lines.append(f"최고 온도가 변화량의 63% 에 이르는 시간(시간 상수)은 약 {t[k]:.3g} 초입니다. "
                     "이 시간의 3~5배가 지나면 거의 다 데워진(식은) 상태예요.")
    return {"headline": f"{t[-1]:g} 초 후 최고 {Ts[-1].max():.1f} °C", "level": "info", "lines": lines, "warnings": []}


def flow(res, inlet_area_mm2: float) -> dict:
    fl = res["fluid"]
    v = res["speed"]
    D = np.sqrt(4 * inlet_area_mm2 / np.pi) / 1000           # 원형으로 본 입구 지름 m
    v_in = res["flow_rate_Ls"] * 1e-3 / (inlet_area_mm2 * 1e-6)
    Re = fl.get("rho", 1000) * v_in * D / fl.get("mu", 1e-3)
    regime = "층류(매끈한 흐름)" if Re < 2300 else "천이 구간" if Re < 4000 else "난류(소용돌이가 많은 흐름)"
    lines = [f"유량 {res['flow_rate_Ls'] * 60:,.2f} L/min, 가장 빠른 곳 {v.max():.2f} m/s, 출구 평균 {res['v_out_mean']:.2f} m/s",
             f"레이놀즈 수 ≈ {Re:,.0f} → {regime}",
             f"속도가 빠른 곳은 압력이 낮아요 (베르누이). 출구 기준 압력 범위 {res['pressure'].min():,.0f} ~ {res['pressure'].max():,.0f} Pa"]
    warn = ["이 결과는 '이상 유동 미리보기' 입니다. 점성 · 난류 · 소용돌이 · 박리 · 마찰 압력 손실은 계산하지 않아요. "
            "흐름이 어디로 얼마나 나뉘는지 감을 잡는 용도로만 쓰고, 압력 손실 · 펌프 선정 · 항력은 CFD(Fluent, OpenFOAM 등)로 "
            "확인하세요."]
    if Re > 4000:
        warn.append("난류 흐름입니다. 굽은 곳 바깥쪽 · 분기부의 실제 흐름은 이 그림과 꽤 다를 수 있어요.")
    return {"headline": f"최고 속도 {v.max():.2f} m/s", "level": "info", "lines": lines, "warnings": warn}
