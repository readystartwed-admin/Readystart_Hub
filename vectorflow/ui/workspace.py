"""해석 작업 영역 (ANSYS Mechanical 구성을 초보자용으로 단순화).

┌ 머리글: 해석 이름 · 질문 · 단계 표시 ───────────────────────────────┐
│ 도구 막대: 모델 · 예제 │ (해석 종류별) 지지 · 하중 버튼 │ 메시 │ ▶ 해석 시작 │
├ 분석 트리 ─┬──────── 3D 화면 ─────────┬──── 속성 패널 ───────────────┤
│ 형상        │ 면 클릭으로 고르기        │ 고른 항목의 설정 · 설명       │
│ 재질 …      │                            │                               │
├────────────┴────────────────────────────┴───────────────────────────────┤
│ 다음 할 일: …                                      [진행 막대]           │
└──────────────────────────────────────────────────────────────────────────┘
해석 종류(정적 · 모달 · 열 · 유동)마다 도구 막대 · 트리 · 결과 종류 · 색이 달라진다.
"""
from __future__ import annotations

import html
import os

import numpy as np
from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QSlider, QSplitter, QStackedWidget, QToolBar, QToolButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from app import theme

from .. import geometry, study as S
from .. import materials as M
from .materials_page import MaterialPicker
from .widgets import Steps, Task, Verdict, card, heading, hline, note, number

DIRECTIONS = [("−Z (아래로)", (0, 0, -1)), ("+Z (위로)", (0, 0, 1)), ("−X", (-1, 0, 0)), ("+X", (1, 0, 0)),
              ("−Y", (0, -1, 0)), ("+Y", (0, 1, 0)), ("면을 수직으로 누르기", None)]


def samples_dir():
    return os.path.join(M.user_dir(), "samples")


class Workspace(QWidget):
    title_changed = Signal(str)
    status = Signal(str)

    def __init__(self, kind: str, dark=True, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.a = S.ANALYSES[kind]
        self.color = self.a["color"]
        self.study = S.Study(kind)
        self.geo = None
        self.mesh = None
        self.result = None
        self.explanation = None
        self.task = None
        self.active = None           # 지금 편집 중인 조건 (dict) → 면 클릭이 이 조건으로 들어감
        self.selected = set()        # 조건 없이 클릭한 면
        self.path = None             # 저장 파일 경로
        self.dirty = False
        self._build(dark)
        self.refresh()

    # 화면 구성 ----------------------------------------------------------------
    def _build(self, dark):
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        # 머리글
        head = QFrame()
        head.setObjectName("wsHead")
        head.setStyleSheet(f"#wsHead{{border-top:3px solid {self.color};background:{theme.t('chrome')};"
                           f"border-bottom:1px solid {theme.t('line')};}}")
        hh = QHBoxLayout(head)
        hh.setContentsMargins(14, 8, 14, 8)
        t = heading(self.a["name"], 17)
        t.setStyleSheet(f"color:{self.color};")
        hh.addWidget(t)
        q = QLabel(f"“{self.a['question']}”")
        q.setStyleSheet(f"color:{theme.t('sub')};")
        hh.addWidget(q)
        hh.addSpacing(18)
        self.steps = Steps(self.a["steps"], self.color)
        self.steps.clicked.connect(self._step_clicked)
        hh.addWidget(self.steps, 1)
        v.addWidget(head)
        # 도구 막대
        tb = QToolBar()
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        tb.setStyleSheet(f"QToolBar{{background:{theme.t('chrome')};border-bottom:1px solid {theme.t('line')};"
                         "padding:3px 8px;spacing:4px;} QToolButton{padding:5px 10px;border-radius:6px;}"
                         f"QToolButton:hover{{background:{theme.t('hover')};}}")
        tb.addAction("📂 모델 불러오기", self.open_model)
        smp = QToolButton(text="예제 ▾")
        smp.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(smp)
        for key, (name, desc) in geometry.SAMPLES.items():
            menu.addAction(f"{name}  —  {desc}", lambda k=key: self.load_sample(k))
        smp.setMenu(menu)
        tb.addWidget(smp)
        tb.addSeparator()
        for kind in self.a["supports"] + self.a["loads"]:
            name, col = S.CONDITIONS[kind][0], S.CONDITIONS[kind][1]
            b = QToolButton(text=f"● {name}")
            b.setStyleSheet(f"QToolButton{{color:{col};font-weight:bold;}}")
            b.setToolTip(S.CONDITIONS[kind][3])
            b.clicked.connect(lambda _=False, k=kind: self.add_condition(k))
            tb.addWidget(b)
            if kind == self.a["supports"][-1] and self.a["loads"]:
                tb.addSeparator()
        tb.addSeparator()
        tb.addAction("▦ 메시 미리보기", self.preview_mesh)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.run_btn = QPushButton("▶  해석 시작")
        self.run_btn.setProperty("primary", True)
        self.run_btn.setMinimumWidth(130)
        self.run_btn.clicked.connect(self.solve)
        tb.addWidget(self.run_btn)
        v.addWidget(tb)
        # 가운데
        split = QSplitter(Qt.Horizontal)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("분석 트리")
        self.tree.setMinimumWidth(210)
        self.tree.itemSelectionChanged.connect(self._tree_sel)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        split.addWidget(self.tree)
        from .viewer import Viewer
        self.viewer = Viewer(dark=dark)
        self.viewer.face_clicked.connect(self._face_clicked)
        self.viewer.background_clicked.connect(self._bg_clicked)
        split.addWidget(self.viewer)
        self.panel = QStackedWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.panel)
        scroll.setMinimumWidth(340)
        split.addWidget(scroll)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 0)
        split.setSizes([230, 900, 380])
        v.addWidget(split, 1)
        # 아래 안내줄
        foot = QFrame()
        foot.setObjectName("wsFoot")
        foot.setStyleSheet(f"#wsFoot{{background:{theme.t('chrome')};border-top:1px solid {theme.t('line')};}}")
        fh = QHBoxLayout(foot)
        fh.setContentsMargins(14, 6, 14, 6)
        self.guide = QLabel()
        self.guide.setWordWrap(True)
        fh.addWidget(self.guide, 1)
        self.prog = QProgressBar()
        self.prog.setRange(0, 0)
        self.prog.setMaximumWidth(220)
        self.prog.setMaximumHeight(8)
        self.prog.setTextVisible(False)
        self.prog.hide()
        fh.addWidget(self.prog)
        v.addWidget(foot)
        self._pages()

    def _pages(self):
        # 0: 형상
        self.p_geo = QWidget()
        g = QVBoxLayout(self.p_geo)
        g.addWidget(heading("형상 (3D 모델)"))
        self.geo_info = note("아직 모델이 없어요.", muted=False)
        g.addWidget(self.geo_info)
        b = QPushButton("모델 불러오기…")
        b.setProperty("primary", True)
        b.clicked.connect(self.open_model)
        g.addWidget(b)
        g.addWidget(note("STEP(.step/.stp) 파일을 권장해요. Creo · SolidWorks · Inventor · NX 파일은 각 프로그램에서 "
                         "'다른 이름으로 저장(내보내기) → STEP' 으로 바꿔서 여세요. 여러 부품이 든 조립품은 서로 붙어 있는 "
                         "것(용접처럼)으로 계산돼요." + (" 유동 해석은 '유체가 차 있는 공간'을 솔리드로 만든 모델이 필요해요 "
                                                      "(관 내부 · 덕트 내부)." if self.kind == "flow" else "")))
        g.addStretch(1)
        # 1: 재질
        self.p_mat = QWidget()
        m = QVBoxLayout(self.p_mat)
        if self.kind == "flow":
            m.addWidget(heading("유체"))
            self.fluid = QComboBox()
            for f in M.fluids():
                self.fluid.addItem(f"{f['name']}  (밀도 {f['rho']:g} kg/m³)", f["id"])
            self.fluid.setCurrentIndex(max(0, self.fluid.findData(self.study.fluid)))
            self.fluid.currentIndexChanged.connect(lambda: self._set_fluid(self.fluid.currentData()))
            m.addWidget(self.fluid)
            m.addWidget(note("이상 유동 미리보기는 밀도만 사용해요. 점도는 레이놀즈 수(흐름 상태) 판단에 씁니다."))
        else:
            m.addWidget(heading("재질"))
            self.body_combo = QComboBox()
            self.body_combo.currentIndexChanged.connect(self._body_changed)
            m.addWidget(self.body_combo)
            self.picker = MaterialPicker()
            self.picker.picked.connect(self._mat_picked)
            m.addWidget(self.picker, 1)
            all_b = QPushButton("모든 몸체에 같은 재질 적용")
            all_b.clicked.connect(self._mat_all)
            m.addWidget(all_b)
        # 2: 메시
        self.p_mesh = QWidget()
        me = QVBoxLayout(self.p_mesh)
        me.addWidget(heading("메시 (요소 나누기)"))
        me.addWidget(note("컴퓨터는 모델을 작은 사면체 조각(요소)으로 나눠서 계산해요. 촘촘할수록 정확하지만 오래 걸려요. "
                          "처음에는 '보통' 으로 풀고, 중요한 결과는 '촘촘하게' 로 다시 풀어서 값이 크게 바뀌지 않는지 확인하세요."))
        self.fine = QComboBox()
        self.fine.addItems(list(geometry.FINENESS))
        self.fine.setCurrentText(self.study.fineness)
        self.fine.currentTextChanged.connect(self._fine_changed)
        me.addWidget(self.fine)
        bm = QPushButton("메시 미리보기")
        bm.clicked.connect(self.preview_mesh)
        me.addWidget(bm)
        self.mesh_info = note("")
        me.addWidget(self.mesh_info)
        me.addStretch(1)
        # 3: 조건
        self.p_cond = QWidget()
        self.cond_lay = QVBoxLayout(self.p_cond)
        # 4: 해석 설정
        self.p_set = QWidget()
        st = QFormLayout(self.p_set)
        st.addRow(heading("해석 설정"))
        if self.kind == "modal":
            self.n_modes = number(6, 1, 30, 0)
            self.n_modes.valueChanged.connect(lambda x: self._set("n_modes", int(x)))
            self.rpm = number(0, 0, 1e6, 0, "rpm")
            self.rpm.valueChanged.connect(lambda x: self._set("rpm", x))
            st.addRow("찾을 모드 개수", self.n_modes)
            st.addRow("운전 속도 (모터 · 팬)", self.rpm)
            st.addRow(note("운전 속도를 넣으면 공진 위험을 자동으로 확인해 드려요. 모르면 0."))
        elif self.kind == "thermal":
            self.trans = QCheckBox("시간에 따라 데워지는 과정 보기 (과도 해석)")
            self.trans.toggled.connect(lambda x: self._set("transient", x))
            self.t_end = number(600, 1, 1e7, 1, "초")
            self.t_end.valueChanged.connect(lambda x: self._set("t_end", x))
            self.t0 = number(25, -273, 3000, 1, "°C")
            self.t0.valueChanged.connect(lambda x: self._set("t0", x))
            st.addRow(self.trans)
            st.addRow("계산할 시간", self.t_end)
            st.addRow("처음 온도", self.t0)
            st.addRow(note("체크하지 않으면 '충분히 오래 지난 뒤' 의 온도(정상 상태)를 계산해요."))
        else:
            st.addRow(note("이 해석에는 따로 설정할 것이 없어요."))
        # 5: 결과
        self.p_res = QWidget()
        r = QVBoxLayout(self.p_res)
        r.addWidget(heading("결과"))
        self.verdict = Verdict()
        r.addWidget(self.verdict)
        form = QFormLayout()
        self.res_kind = QComboBox()
        for key, name, unit in self.a["results"]:
            self.res_kind.addItem(name + (f" ({unit})" if unit else ""), key)
        self.res_kind.currentIndexChanged.connect(self.show_result)
        form.addRow("보여 줄 값", self.res_kind)
        self.mode_list = QListWidget()
        self.mode_list.setMaximumHeight(150)
        self.mode_list.currentRowChanged.connect(lambda *_: self.show_result())
        if self.kind == "modal":
            form.addRow("모드", self.mode_list)
        self.deform = QComboBox()
        self.deform.addItems(["자동 확대", "실제 크기 (×1)", "변형 안 보기"])
        self.deform.currentIndexChanged.connect(self.show_result)
        if self.kind in ("static", "modal"):
            form.addRow("변형 모양", self.deform)
        self.anim = QCheckBox("움직임 재생")
        self.anim.toggled.connect(self.show_result)
        if self.kind in ("static", "modal"):
            form.addRow("", self.anim)
        self.time_slider = QSlider(Qt.Horizontal)
        self.time_slider.valueChanged.connect(self.show_result)
        self.time_label = QLabel()
        if self.kind == "thermal":
            form.addRow("시간", self.time_slider)
            form.addRow("", self.time_label)
        self.stream = QCheckBox("흐름선(유선) 보기")
        self.stream.setChecked(True)
        self.stream.toggled.connect(self.show_result)
        if self.kind == "flow":
            form.addRow("", self.stream)
        r.addLayout(form)
        self.res_range = note("", muted=False)
        r.addWidget(self.res_range)
        r.addWidget(hline())
        r.addWidget(heading("쉬운 설명", 14))
        self.res_text = QLabel()
        self.res_text.setWordWrap(True)
        self.res_text.setTextFormat(Qt.RichText)
        self.res_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        r.addWidget(self.res_text)
        row = QHBoxLayout()
        b1 = QPushButton("그림 저장")
        b1.clicked.connect(self.save_image)
        b2 = QPushButton("보고서 저장 (HTML)")
        b2.clicked.connect(self.save_report)
        row.addWidget(b1)
        row.addWidget(b2)
        r.addLayout(row)
        r.addStretch(1)
        for p in (self.p_geo, self.p_mat, self.p_mesh, self.p_cond, self.p_set, self.p_res):
            p.layout().setContentsMargins(14, 12, 14, 12)
            self.panel.addWidget(p)

    # 트리 ---------------------------------------------------------------------
    def _item(self, parent, text, page, data=None, ok=None):
        it = QTreeWidgetItem(parent, [("✓ " if ok else "• " if ok is None else "! ") + text])
        it.setData(0, Qt.UserRole, (page, data))
        if ok is False:
            it.setForeground(0, QColor("#d97706"))
            it.setToolTip(0, "아직 설정이 필요해요")
        return it

    def rebuild_tree(self):
        keep = self._tree_key()
        self.tree.blockSignals(True)
        self.tree.clear()
        st, geo = self.study, self.geo
        name = os.path.basename(st.model_path) if st.model_path else "모델 없음"
        self._item(self.tree, f"형상: {name}", 0, None, bool(geo))
        if self.kind == "flow":
            fl = M.get(st.fluid)
            self._item(self.tree, f"유체: {fl['name'] if fl else '-'}", 1, None, True)
        else:
            mat_root = self._item(self.tree, "재질", 1, None, bool(geo) and all(str(b) in st.materials for b in geo.volumes))
            for b in (geo.volumes if geo else []):
                mm = M.get(st.materials.get(str(b), ""))
                self._item(mat_root, f"몸체 {b}: {mm['name'] if mm else '(재질 없음)'}", 1, b, bool(mm))
        self._item(self.tree, f"메시: {st.fineness}", 2, None, True if self.mesh else None)
        sup = self._item(self.tree, "지지 · 경계 조건" if self.kind != "thermal" else "냉각 조건", 3, "_sup", None)
        lod = self._item(self.tree, {"static": "하중", "thermal": "열원", "flow": "입구"}.get(self.kind, "하중"), 3, "_load", None)
        for c in st.conditions:
            parent = sup if c["kind"] in self.a["supports"] else lod
            faces = c.get("faces", [])
            ok = bool(faces) or c["kind"] in S.NO_FACE
            it = self._item(parent, f"{c['name']}" + (f"  (면 {len(faces)}개)" if c["kind"] not in S.NO_FACE else ""),
                            3, c["name"], ok)
            if ok:
                it.setForeground(0, QColor(S.CONDITIONS[c["kind"]][1]))
        if self.kind == "modal" or not self.a["loads"]:
            lod.setHidden(True)
        self._item(self.tree, "해석 설정", 4, None, None)
        self._item(self.tree, "결과" + ("" if self.result else " (해석 전)"), 5, None, True if self.result else None)
        self.tree.expandAll()
        self.tree.blockSignals(False)
        self._select_key(keep)

    def _tree_key(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def _select_key(self, key):
        if key is None:
            return
        it_ = self._find_item(lambda d: d == key)
        if it_:
            self.tree.blockSignals(True)
            self.tree.setCurrentItem(it_)
            self.tree.blockSignals(False)

    def _find_item(self, pred):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            it = stack.pop(0)
            if pred(it.data(0, Qt.UserRole)):
                return it
            stack += [it.child(i) for i in range(it.childCount())]
        return None

    def _tree_sel(self):
        key = self._tree_key()
        if not key:
            return
        page, data = key
        self.active = None
        if page == 3 and isinstance(data, str) and not data.startswith("_"):
            c = next((c for c in self.study.conditions if c["name"] == data), None)
            self.edit_condition(c)
            return
        if page == 3:
            self._show_cond_help()
        if page == 1 and self.kind != "flow" and data is not None:
            i = self.body_combo.findData(data)
            if i >= 0:
                self.body_combo.setCurrentIndex(i)
        self.panel.setCurrentIndex(page)
        if page == 5 and self.result:
            self.show_result()
        elif page != 5 and self.result is None:
            self._paint()
        self._update_guide()

    def _tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        if not it:
            return
        page, data = it.data(0, Qt.UserRole)
        if page == 3 and isinstance(data, str) and not data.startswith("_"):
            menu = QMenu(self)
            menu.addAction("삭제", lambda: self.delete_condition(data))
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _step_clicked(self, i):
        name = self.a["steps"][i]
        page = {"형상": 0, "형상(유체 영역)": 0, "재질": 1, "유체": 1, "메시": 2, "해석": 4, "결과": 5}.get(name, 3)
        it = self._find_item(lambda d: d and d[0] == page)
        if it:
            self.tree.setCurrentItem(it)

    # 상태 갱신 ----------------------------------------------------------------
    def refresh(self):
        self.rebuild_tree()
        self._update_steps()
        self._update_guide()
        self._paint()

    def _update_steps(self):
        st, geo = self.study, self.geo
        kinds = {c["kind"] for c in st.conditions if c.get("faces") or c["kind"] in S.NO_FACE}
        mats = self.kind == "flow" or (geo is not None and all(str(b) in st.materials for b in geo.volumes))
        done = []
        for name in self.a["steps"]:
            if name.startswith("형상"):
                done.append(geo is not None)
            elif name in ("재질", "유체"):
                done.append(bool(geo) and mats)
            elif name == "메시":
                done.append(bool(geo) and mats)       # 메시는 해석할 때 자동으로 만든다
            elif name in ("지지 조건", "냉각 조건", "출구"):
                done.append(bool(kinds & set(self.a["supports"])))
            elif name in ("하중", "열원", "입구"):
                done.append(bool(kinds & set(self.a["loads"])) or (self.kind == "thermal" and "temperature" in kinds))
            elif name == "해석":
                done.append(self.result is not None)
            elif name == "결과":
                done.append(self.result is not None and self.panel.currentIndex() == 5)
        self.steps.set_state(done)

    def _update_guide(self):
        if self.task and self.task.isRunning():
            return
        if self.active is not None:
            c = self.active
            msg = (f"<b>{html.escape(c['name'])}</b>: 3D 화면에서 면을 클릭하세요. 다시 클릭하면 빠져요. "
                   "끝나면 빈 곳을 클릭하거나 트리에서 다른 항목을 고르세요.")
            self.guide.setText(msg)
            self.viewer.set_hint("면을 클릭해서 고르기 · 드래그로 회전 · 휠로 확대 · 가운데 버튼으로 이동")
            return
        todo = S.validate(self.study, self.geo)
        self.viewer.set_hint("" if self.geo else "모델 불러오기 또는 예제를 눌러 시작하세요")
        if todo:
            self.guide.setText(f"<b style='color:{self.color}'>다음 할 일</b>  {html.escape(todo[0])}")
        elif self.result is None:
            self.guide.setText(f"<b style='color:{self.color}'>준비 완료</b>  오른쪽 위 '▶ 해석 시작' 을 누르세요.")
        else:
            self.guide.setText(f"<b style='color:{self.color}'>완료</b>  결과를 보고 있어요. 조건을 바꾸면 다시 해석하세요.")

    def _paint(self):
        if self.geo is None:
            return
        colors = {}
        for c in self.study.conditions:
            for f in c.get("faces", []):
                colors[f] = S.CONDITIONS[c["kind"]][1]
        sel = set(self.active.get("faces", [])) if self.active is not None else self.selected
        if self.result is not None and self.panel.currentIndex() == 5:
            return
        self.viewer.clear_result()
        self.viewer.paint_faces(colors, sel)
        self._draw_arrows()

    def _draw_arrows(self):
        if self.geo is None:
            return
        size = self.geo.size
        for c in self.study.conditions:
            if c["kind"] == "force" and c.get("faces"):
                vec = np.array([c.get("fx", 0), c.get("fy", 0), c.get("fz", 0)], float)
                if np.linalg.norm(vec) == 0:
                    continue
                pts = [self.geo.faces[f].center for f in c["faces"] if f in self.geo.faces]
                self.viewer.add_arrows(pts, [vec] * len(pts), S.CONDITIONS["force"][1], size * 0.15)
            elif c["kind"] == "gravity":
                b = self.geo.bbox
                ctr = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2]
                self.viewer.add_arrows([ctr], [[0, 0, np.sign(c.get("gz", -1)) or -1]], S.CONDITIONS["gravity"][1], size * 0.25)
            elif c["kind"] == "inlet" and c.get("faces"):
                pts = [self.geo.faces[f].center for f in c["faces"] if f in self.geo.faces]
                nrm = [[-x for x in (self.geo.faces[f].normal or (0, 0, 1))] for f in c["faces"] if f in self.geo.faces]
                self.viewer.add_arrows(pts, nrm, S.CONDITIONS["inlet"][1], size * 0.12)

    def _changed(self, keep_result=False):
        self.dirty = True
        if not keep_result:
            self.result = None
            self.explanation = None
        self.refresh()

    # 모델 ---------------------------------------------------------------------
    def open_model(self):
        s = QSettings("Readystart", "VectorFlow")
        path, _ = QFileDialog.getOpenFileName(self, "3D 모델 불러오기", s.value("last_dir", ""),
                                              geometry.OPEN_FILTER + ";;모든 파일 (*.*)")
        if path:
            s.setValue("last_dir", os.path.dirname(path))
            self.load_model(path)

    def load_sample(self, key):
        self._run_task(lambda prog: geometry.make_sample(key, samples_dir()), self.load_model, "예제 만드는 중…")

    def load_model(self, path, keep_conditions=False):
        def work(prog):
            prog("모델 불러오는 중…")
            return geometry.load_geometry(path)

        def done(geo):
            self.geo = geo
            self.mesh = None
            self.study.model_path = path
            if not keep_conditions:
                self.study.conditions = []
                self.study.materials = {k: v for k, v in self.study.materials.items() if int(k) in geo.volumes}
            self.result = None
            self.viewer.show_geometry(geo)
            self._fill_bodies()
            b = geo.bbox
            info = (f"<b>{html.escape(os.path.basename(path))}</b><br>몸체 {len(geo.volumes)}개 · 면 {len(geo.faces)}개<br>"
                    f"크기 {b[3] - b[0]:.1f} × {b[4] - b[1]:.1f} × {b[5] - b[2]:.1f} mm<br>"
                    f"부피 {sum(geo.volume_of.values()):,.0f} mm³")
            if geo.warnings:
                info += "<br><span style='color:#d97706'>" + "<br>".join(map(html.escape, geo.warnings)) + "</span>"
            self.geo_info.setText(info)
            self.title_changed.emit(os.path.basename(path))
            self._changed()
            it = self._find_item(lambda d: d and d[0] == (1 if self.kind != "flow" else 3))
            if it is not None:
                self.tree.setCurrentItem(it)

        self._run_task(work, done, "모델 불러오는 중…")

    def _fill_bodies(self):
        if self.kind == "flow":
            return
        self.body_combo.blockSignals(True)
        self.body_combo.clear()
        for b in self.geo.volumes:
            self.body_combo.addItem(f"몸체 {b}  (부피 {self.geo.volume_of.get(b, 0):,.0f} mm³)", b)
        self.body_combo.blockSignals(False)
        self._body_changed()

    def _body_changed(self):
        b = self.body_combo.currentData()
        self.picker.set_current(self.study.materials.get(str(b)) if b is not None else None)

    def _mat_picked(self, mid):
        b = self.body_combo.currentData()
        if b is None:
            QMessageBox.information(self, "재질", "먼저 모델을 불러오세요.")
            return
        self.study.materials[str(b)] = mid
        if len(self.geo.volumes) == 1:
            pass
        self._changed()

    def _mat_all(self):
        mid = self.picker.current()
        if not mid or not self.geo:
            return
        for b in self.geo.volumes:
            self.study.materials[str(b)] = mid
        self._changed()

    def _set_fluid(self, fid):
        self.study.fluid = fid
        self._changed()

    def _fine_changed(self, t):
        self.study.fineness = t
        self.mesh = None
        self._changed()

    def _set(self, key, val):
        setattr(self.study, key, val)
        self._changed()

    # 조건 ---------------------------------------------------------------------
    def add_condition(self, kind):
        if self.geo is None:
            QMessageBox.information(self, "조건", "먼저 3D 모델을 불러오세요.")
            return
        c = {"kind": kind, "name": self.study.new_name(kind), "faces": sorted(self.selected) if kind not in S.NO_FACE else []}
        for key, _, _, default in S.CONDITIONS[kind][2]:
            c[key] = default
        if kind == "force":
            c["mag"], c["dir"] = 1000.0, 0
        self.selected = set()
        self.study.conditions.append(c)
        self._changed()
        it = self._find_item(lambda d: d == (3, c["name"]))
        if it:
            self.tree.setCurrentItem(it)

    def delete_condition(self, name):
        self.study.conditions = [c for c in self.study.conditions if c["name"] != name]
        self.active = None
        self._changed()
        self.panel.setCurrentIndex(3)
        self._show_cond_help()

    def _clear_cond_panel(self):
        """조건 패널을 새 페이지로 바꾼다 (이전 위젯이 겹쳐 보이지 않게)"""
        old = self.p_cond
        self.p_cond = QWidget()
        self.cond_lay = QVBoxLayout(self.p_cond)
        self.cond_lay.setContentsMargins(14, 12, 14, 12)
        self.panel.insertWidget(3, self.p_cond)
        self.panel.removeWidget(old)
        old.hide()
        old.deleteLater()

    def _show_cond_help(self):
        self._clear_cond_panel()
        self.cond_lay.addWidget(heading("조건 추가"))
        self.cond_lay.addWidget(note("위 도구 막대에서 조건 버튼을 누르고, 3D 화면에서 면을 클릭하세요."))
        for kind in self.a["supports"] + self.a["loads"]:
            name, col, _, desc = S.CONDITIONS[kind]
            b = QPushButton(f"+ {name}")
            b.setStyleSheet(f"QPushButton{{color:{col};font-weight:bold;text-align:left;}}")
            b.clicked.connect(lambda _=False, k=kind: self.add_condition(k))
            self.cond_lay.addWidget(card(b, note(desc)))
        self.cond_lay.addStretch(1)
        self.panel.setCurrentIndex(3)

    def edit_condition(self, c):
        if c is None:
            return
        self.active = c if c["kind"] not in S.NO_FACE else None
        self._clear_cond_panel()
        name, col, params, desc = S.CONDITIONS[c["kind"]]
        t = heading(c["name"])
        t.setStyleSheet(f"color:{col};")
        self.cond_lay.addWidget(t)
        self.cond_lay.addWidget(note(desc))
        form = QFormLayout()
        nm = QLineEdit(c["name"])
        nm.editingFinished.connect(lambda: self._rename(c, nm.text()))
        form.addRow("이름", nm)
        if c["kind"] not in S.NO_FACE:
            faces = c.get("faces", [])
            if len(faces) > 6:
                txt = f"면 {len(faces)}개: " + ", ".join(str(f) for f in faces)
            else:
                txt = ", ".join(self.geo.faces[f].label() for f in faces if f in self.geo.faces)
            lab = QLabel(txt or "<span style='color:#d97706'>아직 없어요. 3D 화면에서 면을 클릭하세요.</span>")
            lab.setWordWrap(True)
            form.addRow("고른 면", lab)
            if faces and c["kind"] in ("force", "pressure", "heat_flow", "inlet"):
                area = sum(self.geo.faces[f].area for f in faces if f in self.geo.faces)
                form.addRow("면적 합계", QLabel(f"{area:,.1f} mm²"))
        if c["kind"] == "force":
            mag = number(c.get("mag", 1000.0), 0, 1e12, 2, "N")
            dirc = QComboBox()
            for label, _ in DIRECTIONS:
                dirc.addItem(label)
            dirc.setCurrentIndex(c.get("dir", 0))
            kgf = QLabel()

            def upd():
                c["mag"], c["dir"] = mag.value(), dirc.currentIndex()
                d = DIRECTIONS[c["dir"]][1]
                if d is None:
                    ns = [self.geo.faces[f].normal for f in c.get("faces", []) if f in self.geo.faces and self.geo.faces[f].normal]
                    if not ns:
                        kgf.setText("<span style='color:#d97706'>'수직으로 누르기' 는 평면을 골라야 해요.</span>")
                        d = (0, 0, -1)
                    else:
                        n = np.mean(ns, 0)
                        d = tuple(-n / (np.linalg.norm(n) or 1))
                c["fx"], c["fy"], c["fz"] = (float(x * c["mag"]) for x in d)
                kgf.setText(f"≈ {c['mag'] / 9.80665:,.1f} kgf  ·  벡터 ({c['fx']:.4g}, {c['fy']:.4g}, {c['fz']:.4g}) N")
                self._changed()

            mag.valueChanged.connect(lambda *_: upd())
            dirc.currentIndexChanged.connect(lambda *_: upd())
            form.addRow("크기", mag)
            form.addRow("방향", dirc)
            form.addRow("", kgf)
            c_vec = (c.get("fx", 0), c.get("fy", 0), c.get("fz", 0))
            kgf.setText(f"≈ {c.get('mag', 0) / 9.80665:,.1f} kgf  ·  벡터 ({c_vec[0]:.4g}, {c_vec[1]:.4g}, {c_vec[2]:.4g}) N")
            if not any(c_vec):
                upd()
        else:
            for key, label, unit, default in params:
                sb = number(float(c.get(key, default)), -1e12, 1e12, 4 if key != "h" else 2, unit)
                sb.valueChanged.connect(lambda x, k=key: self._set_cond(c, k, x))
                form.addRow(label, sb)
        self.cond_lay.addLayout(form)
        if c["kind"] == "pin":
            self.cond_lay.addWidget(note("원통면(구멍 안쪽 면)을 골라야 해요. 구멍을 중심으로 회전은 허용하고, 구멍이 밀리는 것과 "
                                         "축 방향으로 빠지는 것은 막아요."))
        if c["kind"] == "convection":
            from ..explain import H_GUIDE
            self.cond_lay.addWidget(note("h 대략값 — " + " / ".join(f"{a}: {b}" for a, b in H_GUIDE)))
        if c["kind"] == "convection":
            rest = QPushButton("다른 조건이 없는 면 모두 고르기")
            rest.setToolTip("열이 들어오는 면 · 온도 고정 면을 뺀 나머지 표면 전체 (공기에 닿는 면)")

            def pick_rest():
                used = {f for x in self.study.conditions if x is not c for f in x.get("faces", [])}
                c["faces"] = sorted(set(self.geo.faces) - used)
                self._changed()
                self.edit_condition(c)

            rest.clicked.connect(pick_rest)
            self.cond_lay.addWidget(rest)
        row = QHBoxLayout()
        if c["kind"] not in S.NO_FACE:
            clr = QPushButton("면 모두 빼기")
            clr.clicked.connect(lambda: (c.__setitem__("faces", []), self._changed(), self.edit_condition(c)))
            row.addWidget(clr)
        dl = QPushButton("조건 삭제")
        dl.setProperty("danger", True)
        dl.clicked.connect(lambda: self.delete_condition(c["name"]))
        row.addWidget(dl)
        self.cond_lay.addLayout(row)
        self.cond_lay.addStretch(1)
        self.panel.setCurrentIndex(3)
        if self.result is not None:
            self.viewer.clear_result()
        self._paint()
        self._update_guide()

    def _rename(self, c, name):
        name = name.strip()
        if name and name != c["name"] and all(x["name"] != name for x in self.study.conditions):
            c["name"] = name
            self._changed()

    def _set_cond(self, c, key, val):
        c[key] = val
        self._changed()

    def _face_clicked(self, tag, add):
        if self.geo is None:
            return
        if self.result is not None and self.panel.currentIndex() == 5:
            return
        if self.active is not None:
            faces = set(self.active.get("faces", []))
            faces ^= {tag}
            if self.active["kind"] == "pin" and tag in faces and self.geo.faces[tag].kind != "Cylinder":
                faces.discard(tag)
                self.status.emit("핀 지지는 원통면(구멍)만 고를 수 있어요.")
            self.active["faces"] = sorted(faces)
            c = self.active
            self._changed()
            self._select_key((3, c["name"]))
            self.edit_condition(c)
        else:
            if add:
                self.selected ^= {tag}
            else:
                self.selected = {tag} if self.selected != {tag} else set()
            self._paint()
            if self.selected:
                self.status.emit(" · ".join(self.geo.faces[t].label() for t in sorted(self.selected)) +
                                 "  →  도구 막대의 조건 버튼을 누르면 이 면에 바로 걸려요.")

    def _bg_clicked(self):
        if self.active is not None:
            self.active = None
            self._paint()
            self._update_guide()

    # 메시 · 해석 ---------------------------------------------------------------
    def preview_mesh(self):
        if self.geo is None:
            QMessageBox.information(self, "메시", "먼저 3D 모델을 불러오세요.")
            return

        def done(mesh):
            self.mesh = mesh
            self.mesh_info.setText(f"절점 {mesh.n_nodes:,}개 · 요소 {mesh.n_elems:,}개 · 요소 크기 약 {mesh.elem_size:.3g} mm")
            tris, _ = S.surface_tris(mesh)
            self.viewer.show_result(mesh.nodes, tris, np.zeros(mesh.n_nodes), "", cmap=["#9fb3c8"], show_edges=True,
                                    ghost=False)
            self.viewer.geo_actor.SetVisibility(False)
            self.panel.setCurrentIndex(2)
            self._update_guide()

        path = self.study.model_path
        fine = self.study.fineness
        self._run_task(lambda prog: geometry.make_mesh(path, fine, progress=prog), done, "메시 만드는 중…")

    def solve(self):
        todo = S.validate(self.study, self.geo)
        if todo:
            QMessageBox.information(self, "해석 시작 전에", "아래를 먼저 해 주세요.\n\n• " + "\n• ".join(todo))
            return
        st, geo = self.study, self.geo
        mesh = self.mesh

        def done(out):
            self.active = None
            self.mesh, self.result, self.explanation = out
            self.mesh_info.setText(self.result["mesh_info"])
            self._fill_result_controls()
            self.rebuild_tree()
            it = self._find_item(lambda d: d and d[0] == 5)
            self.tree.setCurrentItem(it)
            self.panel.setCurrentIndex(5)
            self.show_result()
            self._update_steps()
            self._update_guide()
            self.status.emit("해석이 끝났어요.")

        self._run_task(lambda prog: S.run(st, geo, prog, mesh), done, "해석 중…")

    def _run_task(self, fn, on_done, msg):
        if self.task and self.task.isRunning():
            QMessageBox.information(self, "잠시만요", "지금 계산 중이에요. 끝난 뒤에 다시 눌러 주세요.")
            return
        self.task = Task(fn, self)
        self.task.progress.connect(lambda m: self.guide.setText(f"<b>{html.escape(m)}</b>"))
        self.task.done.connect(lambda out: (self._task_end(), on_done(out)))
        self.task.failed.connect(lambda m: (self._task_end(), QMessageBox.warning(self, "확인해 주세요", m)))
        self.prog.show()
        self.run_btn.setEnabled(False)
        self.guide.setText(f"<b>{msg}</b>")
        self.task.start()

    def _task_end(self):
        self.prog.hide()
        self.run_btn.setEnabled(True)
        self._update_guide()

    # 결과 ---------------------------------------------------------------------
    def _fill_result_controls(self):
        r = self.result
        if r["type"] == "modal":
            self.mode_list.blockSignals(True)
            self.mode_list.clear()
            for i, f in enumerate(r["freqs"]):
                dom = "XYZ"[int(np.argmax(r["participation"][i]))]
                self.mode_list.addItem(f"{i + 1}차  {f:,.1f} Hz  (주로 {dom} 방향)")
            self.mode_list.setCurrentRow(0)
            self.mode_list.blockSignals(False)
        self.time_slider.setVisible(r["type"] == "transient")
        self.time_label.setVisible(r["type"] == "transient")
        lab = self.p_res.findChild(QFormLayout)
        if lab is not None and self.kind == "thermal":
            for w in (self.time_slider, self.time_label):
                lb = lab.labelForField(w)
                if lb is not None:
                    lb.setVisible(r["type"] == "transient")
        if r["type"] == "transient":
            self.time_slider.blockSignals(True)
            self.time_slider.setRange(0, len(r["times"]) - 1)
            self.time_slider.setValue(len(r["times"]) - 1)
            self.time_slider.blockSignals(False)
        ex = self.explanation
        self.verdict.set(ex["headline"], ex["level"])
        body = "".join(f"<p style='margin:0 0 6px 0'>{html.escape(x)}</p>" for x in ex["lines"])
        body += "".join(f"<p style='margin:0 0 6px 0;color:#d97706'>⚠ {html.escape(x)}</p>" for x in ex["warnings"])
        body += f"<p style='color:gray'>{html.escape(self.result['mesh_info'])}</p>"
        self.res_text.setText(body)

    def show_result(self, *_):
        r, mesh = self.result, self.mesh
        if r is None or mesh is None or self.panel.currentIndex() != 5:
            return
        tris, _ = S.surface_tris(mesh)
        key = self.res_kind.currentData()
        name = self.res_kind.currentText()
        disp, scale = None, 0.0
        cmap, clim, n_colors = "jet", None, 12
        size = float(np.linalg.norm(mesh.nodes.max(0) - mesh.nodes.min(0)))
        self.viewer.clear_extra()
        if r["type"] == "static":
            vals = r[key]
            disp = r["displacement"]
            umax = float(r["disp_mag"].max()) or 1.0
            mode = self.deform.currentIndex()
            scale = size * 0.06 / umax if mode == 0 else 1.0 if mode == 1 else 0.0
            if key == "safety":
                cmap, clim, n_colors = "RdYlGn", (0, 3), 6
            label = f"자동 확대 ×{scale:,.0f}" if mode == 0 else ""
            self.res_range.setText(f"최소 {vals.min():.4g} · 최대 {vals.max():.4g}  {label}")
        elif r["type"] == "modal":
            i = max(self.mode_list.currentRow(), 0)
            disp = r["modes"][i]
            vals = np.linalg.norm(disp, axis=1)
            mode = self.deform.currentIndex()
            scale = size * 0.08 if mode != 2 else 0.0
            name = f"{i + 1}차 모드 {r['freqs'][i]:,.1f} Hz"
            self.res_range.setText("색은 상대적인 흔들림 크기 (빨강 = 가장 많이 흔들리는 곳)")
        elif r["type"] == "thermal":
            vals = r[key]
            self.res_range.setText(f"최소 {vals.min():.4g} · 최대 {vals.max():.4g}")
        elif r["type"] == "transient":
            k = self.time_slider.value()
            vals = r["temps"][k]
            clim = (float(r["temps"].min()), float(r["temps"].max()))
            self.time_label.setText(f"{r['times'][k]:g} 초")
            name = f"온도 (°C) · {r['times'][k]:g} s"
            self.res_range.setText(f"이 시각 최소 {vals.min():.4g} · 최대 {vals.max():.4g} °C")
        elif r["type"] == "flow":
            vals = r[key]
            self.res_range.setText(f"최소 {vals.min():.4g} · 최대 {vals.max():.4g}")
        self.viewer.show_result(mesh.nodes, tris, vals, name, disp=disp, scale=scale, cmap=cmap, clim=clim,
                                n_colors=n_colors)
        if disp is not None and self.anim.isChecked() and scale:
            self.viewer.animate(disp, scale, True)
        if r["type"] == "flow" and self.stream.isChecked():
            self._streamlines()

    def _streamlines(self):
        mesh, r = self.mesh, self.result
        from ..fem import core
        seeds = []
        inlet = [f for c in self.study.conditions if c["kind"] == "inlet" for f in c.get("faces", [])]
        for f in inlet:
            t = mesh.tris.get(f)
            if t is None:
                continue
            ids, nrm = core.node_normals(mesh.nodes, mesh.tets, t)
            pick = np.linspace(0, len(ids) - 1, min(60, len(ids))).astype(int)
            ctr = mesh.nodes[ids].mean(0)       # 가장자리 점은 면 가운데 쪽으로 당겨서 확실히 안쪽에서 시작
            seeds.append(ctr + 0.85 * (mesh.nodes[ids[pick]] - ctr) - nrm[pick] * mesh.elem_size * 0.3)
        if seeds:
            self.viewer.show_streamlines(mesh.nodes, mesh.tets, r["velocity"], np.vstack(seeds))

    def save_image(self):
        path, _ = QFileDialog.getSaveFileName(self, "그림 저장", f"{self.a['name']}.png", "PNG (*.png)")
        if path:
            self.viewer.screenshot(path)

    def save_report(self):
        if not self.result:
            QMessageBox.information(self, "보고서", "먼저 해석을 실행하세요.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "보고서 저장", f"{self.a['name']}_보고서.html", "HTML (*.html)")
        if not path:
            return
        import base64
        import tempfile
        img = os.path.join(tempfile.gettempdir(), "vf_report.png")
        self.viewer.screenshot(img)
        with open(img, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        st = self.study
        rows = []
        for b, mid in st.materials.items():
            m = M.get(mid)
            if m:
                rows.append(f"<tr><td>몸체 {b}</td><td>{html.escape(m['name'])}</td><td>{m['E']} GPa</td>"
                            f"<td>{m.get('yield') or '-'} MPa</td><td>{m.get('tensile')} MPa</td></tr>")
        conds = "".join(f"<li>{html.escape(c['name'])}: 면 {c.get('faces')} "
                        + html.escape(", ".join(f"{k}={v}" for k, v in c.items() if k not in ('kind', 'name', 'faces', 'dir')))
                        + "</li>" for c in st.conditions)
        ex = self.explanation
        doc = f"""<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><title>{html.escape(self.a['name'])} 보고서</title>
<body style="font-family:'Malgun Gothic',sans-serif;max-width:900px;margin:30px auto;line-height:1.6">
<h1>{html.escape(self.a['name'])} 해석 보고서</h1>
<p>모델: {html.escape(os.path.basename(st.model_path))} · {html.escape(self.result['mesh_info'])}</p>
<h2>판정</h2><p style="font-size:20px;font-weight:bold">{html.escape(ex['headline'])}</p>
<img src="data:image/png;base64,{b64}" style="width:100%;border:1px solid #ccc">
<h2>설명</h2><ul>{''.join(f'<li>{html.escape(x)}</li>' for x in ex['lines'])}</ul>
{'<h2>주의</h2><ul>' + ''.join(f'<li>{html.escape(x)}</li>' for x in ex['warnings']) + '</ul>' if ex['warnings'] else ''}
<h2>재질</h2><table border=1 cellpadding=6 style="border-collapse:collapse">
<tr><th>몸체</th><th>재질</th><th>탄성계수</th><th>항복강도</th><th>인장강도</th></tr>{''.join(rows)}</table>
<h2>조건</h2><ul>{conds}</ul>
<p style="color:gray">VectorFlow 로 만든 보고서입니다. 해석 결과는 입력한 조건과 가정(선형 탄성, 작은 변형 등)에 따른 근사값이며,
중요한 설계는 시험이나 전문 해석으로 확인하세요.</p></body></html>"""
        with open(path, "w", encoding="utf-8") as f:
            f.write(doc)
        self.status.emit(f"보고서를 저장했어요: {path}")

    # 저장 · 불러오기 -----------------------------------------------------------
    def save(self, path):
        self.study.save(path)
        self.path = path
        self.dirty = False

    def load_study(self, st: S.Study, path=None):
        self.study = st
        self.path = path
        self.fine.setCurrentText(st.fineness)
        if self.kind == "flow":
            self.fluid.setCurrentIndex(max(0, self.fluid.findData(st.fluid)))
        if st.model_path:
            self.load_model(st.model_path, keep_conditions=True)
        else:
            self.refresh()

    def shutdown(self):
        if self.task and self.task.isRunning():
            self.task.wait(3000)
        self.viewer.close_view()
