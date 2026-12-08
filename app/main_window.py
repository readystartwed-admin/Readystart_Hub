"""메인 창: 탭 구조. 새 탭은 TABS 목록에 추가하면 된다."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QLabel, QMainWindow, QMessageBox,
                               QTabWidget, QTextBrowser, QVBoxLayout)

from . import db
from .bom.store import BomStore
from .bom.widget import BomTab
from .tabs.placeholder import PlaceholderTab
from .version import APP_TITLE, CHANGELOG, VERSION

PLANNED_TABS = [
    ("원자재 월별 단가", ["재질별·월별 단가 입력/엑셀 가져오기", "추이 그래프", "BOM 금액 계산에 연동"]),
    ("재질별 물성표", ["밀도·인장강도 등 물성 관리", "BOM 재질 입력 시 밀도 자동 입력"]),
    ("KS / ISO 규격", ["규격 번호·명칭·파일 링크 관리", "검색"]),
    ("업체 리스트", ["BOM에서 자동 수집된 업체 목록 편집", "담당자·연락처·취급 품목"]),
    ("전자 문서 작성", ["양식 기반 문서 작성", "PDF/엑셀 출력"]),
    ("계산 양식", ["중량·단가·공차 등 계산기", "결과를 BOM에 반영"]),
    ("일정 (구글 캘린더)", ["구글 캘린더 연동", "업무 일정·마감 관리"]),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_TITLE}  v{VERSION}")
        from PySide6.QtGui import QIcon
        import os as _os
        _ico = _os.path.join(getattr(sys, "_MEIPASS", _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))),
                             "assets", "app.ico")
        self.setWindowIcon(QIcon(_ico))
        self.resize(1600, 900)
        self.conn = db.connect()
        self.settings = QSettings("WorkManager", "WorkManager")

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.setCentralWidget(self.tabs)

        self.bom_tab = BomTab(BomStore(self.conn))
        self.bom_tab.status.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.tabs.addTab(self.bom_tab, "BOM")
        for title, plan in PLANNED_TABS:
            self.tabs.addTab(PlaceholderTab(title, plan), title)
        self.updates_tab = self._make_updates_tab()
        self.tabs.addTab(self.updates_tab, f"업데이트 정보 (v{VERSION})")

        from PySide6.QtWidgets import QToolButton
        self.dark_btn = QToolButton()
        self.dark_btn.setCheckable(True)
        self.dark_btn.setAutoRaise(True)
        dark = self.settings.value("main/dark", False) in (True, "true", "1", 1)
        self.dark_btn.setChecked(dark)
        self.dark_btn.setText("☀ 라이트 모드" if dark else "🌙 다크 모드")
        self.dark_btn.toggled.connect(self.toggle_dark)
        self.tabs.setCornerWidget(self.dark_btn, Qt.TopRightCorner)

        m = self.menuBar().addMenu("파일")
        m.addAction("BOM 엑셀 가져오기…", self.bom_tab.import_excel)
        m.addAction("BOM 엑셀 내보내기…", self.bom_tab.export_excel)
        m.addSeparator()
        m.addAction("데이터 백업…", self.backup)
        m.addAction("데이터 폴더 열기", self.open_data_dir)
        m.addSeparator()
        m.addAction("종료", self.close)
        h = self.menuBar().addMenu("도움말")
        h.addAction("업데이트 정보", self.show_updates)
        h.addAction("단축키", self.show_help)
        h.addAction("정보", lambda: QMessageBox.about(
            self, APP_TITLE, f"{APP_TITLE} v{VERSION}\n\n데이터 파일:\n{db.db_path()}"))

        self.statusBar().showMessage(f"데이터: {db.db_path()}")
        geo = self.settings.value("main/geometry")
        if geo:
            self.restoreGeometry(geo)
        self.bom_tab.restore_state(self.settings)

    def _make_updates_tab(self):
        from PySide6.QtWidgets import QWidget
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(f"<h2>{APP_TITLE} &nbsp;<span style='color:#E8710A'>v{VERSION}</span></h2>"
                             "<p>버전별 업데이트(공지) 내역입니다.</p>"))
        tb = QTextBrowser()
        html = []
        for ver, date, notes in CHANGELOG:
            items = "".join(f"<li>{n}</li>" for n in notes)
            html.append(f"<h3>v{ver} <span style='color:#888;font-weight:normal'>({date})</span></h3><ul>{items}</ul>")
        tb.setHtml("".join(html))
        lay.addWidget(tb, 1)
        return w

    def show_updates(self):
        self.tabs.setCurrentWidget(self.updates_tab)

    def toggle_dark(self, on: bool):
        from PySide6.QtWidgets import QApplication
        from . import theme
        theme.apply(QApplication.instance(), on)
        self.settings.setValue("main/dark", on)
        self.dark_btn.setText("☀ 라이트 모드" if on else "🌙 다크 모드")
        self.bom_tab.apply_theme()

    def backup(self):
        default = str(db.data_dir() / "backup")
        os.makedirs(default, exist_ok=True)
        from datetime import datetime
        f, _ = QFileDialog.getSaveFileName(self, "백업 저장", os.path.join(
            default, f"workmanager_{datetime.now():%Y%m%d_%H%M}.db"), "DB (*.db)")
        if f:
            from pathlib import Path
            db.backup(self.conn, Path(f))
            self.statusBar().showMessage(f"백업 완료: {f}", 8000)

    def open_data_dir(self):
        p = str(db.data_dir())
        if sys.platform.startswith("win"):
            os.startfile(p)
        else:
            subprocess.Popen(["xdg-open", p])

    def show_help(self):
        QMessageBox.information(self, "단축키", (
            "BOM 표\n"
            "  한 번 클릭 / F2 / 글자 입력 : 셀 편집 (Enter 확정, Shift+Enter 줄바꿈)\n"
            "  Ctrl+N : 행 추가   Ctrl+Shift+N : 하위 품목 추가\n"
            "  Delete : 삭제   Ctrl+D : 행 복사\n"
            "  Alt+↑/↓ : 위/아래 이동\n"
            "  STEP 칸에서 1~19 선택 : 조립 행 지정 (아래 STEP 없는 행은 하위 부품)\n"
            "  Ctrl+I : 사진 창 (Ctrl+V 로 캡처 붙여넣기)   Ctrl+Shift+I : 도면(DWG/PDF) 창\n"
            "  파일을 IMAGE / DRAWING 칸으로 끌어놓기 가능\n"
            "  마우스 휠 버튼을 누른 채 끌기 : 표 이동\n"
            "  도면 아이콘에 마우스 올리기 : 미리보기   CCY 머리글 클릭 : 환산 통화 선택\n"
            "  Ctrl+E : 엑셀 내보내기\n\n"
            "QTY 에는 =18*16 처럼 수식 입력 가능\n"
            "Weight 가 비어 있으면 Volume × Density ÷ 1000 으로 자동 계산(* 표시)\n"
            "열 머리글 오른쪽 클릭 : 열 숨기기/보이기"))

    def closeEvent(self, e):
        self.settings.setValue("main/geometry", self.saveGeometry())
        self.bom_tab.save_state(self.settings)
        self.conn.close()
        super().closeEvent(e)
