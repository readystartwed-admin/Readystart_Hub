"""VectorFlow 실행: 로딩 화면 → (Readystart Hub 로그인 이어받기 또는 로그인) → 메인 화면.

명령줄:  VectorFlow.exe [--dev]   (--dev: 개발용, 로그인 없이 바로 시작)
"""
import os
import sys

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from vectorflow.version import APP_TITLE, VERSION


class App:
    def __init__(self, qapp: QApplication, dev=False):
        from app import theme
        from app.products import VECTORFLOW
        from app.ui.splash import Splash
        self.qapp, self.dev = qapp, dev
        self.conn = self.main = self.login = self.update = None
        self.accounts = None
        self.resumed, self.resume_note = None, ""
        dark = QSettings("Readystart", "VectorFlow").value("theme", "dark") != "light"
        theme.apply(qapp, dark)
        self.splash = Splash(VERSION, VECTORFLOW)
        self.splash.show()
        qapp.processEvents()
        steps = [("해석 엔진 준비 중…", self._preload)]
        if not dev:
            steps = [("계정 정보 확인 중…", self._accounts)] + steps + [("업데이트 확인 중…", self._check_update)]
        self.splash.run(steps, self._loaded, min_ms=1600)

    def _accounts(self):
        from app import db
        from app.auth import AuthError
        from app.auth_online import make_accounts
        self.conn = db.connect()
        self.accounts = make_accounts(self.conn, "vectorflow")
        try:
            self.accounts.count()
            self.resumed = self.accounts.resume()
        except AuthError as e:
            self.resume_note = str(e)
        except Exception:
            pass

    def _preload(self):
        import numpy  # noqa: F401  (무거운 모듈을 로딩 화면에서 미리 불러온다)
        import scipy.sparse  # noqa: F401
        import vectorflow.ui.main_window  # noqa: F401
        import vectorflow.ui.workspace  # noqa: F401

    def _check_update(self):
        from app import updates
        from app.products import VECTORFLOW
        try:
            rel = updates.latest(VECTORFLOW)
        except Exception:
            return
        if rel and updates.is_newer(rel.version, VERSION):
            self.update = rel

    def _loaded(self, err):
        if err is not None:
            self.splash.close()
            QMessageBox.critical(None, APP_TITLE, f"프로그램을 시작하지 못했습니다.\n\n{err}")
            self.qapp.exit(1)
            return
        if self.dev:
            self._on_login(None)
        else:
            from app.products import VECTORFLOW
            from app.ui.login import LoginWindow
            self.login = LoginWindow(self.accounts, VERSION, VECTORFLOW)
            self.login.logged_in.connect(self._on_login)
            if self.resumed:
                self._on_login(self.resumed)
            else:
                if self.resume_note:
                    self.login.show_msg(self.resume_note)
                self.login.show()
        self.splash.close()

    def _on_login(self, user):
        from vectorflow.ui.main_window import MainWindow
        self.main = MainWindow(user, self.accounts, self.update)
        self.main.logout_requested.connect(self._on_logout)
        self.main.show()
        if self.login:
            self.login.hide()
        if self.update:
            self.main.statusBar().showMessage(
                f"새 버전 v{self.update.version} 이 있어요. Readystart Hub 에서 업데이트하세요.", 20000)

    def _on_logout(self):
        self.accounts.logout()
        self.main.close()
        self.main.deleteLater()
        self.main = None
        self.login.reset("로그아웃되었습니다.")
        self.login.show()

    def close(self):
        if self.conn is not None:
            self.conn.close()


def resource(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def selftest() -> int:
    """설치 파일 점검용: 예제 외팔보를 풀어서 교과서 값과 비교한다. 결과는 TEMP 의 vectorflow_selftest.txt.
    (GitHub Actions 에서 exe 를 만든 뒤 VectorFlow.exe --selftest 로 패키징이 깨지지 않았는지 확인)"""
    import tempfile
    import traceback
    out = os.path.join(tempfile.gettempdir(), "vectorflow_selftest.txt")
    try:
        from vectorflow import geometry as g
        from vectorflow import study as S
        p = g.make_sample("beam", os.path.join(tempfile.gettempdir(), "vf_selftest"))
        geo = g.load_geometry(p)
        x0 = [t for t, f in geo.faces.items() if f.normal and f.normal[0] < -0.99][0]
        x1 = [t for t, f in geo.faces.items() if f.normal and f.normal[0] > 0.99][0]
        st = S.Study("static", p, {str(v): "ss275" for v in geo.volumes}, conditions=[
            {"kind": "fixed", "name": "f", "faces": [x0]},
            {"kind": "force", "name": "F", "faces": [x1], "fx": 0, "fy": 0, "fz": -100}])
        mesh, res, ex = S.run(st, geo)
        tip = float(res["displacement"][mesh.nodes[:, 0] > 99.999][:, 2].mean())
        exact = -100 * 100 ** 3 / (3 * 205000 * 10 * 10 ** 3 / 12)
        ok = abs(tip / exact - 1) < 0.03
        msg = f"{'OK' if ok else 'FAIL'} tip={tip:.5f} exact={exact:.5f} {res['mesh_info']}"
    except Exception:
        ok, msg = False, "ERROR\n" + traceback.format_exc()
    with open(out, "w", encoding="utf-8") as f:
        f.write(msg + "\n")
    print(msg)
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ReadyStart.VectorFlow")
        except Exception:
            pass
    qapp = QApplication(sys.argv)
    qapp.setApplicationName(APP_TITLE)
    qapp.setStyle("Fusion")
    if sys.platform.startswith("win"):
        qapp.setFont(QFont("맑은 고딕", 9))
    qapp.setWindowIcon(QIcon(resource("assets/vectorflow.png")))
    ctl = App(qapp, dev="--dev" in sys.argv)
    code = qapp.exec()
    ctl.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
