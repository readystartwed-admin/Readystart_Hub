"""Nexus 실행: 로딩 화면 → 로그인 → 메인 화면 (로그아웃하면 다시 로그인)."""
import sys

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app.version import APP_TITLE, VERSION


class App:
    def __init__(self, qapp: QApplication):
        from app import theme
        from app.main_window import read_theme
        from app.ui.splash import Splash
        self.qapp = qapp
        self.conn = None
        self.main = None
        self.login = None
        self.update = None
        theme.apply(qapp, read_theme(QSettings("WorkManager", "WorkManager")))
        self.splash = Splash(VERSION)
        self.splash.show()
        qapp.processEvents()
        self.splash.run([
            ("데이터베이스 연결 중…", self._connect),
            ("계정 정보 확인 중…", self._accounts),
            ("작업 공간 준비 중…", self._preload),
            ("업데이트 확인 중…", self._check_update),
        ], self._loaded, min_ms=2400)

    def _connect(self):
        from app import db
        self.conn = db.connect()

    def _accounts(self):
        from app.auth_online import make_accounts
        self.accounts = make_accounts(self.conn)
        self.accounts.count()          # 온라인이면 서버 연결 확인
        self._resume()

    def _resume(self):
        """Readystart Hub(또는 다른 앱)에서 이미 로그인했으면 그대로 이어서 사용."""
        from app.auth import AuthError
        self.resumed, self.resume_note = None, ""
        try:
            self.resumed = self.accounts.resume()
        except AuthError as e:
            self.resume_note = str(e)
        except Exception:
            pass

    def _preload(self):
        import app.main_window  # noqa: F401  (BOM 화면 모듈 미리 불러오기)

    def _check_update(self):
        from app import updates
        from app.products import NEXUS
        try:
            rel = updates.latest(NEXUS)
        except Exception:          # 인터넷이 안 되면 건너뜀
            return
        if rel and updates.is_newer(rel.version, VERSION):
            self.update = rel

    def _loaded(self, err):
        if err is not None:
            self.splash.close()
            QMessageBox.critical(None, APP_TITLE, f"프로그램을 시작하지 못했습니다.\n\n{err}")
            self.qapp.exit(1)
            return
        from app.ui.login import LoginWindow
        self.login = LoginWindow(self.accounts, VERSION)
        self.login.logged_in.connect(self._on_login)
        if self.resumed:                     # 한 번 로그인: 로그인 화면 없이 바로 시작
            self._on_login(self.resumed)
        else:
            if self.resume_note:
                self.login.show_msg(self.resume_note)
            self.login.show()
        self.splash.close()

    def _on_login(self, user):
        from app.main_window import MainWindow
        self.main = MainWindow(self.conn, user, self.accounts, self.update)
        self.main.logout_requested.connect(self._on_logout)
        self.main.show()
        self.login.hide()
        if self.update and not getattr(self, "_update_shown", False):
            self._update_shown = True
            from PySide6.QtCore import QTimer
            QTimer.singleShot(700, lambda: self.main and self.main.open_update(self.update))

    def _on_logout(self):
        self.accounts.logout()
        self.login.reset("로그아웃되었습니다.")
        self.login.show()
        self.main.deleteLater()
        self.main = None

    def close(self):
        if self.conn is not None:
            self.conn.close()


def resource(rel):
    import os
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def main():
    if sys.platform.startswith("win"):
        try:  # 작업 표시줄에 프로그램 아이콘이 보이도록
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ReadyStart.Nexus")
        except Exception:
            pass
    qapp = QApplication(sys.argv)
    qapp.setApplicationName(APP_TITLE)
    qapp.setStyle("Fusion")
    if sys.platform.startswith("win"):
        qapp.setFont(QFont("맑은 고딕", 9))
    qapp.setWindowIcon(QIcon(resource("assets/app.png")))
    ctl = App(qapp)
    code = qapp.exec()
    ctl.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
