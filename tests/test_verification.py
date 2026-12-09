"""교과서 공식과 비교하는 검증 테스트.  python -m pytest tests/test_verification.py"""
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vectorflow import geometry as g          # noqa: E402
from vectorflow.fem import elastic            # noqa: E402

TMP = os.path.join(tempfile.gettempdir(), "vf_test")
STEEL = {"E": 205.0, "nu": 0.3, "density": 7.85, "yield": 275, "k": 51.9, "cp": 486, "alpha": 11.7}


def _beam(fine="보통"):
    p = g.make_sample("beam", TMP)
    geo = g.load_geometry(p)
    x0 = [t for t, f in geo.faces.items() if f.normal and abs(f.normal[0] + 1) < 1e-6 and f.center[0] < 1e-6][0]
    x1 = [t for t, f in geo.faces.items() if f.normal and abs(f.normal[0] - 1) < 1e-6][0]
    return p, geo, x0, x1


def test_cantilever_static():
    p, geo, x0, x1 = _beam()
    m = g.make_mesh(p, "보통")
    F, L, b, h = 100.0, 100.0, 10.0, 10.0
    I = b * h ** 3 / 12
    r = elastic.solve_static(m, {v: STEEL for v in geo.volumes},
                             [{"kind": "fixed", "faces": [x0], "name": "fix"},
                              {"kind": "force", "faces": [x1], "vector": [0, 0, -F], "name": "F"}])
    tip = r["displacement"][m.nodes[:, 0] > L - 1e-6][:, 2].mean()
    exact = -F * L ** 3 / (3 * STEEL["E"] * 1000 * I)
    # 전단 변형(티모셴코)까지 넣은 값: δ_s = F L / (κ G A)
    G = STEEL["E"] * 1000 / (2 * 1.3)
    exact_t = exact - F * L / (5 / 6 * G * b * h)
    print("tip", tip, "Euler", exact, "Timoshenko", exact_t)
    assert abs(tip / exact_t - 1) < 0.03
    # 반력 = 하중
    assert np.allclose(r["reactions"]["fix"], [0, 0, F], atol=1e-6 * F + 1e-3)
    # 고정부에서 조금 떨어진 곳(x=L/2) 윗면 굽힘 응력 σ = M c / I
    sel = (np.abs(m.nodes[:, 0] - L / 2) < 1e-6) & (np.abs(m.nodes[:, 2] - h) < 1e-6)
    sx = r["stress"][sel, 0].mean()
    exact_s = F * (L / 2) * (h / 2) / I
    print("sx", sx, exact_s)
    assert abs(sx / exact_s - 1) < 0.05


def test_cantilever_modal():
    p, geo, x0, x1 = _beam()
    m = g.make_mesh(p, "보통")
    r = elastic.solve_modal(m, {v: STEEL for v in geo.volumes}, [{"kind": "fixed", "faces": [x0], "name": "fix"}],
                            n_modes=4)
    E, rho, L, b, h = STEEL["E"] * 1e3, STEEL["density"] * 1e-9, 100.0, 10.0, 10.0
    I, A = b * h ** 3 / 12, b * h
    f1 = 1.875104 ** 2 / (2 * np.pi) * np.sqrt(E * I / (rho * A * L ** 4))
    print("modal", r["freqs"], "exact f1", f1)
    # 정사각 단면 → 1,2차는 같은 진동수(y·z 방향)
    assert abs(r["freqs"][0] / f1 - 1) < 0.03
    assert abs(r["freqs"][1] / f1 - 1) < 0.03


def test_pressure_and_gravity():
    p, geo, x0, x1 = _beam("거칠게")
    m = g.make_mesh(p, "거칠게")
    top = [t for t, f in geo.faces.items() if f.normal and abs(f.normal[2] - 1) < 1e-6][0]
    r = elastic.solve_static(m, {v: STEEL for v in geo.volumes},
                             [{"kind": "fixed", "faces": [x0], "name": "fix"},
                              {"kind": "pressure", "faces": [top], "value": 0.1},
                              {"kind": "gravity", "vector": [0, 0, -elastic.G_MM]}])
    W = 0.1 * 100 * 10 + 7.85e-9 * 1e4 * elastic.G_MM
    assert np.allclose(r["applied"], [0, 0, -W], rtol=1e-6)
    assert np.allclose(r["reactions"]["fix"], [0, 0, W], rtol=1e-4)




def test_thermal_bar():
    """양 끝 온도 고정 → 직선 온도 분포, 열유속 q = k ΔT / L"""
    from vectorflow.fem import thermal
    p, geo, x0, x1 = _beam()
    m = g.make_mesh(p, "거칠게")
    r = thermal.solve_thermal(m, {v: STEEL for v in geo.volumes},
                              [{"kind": "temperature", "faces": [x0], "value": 100},
                               {"kind": "temperature", "faces": [x1], "value": 20}])
    exact = 100 - 80 * m.nodes[:, 0] / 100
    assert np.abs(r["temperature"] - exact).max() < 1e-6
    q = 51.9 * 80 / 0.1                       # W/m²
    assert abs(r["flux"][:, 0].mean() / q - 1) < 1e-6


def test_convection_fin_energy():
    """열 입력 = 대류로 나가는 열 (에너지 수지)"""
    from vectorflow.fem import thermal
    p, geo, x0, x1 = _beam()
    m = g.make_mesh(p, "거칠게")
    others = [t for t in geo.faces if t != x0]
    r = thermal.solve_thermal(m, {v: STEEL for v in geo.volumes},
                              [{"kind": "heat_flow", "faces": [x0], "value": 5.0},
                               {"kind": "convection", "faces": others, "h": 50, "t_inf": 20}])
    from vectorflow.fem import core
    out = 0.0
    for t in others:
        tris = m.tris[t]
        ids, w = core.scalar_face_load(m.nodes, tris, 50e-6)
        out += (w * (r["temperature"][ids] - 20)).sum()
    assert abs(out / 5.0 - 1) < 1e-6


def test_potential_flow_duct():
    """곧은 관: 어디서나 속도 = 입구 속도"""
    from vectorflow.fem import thermal
    p, geo, x0, x1 = _beam()
    m = g.make_mesh(p, "거칠게")
    r = thermal.solve_potential_flow(m, {"rho": 1000},
                                     [{"kind": "inlet", "faces": [x0], "velocity": 2.0},
                                      {"kind": "outlet", "faces": [x1]}])
    assert np.allclose(r["velocity"][:, 0], 2.0, rtol=1e-6)
    assert np.abs(r["pressure"]).max() < 1e-6


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("통과:", name)
