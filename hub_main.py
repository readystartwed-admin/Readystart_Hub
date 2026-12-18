"""Readystart Hub 실행: 로딩 화면 → 로그인 → Hub (로그아웃하면 다시 로그인).

명령줄:  ReadystartHub.exe --install nexus   (로그인 후 바로 Nexus 설치/업데이트)
Mac:     open -a "Readystart Hub" --args --install nexus
"""
import sys

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from hub.version import VERSION
from hub.dashlang import T


class HubApp:
    def __init__(self, qapp: QApplication, auto_install=None):
        from app import theme
        from app.products import HUB
        from app.ui.splash import Splash
        from hub.window import Model
        self.qapp, self.auto = qapp, auto_install
        self.win = self.login = None
        self.model = Model()
        dark = QSettings("WorkManager", "NexusHub").value("theme", "light") == "dark"
        theme.apply(qapp, dark)
        self.splash = Splash(VERSION, HUB)
        self.splash.show()
        qapp.processEvents()
        self.splash.run([
            ("로그인 서버 연결 중…", self._accounts),
            ("앱 목록 확인 중…", lambda: self.model.refresh()),
        ], self._loaded, min_ms=1800)

    def _accounts(self):
        from app import cloud_config
        if cloud_config.SUPABASE_URL and cloud_config.SUPABASE_KEY:
            from app.auth_online import OnlineAccounts
            self.accounts = OnlineAccounts(cloud_config.SUPABASE_URL, cloud_config.SUPABASE_KEY, "hub")
        else:                                   # 온라인 설정이 없으면 Nexus 로컬 계정 사용
            from app import db
            from app.auth import Accounts
            self.accounts = Accounts(db.connect())
        self.accounts.count()
        self.resumed = None
        try:                                    # 다른 앱에서 이미 로그인했으면 이어서 사용
            self.resumed = self.accounts.resume()
        except Exception:
            pass

    def _loaded(self, err):
        if err is not None:
            self.splash.close()
            QMessageBox.critical(None, "Readystart Hub", T("Readystart Hub 를 시작하지 못했습니다.") + f"\n\n{err}")
            self.qapp.exit(1)
            return
        from app.products import HUB
        from app.ui.login import LoginWindow
        self.login = LoginWindow(self.accounts, VERSION, HUB)
        self.login.logged_in.connect(self._on_login)
        rel = self.model.hub_update()
        if rel:                                 # 로그인 전에도 바로 업데이트할 수 있게
            from app.ui.updater import UpdateDialog
            self.login.offer_update(T("새 버전 v{v} 으로 업데이트", v=rel.version),
                                    lambda: UpdateDialog(rel, VERSION, self.login).exec())
        if self.resumed:
            self._on_login(self.resumed)
        else:
            self.login.show()
        self.splash.close()

    def _on_login(self, user):
        from hub.window import HubWindow
        self.win = HubWindow(user, self.accounts, self.model, self.auto)
        self.auto = None
        self.win.logout_requested.connect(self._on_logout)
        self.win.show()
        self.login.hide()
        if "--members" in sys.argv and self.win.members is not None:   # Nexus 의 '회원 관리 · 작업 공유 (Hub)'
            sys.argv.remove("--members")
            self.win.go("members")

    def _on_logout(self):
        self.accounts.logout()
        self.login.reset(T("로그아웃되었습니다."))
        self.login.show()
        self.win.deleteLater()
        self.win = None


def resource(rel):
    import os
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def main():
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ReadyStart.ReadystartHub")
        except Exception:
            pass
    if sys.platform == "darwin":
        # Mac 은 글꼴 크기(pt)를 72dpi 로 계산해서 Windows(96dpi) 기준으로 맞춘 화면 글자가 작게 보인다 → 96 으로 맞춤
        import os
        os.environ.setdefault("QT_FONT_DPI", "96")
    auto = None
    if "--install" in sys.argv:
        i = sys.argv.index("--install")
        auto = sys.argv[i + 1] if i + 1 < len(sys.argv) else "nexus"
    from hub.office import init_before_app, log
    from hub.version import VERSION as _V
    log(f"Readystart Hub {_V} start", sys.platform)
    _old_hook = sys.excepthook

    def _hook(t, v, tb):                        # 창 없는 exe: 처리 못한 오류를 문제 기록 파일에 남긴다
        import traceback
        log("ERROR", "".join(traceback.format_exception(t, v, tb)).replace("\n", " / "))
        _old_hook(t, v, tb)
    sys.excepthook = _hook
    init_before_app()                           # 설계사무소 화면(Qt WebView)은 QApplication 보다 먼저 준비
    qapp = QApplication(sys.argv)
    qapp.setApplicationName("Readystart Hub")
    qapp.setStyle("Fusion")
    if sys.platform.startswith("win"):
        qapp.setFont(QFont("맑은 고딕", 9))
    elif sys.platform == "darwin":
        qapp.setFont(QFont("Apple SD Gothic Neo", 9))
    qapp.setWindowIcon(QIcon(resource("assets/hub.png")))
    if "--office-smoke-hub" in sys.argv:        # CI 확인용: 실제 Hub 창에서 설계사무소 버튼 눌러 보기
        from hub.office import smoke_hub
        i = sys.argv.index("--office-smoke-hub")
        sys.exit(smoke_hub(sys.argv[i + 1] if i + 1 < len(sys.argv) else "office_smoke_hub.png"))
    if "--library-smoke" in sys.argv:           # CI 확인용: 라이브러리 미리보기 (DWG · STEP 3D · Windows 썸네일)
        from hub.libpanel import smoke as lib_smoke
        i = sys.argv.index("--library-smoke")
        sys.exit(lib_smoke(sys.argv[i + 1], sys.argv[i + 2] if i + 2 < len(sys.argv) else "library_smoke.png"))
    if "--dwg-hd-smoke" in sys.argv:            # CI 확인용: DWG 고화질 그림 (ODA → ezdxf / AutoCAD) 만들어 보기
        from hub import dwghd
        i = sys.argv.index("--dwg-hd-smoke")
        sys.exit(dwghd.smoke(sys.argv[i + 1], sys.argv[i + 2]))
    if "--office-smoke" in sys.argv:            # CI 확인용: 설계사무소 화면만 띄워 보고 종료
        from hub.office import smoke
        i = sys.argv.index("--office-smoke")
        sys.exit(smoke(sys.argv[i + 1] if i + 1 < len(sys.argv) else "office_smoke.png"))
    try:
        from hub import watchdog
        watchdog.start(qapp)                    # '응답 없음' 일 때 무엇을 하고 있었는지 hub_log.txt 에 남김
    except Exception:
        pass
    ctl = HubApp(qapp, auto)  # noqa: F841
    sys.exit(qapp.exec())


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()            # DWG 고화질 그림을 따로 도는 프로세스에서 만든다 (hub/dwghd.py)
    main()
