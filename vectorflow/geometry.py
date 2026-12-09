"""3D 모델 불러오기와 메시(요소망) 만들기. gmsh(OpenCASCADE 내장)를 사용한다.

- STEP(.step/.stp) · IGES(.igs/.iges) · BREP: 면(Face) 단위로 정확히 불러온다. (권장)
- STL: 삼각형 덩어리라서 면을 각도로 나눠서 추정한다. (참고용)
- Creo · SolidWorks · Inventor · NX 고유 파일(.prt/.sldprt/.ipt/...)은 직접 열 수 없다.
  각 CAD 에서 '다른 이름으로 저장 → STEP AP214/AP242' 로 내보내서 연다. (UNSUPPORTED_NATIVE 참고)

gmsh 는 전역 상태를 쓰는 라이브러리라서 모든 호출은 _LOCK 안에서 처음부터 다시 불러오는 방식으로 한다.
같은 파일을 같은 순서로 불러오면 면 번호(tag)가 똑같이 나오므로, 화면에서 고른 면 번호를 메시에서도 그대로 쓸 수 있다.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field

import numpy as np

_LOCK = threading.RLock()

CAD_EXT = (".step", ".stp", ".iges", ".igs", ".brep", ".brp")
MESH_EXT = (".stl",)
OPEN_FILTER = "3D 모델 (*.step *.stp *.iges *.igs *.brep *.stl);;STEP (*.step *.stp);;IGES (*.iges *.igs);;STL (*.stl)"

# CAD 고유 형식 → 사용자에게 보여 줄 내보내기 방법
UNSUPPORTED_NATIVE = {
    ".prt": "Creo / NX 파일입니다. Creo: 파일 → 다른 이름으로 저장 → 유형 'STEP (*.stp)'. NX: 파일 → 내보내기 → STEP.",
    ".asm": "Creo 조립품입니다. 파일 → 다른 이름으로 저장 → 'STEP (*.stp)' 로 내보내 주세요.",
    ".sldprt": "SolidWorks 부품입니다. 파일 → 다른 이름으로 저장 → 'STEP AP214 (*.step)' 로 저장해 주세요.",
    ".sldasm": "SolidWorks 조립품입니다. 파일 → 다른 이름으로 저장 → 'STEP AP214 (*.step)' 로 저장해 주세요.",
    ".ipt": "Inventor 부품입니다. 파일 → 내보내기 → CAD 형식 → 'STEP 파일 (*.stp)' 로 저장해 주세요.",
    ".iam": "Inventor 조립품입니다. 파일 → 내보내기 → CAD 형식 → 'STEP 파일 (*.stp)' 로 저장해 주세요.",
    ".catpart": "CATIA 파일입니다. 파일 → 다른 이름으로 저장 → 'stp' 로 저장해 주세요.",
    ".x_t": "Parasolid 파일입니다. 원래 CAD 에서 STEP 으로 내보내 주세요.",
    ".dwg": "DWG 는 2D 도면입니다. 3D 해석에는 STEP 형식의 3D 모델이 필요합니다.",
}


class GeometryError(Exception):
    pass


@dataclass
class Face:
    tag: int
    area: float            # mm²
    center: tuple
    kind: str              # 'Plane' / 'Cylinder' / 'Cone' / 'Sphere' / 'BSpline...' / 'Discrete'
    normal: tuple | None   # 평면이면 바깥쪽 법선
    axis: tuple | None = None   # 원통이면 축 방향
    radius: float | None = None

    def label(self) -> str:
        kinds = {"Plane": "평면", "Cylinder": "원통면", "Cone": "원뿔면", "Sphere": "구면", "Torus": "토러스면"}
        k = kinds.get(self.kind, "곡면")
        extra = f" R{self.radius:.3g}" if self.radius else ""
        return f"면 {self.tag} ({k}{extra}, {self.area:.4g} mm²)"


@dataclass
class Geometry:
    path: str
    faces: dict                # tag → Face
    volumes: list              # 몸체(Body) tag 목록
    volume_of: dict            # 몸체 tag → 부피 mm³
    bbox: tuple                # (xmin, ymin, zmin, xmax, ymax, zmax)
    # 화면 표시용 표면 삼각형
    vis_nodes: np.ndarray      # (n, 3)
    vis_tris: np.ndarray       # (t, 3)
    vis_face: np.ndarray       # (t,) 각 삼각형이 속한 면 tag
    warnings: list = field(default_factory=list)

    @property
    def size(self) -> float:
        b = self.bbox
        return float(np.linalg.norm(np.array(b[3:]) - np.array(b[:3])))


@dataclass
class Mesh:
    nodes: np.ndarray          # (N, 3) mm
    tets: np.ndarray           # (E, 10) 2차 사면체 (gmsh 절점 순서)
    tet_body: np.ndarray       # (E,) 요소가 속한 몸체 tag
    tris: dict                 # 면 tag → (T, 6) 2차 삼각형
    elem_size: float

    @property
    def n_nodes(self):
        return len(self.nodes)

    @property
    def n_elems(self):
        return len(self.tets)


def _gmsh():
    import gmsh
    if not gmsh.isInitialized():
        gmsh.initialize(interruptible=False)
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setNumber("General.Verbosity", 1)
    return gmsh


def check_path(path: str):
    ext = os.path.splitext(path)[1].lower()
    if ext in UNSUPPORTED_NATIVE:
        raise GeometryError(UNSUPPORTED_NATIVE[ext])
    if ext not in CAD_EXT + MESH_EXT:
        raise GeometryError(f"'{ext}' 형식은 열 수 없습니다. STEP(.step/.stp) 파일을 권장합니다.")
    if not os.path.isfile(path):
        raise GeometryError("파일을 찾을 수 없습니다.")


def _import(gmsh, path: str) -> list:
    """파일을 불러와서 몸체(3D) tag 목록을 돌려준다. 여러 몸체는 서로 붙여서(bonded) 절점을 공유하게 한다."""
    gmsh.clear()
    gmsh.model.add("vf")
    ext = os.path.splitext(path)[1].lower()
    if ext in MESH_EXT:
        gmsh.merge(path)
        gmsh.model.mesh.classifySurfaces(np.deg2rad(40), True, True, np.deg2rad(180))
        gmsh.model.mesh.createGeometry()
        surfs = [s[1] for s in gmsh.model.getEntities(2)]
        loop = gmsh.model.geo.addSurfaceLoop(surfs)
        gmsh.model.geo.addVolume([loop])
        gmsh.model.geo.synchronize()
    else:
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.option.setNumber("Geometry.OCCSewFaces", 0)
        gmsh.model.occ.importShapes(path)
        gmsh.model.occ.synchronize()
        if not gmsh.model.getEntities(3) and gmsh.model.getEntities(2):
            # 면만 있는 모델: 면을 꿰매서 닫힌 몸체로 만들어 본다
            gmsh.clear()
            gmsh.model.add("vf")
            gmsh.option.setNumber("Geometry.OCCSewFaces", 1)
            gmsh.option.setNumber("Geometry.OCCMakeSolids", 1)
            gmsh.model.occ.importShapes(path)
            gmsh.model.occ.synchronize()
            gmsh.option.setNumber("Geometry.OCCSewFaces", 0)
            gmsh.option.setNumber("Geometry.OCCMakeSolids", 0)
        vols = gmsh.model.getEntities(3)
        if len(vols) > 1:
            gmsh.model.occ.fragment(vols[:1], vols[1:])
            gmsh.model.occ.synchronize()
    vols = [v[1] for v in gmsh.model.getEntities(3)]
    if not vols:
        raise GeometryError("3D 몸체(솔리드)가 없습니다. 면(서피스)만 있는 모델은 해석할 수 없습니다. "
                            "CAD 에서 솔리드로 만든 뒤 STEP 으로 저장해 주세요.")
    return vols


def _face_info(gmsh, tag: int, center_of_model) -> Face:
    kind = gmsh.model.getType(2, tag)
    area = gmsh.model.occ.getMass(2, tag) if kind != "Discrete surface" else 0.0
    try:
        c = gmsh.model.occ.getCenterOfMass(2, tag)
    except Exception:
        b = gmsh.model.getBoundingBox(2, tag)
        c = ((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2)
    normal = axis = radius = None
    if kind == "Plane":
        uv = gmsh.model.getParametrization(2, tag, list(c))
        n = np.array(gmsh.model.getNormal(tag, uv))
        normal = tuple(float(x) for x in np.round(n / (np.linalg.norm(n) or 1), 6))
    elif kind == "Cylinder":
        try:
            # 원통: 곡률로 반지름, 두 점의 법선 외적으로 축 방향
            b = gmsh.model.getParametrizationBounds(2, tag)
            u0, v0 = b[0][0], b[0][1]
            u1, v1 = b[1][0], b[1][1]
            pts = [(u0 + (u1 - u0) * 0.25, (v0 + v1) / 2), (u0 + (u1 - u0) * 0.6, (v0 + v1) / 2)]
            ns = [np.array(gmsh.model.getNormal(tag, list(p))) for p in pts]
            a = np.cross(ns[0], ns[1])
            if np.linalg.norm(a) > 1e-9:
                axis = tuple(float(x) for x in np.round(a / np.linalg.norm(a), 6))
            k = gmsh.model.getCurvature(2, tag, [(u0 + u1) / 2, (v0 + v1) / 2])
            if k and abs(k[0]) > 1e-12:
                radius = abs(1.0 / k[0])
        except Exception:
            pass
    return Face(tag, float(area), tuple(float(x) for x in c), kind.replace(" surface", ""), normal, axis, radius)


def load_geometry(path: str) -> Geometry:
    check_path(path)
    with _LOCK:
        gmsh = _gmsh()
        try:
            vols = _import(gmsh, path)
            warnings = []
            if os.path.splitext(path)[1].lower() in MESH_EXT:
                warnings.append("STL 은 면 정보가 없어서 면을 각도로 나눠 추정했습니다. 정확한 해석은 STEP 을 쓰세요.")
            bbox = gmsh.model.getBoundingBox(-1, -1)
            vol_of = {}
            for v in vols:
                try:
                    vol_of[v] = float(gmsh.model.occ.getMass(3, v))
                except Exception:
                    vol_of[v] = 0.0
            faces = {}
            for _, t in gmsh.model.getEntities(2):
                faces[t] = _face_info(gmsh, t, None)
            # 화면 표시용 표면 삼각형 (거칠게)
            size = float(np.linalg.norm(np.array(bbox[3:]) - np.array(bbox[:3])))
            gmsh.option.setNumber("Mesh.MeshSizeMax", size / 30)
            gmsh.option.setNumber("Mesh.MeshSizeMin", 0)
            gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 16)
            gmsh.option.setNumber("Mesh.ElementOrder", 1)
            if os.path.splitext(path)[1].lower() not in MESH_EXT:
                gmsh.model.mesh.generate(2)
            ntags, coords, _ = gmsh.model.mesh.getNodes()
            index = _index(ntags)
            nodes = coords.reshape(-1, 3)
            tris, owner = [], []
            for _, t in gmsh.model.getEntities(2):
                ets, _, enodes = gmsh.model.mesh.getElements(2, t)
                for et, en in zip(ets, enodes):
                    if et == 2:
                        tri = index[en.astype(np.int64)].reshape(-1, 3)
                        tris.append(tri)
                        owner.append(np.full(len(tri), t))
            if not tris:
                raise GeometryError("표면을 만들지 못했습니다. 모델이 깨져 있을 수 있습니다.")
            return Geometry(path, faces, vols, vol_of, tuple(bbox), nodes.copy(), np.vstack(tris),
                            np.concatenate(owner), warnings)
        except GeometryError:
            raise
        except Exception as e:
            raise GeometryError(f"모델을 불러오지 못했습니다: {e}") from e
        finally:
            gmsh.clear()


def _index(ntags: np.ndarray) -> np.ndarray:
    ntags = ntags.astype(np.int64)
    idx = np.full(int(ntags.max()) + 1, -1, dtype=np.int64)
    idx[ntags] = np.arange(len(ntags))
    return idx


FINENESS = {"거칠게": 12, "보통": 20, "촘촘하게": 32, "아주 촘촘하게": 48}


def make_mesh(path: str, fineness: str = "보통", size: float | None = None, refine_faces: dict | None = None,
              progress=None) -> Mesh:
    """2차 사면체(10절점) 메시를 만든다. refine_faces: {면 tag: 요소 크기} (응력 집중부 세밀하게)."""
    check_path(path)
    with _LOCK:
        gmsh = _gmsh()
        try:
            _import(gmsh, path)
            bbox = gmsh.model.getBoundingBox(-1, -1)
            diag = float(np.linalg.norm(np.array(bbox[3:]) - np.array(bbox[:3])))
            h = size or diag / FINENESS.get(fineness, 20)
            gmsh.option.setNumber("Mesh.MeshSizeMax", h)
            gmsh.option.setNumber("Mesh.MeshSizeMin", h / 20)
            gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 12)   # 구멍·필렛은 원 둘레 12등분 이상
            gmsh.option.setNumber("Mesh.ElementOrder", 2)
            gmsh.option.setNumber("Mesh.SecondOrderLinear", 0)
            gmsh.option.setNumber("Mesh.Optimize", 1)
            if refine_faces:
                fields = []
                for tag, hs in refine_faces.items():
                    f = gmsh.model.mesh.field.add("Constant")
                    gmsh.model.mesh.field.setNumbers(f, "SurfacesList", [int(tag)])
                    gmsh.model.mesh.field.setNumber(f, "VIn", float(hs))
                    gmsh.model.mesh.field.setNumber(f, "VOut", h)
                    fields.append(f)
                fmin = gmsh.model.mesh.field.add("Min")
                gmsh.model.mesh.field.setNumbers(fmin, "FieldsList", fields)
                gmsh.model.mesh.field.setAsBackgroundMesh(fmin)
            if progress:
                progress("메시 만드는 중 (표면)…")
            gmsh.model.mesh.generate(2)
            if progress:
                progress("메시 만드는 중 (내부)…")
            gmsh.model.mesh.generate(3)
            ntags, coords, _ = gmsh.model.mesh.getNodes()
            index = _index(ntags)
            nodes = coords.reshape(-1, 3).copy()
            tets, body = [], []
            for _, v in gmsh.model.getEntities(3):
                ets, _, enodes = gmsh.model.mesh.getElements(3, v)
                for et, en in zip(ets, enodes):
                    if et == 11:      # 10절점 사면체
                        t = index[en.astype(np.int64)].reshape(-1, 10)
                        tets.append(t)
                        body.append(np.full(len(t), v))
            if not tets:
                raise GeometryError("내부 메시를 만들지 못했습니다. 모델에 틈이나 겹친 면이 있는지 확인해 주세요.")
            tris = {}
            for _, s in gmsh.model.getEntities(2):
                ets, _, enodes = gmsh.model.mesh.getElements(2, s)
                for et, en in zip(ets, enodes):
                    if et == 9:       # 6절점 삼각형
                        tris[s] = index[en.astype(np.int64)].reshape(-1, 6)
            tets = np.vstack(tets)
            # 쓰이지 않는 절점(점·선 요소 전용) 정리
            used = np.unique(np.concatenate([tets.ravel()] + [t.ravel() for t in tris.values()]))
            remap = np.full(len(nodes), -1, dtype=np.int64)
            remap[used] = np.arange(len(used))
            return Mesh(nodes[used], remap[tets], np.concatenate(body),
                        {k: remap[v] for k, v in tris.items()}, h)
        except GeometryError:
            raise
        except Exception as e:
            raise GeometryError(f"메시를 만들지 못했습니다: {e}\n요소 크기를 바꾸거나 모델을 단순하게 해 보세요.") from e
        finally:
            gmsh.clear()


# ---------------------------------------------------------------------------
# 예제 모델 (처음 쓰는 사람이 바로 해 볼 수 있게)
SAMPLES = {
    "bracket": ("L자 브래킷 (구멍 2개)", "정적 구조 · 진동 연습용"),
    "beam": ("외팔보 100×10×10", "교과서 공식과 비교하는 검증용"),
    "heatsink": ("방열판 (핀 6개)", "열전달 연습용"),
    "duct": ("굽은 덕트 (유체 영역)", "유동 연습용"),
}


def make_sample(name: str, folder: str) -> str:
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, f"sample_{name}.step")
    with _LOCK:
        gmsh = _gmsh()
        try:
            gmsh.clear()
            gmsh.model.add("sample")
            occ = gmsh.model.occ
            if name == "beam":
                occ.addBox(0, 0, 0, 100, 10, 10)
            elif name == "bracket":
                a = occ.addBox(0, 0, 0, 80, 40, 6)
                b = occ.addBox(0, 0, 0, 6, 40, 60)
                (u, _) = occ.fuse([(3, a)], [(3, b)])
                h1 = occ.addCylinder(55, 20, -1, 0, 0, 8, 5)
                h2 = occ.addCylinder(-1, 20, 40, 8, 0, 0, 5)
                occ.cut(u, [(3, h1), (3, h2)])
            elif name == "heatsink":
                base = occ.addBox(0, 0, 0, 60, 40, 5)
                fins = [(3, occ.addBox(4 + i * 10, 0, 5, 2, 40, 25)) for i in range(6)]
                occ.fuse([(3, base)], fins)
            elif name == "duct":
                p1 = occ.addCylinder(0, 0, 0, 60, 0, 0, 10)
                tor = occ.addTorus(60, 40, 0, 40, 10, angle=np.pi / 2)
                occ.rotate([(3, tor)], 60, 40, 0, 0, 0, 1, -np.pi / 2)
                p2 = occ.addCylinder(100, 40, 0, 0, 60, 0, 10)
                occ.fuse([(3, p1)], [(3, tor), (3, p2)])
            else:
                raise GeometryError("예제를 찾을 수 없습니다.")
            occ.synchronize()
            gmsh.write(out)
            return out
        finally:
            gmsh.clear()
