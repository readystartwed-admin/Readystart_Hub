"""앱 화면 · 제품 세부 정보 화면 (Creative Cloud 데스크탑 '앱' 구성).

앱 화면: 분류 칩 + '업데이트 관리' / 이 기기에 설치됨 / 추천 앱(큰 배너 카드 + 앱 카드)
세부 정보: 왼쪽 정보 카드(아이콘 · 플랫폼 · 설명 · 작동 · 언어 · 버전 · 설치 상태) +
          오른쪽 큰 그림 · 주요 용도 · 함께 사용하면 좋은 추천 항목 · 추가 리소스
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QToolButton, QVBoxLayout, QWidget)

from app import theme
from app.products import APPS, HUB
from app.ui import icons
from app.ui.spectrum import AppTile, ThinBar

from .catalog import DETAIL_BANNER, INFO
from .widgets import (AnimView, AppCard, ArtThumb, BannerCard, Card, Link, SoonCard, chip, clear, icon_label, pal, pill,
                      size_text, text)
from .dashlang import T, en as is_en


def _info_text(p) -> str:
    i = INFO.get(p.id)
    return f" {i.ko} {i.en} {i.short}" if i else ""


def _scroll(page: QWidget, margins=(40, 18, 40, 30)) -> QVBoxLayout:
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    inner = QWidget(objectName="inner")
    sa.setWidget(inner)
    outer.addWidget(sa)
    v = QVBoxLayout(inner)
    v.setContentsMargins(*margins)
    v.setSpacing(14)
    page.scroll = sa
    return v



def _cat(ko: str) -> str:
    """앱 분류 이름. '업무' 는 양식 표의 '업무(Task)' 와 영어가 달라 따로 둔다."""
    return "Work" if ko == "업무" and is_en() else T(ko)

class AppsPage(QWidget):
    COLS = 4

    def __init__(self, win):
        super().__init__(objectName="page")
        self.win = win
        self.filter = "내 앱"
        self.query = ""
        self.cards: list[AppCard] = []
        self.v = _scroll(self)

    def set_filter(self, f):
        self.filter = f
        self.query = ""
        self.refresh()

    def search(self, q: str):
        self.query = q.strip()
        self.refresh()

    def refresh(self):
        k = pal()
        win, m = self.win, self.win.model
        v = self.v
        clear(v)
        self.cards = []
        bar = QHBoxLayout()
        bar.setSpacing(8)
        cats = [("내 앱", "bookmark"), ("모든 앱", "apps")] + [(c, None) for c in sorted({p.category for p in APPS})]
        for name, ic in cats:
            b = chip(_cat(name), name == self.filter and not self.query, ic)
            b.clicked.connect(lambda _=False, n=name: self.set_filter(n))
            bar.addWidget(b)
        bar.addStretch(1)
        um = QPushButton("  " + T("업데이트 관리"))
        um.setProperty("kind", "ghost")
        um.setIcon(icons.icon("sliders", k["ink"], 18))
        um.setIconSize(QSize(18, 18))
        um.setCursor(Qt.PointingHandCursor)
        um.clicked.connect(lambda: win.go("updates"))
        bar.addWidget(um)
        v.addLayout(bar)
        v.addSpacing(6)
        if self.query:
            q = self.query.lower()
            found = [p for p in APPS if q in (p.name + p.desc + p.summary + " ".join(p.credits) + _info_text(p)).lower()]
            v.addWidget(text(T("'{q}' 검색 결과", q=self.query), "h2"))
            if found:
                self._grid(v, [self._card(p) for p in found])
            else:
                v.addWidget(text(T("검색 결과가 없습니다. 다른 단어로 찾아보세요."), "p"))
        elif self.filter == "내 앱":
            v.addWidget(text(T("이 기기에 설치됨"), "h2"))
            inst = [p for p in APPS if m.installed.get(p.id)]
            if inst:
                self._grid(v, [self._card(p, installed_view=True) for p in inst])
            else:
                e = Card("section", 14, True)
                el = QHBoxLayout(e)
                el.setContentsMargins(20, 18, 20, 18)
                el.addWidget(icon_label("desktop", 26, k["sub"]))
                el.addWidget(text(T("아직 이 기기에 설치한 앱이 없습니다. 아래 추천 앱에서 설치해 보세요."), "p"), 1)
                v.addWidget(e)
            v.addSpacing(16)
            v.addWidget(text(T("추천 앱"), "h2"))
            items = []
            # 배너: 아직 설치하지 않은 앱을 먼저 소개
            first = next((p for p in APPS if not m.installed.get(p.id) and p.id in INFO), APPS[0] if APPS else None)
            if first and first.id in INFO:
                b = INFO[first.id].banner
                ban = BannerCard(first, b[0], b[1], b[2], fy=0.15, anim=INFO[first.id].banner_anim)
                ban.clicked.connect(lambda: win.do(first.id, "detail"))
                items.append((ban, 2))
            for p in APPS:
                items.append((self._card(p), 1))
            items.append((SoonCard(), 1))
            self._grid(v, items)
        else:
            sel = APPS if self.filter == "모든 앱" else [p for p in APPS if p.category == self.filter]
            v.addWidget(text(_cat(self.filter), "h2"))
            self._grid(v, [self._card(p) for p in sel] + [SoonCard()])
        v.addStretch(1)

    def _card(self, p, installed_view=False):
        c = AppCard(p, self.win.model, installed_view)
        c.action.connect(self.win.do)
        self.cards.append(c)
        return c

    def _grid(self, v, items):
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(16)
        r = c = 0
        for it in items:
            w, span = it if isinstance(it, tuple) else (it, 1)
            if c + span > self.COLS:
                r, c = r + 1, 0
            g.addWidget(w, r, c, 1, span)
            c += span
        for i in range(self.COLS):
            g.setColumnStretch(i, 1)
        v.addLayout(g)

    def refresh_jobs(self):
        for c in self.cards:
            c.refresh()


class DetailPage(QWidget):
    def __init__(self, win):
        super().__init__(objectName="page")
        self.win = win
        self.pid = None
        self.expanded = False
        self.use_idx = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 0, 12, 12)
        lay.setSpacing(0)
        self.head = QFrame(objectName="detailhead")
        self.head.setFixedHeight(46)
        hh = QHBoxLayout(self.head)
        hh.setContentsMargins(14, 0, 14, 0)
        self.back = QToolButton()
        self.back.setFixedSize(30, 30)
        self.back.setCursor(Qt.PointingHandCursor)
        self.back.setToolTip(T("뒤로"))
        self.back.clicked.connect(win.back)
        hh.addWidget(self.back)
        self.title = QLabel()
        self.title.setAlignment(Qt.AlignCenter)
        hh.addWidget(self.title, 1)
        hh.addSpacing(30)
        lay.addWidget(self.head)
        body = QWidget(objectName="detailbody")
        lay.addWidget(body, 1)
        self.v = _scroll(body, (36, 24, 36, 30))
        self.status_box = None

    def show_product(self, pid):
        if pid != self.pid:
            self.expanded, self.use_idx = False, 0
        self.pid = pid
        self.refresh()
        self.scroll_top()

    def scroll_top(self):
        sa = self.findChild(QScrollArea)
        if sa:
            sa.verticalScrollBar().setValue(0)

    def refresh(self):
        k = pal()
        p = next((x for x in APPS if x.id == self.pid), None)
        if p is None:
            return
        info = INFO.get(p.id)
        m = self.win.model
        bg = k["page"] if theme.dark_mode else k["card"]       # 다크: 메뉴 · 머리글과 한 판으로 / 라이트: 흰 화면
        self.head.setStyleSheet(f"QFrame#detailhead{{background:{bg};border:none;}}")
        self.back.setIcon(icons.icon("chevron_l", k["ink"], 20))
        self.back.setStyleSheet(f"QToolButton{{border:none;border-radius:15px;background:transparent;}}"
                                f"QToolButton:hover{{background:{k['hover']};}}")
        self.title.setText(p.name)
        self.title.setStyleSheet(f"color:{k['ink']};font-size:11pt;")
        self.findChild(QWidget, "detailbody").setStyleSheet(f"QWidget#detailbody{{background:{bg};}}"
                                                            f"QWidget#inner{{background:{bg};}}")
        v = self.v
        self._busy = None
        clear(v)
        row = QHBoxLayout()
        row.setSpacing(28)
        # 왼쪽 정보 카드 ----------------------------------------------------
        card = Card("section", 12, True)
        card.setFixedWidth(330)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(24, 24, 24, 20)
        cl.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(18)
        top.addWidget(AppTile(p, 56))
        nm = QLabel(p.name)
        nm.setStyleSheet(f"color:{k['ink']};font-size:17pt;font-weight:bold;")
        nmc = QVBoxLayout()
        nmc.setSpacing(2)
        nmc.addWidget(nm)
        if info and info.ko and not is_en():
            nmc.addWidget(text(info.ko, "ink", wrap=True))
        if info and info.en:
            nmc.addWidget(text(info.en, "sub", wrap=True))
        top.addLayout(nmc, 1)
        cl.addLayout(top)
        cl.addSpacing(4)
        tabs = QHBoxLayout()
        tabs.setSpacing(0)
        # 데스크톱 전용 (배포된 운영체제마다 탭: Windows / Mac). 모바일 · 태블릿 · 웹 탭은 두지 않고 아래 한 줄로 안내
        oses = self.win.model.os_list(p)
        for ic, label, on in [("desktop", T("데스크톱 ({o})", o=o), True) for o in oses]:
            t = QVBoxLayout()
            t.setSpacing(2)
            il = icon_label(ic, 16, k["ink"] if on else k["sub"])
            t.addWidget(il, 0, Qt.AlignHCenter)
            lab = QLabel(label)
            lab.setAlignment(Qt.AlignCenter)
            lab.setStyleSheet(f"color:{k['ink'] if on else k['sub']};font-size:8pt;")
            t.addWidget(lab)
            line = QFrame()
            line.setFixedHeight(2)
            line.setStyleSheet(f"background:{k['ink'] if on else k['line']};border:none;")
            t.addWidget(line)
            w = QWidget()
            w.setLayout(t)
            w.setToolTip("" if on else T("준비 중입니다"))
            tabs.addWidget(w)
            tabs.addSpacing(10)
        tabs.addStretch(1)
        cl.addLayout(tabs)
        cl.addWidget(text(T("{os} 데스크톱 앱입니다", os=" · ".join(oses))
                          + (T(" (Mac: Apple 실리콘 · Intel)") if "Mac" in oses else "")
                          + T(". 모바일 · 태블릿 · 웹은 지원하지 않습니다."), "sub", wrap=True))
        lead = T(info.short) if info and info.short else T(p.desc)
        d = text(lead, "ink", wrap=True)
        d.setStyleSheet("line-height:140%;")
        cl.addWidget(d)
        desc = T(info.long_desc) if info else ""
        if self.expanded and desc:
            cl.addWidget(text(desc, "p", wrap=True))
        if desc:
            more = Link(T("간단히 보기") if self.expanded else T("자세히 보기"), bold=False, color=k["link"])
            more.clicked.connect(self._toggle_desc)
            cl.addWidget(more, 0, Qt.AlignLeft)
        cl.addSpacing(4)
        rel = m.latest.get(p.id)
        inst = m.installed.get(p.id)
        ver = (rel.version if rel else (inst["version"] if inst else "-"))
        for ic, col, label in (("check_circle", k["ok"], T("이 디바이스에서 작동")),
                               ("globe", k["ink"], T(info.languages if info else "한국어")),
                               ("clock", k["ink"], T("버전 {v}", v=ver) + (f"  ·  {size_text(rel)}" if rel else ""))):
            r = QHBoxLayout()
            r.setSpacing(10)
            r.addWidget(icon_label(ic, 18, col))
            r.addWidget(text(label, "ink"), 1)
            cl.addLayout(r)
        cl.addSpacing(6)
        self.status_box = QVBoxLayout()
        self.status_box.setSpacing(8)
        cl.addLayout(self.status_box)
        self._fill_status()
        lcol = QVBoxLayout()
        lcol.addWidget(card)
        lcol.addStretch(1)
        row.addLayout(lcol)
        # 오른쪽 -----------------------------------------------------------
        right = QVBoxLayout()
        right.setSpacing(16)
        # 가로 배너(1200 x 350)는 높이를 폭에 맞춰 그림 전체(오른쪽 아래 READYSTART 로고 포함)가 보이게
        name = DETAIL_BANNER.get(p.id)
        if info and info.anim:
            # 설명 애니메이션 (화면에 보일 때만 재생, 그림 전체가 보이게)
            hero = AnimView(info.anim, radius=12)
            hero.setFixedHeight(340)
        elif name:
            hero = ArtThumb(name, radius=12, fy=0.5, ratio=350 / 1200)
            hero.setFixedHeight(220)
        else:
            hero = ArtThumb(p.hero_art or p.art, radius=12, fy=0.4)
            hero.setMinimumHeight(240)
            hero.setMaximumHeight(300)
        right.addWidget(hero)
        if info:
            right.addSpacing(8)
            right.addWidget(text(T("주요 용도"), "h2"))
            uc = Card("section", 12, True)
            ul = QHBoxLayout(uc)
            ul.setContentsMargins(0, 0, 0, 0)
            ul.setSpacing(0)
            lst = QVBoxLayout()
            lst.setContentsMargins(24, 24, 24, 24)
            lst.setSpacing(12)
            for i, (t, body) in enumerate(info.uses):
                on = i == self.use_idx
                item = QHBoxLayout()
                item.setSpacing(12)
                bar = QFrame()
                bar.setFixedWidth(2)
                bar.setStyleSheet(f"background:{k['ink'] if on else 'transparent'};border:none;")
                item.addWidget(bar)
                col = QVBoxLayout()
                col.setSpacing(6)
                tl = Link(T(t), bold=on, size=10)
                tl.setStyleSheet(f"color:{k['ink'] if on else k['mut']};font-size:10pt;"
                                 f"font-weight:{'bold' if on else 'normal'};background:transparent;")
                tl.clicked.connect(lambda i=i: self._set_use(i))
                col.addWidget(tl)
                if on:
                    col.addWidget(text(T(body), "p", wrap=True))
                item.addLayout(col, 1)
                lst.addLayout(item)
            lst.addStretch(1)
            ul.addLayout(lst, 1)
            arts = [x[2] for x in info.learn] or [p.art]
            # 고른 용도의 그림. 세로(3:4) 그림을 통째로 보여 줘 오른쪽 아래 READYSTART 로고가 잘리지 않게
            ua = ArtThumb(arts[self.use_idx % len(arts)], radius=12, fy=0.5, corners="right")
            ua.setFixedSize(300, 400)
            ul.addWidget(ua)
            right.addWidget(uc)
        right.addSpacing(8)
        right.addWidget(text(T("함께 사용하면 좋은 추천 항목"), "h2"))
        g = QHBoxLayout()
        g.setSpacing(16)
        for q in [HUB] + [x for x in APPS if x.id != p.id]:
            c = Card("section", 12, True)
            c.setFixedHeight(170)
            cv = QVBoxLayout(c)
            cv.setContentsMargins(18, 16, 18, 14)
            cv.setSpacing(10)
            t = QHBoxLayout()
            t.setSpacing(10)
            t.addWidget(AppTile(q, 30))
            t.addWidget(text(q.name, "h3"), 1)
            dk = icon_label("desktop", 16, k["sub"])        # 데스크톱 전용 표시
            dk.setToolTip(T("{os} 데스크톱", os=" · ".join(self.win.model.os_list(q))))
            t.addWidget(dk, 0, Qt.AlignTop)
            cv.addLayout(t)
            qi = INFO.get(q.id)
            cv.addWidget(text(T(qi.short) if qi and qi.short else T(q.desc), "p", wrap=True))
            cv.addStretch(1)
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background:{k['line']};border:none;")
            cv.addWidget(line)
            br = QHBoxLayout()
            br.addStretch(1)
            more = pill(T("자세히"), "outline", small=False)
            if q.id == HUB.id:                            # Hub 는 세부 정보 화면 대신 정보 창
                more.clicked.connect(self.win.about)
            else:
                more.clicked.connect(lambda _=False, qid=q.id: self.win.show_detail(qid))
            br.addWidget(more)
            cv.addLayout(br)
            g.addWidget(c, 1)
        g.addStretch(1) if len(APPS) < 2 else None
        right.addLayout(g)
        right.addSpacing(8)
        right.addWidget(text(T("추가 리소스"), "h2"))
        for label, fn in (("새로운 기능 · 릴리스 노트", lambda: self.win.do(p.id, "notes")),
                          ("Readystart Hub 도움말", self.win.show_help),
                          ("다운로드 폴더 열기", self.win.open_downloads)):
            lk = Link(T(label) + "  ↗", bold=False, color=k["link"], size=9.5)
            lk.clicked.connect(fn)
            right.addWidget(lk, 0, Qt.AlignLeft)
        row.addLayout(right, 1)
        v.addLayout(row)
        v.addStretch(1)

    def _toggle_desc(self):
        self.expanded = not self.expanded
        self.refresh()

    def _set_use(self, i):
        self.use_idx = i
        self.refresh()

    def _fill_status(self):
        """설치 상태 줄: 설치 / 대기 중… 취소 / 설치 중 78% / 열기 · 제거."""
        if self.status_box is None:
            return
        k = pal()
        p = next((x for x in APPS if x.id == self.pid), None)
        if p is None:
            return
        m = self.win.model
        st = m.state(p)
        job = m.jobs.get(p.id)
        busy = getattr(self, "_busy", None)
        if job is not None and busy and busy[0] is job and busy[3] == job.can_cancel():   # 진행률만 갱신
            busy[1].setText(job.label())
            busy[2].setValue(job.overall)
            return
        self._busy = None
        clear(self.status_box)
        if not m.can_use(p.id) and st != "busy":
            req = m.requested(p.id)
            if req is None:
                self.status_box.addWidget(text(T("관리자 승인이 필요합니다. 관리자에게 사용 권한을 요청하세요."), "p", wrap=True))
                return
            r = QHBoxLayout()
            b = pill(T("요청됨") if req else T("승인 요청"), "primary", small=False)
            b.setEnabled(not req)
            b.clicked.connect(lambda: self.win.do(p.id, "request"))
            r.addWidget(b)
            r.addStretch(1)
            self.status_box.addLayout(r)
            self.status_box.addWidget(text(
                T("관리자에게 승인을 요청했습니다. 승인되면 다시 로그인하지 않아도 바로 {name} 을(를) 설치할 수 있습니다.", name=p.name)
                if req else T("{name} 을(를) 쓰려면 관리자 승인이 필요합니다. [승인 요청]을 누르면 관리자에게 요청이 전달됩니다.", name=p.name),
                "sub", wrap=True))
            return
        if st == "busy":
            r = QHBoxLayout()
            lab = text(job.label(), "ink")
            r.addWidget(lab, 1)
            if job.can_cancel():
                c = Link(T("취소"), bold=False)
                c.clicked.connect(lambda: self.win.do(p.id, "cancel"))
                r.addWidget(c)
            self.status_box.addLayout(r)
            bar = ThinBar(height=4)
            bar.setValue(job.overall)
            self.status_box.addWidget(bar)
            self._busy = (job, lab, bar, job.can_cancel())
            return
        r = QHBoxLayout()
        r.setSpacing(10)
        label, act, kind = {"update": ("업데이트", "update", "primary"), "installed": ("열기", "open", "primary"),
                            "none": ("설치", "install", "primary")}.get(st, ("설치", "", "primary"))
        b = pill(T(label), kind, small=False)
        b.setEnabled(bool(act))
        b.clicked.connect(lambda: self.win.do(p.id, act))
        r.addWidget(b)
        r.addStretch(1)
        if m.installed.get(p.id):
            rm = Link(T("제거"), bold=False, color=k["mut"])
            rm.clicked.connect(lambda: self.win.do(p.id, "remove"))
            r.addWidget(rm)
        self.status_box.addLayout(r)
        if st == "offline":
            self.status_box.addWidget(text(T("서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요."), "sub", wrap=True))
        elif st == "nomac":
            b.setText(T("준비 중"))
            self.status_box.addWidget(text(T("{name} 의 Mac 버전은 아직 준비 중입니다. 나오면 여기서 바로 설치할 수 있습니다.", name=p.name),
                                           "sub", wrap=True))

    def refresh_jobs(self):
        self._fill_status()
