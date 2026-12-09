"""설계 검토 작업 영역: 볼트 · 피로 · 베어링 · 좌굴 손계산 (입력 → 바로 판정 + 쉬운 설명)."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QTabWidget, QVBoxLayout,
                               QWidget)

from app import theme

from .. import checks as C
from .. import materials as M
from .widgets import Verdict, heading, note, number

COLOR = "#10b981"


class _Calc(QWidget):
    """왼쪽 입력, 오른쪽 결과. 입력을 바꾸면 바로 다시 계산."""
    title = ""
    intro = ""

    def __init__(self, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 14, 18, 14)
        left = QVBoxLayout()
        left.addWidget(heading(self.title, 16))
        left.addWidget(note(self.intro))
        self.form = QFormLayout()
        left.addLayout(self.form)
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        lw.setMaximumWidth(460)
        h.addWidget(lw)
        right = QVBoxLayout()
        self.verdict = Verdict()
        right.addWidget(self.verdict)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.text.setAlignment(Qt.AlignTop)
        right.addWidget(self.text, 1)
        h.addLayout(right, 1)
        self._ready = False
        self.build()
        self._ready = True
        self.calc()

    def add(self, label, w, tip=""):
        if tip:
            w.setToolTip(tip)
        self.form.addRow(label, w)
        sig = w.valueChanged if hasattr(w, "valueChanged") else getattr(w, "currentIndexChanged", None)
        if sig is not None:
            sig.connect(lambda *_: self._ready and self.calc())
        return w

    def show_res(self, res, lines, safety, good=1.5, ok=1.0):
        v = C.verdict(safety, good, ok)
        self.verdict.set(f"{v}  ·  안전율 {safety:.2f}", {"안전": "ok", "주의": "warn", "위험": "bad"}[v])
        self.text.setText("".join(f"<p style='margin:0 0 8px 0'>{html.escape(x)}</p>" for x in lines))

    def build(self):
        raise NotImplementedError

    def calc(self, *_):
        raise NotImplementedError


class BoltCalc(_Calc):
    title = "볼트 체결 (VDI 2230 간이)"
    intro = ("조임 토크로 볼트가 얼마나 세게 당겨지는지, 볼트가 버티는지, 바깥 힘에 접합면이 벌어지지 않는지 확인해요. "
             "ANSYS 에서는 별도 추가 기능이 필요한 계산입니다.")

    def build(self):
        self.size = self.add("볼트 크기", QComboBox())
        self.size.addItems(list(C.METRIC))
        self.size.setCurrentText("M8")
        self.grade = self.add("강도 구분", QComboBox(), "볼트 머리에 찍힌 숫자 (8.8, 10.9 …)")
        self.grade.addItems(list(C.BOLT_CLASS))
        self.grade.setCurrentText("8.8")
        self.torque = self.add("조임 토크", number(25, 0.1, 5000, 1, "N·m"))
        self.mu = self.add("나사 마찰계수", number(0.12, 0.04, 0.4, 3), "기름 0.10 / 건조 0.14~0.18 / 몰리브덴 0.08")
        self.muh = self.add("머리 마찰계수", number(0.12, 0.04, 0.4, 3))
        self.fa = self.add("볼트 1개에 걸리는 바깥 힘", number(0, 0, 1e7, 0, "N"), "볼트를 당겨서 접합면을 벌리려는 힘")
        self.phi = self.add("힘 분담 비율 Φ", number(0.2, 0.01, 1, 2), "바깥 힘 중 볼트가 더 받는 비율 (보통 0.1~0.3)")

    def calc(self, *_):
        res, lines = C.bolt(self.size.currentText(), self.grade.currentText(), self.torque.value(), self.mu.value(),
                            self.muh.value(), self.fa.value(), self.phi.value())
        safety = res["safety"] if self.fa.value() else 1 / max(res["utilization"], 1e-9)
        self.show_res(res, lines, safety, 1.2, 1.0)


class FatigueCalc(_Calc):
    title = "피로 (반복 하중)"
    intro = ("같은 힘이 수만 번 반복되면 강도보다 낮은 응력에서도 금이 가요. 정적 해석에서 나온 최대 응력을 넣으면 "
             "재질에서 피로한도를 자동으로 추정해 무한 수명인지 확인해요.")

    def build(self):
        self.mat = self.add("재질", QComboBox())
        for m in M.materials():
            if m.get("tensile"):
                self.mat.addItem(m["name"], m["id"])
        self.mat.setCurrentIndex(max(0, self.mat.findData("s45c")))
        self.smax = self.add("최대 응력", number(200, -5000, 5000, 1, "MPa"))
        self.smin = self.add("최소 응력", number(0, -5000, 5000, 1, "MPa"), "켜졌다 꺼지는 하중은 0, 양쪽으로 흔들리면 -최대")
        self.surf = self.add("표면 상태", QComboBox())
        self.surf.addItems(list(C.SURFACE))
        self.surf.setCurrentIndex(1)

    def calc(self, *_):
        m = M.get(self.mat.currentData())
        mat = "aluminum" if m["category"] == "알루미늄" else "steel"
        res, lines = C.fatigue(self.smax.value(), self.smin.value(), m["tensile"], m.get("yield"),
                               self.surf.currentText(), mat)
        if m["category"] not in ("탄소강", "기계구조용 탄소강", "합금강", "강판", "스테인리스강", "알루미늄", "주철"):
            lines.append("⚠ 이 재질(플라스틱 · 구리 등)은 추정식이 잘 맞지 않아요. 제조사 S-N 자료를 확인하세요.")
        self.show_res(res, lines, min(res["safety"], 99))


class BearingCalc(_Calc):
    title = "베어링 수명 (ISO 281)"
    intro = "베어링 카탈로그의 기본 동정격하중 C 와 걸리는 힘 · 회전 속도로 수명 시간을 계산해요."

    def build(self):
        self.kind = self.add("종류", QComboBox())
        self.kind.addItems(["볼 베어링", "롤러 베어링"])
        self.C = self.add("기본 동정격하중 C", number(13.5, 0.1, 1e5, 2, "kN"), "카탈로그 값 (예: 6204 = 13.5 kN)")
        self.C0 = self.add("기본 정정격하중 C₀", number(6.55, 0.1, 1e5, 2, "kN"), "축 방향 힘이 있을 때 사용")
        self.fr = self.add("반경 방향 힘 Fr", number(1500, 0, 1e7, 0, "N"))
        self.fa = self.add("축 방향 힘 Fa", number(0, 0, 1e7, 0, "N"))
        self.rpm = self.add("회전 속도", number(1500, 1, 1e6, 0, "rpm"))
        self.target = self.add("목표 수명", number(20000, 100, 1e7, 0, "시간"))

    def calc(self, *_):
        res, lines = C.bearing(self.C.value(), max(self.fr.value(), 1e-9), self.fa.value(), self.rpm.value(),
                               self.kind.currentText(), self.C0.value())
        self.show_res(res, lines, res["hours"] / self.target.value(), 1.0, 0.7)
        self.verdict.set(f"수명 {res['hours']:,.0f} 시간 (목표의 {res['hours'] / self.target.value() * 100:.0f}%)",
                         "ok" if res["hours"] >= self.target.value() else "bad")


class BucklingCalc(_Calc):
    title = "좌굴 (기둥이 휘어 꺾임)"
    intro = ("가늘고 긴 기둥 · 봉 · 실린더 로드를 누르면 강도보다 훨씬 작은 힘에서 갑자기 휘어 꺾여요. "
             "Euler · Johnson 공식으로 견디는 하중을 계산해요.")

    def build(self):
        self.mat = self.add("재질", QComboBox())
        for m in M.materials():
            if m.get("yield"):
                self.mat.addItem(m["name"], m["id"])
        self.mat.setCurrentIndex(max(0, self.mat.findData("ss275")))
        self.ends = self.add("양 끝 고정 방법", QComboBox())
        self.ends.addItems(list(C.END_K))
        self.shape = self.add("단면 모양", QComboBox())
        self.shape.addItems(list(C.SECTIONS))
        self.shape.setCurrentText("원형 관")
        self.a = self.add("치수 1", number(42.7, 0.1, 1e5, 2, "mm"))
        self.b = self.add("치수 2", number(36.7, 0, 1e5, 2, "mm"))
        self.dims_note = note("")
        self.form.addRow("", self.dims_note)
        self.L = self.add("길이", number(1000, 1, 1e6, 1, "mm"))
        self.P = self.add("누르는 힘", number(20000, 1, 1e9, 0, "N"))

    def calc(self, *_):
        m = M.get(self.mat.currentData())
        shape = self.shape.currentText()
        keys = C.SECTIONS[shape]
        names = {"d": "지름 d (관은 안지름)", "b": "폭 b", "h": "높이 h", "D": "바깥지름 D", "B": "바깥 폭 B", "t": "두께 t"}
        self.dims_note.setText("치수 1 = " + names[keys[0]] + (" · 치수 2 = " + names[keys[1]] if len(keys) > 1 else ""))
        dims = {keys[0]: self.a.value()}
        if len(keys) > 1:
            dims[keys[1]] = self.b.value()
        try:
            res, lines = C.buckling(self.P.value(), self.L.value(), self.ends.currentText(), shape, dims, m["E"], m["yield"])
        except (ValueError, ZeroDivisionError):
            self.verdict.set("치수를 확인하세요", "warn")
            return
        if res["A"] <= 0:
            self.verdict.set("안지름이 바깥지름보다 커요", "warn")
            return
        self.show_res(res, lines, res["safety"], 3.0, 1.5)


class ChecksPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        head = QFrame()
        head.setObjectName("ckHead")
        head.setStyleSheet(f"#ckHead{{border-top:3px solid {COLOR};background:{theme.t('chrome')};"
                           f"border-bottom:1px solid {theme.t('line')};}}")
        hh = QHBoxLayout(head)
        hh.setContentsMargins(14, 8, 14, 8)
        t = heading("설계 검토 (손계산)", 17)
        t.setStyleSheet(f"color:{COLOR};")
        hh.addWidget(t)
        q = QLabel("“볼트 · 베어링 · 피로 · 좌굴은 괜찮을까?”")
        q.setStyleSheet(f"color:{theme.t('sub')};")
        hh.addWidget(q)
        hh.addStretch(1)
        v.addWidget(head)
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        for w, name in [(BoltCalc(), "볼트 체결"), (FatigueCalc(), "피로"), (BearingCalc(), "베어링 수명"), (BucklingCalc(), "좌굴")]:
            tabs.addTab(w, name)
        v.addWidget(tabs, 1)
        v.addWidget(note("  손계산은 대략적인 확인용입니다. 중요한 부품은 규격 원문과 제조사 자료로 다시 확인하세요."))
