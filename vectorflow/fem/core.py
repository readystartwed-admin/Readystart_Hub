"""2차 사면체(10절점) · 2차 삼각형(6절점) 요소 공통 계산.

절점 순서는 gmsh 와 같다.
  사면체: 꼭짓점 0~3, 모서리 4:(0,1) 5:(1,2) 6:(2,0) 7:(3,0) 8:(3,2) 9:(3,1)
  삼각형: 꼭짓점 0~2, 모서리 3:(0,1) 4:(1,2) 5:(2,0)
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

TET_EDGES = [(0, 1), (1, 2), (2, 0), (3, 0), (3, 2), (3, 1)]
TRI_EDGES = [(0, 1), (1, 2), (2, 0)]
CHUNK = 20000          # 요소를 이만큼씩 나눠서 계산 (메모리 절약)


# 적분점 ------------------------------------------------------------------------
@lru_cache(maxsize=None)
def quad(kind: str, degree: int):
    """kind: 'tet' / 'tri'. 돌려주는 값: (적분점 (Q,dim), 가중치 (Q,))"""
    if kind == "tet" and degree <= 2:
        a, b = 0.5854101966249685, 0.1381966011250105
        p = np.array([[b, b, b], [a, b, b], [b, a, b], [b, b, a]])
        return p, np.full(4, 1 / 24)
    if kind == "tri" and degree <= 2:
        p = np.array([[1 / 6, 1 / 6], [2 / 3, 1 / 6], [1 / 6, 2 / 3]])
        return p, np.full(3, 1 / 6)
    if kind == "tri" and degree <= 4:
        a, b = 0.445948490915965, 0.091576213509771
        wa, wb = 0.223381589678011 / 2, 0.109951743655322 / 2
        p = np.array([[a, a], [1 - 2 * a, a], [a, 1 - 2 * a], [b, b], [1 - 2 * b, b], [b, 1 - 2 * b]])
        return p, np.array([wa, wa, wa, wb, wb, wb])
    # 사면체 4차 (질량 행렬용): gmsh 의 적분 규칙을 빌려 쓴다
    from ..geometry import _LOCK, _gmsh
    with _LOCK:
        gmsh = _gmsh()
        pts, w = gmsh.model.mesh.getIntegrationPoints(4, "Gauss4")
    return np.asarray(pts).reshape(-1, 3), np.asarray(w)


# 형상 함수 ---------------------------------------------------------------------
def tet10(pts: np.ndarray):
    """pts (Q,3) 자연 좌표 → N (Q,10), dN/dξ (Q,10,3)"""
    pts = np.atleast_2d(pts)
    x, y, z = pts[:, 0], pts[:, 1], pts[:, 2]
    L = np.stack([1 - x - y - z, x, y, z], 1)                    # (Q,4)
    dL = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
    Q = len(pts)
    N = np.empty((Q, 10))
    dN = np.empty((Q, 10, 3))
    for i in range(4):
        N[:, i] = L[:, i] * (2 * L[:, i] - 1)
        dN[:, i] = (4 * L[:, i] - 1)[:, None] * dL[i]
    for k, (a, b) in enumerate(TET_EDGES):
        N[:, 4 + k] = 4 * L[:, a] * L[:, b]
        dN[:, 4 + k] = 4 * (L[:, a, None] * dL[b] + L[:, b, None] * dL[a])
    return N, dN


def tri6(pts: np.ndarray):
    pts = np.atleast_2d(pts)
    x, y = pts[:, 0], pts[:, 1]
    L = np.stack([1 - x - y, x, y], 1)
    dL = np.array([[-1, -1], [1, 0], [0, 1]], float)
    Q = len(pts)
    N = np.empty((Q, 6))
    dN = np.empty((Q, 6, 2))
    for i in range(3):
        N[:, i] = L[:, i] * (2 * L[:, i] - 1)
        dN[:, i] = (4 * L[:, i] - 1)[:, None] * dL[i]
    for k, (a, b) in enumerate(TRI_EDGES):
        N[:, 3 + k] = 4 * L[:, a] * L[:, b]
        dN[:, 3 + k] = 4 * (L[:, a, None] * dL[b] + L[:, b, None] * dL[a])
    return N, dN


TET10_NODES = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1],
                        [.5, 0, 0], [.5, .5, 0], [0, .5, 0], [0, 0, .5], [0, .5, .5], [.5, 0, .5]])


def tet_grads(X: np.ndarray, T: np.ndarray, dN: np.ndarray):
    """요소 좌표로 실제 기울기 계산. X (N,3), T (e,10), dN (Q,10,3) → dNdx (e,Q,10,3), detJ (e,Q)"""
    xe = X[T]                                       # (e,10,3)
    J = np.einsum("eai,qaj->eqij", xe, dN)          # J[i,j] = Σ x_a,i dN_a/dξ_j
    det = np.linalg.det(J)
    inv = np.linalg.inv(J)                          # inv[j,i]
    dNdx = np.einsum("qaj,eqji->eqai", dN, inv)
    return dNdx, det


def surface_vectors(X: np.ndarray, tris: np.ndarray, dN: np.ndarray):
    """삼각형 적분점의 면적 벡터 (e,Q,3): 크기 = 면적 배율, 방향 = 법선 (gmsh 방향)"""
    xe = X[tris]                                    # (e,6,3)
    t1 = np.einsum("eai,qa->eqi", xe, dN[:, :, 0])
    t2 = np.einsum("eai,qa->eqi", xe, dN[:, :, 1])
    return np.cross(t1, t2)


def outward_sign(X: np.ndarray, T: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """각 표면 삼각형의 gmsh 법선이 몸체 바깥쪽이면 +1, 안쪽이면 -1.
    삼각형 꼭짓점 3개를 가진 사면체를 찾아 그 무게중심과 비교한다."""
    faces = np.concatenate([T[:, [0, 1, 2]], T[:, [0, 1, 3]], T[:, [0, 2, 3]], T[:, [1, 2, 3]]])
    owner = np.tile(np.arange(len(T)), 4)
    key_f = np.sort(faces, 1)
    key_t = np.sort(tris[:, :3], 1)
    n = int(X.shape[0]) + 1
    hf = (key_f[:, 0] * n + key_f[:, 1]) * n + key_f[:, 2]
    ht = (key_t[:, 0] * n + key_t[:, 1]) * n + key_t[:, 2]
    order = np.argsort(hf)
    pos = np.searchsorted(hf[order], ht)
    pos = np.clip(pos, 0, len(order) - 1)
    tet = owner[order[pos]]
    xc = X[T[tet, :4]].mean(1)
    a, b, c = X[tris[:, 0]], X[tris[:, 1]], X[tris[:, 2]]
    nrm = np.cross(b - a, c - a)
    s = np.sign(np.einsum("ei,ei->e", nrm, (a + b + c) / 3 - xc))
    s[s == 0] = 1
    return s


def node_normals(X: np.ndarray, T: np.ndarray, tris: np.ndarray):
    """면에 속한 절점마다 바깥쪽 단위 법선 (면적 가중 평균). → (절점 번호 배열, 법선 (n,3))"""
    s = outward_sign(X, T, tris)
    a, b, c = X[tris[:, 0]], X[tris[:, 1]], X[tris[:, 2]]
    nrm = np.cross(b - a, c - a) * s[:, None]
    ids = np.unique(tris)
    pos = np.searchsorted(ids, tris)
    acc = np.zeros((len(ids), 3))
    for k in range(6):
        np.add.at(acc, pos[:, k], nrm)
    acc /= np.linalg.norm(acc, axis=1, keepdims=True) + 1e-30
    return ids, acc


def face_area(X, tris) -> float:
    p, w = quad("tri", 2)
    _, dN = tri6(p)
    sv = surface_vectors(X, tris, dN)
    return float((np.linalg.norm(sv, axis=2) * w).sum())


def integrate_face(X, T, tris, traction: np.ndarray | None = None, pressure: float | None = None, ndof=3):
    """면에 걸린 하중을 절점 힘으로 바꾼다.
    traction: 단위 면적당 힘 벡터 (3,)  (N/mm²) / pressure: 면을 누르는 압력 (MPa, 바깥 법선 반대 방향)
    돌려주는 값: (절점 번호 (n,), 절점 힘 (n,3))"""
    p, w = quad("tri", 2)
    N, dN = tri6(p)
    sv = surface_vectors(X, tris, dN)               # (e,Q,3)
    if pressure is not None:
        s = outward_sign(X, T, tris)
        q = -pressure * sv * s[:, None, None]       # 압력 × 면적벡터(바깥) → 안쪽으로 미는 힘
    else:
        q = np.linalg.norm(sv, axis=2)[..., None] * np.asarray(traction)[None, None, :]
    fe = np.einsum("q,qa,eqi->eai", w, N, q)        # (e,6,3)
    ids = np.unique(tris)
    pos = np.searchsorted(ids, tris)
    out = np.zeros((len(ids), 3))
    for k in range(6):
        np.add.at(out, pos[:, k], fe[:, k])
    return ids, out


def scalar_face_load(X, tris, value: float):
    """면에 고르게 걸린 스칼라 값(열유속 등) → 절점 값 ∫ N q dA"""
    p, w = quad("tri", 2)
    N, dN = tri6(p)
    jac = np.linalg.norm(surface_vectors(X, tris, dN), axis=2)    # (e,Q)
    fe = np.einsum("q,qa,eq->ea", w, N, jac) * value
    ids = np.unique(tris)
    pos = np.searchsorted(ids, tris)
    out = np.zeros(len(ids))
    for k in range(6):
        np.add.at(out, pos[:, k], fe[:, k])
    return ids, out


def face_mass(X, tris, h: float):
    """대류 경계용 ∫ h N_i N_j dA 를 (행, 열, 값) 으로"""
    p, w = quad("tri", 4)
    N, dN = tri6(p)
    jac = np.linalg.norm(surface_vectors(X, tris, dN), axis=2)
    me = np.einsum("q,qa,qb,eq->eab", w, N, N, jac) * h
    rows = np.repeat(tris, 6, axis=1).ravel()
    cols = np.tile(tris, (1, 6)).ravel()
    return rows, cols, me.ravel()


def nodal_average(n_nodes: int, T: np.ndarray, values: np.ndarray) -> np.ndarray:
    """요소 절점 값 (e,10,...) 을 절점마다 평균"""
    shape = values.shape[2:]
    acc = np.zeros((n_nodes,) + shape)
    cnt = np.zeros(n_nodes)
    for k in range(T.shape[1]):
        np.add.at(acc, T[:, k], values[:, k])
        np.add.at(cnt, T[:, k], 1)
    cnt[cnt == 0] = 1
    return acc / cnt.reshape((-1,) + (1,) * len(shape))


def check_mesh(X, T):
    p, _ = quad("tet", 2)
    _, dN = tet10(p)
    bad = 0
    for s in range(0, len(T), CHUNK):
        _, det = tet_grads(X, T[s:s + CHUNK], dN)
        bad += int((det <= 0).sum())
    return bad


def solve_spd(K, f, tol=1e-8, progress=None, near_null=None):
    """대칭 양의 정부호 연립방정식 풀기. 작으면 직접법, 크면 AMG 로 미리 다듬은 공액기울기법."""
    import scipy.sparse.linalg as spla
    n = K.shape[0]
    if n <= 60000:
        return spla.spsolve(K.tocsc(), f)
    try:
        import pyamg
        if progress:
            progress(f"연립방정식 {n:,}개 푸는 중 (AMG)…")
        ml = pyamg.smoothed_aggregation_solver(K.tocsr(), B=near_null, max_coarse=500)
        res = []
        x = ml.solve(f, tol=tol, accel="cg", maxiter=400, residuals=res)
        if res and res[-1] > tol * 100 * (res[0] or 1):
            raise RuntimeError("수렴 안 됨")
        return x
    except ImportError:
        return spla.spsolve(K.tocsc(), f)
