"""VectorFlow 메인 창: 홈(무엇을 알고 싶나요?) · 해석 작업 영역 탭 · 재질 물성표 · 설계 검토."""
from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QLabel, QMainWindow, QMessageBox, QTabWidget,
                               QVBoxLayout, QWidget)

from app import theme

from .. import study as S
from ..version import APP_TITLE, CHANGELOG, VERSION
from .widgets import heading, note

FILE_FILTER = "VectorFlow 해석 (*.vfj)"
HOME_EXTRA = [("checks", "설계 검토 (손계산)", "볼트 · 베어링 · 피로 · 좌굴은 괜찮을까?", "#10b981",
               "볼트 조임 토크 · 베어링 수명 · 반복 하중 피로 · 기둥 좌굴을 공식으로 바로 계산"),
              ("materials", "재질 물성표", "재질마다 강도 · 경도는?", "#64748b",
               "강 · 스테인리스 · 알루미늄 · 주철 · 플라스틱 20종 + 내 재질 추가")]
DESCS = {
    "static": "힘 · 압력 · 무게를 받을 때 응력, 변형, 안전율을 계산해요. 브래킷 · 프레임 · 축 · 지그.",
    "modal": "물체가 잘 떨리는 진동수(고유진동수)와 흔들리는 모양을 찾아요. 모터 · 팬 · 펌프 주변 구조물.",
    "thermal": "열이 들어오고 빠져나갈 때 온도 분포를 계산해요. 방열판 · 히터 · 전자 부품 케이스.",
    "flow": "관 · 덕트 안에서 유체가 어느 쪽으로 얼마나 빠르게 흐르는지 미리 봐요. (이상 유동 근사)",
}


class Card(QFrame):
    clicked = Signal()

    def __init__(self, title, question, desc, color):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("homeCard")
        self.setStyleSheet(f"#homeCard{{background:{theme.t('panel')};border:1px solid {theme.t('line')};"
                           f"border-top:4px solid {color};border-radius:12px;}}"
                           f"#homeCard:hover{{border-color:{color};}}")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        q = QLabel(question)
        f = q.font()
        f.setPixelSize(18)
        f.setBold(True)
        q.setFont(f)
        q.setWordWrap(True)
        v.addWidget(q)
        t = QLabel(title)
        t.setStyleSheet(f"color:{color};font-weight:bold;")
        v.addWidget(t)
        v.addWidget(note(desc))
        v.addStretch(1)
        self.setMinimumSize(260, 160)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class Home(QWidget):
    open_kind = Signal(str)

    def __init__(self, user_name="", parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(40, 30, 40, 30)
        v.addWidget(heading(f"{user_name + '님, ' if user_name else ''}무엇을 알고 싶나요?", 26))
        v.addWidget(note("궁금한 것을 고르면 그 해석에 맞는 작업 영역이 열려요. 처음이라면 작업 영역의 '예제' 로 연습해 보세요."))
        v.addSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(16)
        items = [(k, S.ANALYSES[k]["name"], S.ANALYSES[k]["question"], S.ANALYSES[k]["color"], DESCS[k]) for k in S.ORDER]
        items += HOME_EXTRA
        for i, (k, title, q, col, desc) in enumerate(items):
            c = Card(title, q, desc, col)
            c.clicked.connect(lambda k=k: self.open_kind.emit(k))
            grid.addWidget(c, i // 3, i % 3)
        v.addLayout(grid)
        v.addSpacing(16)
        v.addWidget(heading("사용 순서", 15))
        v.addWidget(note("① 3D 모델(STEP) 불러오기 → ② 재질 고르기 (물성 자동 입력) → ③ 지지 조건: 붙잡는 면 클릭 → "
                         "④ 하중: 힘 · 압력 걸 면 클릭 → ⑤ ▶ 해석 시작 → ⑥ 색 그림과 쉬운 설명으로 결과 확인", muted=False))
        v.addWidget(note("Creo · SolidWorks · Inventor · NX 파일은 각 프로그램에서 STEP 으로 저장해서 여세요."))
        v.addStretch(1)


class MainWindow(QMainWindow):
    logout_requested = Signal()

    def __init__(self, user=None, accounts=None, update=None):
        super().__init__()
        self.user, self.accounts, self.update = user, accounts, update
        self.settings = QSettings("Readystart", "VectorFlow")
        self.setWindowTitle(f"{APP_TITLE}  v{VERSION}")
        self.resize(1500, 920)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.setCentralWidget(self.tabs)
        name = getattr(user, "name", "") or getattr(user, "username", "") if user else ""
        self.home = Home(name)
        self.home.open_kind.connect(self.open_kind)
        self.tabs.addTab(self.home, "홈")
        self.tabs.tabBar().setTabButton(0, self.tabs.tabBar().ButtonPosition.RightSide, None)
        self.counter = {}
        self._menus()
        self.statusBar().showMessage("준비")
        self.restoreGeometry(self.settings.value("geometry", b""))

    def _menus(self):
        mb = self.menuBar()
        f = mb.addMenu("파일")
        new = f.addMenu("새 해석")
        for k in S.ORDER:
            new.addAction(S.ANALYSES[k]["name"], lambda k=k: self.open_kind(k))
        f.addAction(self._act("해석 열기…", self.open_study, QKeySequence.Open))
        f.addAction(self._act("해석 저장", self.save_study, QKeySequence.Save))
        f.addAction(self._act("다른 이름으로 저장…", lambda: self.save_study(True), QKeySequence.SaveAs))
        f.addSeparator()
        f.addAction("모델 불러오기…", lambda: self._ws() and self._ws().open_model())
        f.addSeparator()
        if self.accounts is not None:
            f.addAction("로그아웃", self.logout_requested.emit)
        f.addAction(self._act("끝내기", self.close, QKeySequence.Quit))
        t = mb.addMenu("도구")
        t.addAction("재질 물성표", lambda: self.open_kind("materials"))
        t.addAction("설계 검토 (손계산)", lambda: self.open_kind("checks"))
        h = mb.addMenu("도움말")
        h.addAction("처음 사용하기", lambda: self.tabs.setCurrentIndex(0))
        h.addAction("이 프로그램으로 할 수 있는 것 · 없는 것", self.limits)
        h.addAction("업데이트 정보", self.changelog)
        h.addAction(f"{APP_TITLE} 정보", self.about)

    def _act(self, text, fn, key=None):
        a = QAction(text, self)
        a.triggered.connect(fn)
        if key is not None:
            a.setShortcut(key)
        return a

    def _ws(self):
        from .workspace import Workspace
        w = self.tabs.currentWidget()
        return w if isinstance(w, Workspace) else None

    def open_kind(self, kind):
        if kind == "materials":
            from .materials_page import MaterialsPage
            for i in range(self.tabs.count()):
                if isinstance(self.tabs.widget(i), MaterialsPage):
                    self.tabs.setCurrentIndex(i)
                    return
            self.tabs.setCurrentIndex(self.tabs.addTab(MaterialsPage(), "재질 물성표"))
            return
        if kind == "checks":
            from .checks_page import ChecksPage
            self.tabs.setCurrentIndex(self.tabs.addTab(ChecksPage(), "설계 검토"))
            return
        return self._new_ws(kind)

    def _new_ws(self, kind):
        from .workspace import Workspace
        ws = Workspace(kind, dark=theme.dark_mode)
        self.counter[kind] = self.counter.get(kind, 0) + 1
        label = f"{S.ANALYSES[kind]['name']} {self.counter[kind]}"
        i = self.tabs.addTab(ws, label)
        ws.title_changed.connect(lambda name, ws=ws, label=label: self._retitle(ws, f"{label} · {name}"))
        ws.status.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.tabs.setCurrentIndex(i)
        return ws

    def _retitle(self, ws, text):
        i = self.tabs.indexOf(ws)
        if i >= 0:
            self.tabs.setTabText(i, text if len(text) < 40 else text[:38] + "…")

    def close_tab(self, i):
        if i == 0:
            return
        w = self.tabs.widget(i)
        if getattr(w, "dirty", False) and w.geo is not None:
            r = QMessageBox.question(self, APP_TITLE, "저장하지 않은 해석이 있어요. 닫을까요?")
            if r != QMessageBox.Yes:
                return
        if hasattr(w, "shutdown"):
            w.shutdown()
        self.tabs.removeTab(i)
        w.deleteLater()

    def open_study(self):
        path, _ = QFileDialog.getOpenFileName(self, "해석 열기", self.settings.value("study_dir", ""), FILE_FILTER)
        if not path:
            return
        try:
            st = S.Study.load(path)
        except Exception as e:
            QMessageBox.warning(self, APP_TITLE, f"파일을 열지 못했어요: {e}")
            return
        if not os.path.isfile(st.model_path):
            QMessageBox.information(self, APP_TITLE, f"모델 파일을 찾을 수 없어요:\n{st.model_path}\n모델을 다시 불러와 주세요.")
            st.model_path = ""
        ws = self._new_ws(st.kind)
        ws.load_study(st, path)

    def save_study(self, as_new=False):
        ws = self._ws()
        if ws is None:
            QMessageBox.information(self, APP_TITLE, "저장할 해석 탭을 먼저 여세요.")
            return
        path = ws.path
        if as_new or not path:
            path, _ = QFileDialog.getSaveFileName(self, "해석 저장", os.path.join(self.settings.value("study_dir", ""),
                                                  f"{ws.a['name']}.vfj"), FILE_FILTER)
            if not path:
                return
            self.settings.setValue("study_dir", os.path.dirname(path))
        ws.save(path)
        self.statusBar().showMessage(f"저장했어요: {path}", 6000)

    def limits(self):
        QMessageBox.information(self, "할 수 있는 것 · 없는 것", (
            "할 수 있는 것\n"
            "• 정적 구조: 선형 탄성, 작은 변형, 여러 몸체는 붙어 있는 것으로 계산 (2차 사면체 요소)\n"
            "• 진동: 고유진동수 · 모드 모양, 운전 속도와 공진 비교\n"
            "• 열전달: 전도 + 표면 대류, 정상 상태와 시간에 따른 변화\n"
            "• 유동 미리보기: 점성 없는 이상 유동 (흐름 방향 · 속도 분배)\n"
            "• 설계 검토: 볼트 · 피로 · 베어링 · 좌굴 손계산\n\n"
            "아직 못 하는 것 (ANSYS 같은 전문 프로그램 필요)\n"
            "• 접촉 · 마찰 · 볼트 예하중이 들어간 조립품 해석\n"
            "• 소성(항복 이후) · 큰 변형 · 고무 같은 비선형 재질\n"
            "• 충돌 · 낙하 같은 빠른 동역학\n"
            "• 점성 · 난류 CFD (압력 손실, 항력, 열유체 연성)\n"
            "• 복사 열전달, 열 → 응력 연성\n\n"
            "검증: 외팔보 처짐 · 굽힘 응력 · 고유진동수를 교과서 공식과 비교해 1% 이내로 맞는 것을 확인했어요."))

    def changelog(self):
        txt = "\n\n".join(f"v{v} ({d})\n" + "\n".join(f"• {x}" for x in items) for v, d, items in CHANGELOG)
        QMessageBox.information(self, "업데이트 정보", txt)

    def about(self):
        QMessageBox.about(self, APP_TITLE, f"{APP_TITLE} v{VERSION}\n\n힘의 벡터와 열 · 유체의 흐름을 함께 보는 해석 프로그램\n"
                          "Readystart Hub 앱\n\n메시: Gmsh (GPL, gmsh.info) · 계산: NumPy · SciPy · PyAMG · 화면: VTK · PyVista")

    def closeEvent(self, e):
        dirty = [self.tabs.widget(i) for i in range(self.tabs.count())
                 if getattr(self.tabs.widget(i), "dirty", False) and getattr(self.tabs.widget(i), "geo", None) is not None]
        if dirty and QMessageBox.question(self, APP_TITLE, "저장하지 않은 해석이 있어요. 끝낼까요?") != QMessageBox.Yes:
            e.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if hasattr(w, "shutdown"):
                w.shutdown()
        super().closeEvent(e)
