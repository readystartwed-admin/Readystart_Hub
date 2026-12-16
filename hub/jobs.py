"""앱 설치 / 업데이트 / 제거 작업 (다운로드 → 조용히 설치 → 상태 갱신)."""
from __future__ import annotations

from PySide6.QtCore import QObject, QProcess, Signal

from app import updates
from app.products import Product
from .dashlang import T


class Job(QObject):
    """한 앱의 설치(또는 업데이트) 작업."""
    changed = Signal()            # 진행률/상태가 바뀜
    finished = Signal(bool, str)  # 성공 여부, 메시지

    def __init__(self, product: Product, rel: updates.Release | None = None, uninstall=False, update=False, parent=None):
        super().__init__(parent)
        self.product, self.rel, self.uninstall = product, rel, uninstall
        self.verb = "업데이트" if update else "설치"     # 이미 설치된 앱이면 '업데이트 중'
        self.phase = "wait"       # download / install / remove / done / failed
        self.got = self.total = 0
        self.dl = None
        self.proc = None
        self.log = None

    @property
    def percent(self) -> int | None:
        if self.phase == "download" and self.total:
            return int(self.got * 100 / self.total)
        return None

    @property
    def overall(self) -> float | None:
        """전체 진행률 0~1 (다운로드가 80%, 설치가 나머지). 설치 단계는 None(진행률 모름)."""
        if self.phase == "download" and self.total:
            return self.got / self.total * 0.8
        if self.phase == "wait":
            return 0.0
        return None

    def label(self) -> str:
        """Creative Cloud 처럼: 대기 중… / 설치 중…(78%) / 구성 요소 추가 중"""
        if self.phase == "download":
            p = self.percent
            return T(self.verb + " 중…({p}%)", p=int(p * 0.8)) if p is not None else T(self.verb + " 중…")
        if self.phase == "install":
            return T("{name} 구성 요소 추가 중", name=self.product.name) if self.verb == "설치" else T("{name} 업데이트 적용 중", name=self.product.name)
        if self.phase == "remove":
            return T("제거 중…")
        return T("대기 중…")

    def start(self):
        if self.uninstall:
            cmd = updates.uninstall_cmd(self.product)
            if not cmd:
                self._end(False, T("제거 정보를 찾을 수 없습니다."))
                return
            self.phase = "remove"
            self._run(cmd)
            return
        self.phase = "download"
        self.changed.emit()
        self.dl = updates.Downloader(self.rel, self)
        self.dl.progress.connect(self._on_progress)
        self.dl.done.connect(self._on_downloaded)
        self.dl.failed.connect(lambda m: self._end(False, m or T("취소했습니다.")))
        self.dl.start()

    def cancel(self):
        if self.dl and self.dl.isRunning():
            self.dl.cancel()

    def can_cancel(self) -> bool:
        return self.phase == "download"

    def _on_progress(self, got, total):
        self.got, self.total = got, total
        self.changed.emit()

    def _on_downloaded(self, path):
        self.phase = "install"
        self.changed.emit()
        import os
        self.log = os.path.join(updates.download_dir(), f"setup_{self.product.id}.log")
        try:
            cmd = updates.install_cmd(self.product, path, self.log)   # Windows: Setup.exe / Mac: dmg → .app 복사
        except OSError as e:
            self._end(False, T("설치를 준비하지 못했습니다. ({e})", e=e))
            return
        self._run(cmd)

    def _run(self, cmd):
        self.changed.emit()
        self.proc = QProcess(self)
        from PySide6.QtCore import QProcessEnvironment
        env = QProcessEnvironment()
        for k, v in updates.clean_env().items():
            env.insert(k, v)
        self.proc.setProcessEnvironment(env)
        self.proc.finished.connect(self._on_proc)
        self.proc.errorOccurred.connect(lambda e: e == QProcess.FailedToStart and
                                        self._end(False, T("설치 프로그램을 실행하지 못했습니다.")))
        self.proc.start(cmd[0], cmd[1:])

    def _on_proc(self, code, status):
        if code == 0 and status == QProcess.NormalExit:
            what = "제거" if self.uninstall else self.verb
            self._end(True, T("{name}을(를) " + what + "했습니다.", name=self.product.name))
        else:
            if self.uninstall:
                self._end(False, T("제거에 실패했습니다. (코드 {code})", code=code))
            else:
                self._end(False, updates.setup_error(code, self.log))

    def _end(self, ok, msg):
        if self.phase in ("done", "failed"):
            return
        self.phase = "done" if ok else "failed"
        self.changed.emit()
        self.finished.emit(ok, msg)
