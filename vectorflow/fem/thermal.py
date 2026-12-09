"""열전달(정상 · 과도)과 이상 유동(포텐셜 유동) 해석. 둘 다 같은 스칼라 확산 방정식이다.

열전달 가정: 전도만 계산하고, 표면의 대류는 열전달계수 h 로 넣는다. 복사 · 상변화 · 유체 내부 흐름은 다루지 않는다.
유동(미리보기) 가정: 점성이 없고 압축되지 않는 이상 유동. 소용돌이 · 난류 · 박리 · 마찰 압력 손실은 나오지 않는다.
  → 유체가 '어느 쪽으로 얼마나 빠르게' 나눠 흐르는지 감을 잡는 용도다. 압력 손실이 중요하면 CFD(Fluent · OpenFOAM)가 필요하다.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp

from . import core
from .elastic import SolveError, _faces_tris


def assemble_diffusion(mesh, kappa: np.ndarray):
    """∫ κ ∇N·∇N dV  (κ: 요소별 값)"""
    X, T = mesh.nodes, mesh.tets
    p, w = core.quad("tet", 2)
    _, dN = core.tet10(p)
    rows, cols, vals = [], [], []
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        dNdx, det = core.tet_grads(X, Tc, dN)
        ke = np.einsum("q,eq,eqai,eqbi,e->eab", w, det, dNdx, dNdx, kappa[s:s + core.CHUNK], optimize=True)
        rows.append(np.repeat(Tc, 10, axis=1).ravel())
        cols.append(np.tile(Tc, (1, 10)).ravel())
        vals.append(ke.ravel())
    n = mesh.n_nodes
    return sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()


def assemble_capacity(mesh, c: np.ndarray):
    """∫ c N N dV  (c = ρ·cp, 요소별)"""
    X, T = mesh.nodes, mesh.tets
    p, w = core.quad("tet", 4)
    N, dN = core.tet10(p)
    rows, cols, vals = [], [], []
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        _, det = core.tet_grads(X, Tc, dN)
        me = np.einsum("q,eq,qa,qb,e->eab", w, det, N, N, c[s:s + core.CHUNK])
        rows.append(np.repeat(Tc, 10, axis=1).ravel())
        cols.append(np.tile(Tc, (1, 10)).ravel())
        vals.append(me.ravel())
    n = mesh.n_nodes
    return sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()


def _volume_load(mesh, per_elem: np.ndarray):
    """∫ q N dV  (q: 요소별 단위 부피당 값)"""
    X, T = mesh.nodes, mesh.tets
    p, w = core.quad("tet", 2)
    N, dN = core.tet10(p)
    f = np.zeros(mesh.n_nodes)
    vol = np.zeros(len(T))
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        _, det = core.tet_grads(X, Tc, dN)
        np.add.at(f, Tc, np.einsum("q,eq,qa,e->ea", w, det, N, per_elem[s:s + core.CHUNK]))
        vol[s:s + core.CHUNK] = (det * w).sum(1)
    return f, vol


def element_volumes(mesh):
    return _volume_load(mesh, np.zeros(mesh.n_elems))[1]


def gradient(mesh, phi: np.ndarray):
    """절점 값의 기울기 (N,3) — 요소 절점에서 계산해서 평균"""
    X, T = mesh.nodes, mesh.tets
    _, dN = core.tet10(core.TET10_NODES)
    acc = np.zeros((mesh.n_nodes, 3))
    cnt = np.zeros(mesh.n_nodes)
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        dNdx, _ = core.tet_grads(X, Tc, dN)
        gq = np.einsum("eqai,ea->eqi", dNdx, phi[Tc])
        for k in range(10):
            np.add.at(acc, Tc[:, k], gq[:, k])
            np.add.at(cnt, Tc[:, k], 1)
    cnt[cnt == 0] = 1
    return acc / cnt[:, None]


def _per_elem(mesh, materials, key, scale):
    out = np.empty(mesh.n_elems)
    for body in np.unique(mesh.tet_body):
        m = materials.get(int(body))
        if m is None:
            raise SolveError(f"몸체 {body} 에 재질이 지정되지 않았습니다.")
        if m.get(key) in (None, 0):
            raise SolveError(f"재질 '{m.get('name', body)}' 에 {key} 값이 없습니다. 물성표에서 확인해 주세요.")
        out[mesh.tet_body == body] = m[key] * scale
    return out


def _thermal_system(mesh, materials, conditions):
    k = _per_elem(mesh, materials, "k", 1e-3)                  # W/(m·K) → W/(mm·K)
    K = assemble_diffusion(mesh, k)
    f = np.zeros(mesh.n_nodes)
    fixed = {}
    extra = []
    X = mesh.nodes
    for c in conditions:
        kind = c["kind"]
        if kind == "temperature":
            for n in np.unique(_faces_tris(mesh, c["faces"])):
                fixed[n] = float(c["value"])
        elif kind in ("heat_flux", "heat_flow"):
            tris = _faces_tris(mesh, c["faces"])
            q = float(c["value"])
            if kind == "heat_flow":                            # 전체 W → W/mm²
                q /= core.face_area(X, tris)
            else:
                q *= 1e-6                                      # W/m² → W/mm²
            ids, fn = core.scalar_face_load(X, tris, q)
            f[ids] += fn
        elif kind == "convection":
            tris = _faces_tris(mesh, c["faces"])
            h = float(c["h"]) * 1e-6                           # W/(m²·K) → W/(mm²·K)
            r, cc, v = core.face_mass(X, tris, h)
            extra.append((r, cc, v))
            ids, fn = core.scalar_face_load(X, tris, h * float(c["t_inf"]))
            f[ids] += fn
        elif kind == "heat_gen":
            vol = element_volumes(mesh)
            bodies = c.get("bodies") or list(np.unique(mesh.tet_body))
            sel = np.isin(mesh.tet_body, bodies)
            qv = np.zeros(mesh.n_elems)
            qv[sel] = float(c["value"]) / vol[sel].sum()       # 전체 W 를 부피로 나눔
            f += _volume_load(mesh, qv)[0]
    if extra:
        n = mesh.n_nodes
        K = K + sp.coo_matrix((np.concatenate([e[2] for e in extra]),
                               (np.concatenate([e[0] for e in extra]), np.concatenate([e[1] for e in extra]))),
                              shape=(n, n)).tocsr()
    return K, f, fixed, k


def solve_thermal(mesh, materials: dict, conditions: list, progress=None) -> dict:
    K, f, fixed, kel = _thermal_system(mesh, materials, conditions)
    kinds = {c["kind"] for c in conditions}
    if not fixed and "convection" not in kinds:
        raise SolveError("열이 빠져나갈 곳이 없습니다. '온도 고정' 이나 '대류(공기 냉각)' 를 한 면 이상 걸어 주세요.\n"
                         "(열이 들어오기만 하면 온도가 끝없이 올라가서 정상 상태가 없어요)")
    T = _solve_fixed(K, f, fixed, progress)
    grad = gradient(mesh, T)
    k_node = core.nodal_average(mesh.n_nodes, mesh.tets, np.repeat(kel[:, None], 10, 1))
    flux = -k_node[:, None] * grad * 1e6                       # W/mm² → W/m²
    # 들어오고 나가는 열 확인 (에너지 수지)
    R = K @ T - f
    return {"type": "thermal", "temperature": T, "flux": flux, "flux_mag": np.linalg.norm(flux, axis=1),
            "balance_W": float(R[list(fixed)].sum()) if fixed else 0.0, "n_dof": mesh.n_nodes}


def solve_transient(mesh, materials, conditions, t_end: float, steps: int = 40, t0: float = 20.0, progress=None):
    """과도 열전달 (후진 오일러). 결과: 시간 목록과 각 시간의 온도"""
    import scipy.sparse.linalg as spla
    K, f, fixed, _ = _thermal_system(mesh, materials, conditions)
    # ρ[g/cm³]·cp[J/(kg·K)] → J/(mm³·K):  ρ×1e-6 kg/mm³ × cp
    rc = _per_elem(mesh, materials, "density", 1e-6) * _per_elem(mesh, materials, "cp", 1.0)
    C = assemble_capacity(mesh, rc)
    dt = t_end / steps
    A = (C / dt + K).tocsr()
    n = mesh.n_nodes
    free = np.ones(n, bool)
    fx = np.array(sorted(fixed), dtype=np.int64)
    fv = np.array([fixed[i] for i in fx])
    free[fx] = False
    lu = spla.splu(A[free][:, free].tocsc())
    T = np.full(n, float(t0))
    T[fx] = fv
    times, temps = [0.0], [T.copy()]
    for i in range(steps):
        rhs = (C @ T) / dt + f
        rhs = rhs[free] - (A[free][:, fx] @ fv if fx.size else 0)
        T[free] = lu.solve(rhs)
        times.append((i + 1) * dt)
        temps.append(T.copy())
        if progress:
            progress(f"시간 {times[-1]:.4g} s / {t_end:g} s")
    return {"type": "transient", "times": np.array(times), "temps": np.array(temps), "temperature": T,
            "n_dof": n}


def _solve_fixed(K, f, fixed, progress=None):
    n = K.shape[0]
    fx = np.array(sorted(fixed), dtype=np.int64)
    fv = np.array([fixed[i] for i in fx])
    free = np.ones(n, bool)
    free[fx] = False
    x = np.zeros(n)
    x[fx] = fv
    rhs = f[free] - (K[free][:, fx] @ fv if fx.size else 0)
    x[free] = core.solve_spd(K[free][:, free], rhs, progress=progress)
    return x


def solve_potential_flow(mesh, fluid: dict, conditions: list, progress=None) -> dict:
    """입구 속도(m/s)와 출구를 받아 이상 유동 속도장과 (베르누이) 압력을 계산한다."""
    X = mesh.nodes
    K = assemble_diffusion(mesh, np.ones(mesh.n_elems))
    f = np.zeros(mesh.n_nodes)
    fixed = {}
    q_in = 0.0
    out_faces = []
    for c in conditions:
        if c["kind"] == "inlet":
            tris = _faces_tris(mesh, c["faces"])
            v = float(c["velocity"]) * 1000.0                  # m/s → mm/s
            ids, fn = core.scalar_face_load(X, tris, v)         # ∂φ/∂n = -v (들어오는 방향)
            f[ids] += fn
            q_in += v * core.face_area(X, tris)
        elif c["kind"] == "outlet":
            out_faces += list(c["faces"])
            for n in np.unique(_faces_tris(mesh, c["faces"])):
                fixed[n] = 0.0
    if q_in == 0 or not fixed:
        raise SolveError("유동 해석에는 '입구'(속도) 와 '출구' 가 각각 한 면 이상 필요합니다.")
    phi = _solve_fixed(K, f, fixed, progress)
    vel = -gradient(mesh, phi) / 1000.0                         # mm/s → m/s
    speed = np.linalg.norm(vel, axis=1)
    out_ids = np.unique(_faces_tris(mesh, out_faces))
    v_out = float(speed[out_ids].mean())
    rho = float(fluid.get("rho", 1000.0))                       # kg/m³
    p = 0.5 * rho * (v_out ** 2 - speed ** 2)                   # Pa, 출구 기준 (게이지 압력)
    area_out = core.face_area(X, _faces_tris(mesh, out_faces))
    return {"type": "flow", "velocity": vel, "speed": speed, "pressure": p, "phi": phi,
            "flow_rate_Ls": q_in * 1e-6, "v_out_mean": q_in / area_out / 1000.0, "n_dof": mesh.n_nodes,
            "fluid": fluid}
