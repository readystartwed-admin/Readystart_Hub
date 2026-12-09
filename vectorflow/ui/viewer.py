"""3D 화면 (VTK · PyVista). 면 클릭으로 고르기, 조건 색칠, 결과 등고선 · 변형 · 애니메이션 · 유선."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

BASE = (178, 186, 196)        # 아무 조건도 없는 면 (밝은 회색)
SEL = (255, 196, 0)           # 고른 면 (노랑)


def korean_font() -> str | None:
    """VTK 글자(색 막대 제목)에 쓸 한글 글꼴 파일"""
    import os
    for f in [r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\gulim.ttc",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/System/Library/Fonts/AppleSDGothicNeo.ttc"]:
        if os.path.isfile(f):
            return f
    return None


def _rgb(hex_: str):
    c = QColor(hex_)
    return (c.red(), c.green(), c.blue())


class Viewer(QWidget):
    face_clicked = Signal(int, bool)      # 면 tag, Ctrl/Shift 로 추가 선택인지
    background_clicked = Signal()

    def __init__(self, parent=None, dark=True):
        super().__init__(parent)
        import pyvista as pv
        from pyvistaqt import QtInteractor
        pv.global_theme.font.family = "arial"
        self.pv = pv
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.plotter = QtInteractor(self, auto_update=False)
        lay.addWidget(self.plotter.interactor, 1)
        self._bar = self._view_bar()
        self._bar.setParent(self)
        self.hint = QLabel(self)
        self.hint.setObjectName("viewerHint")
        self.hint.setStyleSheet("#viewerHint{background:rgba(20,20,20,170);color:#fff;border-radius:8px;padding:6px 12px;}")
        self.hint.hide()
        self.dark = dark
        self._set_bg()
        self.plotter.enable_anti_aliasing("ssaa") if hasattr(self.plotter, "enable_anti_aliasing") else None
        self.plotter.add_axes(interactive=False, line_width=2, labels_off=False)
        self.geo_actor = None
        self.geo_poly = None
        self.face_of_cell = None
        self.res_actor = None
        self._extra = []
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._anim_step)
        self._anim_t = 0
        self._press = None
        iren = self.plotter.iren
        iren.add_observer("LeftButtonPressEvent", self._on_press)
        iren.add_observer("LeftButtonReleaseEvent", self._on_release)

    # 꾸미기 -------------------------------------------------------------------
    def _set_bg(self):
        if self.dark:
            self.plotter.set_background("#3d4452", top="#1c1f26")
        else:
            self.plotter.set_background("#e9edf2", top="#b9c3d1")

    def set_dark(self, dark: bool):
        self.dark = dark
        self._set_bg()
        self.render()

    def _view_bar(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 6, 6, 6)
        h.setSpacing(4)
        for text, tip, fn in [("ISO", "기본 시점", lambda: self.view("iso")), ("앞", "앞(-Y)에서 보기", lambda: self.view("xz")),
                              ("위", "위(+Z)에서 보기", lambda: self.view("xy")), ("옆", "옆(+X)에서 보기", lambda: self.view("yz")),
                              ("맞춤", "화면에 꽉 차게", lambda: self.fit())]:
            b = QToolButton(text=text)
            b.setToolTip(tip)
            b.setStyleSheet("QToolButton{background:rgba(30,30,30,150);color:#eee;border:none;border-radius:6px;"
                            "padding:4px 8px;} QToolButton:hover{background:rgba(70,90,160,200);}")
            b.clicked.connect(fn)
            h.addWidget(b)
        return w

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._bar.adjustSize()
        self._bar.move(self.width() - self._bar.width() - 4, 4)
        self._place_hint()

    def _place_hint(self):
        self.hint.adjustSize()
        self.hint.move((self.width() - self.hint.width()) // 2, self.height() - self.hint.height() - 14)

    def set_hint(self, text: str):
        self.hint.setText(text)
        self.hint.setVisible(bool(text))
        self._place_hint()
        self.hint.raise_()

    def view(self, which):
        p = self.plotter
        {"iso": p.view_isometric, "xy": p.view_xy, "xz": p.view_xz, "yz": p.view_yz}[which]()
        self.render()

    def fit(self):
        self.plotter.reset_camera()
        self.render()

    def render(self):
        self.plotter.render()

    def screenshot(self, path):
        self.plotter.screenshot(path)

    # 정리 ---------------------------------------------------------------------
    def clear_extra(self):
        for a in self._extra:
            self.plotter.remove_actor(a, render=False)
        self._extra = []

    def clear_result(self):
        self._anim.stop()
        if self.res_actor is not None:
            self.plotter.remove_actor(self.res_actor, render=False)
            self.res_actor = None
        try:
            self.plotter.remove_scalar_bar()
        except Exception:
            pass
        self.clear_extra()
        if self.geo_actor is not None:
            self.geo_actor.SetVisibility(True)
        self.render()

    def clear_all(self):
        self.clear_result()
        if self.geo_actor is not None:
            self.plotter.remove_actor(self.geo_actor, render=False)
        self.geo_actor = self.geo_poly = None
        self.render()

    # 형상 ---------------------------------------------------------------------
    def show_geometry(self, geo, reset=True):
        pv = self.pv
        self.clear_all()
        faces = np.hstack([np.full((len(geo.vis_tris), 1), 3), geo.vis_tris]).ravel()
        poly = pv.PolyData(geo.vis_nodes, faces)
        self.face_of_cell = geo.vis_face.astype(int)
        poly.cell_data["rgb"] = np.tile(np.array(BASE, np.uint8), (poly.n_cells, 1))
        self.geo_poly = poly
        self.geo_actor = self.plotter.add_mesh(poly, scalars="rgb", rgb=True, show_edges=False, smooth_shading=False,
                                               pickable=True, render=False, specular=0.25, ambient=0.15)
        # 면 경계선 (형상 모서리)
        edges = poly.extract_feature_edges(boundary_edges=False, feature_edges=True, manifold_edges=False,
                                           non_manifold_edges=False, feature_angle=25)
        if edges.n_points:
            self._edge_actor = self.plotter.add_mesh(edges, color="#20242c", line_width=1.2, pickable=False, render=False)
            self._extra.append(self._edge_actor)
        if reset:
            self.plotter.view_isometric()
            self.plotter.reset_camera()
        self.render()

    def paint_faces(self, colors: dict, selected: set):
        """colors: 면 tag → '#rrggbb' (조건 색), selected: 지금 고른 면"""
        if self.geo_poly is None:
            return
        rgb = np.tile(np.array(BASE, np.uint8), (self.geo_poly.n_cells, 1))
        for tag, col in colors.items():
            rgb[self.face_of_cell == tag] = _rgb(col)
        for tag in selected:
            rgb[self.face_of_cell == tag] = SEL
        self.geo_poly.cell_data["rgb"] = rgb
        self.geo_poly.Modified()
        self.render()

    def add_arrows(self, points, vectors, color="#ef4444", scale=None):
        pv = self.pv
        pts = np.asarray(points, float)
        vec = np.asarray(vectors, float)
        n = np.linalg.norm(vec, axis=1, keepdims=True)
        n[n == 0] = 1
        if scale is None and self.geo_poly is not None:
            scale = self.geo_poly.length * 0.12
        dirs = vec / n
        for p, d in zip(pts, dirs):
            arrow = pv.Arrow(start=p - d * scale, direction=d, scale=scale, tip_length=0.3, tip_radius=0.12,
                             shaft_radius=0.04)
            self._extra.append(self.plotter.add_mesh(arrow, color=color, pickable=False, render=False))
        self.render()

    # 고르기 -------------------------------------------------------------------
    def _on_press(self, obj, ev):
        self._press = obj.GetEventPosition()

    def _on_release(self, obj, ev):
        pos = obj.GetEventPosition()
        if self._press is None or abs(pos[0] - self._press[0]) + abs(pos[1] - self._press[1]) > 4:
            return
        if self.geo_actor is None or not self.geo_actor.GetVisibility():
            return
        import vtk
        picker = vtk.vtkCellPicker()
        picker.SetTolerance(0.0005)
        picker.Pick(pos[0], pos[1], 0, self.plotter.renderer)
        add = bool(obj.GetControlKey() or obj.GetShiftKey())
        if picker.GetActor() is self.geo_actor and picker.GetCellId() >= 0:
            self.face_clicked.emit(int(self.face_of_cell[picker.GetCellId()]), add)
        else:
            self.background_clicked.emit()

    # 결과 ---------------------------------------------------------------------
    def show_result(self, nodes, tris, values, title="", disp=None, scale=0.0, cmap="jet", clim=None, n_colors=12,
                    show_edges=False, ghost=False):
        pv = self.pv
        self._anim.stop()
        if self.res_actor is not None:
            self.plotter.remove_actor(self.res_actor, render=False)
        try:
            self.plotter.remove_scalar_bar()
        except Exception:
            pass
        pts = nodes + (disp * scale if disp is not None else 0)
        faces = np.hstack([np.full((len(tris), 1), 3), tris]).ravel()
        poly = pv.PolyData(pts, faces)
        poly.point_data["v"] = values
        self.res_poly = poly
        self._res_base = nodes
        if self.geo_actor is not None:
            self.geo_actor.SetVisibility(bool(ghost and disp is not None and scale))
            self.geo_actor.GetProperty().SetOpacity(0.12 if ghost else 1.0)
        font = korean_font()
        if not font:     # 한글 글꼴이 없으면 단위만 표시 (VTK 기본 글꼴은 한글이 안 나옴)
            title = title[title.rfind("(") :] if "(" in title else ""
        sargs = dict(title=title + "\n", vertical=True, position_x=0.04, position_y=0.25, height=0.5, width=0.06,
                     n_labels=n_colors // 2 + 1, fmt="%.3g", color="white" if self.dark else "black",
                     title_font_size=14, label_font_size=12)
        self.res_actor = self.plotter.add_mesh(poly, scalars="v", cmap=cmap, clim=clim, n_colors=n_colors,
                                               show_edges=show_edges, edge_color="#333333", pickable=False,
                                               scalar_bar_args=sargs, render=False, smooth_shading=True,
                                               interpolate_before_map=True)
        if font:
            import vtk
            for sb in self.plotter.scalar_bars.values():
                for tp in (sb.GetTitleTextProperty(), sb.GetLabelTextProperty()):
                    tp.SetFontFamily(vtk.VTK_FONT_FILE)
                    tp.SetFontFile(font)
        self.render()

    def restore_geometry_opacity(self):
        if self.geo_actor is not None:
            self.geo_actor.GetProperty().SetOpacity(1.0)

    def set_deformation(self, disp, scale):
        if self.res_actor is None:
            return
        self.res_poly.points = self._res_base + disp * scale
        self.render()

    def animate(self, disp, scale, on=True):
        self._anim_disp, self._anim_scale = disp, scale
        if on:
            self._anim_t = 0
            self._anim.start(40)
        else:
            self._anim.stop()
            self.set_deformation(disp, scale)

    def _anim_step(self):
        self._anim_t += 1
        s = np.sin(self._anim_t * 2 * np.pi / 30)
        self.set_deformation(self._anim_disp, self._anim_scale * s)

    def show_streamlines(self, nodes, tets, vel, seeds, color_by="speed"):
        """유동: 사면체 메시 안에서 속도장을 따라 선 긋기"""
        pv = self.pv
        # 꼭짓점 절점만 쓴다 (안 쓰는 중간 절점이 섞이면 VTK 가 셀을 못 찾아 선이 안 그려짐)
        corner = np.unique(tets[:, :4])
        remap = np.full(len(nodes), -1, dtype=np.int64)
        remap[corner] = np.arange(len(corner))
        t4 = remap[tets[:, :4]]
        cells = np.hstack([np.full((len(t4), 1), 4), t4]).ravel()
        grid = pv.UnstructuredGrid(cells, np.full(len(t4), pv.CellType.TETRA, np.uint8), nodes[corner])
        grid.point_data["vel"] = vel[corner]
        grid.point_data["speed"] = np.linalg.norm(vel[corner], axis=1)
        src = pv.PolyData(np.asarray(seeds, float))
        try:
            lines = grid.streamlines_from_source(src, vectors="vel", max_length=grid.length * 4,
                                                 integration_direction="forward", max_steps=4000)
        except Exception:
            return
        if lines.n_points:
            tube = lines.tube(radius=grid.length * 0.0025)
            self._extra.append(self.plotter.add_mesh(tube, scalars="speed", cmap="jet", show_scalar_bar=False,
                                                     pickable=False, render=False))
            if self.res_actor is not None:
                self.res_actor.GetProperty().SetOpacity(0.25)
        self.render()

    def close_view(self):
        self._anim.stop()
        try:
            self.plotter.close()
        except Exception:
            pass
