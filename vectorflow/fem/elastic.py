"""선형 정적 구조 해석과 진동(모달) 해석.

가정: 작은 변형 · 선형 탄성 · 등방성 재질. 여러 몸체는 붙어 있는(bonded) 것으로 본다.
(접촉 · 마찰 · 소성 · 큰 변형은 다루지 않는다 → 결과 설명에서 사용자에게 알려 준다.)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp

from . import core

G_MM = 9806.65            # 중력 가속도 mm/s²


class SolveError(Exception):
    pass


def d_matrix(E: float, nu: float) -> np.ndarray:
    lam = E * nu / ((1 + nu) * (1 - 2 * nu))
    mu = E / (2 * (1 + nu))
    D = np.zeros((6, 6))
    D[:3, :3] = lam
    D[np.arange(3), np.arange(3)] += 2 * mu
    D[np.arange(3, 6), np.arange(3, 6)] = mu
    return D


def _b_matrix(dNdx):
    """dNdx (e,Q,10,3) → B (e,Q,6,30)  변형률 순서 xx yy zz xy yz zx (공학 전단 변형률)"""
    e, q = dNdx.shape[:2]
    B = np.zeros((e, q, 6, 30))
    dx, dy, dz = dNdx[..., 0], dNdx[..., 1], dNdx[..., 2]
    B[:, :, 0, 0::3] = dx
    B[:, :, 1, 1::3] = dy
    B[:, :, 2, 2::3] = dz
    B[:, :, 3, 0::3] = dy
    B[:, :, 3, 1::3] = dx
    B[:, :, 4, 1::3] = dz
    B[:, :, 4, 2::3] = dy
    B[:, :, 5, 0::3] = dz
    B[:, :, 5, 2::3] = dx
    return B


def _dofs(T):
    return (T[:, :, None] * 3 + np.arange(3)).reshape(len(T), 30)


def _props(mesh, materials):
    """몸체별 재질 → 요소별 (E MPa, ν, ρ t/mm³, 항복 MPa)"""
    E = np.empty(mesh.n_elems)
    nu = np.empty(mesh.n_elems)
    rho = np.empty(mesh.n_elems)
    for body in np.unique(mesh.tet_body):
        m = materials.get(int(body))
        if m is None:
            raise SolveError(f"몸체 {body} 에 재질이 지정되지 않았습니다.")
        sel = mesh.tet_body == body
        E[sel] = m["E"] * 1000.0
        nu[sel] = m["nu"]
        rho[sel] = m["density"] * 1e-9
    return E, nu, rho


def assemble_stiffness(mesh, E, nu, progress=None):
    X, T = mesh.nodes, mesh.tets
    p, w = core.quad("tet", 2)
    _, dN = core.tet10(p)
    rows, cols, vals = [], [], []
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        dNdx, det = core.tet_grads(X, Tc, dN)
        if (det <= 0).any():
            raise SolveError("메시에 뒤집힌 요소가 있습니다. 메시를 다시 만들어 주세요.")
        B = _b_matrix(dNdx)
        D = np.stack([d_matrix(a, b) for a, b in zip(E[s:s + core.CHUNK], nu[s:s + core.CHUNK])])
        Ke = np.einsum("q,eq,eqki,ekl,eqlj->eij", w, det, B, D, B, optimize=True)
        d = _dofs(Tc)
        rows.append(np.repeat(d, 30, axis=1).ravel())
        cols.append(np.tile(d, (1, 30)).ravel())
        vals.append(Ke.ravel())
        if progress:
            progress(f"강성 행렬 조립 {min(s + core.CHUNK, len(T)):,}/{len(T):,}")
    n = mesh.n_nodes * 3
    K = sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    return K


def assemble_mass(mesh, rho):
    X, T = mesh.nodes, mesh.tets
    p, w = core.quad("tet", 4)
    N, dN = core.tet10(p)
    rows, cols, vals = [], [], []
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        _, det = core.tet_grads(X, Tc, dN)
        me = np.einsum("q,eq,qa,qb,e->eab", w, det, N, N, rho[s:s + core.CHUNK])   # (e,10,10)
        for c in range(3):
            d = Tc * 3 + c
            rows.append(np.repeat(d, 10, axis=1).ravel())
            cols.append(np.tile(d, (1, 10)).ravel())
            vals.append(me.ravel())
    n = mesh.n_nodes * 3
    return sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()


def _faces_tris(mesh, faces):
    tr = [mesh.tris[f] for f in faces if f in mesh.tris]
    if not tr:
        raise SolveError("선택한 면을 메시에서 찾지 못했습니다. 메시를 다시 만들어 주세요.")
    return np.vstack(tr)


@dataclass
class Constraints:
    fixed: np.ndarray                     # 고정 자유도 번호
    values: np.ndarray                    # 고정 자유도 값 (강제 변위)
    penalty: sp.csr_matrix | None         # 미끄럼·핀 지지 벌칙 강성
    groups: dict = field(default_factory=dict)   # 조건 이름 → 자유도 번호 (반력 계산용)


def build_constraints(mesh, conditions, K) -> Constraints:
    X, T = mesh.nodes, mesh.tets
    fixed, groups = {}, {}
    pen_r, pen_c, pen_v = [], [], []
    kpen = float(K.diagonal().max()) * 1e3
    for i, c in enumerate(conditions):
        kind = c["kind"]
        name = c.get("name") or f"{kind}{i}"
        if kind == "fixed":
            ids = np.unique(_faces_tris(mesh, c["faces"]))
            d = (ids[:, None] * 3 + np.arange(3)).ravel()
            for x in d:
                fixed[x] = 0.0
            groups[name] = d
        elif kind == "displacement":
            ids = np.unique(_faces_tris(mesh, c["faces"]))
            dd = []
            for comp, v in enumerate(c["vector"]):
                if v is None:
                    continue
                for n in ids:
                    fixed[n * 3 + comp] = float(v)
                    dd.append(n * 3 + comp)
            groups[name] = np.array(dd, dtype=np.int64)
        elif kind in ("frictionless", "pin"):
            tris = _faces_tris(mesh, c["faces"])
            ids, nrm = core.node_normals(X, T, tris)
            dirs = [nrm]
            if kind == "pin":
                ax = c.get("axis")
                if ax is None:
                    raise SolveError("핀 지지는 원통면(구멍)에만 걸 수 있습니다.")
                dirs.append(np.tile(np.asarray(ax, float), (len(ids), 1)))
            for dvec in dirs:
                blk = kpen * np.einsum("ni,nj->nij", dvec, dvec)     # (n,3,3)
                d = ids[:, None] * 3 + np.arange(3)
                pen_r.append(np.repeat(d, 3, axis=1).ravel())
                pen_c.append(np.tile(d, (1, 3)).ravel())
                pen_v.append(blk.ravel())
            groups[name] = (ids[:, None] * 3 + np.arange(3)).ravel()
    n = K.shape[0]
    P = None
    if pen_r:
        P = sp.coo_matrix((np.concatenate(pen_v), (np.concatenate(pen_r), np.concatenate(pen_c))), shape=(n, n)).tocsr()
    fx = np.array(sorted(fixed), dtype=np.int64)
    return Constraints(fx, np.array([fixed[k] for k in fx]), P, groups)


def load_vector(mesh, conditions, rho):
    X, T = mesh.nodes, mesh.tets
    f = np.zeros(mesh.n_nodes * 3)
    for c in conditions:
        kind = c["kind"]
        if kind == "force":
            tris = _faces_tris(mesh, c["faces"])
            area = core.face_area(X, tris)
            ids, fn = core.integrate_face(X, T, tris, traction=np.asarray(c["vector"], float) / area)
            f[(ids[:, None] * 3 + np.arange(3)).ravel()] += fn.ravel()
        elif kind == "pressure":
            tris = _faces_tris(mesh, c["faces"])
            ids, fn = core.integrate_face(X, T, tris, pressure=float(c["value"]))
            f[(ids[:, None] * 3 + np.arange(3)).ravel()] += fn.ravel()
        elif kind == "gravity":
            g = np.asarray(c.get("vector", (0, 0, -G_MM)), float)
            p, w = core.quad("tet", 2)
            N, dN = core.tet10(p)
            for s in range(0, len(T), core.CHUNK):
                Tc = T[s:s + core.CHUNK]
                _, det = core.tet_grads(X, Tc, dN)
                fe = np.einsum("q,eq,qa,e->ea", w, det, N, rho[s:s + core.CHUNK])     # (e,10)
                for comp in range(3):
                    np.add.at(f, Tc * 3 + comp, fe * g[comp])
    return f


def rigid_modes(X):
    """AMG 가 잘 수렴하도록 강체 운동 6개 (near-nullspace)"""
    n = len(X)
    B = np.zeros((n * 3, 6))
    c = X - X.mean(0)
    for i in range(3):
        B[i::3, i] = 1
    B[0::3, 3], B[1::3, 3] = -c[:, 1], c[:, 0]
    B[1::3, 4], B[2::3, 4] = -c[:, 2], c[:, 1]
    B[0::3, 5], B[2::3, 5] = c[:, 2], -c[:, 0]
    return B


def _check_supported(cons: Constraints, conditions):
    kinds = {c["kind"] for c in conditions}
    if not cons.fixed.size and cons.penalty is None:
        raise SolveError("지지 조건이 없습니다. 물체가 허공에 떠 있으면 계산할 수 없어요.\n"
                         "'고정 지지' 로 붙잡을 면(볼트 자리, 용접면 등)을 하나 이상 골라 주세요.")
    if not (kinds & {"fixed", "displacement", "pin"}) and len(cons.fixed) < 6:
        raise SolveError("미끄럼 지지만으로는 물체가 미끄러져 나갈 수 있어요. '고정 지지' 를 하나 더 걸어 주세요.")


def nodal_stress(mesh, u, E, nu):
    """절점 응력 (N,6) — 요소 절점에서 계산해서 평균"""
    X, T = mesh.nodes, mesh.tets
    _, dN = core.tet10(core.TET10_NODES)
    acc = np.zeros((mesh.n_nodes, 6))
    cnt = np.zeros(mesh.n_nodes)
    for s in range(0, len(T), core.CHUNK):
        Tc = T[s:s + core.CHUNK]
        dNdx, _ = core.tet_grads(X, Tc, dN)
        B = _b_matrix(dNdx)                                    # (e,10,6,30)
        ue = u[_dofs(Tc)]                                      # (e,30)
        eps = np.einsum("eqkj,ej->eqk", B, ue)
        D = np.stack([d_matrix(a, b) for a, b in zip(E[s:s + core.CHUNK], nu[s:s + core.CHUNK])])
        sig = np.einsum("ekl,eql->eqk", D, eps)               # (e,10,6)
        for k in range(10):
            np.add.at(acc, Tc[:, k], sig[:, k])
            np.add.at(cnt, Tc[:, k], 1)
    cnt[cnt == 0] = 1
    return acc / cnt[:, None]


def von_mises(s):
    sx, sy, sz, txy, tyz, tzx = s.T
    return np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (txy ** 2 + tyz ** 2 + tzx ** 2))


def principal(s):
    sx, sy, sz, txy, tyz, tzx = s.T
    M = np.stack([np.stack([sx, txy, tzx], -1), np.stack([txy, sy, tyz], -1), np.stack([tzx, tyz, sz], -1)], -2)
    return np.linalg.eigvalsh(M)[:, ::-1]                     # 최대, 중간, 최소


def solve_static(mesh, materials: dict, conditions: list, progress=None) -> dict:
    E, nu, rho = _props(mesh, materials)
    K = assemble_stiffness(mesh, E, nu, progress)
    cons = build_constraints(mesh, conditions, K)
    _check_supported(cons, conditions)
    f = load_vector(mesh, conditions, rho)
    if not np.any(f) and not np.any(cons.values):
        raise SolveError("하중이 없습니다. '힘' · '압력' · '중력' 중 하나 이상을 걸어 주세요.")
    Kt = K + cons.penalty if cons.penalty is not None else K
    n = K.shape[0]
    free = np.ones(n, bool)
    free[cons.fixed] = False
    u = np.zeros(n)
    u[cons.fixed] = cons.values
    rhs = f[free] - Kt[free][:, cons.fixed] @ cons.values if cons.fixed.size else f[free]
    Kff = Kt[free][:, free]
    if progress:
        progress(f"연립방정식 {Kff.shape[0]:,}개 푸는 중…")
    near = rigid_modes(mesh.nodes)[free]
    uf = core.solve_spd(Kff, rhs, progress=progress, near_null=near)
    if not np.all(np.isfinite(uf)):
        raise SolveError("계산이 풀리지 않았습니다. 지지 조건이 충분한지 확인해 주세요.")
    u[free] = uf
    scale = np.abs(u).max()
    if scale > mesh.elem_size * 50 or scale > 1e6:
        raise SolveError("변형이 비정상적으로 큽니다. 물체가 지지 조건에 제대로 붙잡혀 있지 않은 것 같아요.")
    if progress:
        progress("응력 계산 중…")
    stress = nodal_stress(mesh, u, E, nu)
    R = K @ u - f                                             # 고정 자유도의 지지 반력
    if cons.penalty is not None:
        R = R + cons.penalty @ u                              # 미끄럼·핀 지지는 벌칙 스프링 힘
    fixed_mask = np.zeros(n, bool)
    fixed_mask[cons.fixed] = True
    reactions = {}
    for c in conditions:
        name = c.get("name")
        d = cons.groups.get(name)
        if d is None:
            continue
        if c["kind"] in ("frictionless", "pin"):
            r = -(cons.penalty @ u)[d]
        else:
            r = np.where(fixed_mask[d], R[d], 0.0)
        out = np.zeros(3)
        np.add.at(out, d % 3, r)
        reactions[name] = out
    U = u.reshape(-1, 3)
    return {
        "type": "static",
        "displacement": U,
        "disp_mag": np.linalg.norm(U, axis=1),
        "stress": stress,
        "von_mises": von_mises(stress),
        "principal": principal(stress),
        "reactions": reactions,
        "applied": f.reshape(-1, 3).sum(0),
        "n_dof": n,
    }


def solve_modal(mesh, materials: dict, conditions: list, n_modes=6, progress=None) -> dict:
    import scipy.sparse.linalg as spla
    E, nu, rho = _props(mesh, materials)
    K = assemble_stiffness(mesh, E, nu, progress)
    M = assemble_mass(mesh, rho)
    cons = build_constraints(mesh, [c for c in conditions if c["kind"] in ("fixed", "frictionless", "pin", "displacement")], K)
    Kt = K + cons.penalty if cons.penalty is not None else K
    n = K.shape[0]
    free = np.ones(n, bool)
    free[cons.fixed] = False
    Kff, Mff = Kt[free][:, free].tocsc(), M[free][:, free].tocsc()
    if progress:
        progress(f"고유진동수 {n_modes}개 찾는 중 (자유도 {Kff.shape[0]:,}개)…")
    free_free = not cons.fixed.size and cons.penalty is None
    k = n_modes + (6 if free_free else 0)
    sigma = -(2 * np.pi * 1.0) ** 2           # 0 Hz(강체 운동) 근처에서도 풀리게 조금 아래로
    vals, vecs = spla.eigsh(Kff, k=k, M=Mff, sigma=sigma, which="LM")
    order = np.argsort(vals)
    vals, vecs = vals[order], vecs[:, order]
    vals = np.clip(vals, 0, None)
    if free_free:
        vals, vecs = vals[6:], vecs[:, 6:]
    freqs = np.sqrt(vals) / (2 * np.pi)
    modes = []
    for i in range(len(freqs)):
        u = np.zeros(n)
        u[free] = vecs[:, i]
        U = u.reshape(-1, 3)
        U /= np.abs(U).max() or 1
        modes.append(U)
    # 유효 질량 비율 (각 방향으로 얼마나 크게 흔들리는 모드인지)
    Mfull = M
    total = np.array([Mfull[i::3][:, i::3].sum() for i in range(3)])
    part = []
    for U in modes:
        u = U.ravel()
        mu = u @ (Mfull @ u)
        g = np.array([u @ (Mfull @ np.tile(np.eye(3)[i], mesh.n_nodes)) for i in range(3)])
        part.append(g ** 2 / (mu * total))
    return {"type": "modal", "freqs": freqs, "modes": modes, "participation": np.array(part), "free_free": free_free,
            "n_dof": n}
