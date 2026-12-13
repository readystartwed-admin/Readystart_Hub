"""설계사무소: READYSTART 3D 설계사무소 화면(office/readystart-3d-office.html)을 Hub 창 안에서 보여 준다.

- Windows: Qt WebView 의 WebView2 (Windows 에 기본으로 있는 Edge 웹 엔진)를 Hub 화면 안에 넣는다 (make_page).
  웹 엔진을 Hub 에 같이 넣지 않아서 설치 파일 크기 · 시작 속도는 거의 그대로다.
  사무소 저장소(카드 · 넣은 모델 · 명함 사진)는 %LOCALAPPDATA%\\Readystart Hub\\WebView2 에 남는다.
- Mac, 또는 WebView2 를 쓸 수 없으면 예전처럼 별도 창(Edge/Chrome 앱 모드)으로 연다 (open_office).

- Hub 안에 작은 웹 서버(127.0.0.1 전용)를 띄워 office/ 폴더를 보여 준다.
  (file:// 로 열면 브라우저가 모델 파일(models/*.json) 읽기를 막는다)
- 포트를 고정(47815)해 두어 사무소에서 바꾼 내용(카드, 넣은 GLB 등 브라우저 저장소)이 다음에도 남는다.
- 별도 창은 Microsoft Edge 의 앱 모드(주소창 없는 별도 창)로 연다.
  Edge 가 없으면 Chrome, 그것도 없으면 기본 브라우저로 연다.
"""
from __future__ import annotations

import functools
import http.server
import mimetypes
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
import webbrowser

PAGE = "readystart-3d-office.html"
PORT = 47815
PING = "/__readystart_office__"

mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/json", ".json")

_server: http.server.ThreadingHTTPServer | None = None
_port = 0


def office_dir() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "office")


class _Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == PING:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):     # 창 없는 exe 에는 콘솔이 없어서 기록을 남기지 않는다
        pass


def _ours(port: int) -> bool:
    """그 포트에 이미 떠 있는 서버가 (다른 Hub 창의) 설계사무소 서버인지."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{PING}", timeout=1) as r:
            return r.read() == b"ok"
    except Exception:
        return False


def start_server() -> int:
    """서버를 (한 번만) 띄우고 포트를 돌려준다."""
    global _server, _port
    if _port:
        return _port
    handler = functools.partial(_Handler, directory=office_dir())
    for port in (PORT, 0):
        try:
            _server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
            break
        except OSError:
            if port and _ours(port):          # Hub 가 하나 더 실행 중: 그 서버를 같이 쓴다
                _port = port
                return _port
    _server.daemon_threads = True
    threading.Thread(target=_server.serve_forever, name="office-server", daemon=True).start()
    _port = _server.server_address[1]
    return _port


def _find_browser() -> str | None:
    """앱 모드(--app)를 지원하는 브라우저 경로: Edge → Chrome."""
    names = ("msedge", "chrome")
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    if sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge"):
            for base in ("/Applications", os.path.expanduser("~/Applications")):
                p = os.path.join(base, f"{app}.app", "Contents", "MacOS", app)
                if os.path.isfile(p):
                    return p
        return None     # Safari 는 앱 모드가 없어서 기본 브라우저로 연다
    roots = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    rels = (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")
    for rel in rels:
        for root in roots:
            p = os.path.join(root, rel) if root else ""
            if p and os.path.isfile(p):
                return p
    return None


def url() -> str:
    return f"http://127.0.0.1:{start_server()}/{PAGE}"


def open_office() -> str:
    """설계사무소 창을 연다. 실패하면 오류 문구, 성공하면 빈 문자열."""
    if not os.path.isfile(os.path.join(office_dir(), PAGE)):
        return "설계사무소 파일을 찾을 수 없습니다. Readystart Hub 를 다시 설치해 보세요."
    try:
        u = url()
    except OSError as e:
        return f"설계사무소를 열 수 없습니다: {e}"
    exe = _find_browser()
    if exe:
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen([exe, f"--app={u}", "--window-size=1600,940", "--start-maximized"],
                             creationflags=flags, close_fds=True)
            return ""
        except OSError:
            pass
    if not webbrowser.open(u):
        return "브라우저를 열 수 없습니다. 주소: " + u
    return ""


# ---------------------------------------------------------------- Hub 창 안에서 보기 (Windows · WebView2)

def _webview2_runtime() -> bool:
    """WebView2 런타임(Edge 웹 엔진)이 설치돼 있는지. Windows 10/11 에는 보통 기본으로 있다."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
    except ImportError:
        return False
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    keys = [(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}")]
    for root, k in keys:
        try:
            with winreg.OpenKey(root, k) as h:
                v, _ = winreg.QueryValueEx(h, "pv")
                if v and v != "0.0.0.0":
                    return True
        except OSError:
            pass
    return False


def embed_ok() -> bool:
    """Hub 창 안에 넣을 수 있는지 (Windows + WebView2 런타임 + Qt WebView 의 webview2 플러그인)."""
    if os.environ.get("READYSTART_OFFICE_WINDOW") == "1":      # 문제가 있을 때 별도 창으로 되돌리는 스위치
        return False
    if not _webview2_runtime():
        return False
    try:
        from PySide6 import QtWebView  # noqa: F401
        from PySide6.QtCore import QCoreApplication, QLibraryInfo
    except Exception:
        return False
    dirs = [QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), *QCoreApplication.libraryPaths()]
    if getattr(sys, "_MEIPASS", None):
        dirs.append(os.path.join(sys._MEIPASS, "PySide6", "plugins"))
    return any(os.path.isfile(os.path.join(d, "webview", "qtwebview_webview2.dll")) for d in dirs if d)


def init_before_app():
    """QApplication 을 만들기 전에 부른다 (Qt WebView 규칙)."""
    if not sys.platform.startswith("win"):
        return
    os.environ.setdefault("QT_WEBVIEW_PLUGIN", "webview2")
    try:
        from PySide6.QtWebView import QtWebView
        QtWebView.initialize()
    except Exception:
        pass


def make_page(parent=None):
    """Hub 화면 스택에 넣을 설계사무소 화면. 넣을 수 없으면 None (그때는 open_office 로 별도 창)."""
    if not embed_ok():
        return None
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtWebView import QWebView, QWebViewLoadingInfo, QWebViewSettings
    from PySide6.QtWidgets import QLabel, QPushButton, QStackedLayout, QVBoxLayout, QWidget

    class OfficePage(QWidget):
        """처음 열 때 사무소를 불러오고, 다른 메뉴에 갔다 와도 그대로 둔다 (직원들이 계속 움직임)."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("page")
            self.loaded = False
            self.lay = QStackedLayout(self)
            self.web = QWebView()
            st = self.web.settings()
            st.setAttribute(QWebViewSettings.WebAttribute.LocalStorageEnabled, True)
            st.setAttribute(QWebViewSettings.WebAttribute.JavaScriptEnabled, True)
            self.web.loadingChanged.connect(self._loading)
            self.box = QWidget.createWindowContainer(self.web, self)
            self.box.setFocusPolicy(Qt.StrongFocus)
            self.lay.addWidget(self.box)
            # 불러오기 실패 화면
            self.err = QWidget(self)
            v = QVBoxLayout(self.err)
            v.setContentsMargins(48, 24, 48, 24)
            v.addStretch(1)
            self.msg = QLabel("", self.err)
            self.msg.setWordWrap(True)
            v.addWidget(self.msg)
            again = QPushButton("다시 불러오기", self.err)
            again.clicked.connect(self.reload)
            v.addWidget(again)
            ext = QPushButton("별도 창으로 열기", self.err)
            ext.clicked.connect(open_office)
            v.addWidget(ext)
            v.addStretch(2)
            self.lay.addWidget(self.err)

        def ensure_loaded(self) -> str:
            """처음 보일 때 한 번 불러온다. 실패하면 오류 문구."""
            if self.loaded:
                return ""
            if not os.path.isfile(os.path.join(office_dir(), PAGE)):
                return "설계사무소 파일을 찾을 수 없습니다. Readystart Hub 를 다시 설치해 보세요."
            try:
                u = url()
            except OSError as e:
                return f"설계사무소를 열 수 없습니다: {e}"
            self.loaded = True
            self.lay.setCurrentWidget(self.box)
            self.web.setUrl(QUrl(u))
            return ""

        def reload(self):
            self.loaded = False
            err = self.ensure_loaded()
            if err:
                self._show_err(err)

        def _loading(self, info):
            if info.status() == QWebViewLoadingInfo.LoadStatus.Failed:
                self._show_err("설계사무소 화면을 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 다시 불러오세요.\n"
                               "(3D 화면 부품을 인터넷에서 받아 옵니다)\n\n" + (info.errorString() or ""))

        def _show_err(self, text_: str):
            self.msg.setText(text_)
            self.lay.setCurrentWidget(self.err)

    return OfficePage(parent)


def smoke(out_png: str) -> int:
    """CI 확인용 (ReadystartHub.exe --office-smoke 결과.png): 사무소를 Hub 처럼 창 안에 띄우고 20초 뒤
    3D 화면 · 모델 넣기(OBJ/FBX) 부품이 준비됐는지 확인하고 화면을 찍는다. 성공 0, 실패 1."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMainWindow
    app = QApplication.instance()

    def print(*a, **k):                         # 창 없는 exe 라 콘솔 대신 결과.png.log 에도 남긴다
        with open(out_png + ".log", "a", encoding="utf-8") as f:
            f.write(" ".join(str(x) for x in a) + "\n")
    page = make_page()
    if page is None:
        print("office-smoke: 창 안에 넣을 수 없음 (WebView2 또는 플러그인 없음)")
        return 1
    w = QMainWindow()
    w.setWindowTitle("office smoke")
    w.setCentralWidget(page)
    w.resize(1400, 860)
    w.show()
    print("office-smoke: load", page.ensure_loaded() or "ok")
    res = {"code": 1}
    js = ("[typeof THREE, typeof THREE.FBXLoader, typeof THREE.OBJLoader, typeof fflate, "
          "document.querySelectorAll('#roster button').length, !!document.querySelector('canvas')].join(',')")

    def check():
        def got(r):
            print("office-smoke: js", r)
            parts = str(r).split(",")
            ok = len(parts) == 6 and parts[0] == "object" and parts[1] == "function" and parts[2] == "function" \
                and parts[3] == "object" and parts[4].isdigit() and int(parts[4]) > 0 and parts[5] == "true"
            res["code"] = 0 if ok else 1
            w.activateWindow()
            QTimer.singleShot(1500, finish)
        page.web.runJavaScript(js, got)

    def finish():
        try:
            w.screen().grabWindow(0).save(out_png)
        except Exception as e:
            print("office-smoke: screenshot failed", e)
        app.exit(res["code"])

    QTimer.singleShot(20000, check)
    QTimer.singleShot(60000, lambda: (print("office-smoke: timeout"), app.exit(1)))
    return app.exec()


def smoke_hub(out_png: str) -> int:
    """CI 확인용 (ReadystartHub.exe --office-smoke-hub 결과.png): 실제 Hub 창(가짜 로그인)을 띄워
    왼쪽 '설계사무소' 버튼을 눌렀을 때 화면이 사무소로 바뀌는지 확인하고, 화면을 찍어 로그에 남긴다."""
    import base64
    import traceback
    from types import SimpleNamespace
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QTimer
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    logf = out_png + ".log"

    def log(*a):
        with open(logf, "a", encoding="utf-8") as f:
            f.write(" ".join(str(x) for x in a) + "\n")

    def hook(t, v, tb):
        log("EXCEPTION", "".join(traceback.format_exception(t, v, tb)).replace("\n", " / "))
    sys.excepthook = hook

    class Fake:
        def __getattr__(self, name):
            return lambda *a, **k: [] if name.startswith(("list", "users", "pending")) else None
        def can_use(self, *a):
            return True
        def count(self):
            return 1
    user = SimpleNamespace(id="u1", username="smoke", display="Smoke", role="admin", is_admin=True,
                           status="active", email="", phone="", dept="")
    from hub.window import HubWindow, Model
    m = Model()
    m.refresh(online=False)
    try:
        w = HubWindow(user, Fake(), m)
    except Exception:
        log("EXCEPTION window", traceback.format_exc().replace("\n", " / "))
        return 1
    w.resize(1400, 860)
    w.show()
    w.raise_()
    w.activateWindow()
    log("office page:", type(w.office).__name__ if w.office is not None else None)
    res = {"code": 1}

    def shot(tag):
        try:
            pm = w.screen().grabWindow(0).scaledToWidth(900)
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.save(buf, "JPG", 45)
            pm.save(out_png)
            b = base64.b64encode(bytes(ba)).decode()
            log(f"IMG {tag} {len(b)}")
            for i in range(0, len(b), 3900):
                log(f"IMGPART {tag} {i // 3900}: {b[i:i + 3900]}")
        except Exception as e:
            log("screenshot failed", e)

    def click():
        log("click office_btn; checkable", w.office_btn.isCheckable())
        w.office_btn.click()
        QTimer.singleShot(1500, after_click)

    def after_click():
        cur = w.stack.currentWidget()
        log("page:", w.page, "current is office:", cur is w.office, "visible:",
            w.office.isVisible() if w.office is not None else None,
            "box:", w.office.box.geometry().getRect() if w.office is not None else None,
            "web:", (w.office.web.isVisible(), w.office.web.geometry().getRect(), w.office.web.url().toString())
            if w.office is not None else None)
        QTimer.singleShot(20000, check)

    def check():
        if w.office is None:
            finish()
            return
        js = ("[typeof THREE, typeof THREE.FBXLoader, document.querySelectorAll('#roster button').length, "
              "!!document.querySelector('canvas'), innerWidth, innerHeight].join(',')")

        def got(r):
            log("js:", r)
            parts = str(r).split(",")
            res["code"] = 0 if (w.page == "office" and len(parts) == 6 and parts[1] == "function") else 1
            finish()
        w.office.web.runJavaScript(js, got)
        QTimer.singleShot(8000, finish)

    def finish():
        if res.get("done"):
            return
        res["done"] = True
        shot("after")
        app.exit(res["code"])

    QTimer.singleShot(4000, click)
    QTimer.singleShot(90000, lambda: (log("timeout"), app.exit(1)))
    return app.exec()
