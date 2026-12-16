"""업데이트 창 (Creative Cloud 업데이트 구성): 아트워크 머리, 새 버전 내용, 진행 막대."""
from __future__ import annotations

import subprocess

from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout)

from .. import theme, updates
from .spectrum import AppTile, ArtView, ThinBar
from hub.dashlang import T


class UpdateDialog(QDialog):
    def __init__(self, rel: updates.Release, current: str, parent=None):
        super().__init__(parent)
        self.rel = rel
        pr = rel.product
        self.setWindowTitle(T("{name} 업데이트", name=pr.name))
        self.setFixedWidth(560)
        k = theme.tokens
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # Readystart Hub 는 가로 배너 그림(사용자 작품 W_Design_04)을, 다른 앱은 앱 그림을 쓴다
        wide = getattr(pr, "id", "") == "hub"
        hero = ArtView("banner_04.jpg" if wide else (pr.update_art or pr.art), fx=0.5, fy=0.35 if wide else 0.25,
                       shade=170)
        hero.setFixedHeight(round(560 * 350 / 1200) if wide else 150)   # 가로 배너는 그림 전체(로고 포함)가 보이게
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(28, 0, 28, 0)
        hl.setSpacing(16)
        hl.addWidget(AppTile(pr, 56, outline=True))
        t = QLabel("<span style='font-size:17pt;font-weight:bold'>" + T("{name} 업데이트", name=pr.name) + "</span><br>"
                   f"<span style='font-size:10pt'>v{current}  →  <b>v{rel.version}</b></span>")
        t.setStyleSheet("color:white;background:transparent;")
        hl.addWidget(t, 1)
        lay.addWidget(hero)

        body = QVBoxLayout()
        body.setContentsMargins(28, 20, 28, 22)
        body.setSpacing(10)
        self.head = QLabel(T("새 버전을 사용할 수 있습니다"))
        self.head.setFont(theme.brand_font(16))
        body.addWidget(self.head)
        sub = QLabel(T("{d} 출시 · 설치 파일 {mb} · 작업 중인 데이터는 그대로 유지됩니다.", d=rel.date, mb=updates.mb(rel.size)))
        sub.setStyleSheet(f"color:{k['sub']};")
        body.addWidget(sub)
        notes = QTextBrowser()
        items = "".join(f"<li style='margin:3px 0'>{n.lstrip('-• ').strip()}</li>"
                        for n in rel.notes.splitlines() if n.strip()) or "<li>" + T("성능 및 안정성 개선") + "</li>"
        notes.setHtml(f"<ul style='margin-left:-14px;color:{k['mut']}'>{items}</ul>")
        notes.setFixedHeight(150)
        body.addWidget(notes)
        self.bar = ThinBar()
        self.bar.hide()
        body.addWidget(self.bar)
        self.state = QLabel()
        self.state.setStyleSheet(f"color:{k['mut']};")
        self.state.hide()
        body.addWidget(self.state)
        body.addSpacing(6)
        row = QHBoxLayout()
        row.addStretch(1)
        self.later = QPushButton(T("나중에"))
        self.later.clicked.connect(self.reject)
        self.go = QPushButton(T("지금 업데이트"))
        self.go.setProperty("primary", True)
        self.go.clicked.connect(self.start)
        row.addWidget(self.later)
        row.addWidget(self.go)
        body.addLayout(row)
        lay.addLayout(body)
        self.dl = None

    def start(self):
        self.go.setEnabled(False)
        self.later.setText(T("취소"))
        self.head.setText(T("업데이트 다운로드 중"))
        self.bar.show()
        self.bar.setValue(None)
        self.state.show()
        self.state.setText(T("연결하는 중…"))
        self.dl = updates.Downloader(self.rel, self)
        self.dl.progress.connect(self._progress)
        self.dl.done.connect(self._install)
        self.dl.failed.connect(self._failed)
        self.dl.start()

    def _progress(self, got, total):
        if total:
            self.bar.setValue(got / total)
            self.state.setText(f"{int(got * 100 / total)}%   ·   {updates.mb(got)} / {updates.mb(total)}")
        else:
            self.state.setText(updates.mb(got))

    def _failed(self, msg):
        self.go.setEnabled(True)
        self.go.setText(T("다시 시도"))
        self.later.setText(T("닫기"))
        self.bar.hide()
        self.head.setText(T("업데이트하지 못했습니다") if msg else T("업데이트를 취소했습니다"))
        self.state.setText(msg)

    def _install(self, path):
        self.bar.setValue(None)
        self.head.setText(T("설치를 시작합니다"))
        self.state.setText(T("{name}이(가) 잠시 닫혔다가 새 버전으로 다시 열립니다.", name=self.rel.product.name))
        QApplication.processEvents()
        if updates.IS_MAC:
            if not self._mac_install(path):
                return
        else:
            subprocess.Popen([path, *updates.setup_args(relaunch=True, silent=False)], close_fds=True,
                             env=updates.clean_env())
        app = QApplication.instance()
        app.closeAllWindows()
        app.quit()

    def _mac_install(self, path) -> bool:
        """Mac: 이 앱이 닫히면 dmg 의 새 .app 으로 바꾸고 다시 여는 스크립트를 따로 띄운다."""
        import os
        pr = self.rel.product
        bundle = updates.mac_bundle() if pr.id == "hub" else None
        inst = None if bundle else updates.installed(pr)
        dest = os.path.dirname(bundle) if bundle else (inst["dir"] if inst else updates.mac_install_dir())
        if not os.access(dest, os.W_OK):
            self._failed(T("{dest} 폴더에 쓸 수 없습니다. Finder 에서 새 버전 dmg 를 열어 직접 옮겨 주세요.", dest=dest) + f"\n{path}")
            return False
        script = os.path.join(updates.download_dir(), f"update_{pr.id}.sh")
        try:
            with open(script, "w", encoding="utf-8") as f:
                f.write(updates.mac_install_script(path, pr, dest, relaunch_after_pid=os.getpid(),
                                                   app_name=os.path.basename(bundle) if bundle else None))
            log = os.path.join(updates.download_dir(), f"update_{pr.id}.log")
            with open(log, "w") as out:
                subprocess.Popen(["/bin/bash", script], stdout=out, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True, close_fds=True,
                                 env=updates.clean_env())
        except OSError as e:
            self._failed(T("업데이트를 시작하지 못했습니다. ({e})", e=e))
            return False
        return True

    def reject(self):
        if self.dl and self.dl.isRunning():
            self.dl.cancel()
            self.dl.wait(3000)
        super().reject()
