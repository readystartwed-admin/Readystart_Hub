"""설계사무소: READYSTART 사옥 3D 화면(office/hq/index.html)을 Hub 창 안에서 보여 준다.
(예전 3D 설계사무소 office/readystart-3d-office.html 은 화면 오른쪽 위 버튼으로 오간다)

- Windows: Qt WebView 의 WebView2 (Windows 에 기본으로 있는 Edge 웹 엔진)를 Hub 화면 안에 넣는다 (make_page).
  웹 엔진을 Hub 에 같이 넣지 않아서 설치 파일 크기 · 시작 속도는 거의 그대로다.
  사무소 저장소(카드 · 넣은 모델 · 명함 사진)는 %LOCALAPPDATA%\\Readystart Hub\\WebView2 에 남는다.
  v2.6.0: 그 내용은 로그인한 계정에도 저장된다 (office/sync.js ↔ 아래 /__sync/ ↔ hub/usersync.py).
- Mac, 또는 WebView2 를 쓸 수 없으면 예전처럼 별도 창(Edge/Chrome 앱 모드)으로 연다 (open_office).

- Hub 안에 작은 웹 서버(127.0.0.1 전용)를 띄워 office/ 폴더를 보여 준다.
  (file:// 로 열면 브라우저가 모델 파일(models/*.json) 읽기를 막는다)
- 포트를 고정(47815)해 두어 사무소에서 바꾼 내용(카드, 넣은 GLB 등 브라우저 저장소)이 다음에도 남는다.
- 별도 창은 Microsoft Edge 의 앱 모드(주소창 없는 별도 창)로 연다.
  Edge 가 없으면 Chrome, 그것도 없으면 기본 브라우저로 연다.
"""
from __future__ import annotations

import functools
import hmac
import http.server
import json
import mimetypes
import os
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.request
import webbrowser

from .dashlang import T

PAGE = "hq/index.html"          # v2.5.0: READYSTART 사옥 3D (공장 + 사무실 + 외부). 예전 3D 설계사무소는 화면 안 버튼으로 오감
OLD_PAGE = "readystart-3d-office.html"
PORT = 47815
PING = "/__readystart_office__"

mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".js")   # Windows 레지스트리가 .js 를 text/plain 으로 바꿔 두면 3D 보기 worker 가 막힐 수 있음

_server: http.server.ThreadingHTTPServer | None = None
_port = 0
on_cad_thumb = None     # 3D 보기가 카드 그림을 저장하면 불림 (다른 스레드에서, 경로 하나)


def office_dir() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "office")


SYNC_KEY = secrets.token_urlsafe(18)    # 이 Hub 가 연 사무소 페이지만 계정 저장(/__sync/)을 쓸 수 있게
MAX_BODY = 60 * 1024 * 1024


class _Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == PING:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if self.path.startswith("/__sync/"):
            return self._sync("GET")
        if self.path.startswith("/__cad/"):
            return self._cad("GET")
        super().do_GET()

    def do_PUT(self):
        if self.path.startswith("/__cad/"):
            return self._cad("PUT")
        self._sync("PUT")

    # ------------------------------------------------ 라이브러리 3D 미리보기 (office/cadview ↔ hub/cadpreview.py)
    def _cad(self, method: str):
        """GET /__cad/file?p=경로 : STEP · IGES 파일 내용,  PUT /__cad/thumb?p=경로 : 3D 보기가 찍은 카드 그림 저장,
        GET · PUT /__cad/mesh?p=경로 : 한 번 읽은 3D 모양 (다음에는 STEP 을 다시 읽지 않고 바로 연다).
        이 Hub 가 연 페이지만 (X-Readystart = SYNC_KEY), 3D 모델 파일만 읽는다."""
        from urllib.parse import parse_qs, urlsplit

        from hub import cadpreview
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost") or not hmac.compare_digest(
                self.headers.get("X-Readystart", ""), SYNC_KEY):
            return self._send(403, b'{"error":"forbidden"}')
        u = urlsplit(self.path)
        p = (parse_qs(u.query).get("p") or [""])[0]
        if cadpreview.lib_ext(p) not in cadpreview.STEP_EXTS or not os.path.isfile(p):
            return self._json({"error": "not a model file"}, 404)
        try:
            if u.path == "/__cad/file" and method == "GET":
                size = os.path.getsize(p)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with open(p, "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 1024 * 1024)
                return
            if u.path == "/__cad/mesh" and method == "GET":     # 한 번 읽어 맡겨 둔 모양 (없으면 204)
                mp = cadpreview.mesh_file(p)
                if not mp:
                    return self._send(204)
                size = os.path.getsize(mp)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with open(mp, "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 1024 * 1024)
                return
            if u.path == "/__cad/mesh" and method == "PUT":
                n = int(self.headers.get("Content-Length") or 0)
                ok = cadpreview.save_mesh(p, self.rfile, n)
                log("cad: mesh saved" if ok else "cad: mesh not saved", os.path.basename(p),
                    f"{n // 1024}KB read {self.headers.get('X-Read-Ms', '?')}ms")
                return self._json({"ok": ok}, 200 if ok else 413)
            if u.path == "/__cad/thumb" and method == "PUT":
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0 or n > 8 * 1024 * 1024:
                    return self._json({"error": "bad size"}, 413)
                ok = cadpreview.save_snapshot(p, self.rfile.read(n))
                if ok and on_cad_thumb is not None:
                    try:
                        on_cad_thumb(p)
                    except Exception:
                        log_exc("cad thumb callback")
                return self._json({"ok": ok}, 200 if ok else 400)
        except (OSError, ConnectionError) as e:
            log("cad:", method, u.path, e)
            return None
        return self._json({"error": "not found"}, 404)

    def do_DELETE(self):
        self._sync("DELETE")

    # ------------------------------------------------ 계정 저장 (office/sync.js ↔ hub/usersync.py)
    def _send(self, code: int, body: bytes = b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _sync(self, method: str):
        from urllib.parse import parse_qs, urlsplit

        from hub import usersync
        from app.cloud import CloudError
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost") or not hmac.compare_digest(
                self.headers.get("X-Readystart", ""), SYNC_KEY):
            return self._send(403, b'{"error":"forbidden"}')
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        body = b""
        if method == "PUT":
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self._json({"error": "too large"}, 413)
            body = self.rfile.read(n) if n else b""
        b = q.get("b", "")
        if u.path.endswith("/blob") and (not b.startswith("blob:rs-") or len(b) > 300):
            return self._json({"error": "bad key"}, 400)
        try:
            if u.path == "/__sync/state" and method == "GET":
                return self._json(usersync.state())
            if u.path == "/__sync/kv" and method == "PUT":
                j = json.loads(body or b"{}")
                st = {str(k): str(v) for k, v in (j.get("set") or {}).items()}
                dl = [str(k) for k in (j.get("del") or [])]
                if any(not k.startswith("rs-") or len(k) > 200 for k in [*st, *dl]):
                    return self._json({"error": "bad key"}, 400)
                usersync.kv_put(st, dl)
                return self._json({"ok": True})
            if u.path == "/__sync/blob" and method == "GET":
                return self._send(200, usersync.blob_get(b), "application/octet-stream")
            if u.path == "/__sync/blob" and method == "PUT":
                usersync.blob_put(b, q.get("v", "")[:40] or "1", body)
                return self._json({"ok": True})
            if u.path == "/__sync/blob" and method == "DELETE":
                usersync.blob_delete(b)
                return self._json({"ok": True})
        except CloudError as e:
            log("sync:", method, u.path, b, e.status, e)
            return self._json({"error": str(e)}, 503 if e.offline else 502)
        except Exception as e:
            log_exc("sync: " + u.path)
            return self._json({"error": str(e)}, 500)
        return self._json({"error": "not found"}, 404)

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
    port = start_server()
    # 이 Hub 가 띄운 서버일 때만 열쇠를 붙인다 (다른 Hub 창의 서버면 그 Hub 의 로그인이라 계정 저장을 쓰지 않음)
    k = f"?k={SYNC_KEY}" if _server is not None and _server.server_address[1] == port else ""
    return f"http://127.0.0.1:{port}/{PAGE}{k}"


def cad_url(path: str = "", lang: str = "ko", light: bool = False) -> str:
    """라이브러리 3D 미리보기 페이지 주소 (office/cadview). path 를 주면 그 모델을 바로 연다."""
    from urllib.parse import urlencode
    port = start_server()
    q = {"k": SYNC_KEY if _server is not None and _server.server_address[1] == port else "",
         "lang": lang, "theme": "light" if light else "dark"}
    if path:
        q["p"] = path
    return f"http://127.0.0.1:{port}/cadview/index.html?" + urlencode(q)


def open_app_window(u: str, size="1280,860") -> str:
    """주소를 Edge/Chrome 앱 모드 창(주소창 없음)으로 연다. 실패하면 오류 문구."""
    exe = _find_browser()
    if exe:
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen([exe, f"--app={u}", f"--window-size={size}"], creationflags=flags, close_fds=True)
            return ""
        except OSError:
            pass
    if not webbrowser.open(u):
        return "브라우저를 열 수 없습니다. 주소: " + u
    return ""


def open_office(*_) -> str:
    """설계사무소 창을 연다. 실패하면 오류 문구, 성공하면 빈 문자열."""
    log("office: open separate window")
    if not os.path.isfile(os.path.join(office_dir(), PAGE)):
        return T("설계사무소 파일을 찾을 수 없습니다. Readystart Hub 를 다시 설치해 보세요.")
    try:
        u = url()
    except OSError as e:
        return T("설계사무소를 열 수 없습니다: {e}", e=e)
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
        return T("브라우저를 열 수 없습니다. 주소: ") + u
    return ""


# ---------------------------------------------------------------- 문제 기록 (창 없는 exe 라 콘솔이 없음)

def log_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Readystart Hub", "hub_log.txt")


def log(*a):
    """%LOCALAPPDATA%\\Readystart Hub\\hub_log.txt 에 한 줄 남긴다 (1MB 넘으면 새로 시작)."""
    try:
        import time
        p = log_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        mode = "w" if os.path.isfile(p) and os.path.getsize(p) > 1_000_000 else "a"
        with open(p, mode, encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    except Exception:
        pass


def log_exc(where: str):
    import traceback
    log(where, traceback.format_exc().replace("\n", " / "))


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
    ok = _embed_ok()
    log("office: embed", ok)
    return ok


def _embed_ok() -> bool:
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
    from PySide6.QtCore import Qt, QTimer, QUrl
    from PySide6.QtWebView import QWebView, QWebViewLoadingInfo, QWebViewSettings
    from PySide6.QtWidgets import QLabel, QPushButton, QStackedLayout, QVBoxLayout, QWidget

    class _Holder(QWidget):
        """웹 화면 자리 (네이티브 창). 크기가 바뀌면 웹 화면도 맞춘다."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAttribute(Qt.WA_NativeWindow, True)
            self.web = None
            v = QVBoxLayout(self)
            self.wait = QLabel(T("READY START 를 불러오는 중…"), self)
            self.wait.setAlignment(Qt.AlignCenter)
            v.addWidget(self.wait)

        def fit(self):
            if self.web is not None:
                self.web.setGeometry(0, 0, self.width(), self.height())

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self.fit()

    class OfficePage(QWidget):
        """처음 열 때 사무소를 불러오고, 다른 메뉴에 갔다 와도 그대로 둔다 (직원들이 계속 움직임).
        불러오는 동안은 '불러오는 중' 화면, 실패하거나 응답이 없으면 이유와 '별도 창으로 열기' 를 보여 준다
        (빈 화면이나 이전 화면이 그대로 남아 있는 것처럼 보이지 않게)."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("page")
            self.loaded = False
            self.ready = False
            self.lay = QStackedLayout(self)
            # 웹 화면 자리를 맨 먼저 넣어 처음 보이는 화면이 '불러오는 중' 이 되게 한다.
            # (예전에는 실패 화면이 먼저 들어가 있어서, 처음 열 때 문구 없는 '다시 불러오기 · 별도 창으로 열기'
            #  막대 버튼만 잠깐 보였다)
            # QWebView 는 이 자리(네이티브 창)를 부모로 해서 만든다.
            # (createWindowContainer 로 붙이면 Windows 에서 웹 화면이 그려지지 않고 이전 화면이 남는 경우가 있었다, v2.3.0)
            self.box = _Holder(self)
            self.lay.addWidget(self.box)
            # 불러오기 실패 화면
            self.err = QWidget(self)
            v = QVBoxLayout(self.err)
            v.setContentsMargins(48, 24, 48, 24)
            v.addStretch(1)
            self.msg = QLabel("", self.err)
            self.msg.setWordWrap(True)
            self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.addWidget(self.msg)
            again = QPushButton(T("다시 불러오기"), self.err)
            again.clicked.connect(self.reload)
            v.addWidget(again)
            ext = QPushButton(T("별도 창으로 열기"), self.err)
            ext.clicked.connect(open_office)
            v.addWidget(ext)
            v.addStretch(2)
            self.lay.addWidget(self.err)
            self.lay.setCurrentWidget(self.box)
            self.web = None
            self._timer = QTimer(self, singleShot=True, interval=25000, timeout=self._timeout)

        def _make_web(self):
            """웹 화면(WebView2)은 처음 열 때, 자리가 화면에 보인 뒤에 만든다."""
            if self.web is not None:
                return
            self.box.winId()                              # 자리의 네이티브 창을 확실히 만든다
            self.web = QWebView(self.box.windowHandle())
            st = self.web.settings()
            st.setAttribute(QWebViewSettings.WebAttribute.LocalStorageEnabled, True)
            st.setAttribute(QWebViewSettings.WebAttribute.JavaScriptEnabled, True)
            self.web.loadingChanged.connect(self._loading)
            self.box.web = self.web
            self.box.fit()
            self.web.show()
            log("office: web view created", self.box.size().toTuple())

        def ensure_loaded(self) -> str:
            """처음 보일 때 한 번 불러온다. 실패하면 오류 문구."""
            if self.loaded:
                return ""
            if not os.path.isfile(os.path.join(office_dir(), PAGE)):
                return T("설계사무소 파일을 찾을 수 없습니다. Readystart Hub 를 다시 설치해 보세요.")
            try:
                u = url()
            except OSError as e:
                return T("설계사무소를 열 수 없습니다: {e}", e=e)
            self.loaded = True
            self.ready = False
            self.lay.setCurrentWidget(self.box)          # '불러오는 중' 글자는 자리 위에 있다가 웹 화면에 덮인다
            try:
                self._make_web()
                self.web.setUrl(QUrl(u))
            except Exception as e:
                log_exc("office: web view failed")
                self._show_err(T("Hub 창 안에 설계사무소를 띄우지 못했습니다.") + f"\n({e})")
                return ""
            log("office: load", u)
            self._timer.start()
            return ""

        def reload(self):
            self.loaded = False
            err = self.ensure_loaded()
            if err:
                self._show_err(err)

        def _show_web(self):
            if not self.ready:
                self.ready = True
                self._timer.stop()
                self.lay.setCurrentWidget(self.box)
                log("office: shown")

        def _loading(self, info):
            st = info.status()
            log("office: loading", st, info.errorString() or "")
            if st == QWebViewLoadingInfo.LoadStatus.Succeeded:
                self._show_web()
            elif st == QWebViewLoadingInfo.LoadStatus.Failed:
                self._show_err(T("설계사무소 화면을 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 다시 불러오세요.\n"
                               "(3D 화면 부품을 인터넷에서 받아 옵니다)") + "\n\n" + (info.errorString() or ""))

        def _timeout(self):
            # 완료 신호를 못 받았어도 실제로는 열렸을 수 있다 → 페이지에 직접 물어본다
            log("office: timeout, progress", self.web.loadProgress() if self.web else None)
            done = {"v": False}

            def got(r):
                done["v"] = True
                log("office: readyState", r)
                if str(r) in ("complete", "interactive"):
                    self._show_web()
                else:
                    self._no_answer()
            try:
                self.web.runJavaScript("document.readyState", got)
            except Exception:
                log_exc("office: runJavaScript")
            QTimer.singleShot(4000, lambda: None if done["v"] or self.ready else self._no_answer())

        def _no_answer(self):
            if self.ready:
                return
            self._show_err(T("Hub 창 안의 웹 화면(Microsoft Edge WebView2)이 응답하지 않습니다.\n"
                           "'별도 창으로 열기' 를 눌러 주세요. 문제 기록: ") + log_path())

        def _hidden(self, on: bool):
            """다른 메뉴로 가면 3D 화면을 아주 느리게만 그리게 한다 (office/sync.js 의 window.__rsHidden).
            보이지 않는 사옥 3D 가 그래픽카드를 계속 써서 대시보드 애니메이션이 버벅이던 문제."""
            if self.web is None or not self.loaded:
                return
            try:
                self.web.runJavaScript("window.__rsHidden = %s" % ("true" if on else "false"), lambda r: None)
            except Exception:
                log_exc("office: hidden flag")

        def showEvent(self, e):
            super().showEvent(e)
            self._hidden(False)

        def hideEvent(self, e):
            super().hideEvent(e)
            self._hidden(True)

        def _show_err(self, text_: str):
            self._timer.stop()
            log("office: error", text_.replace("\n", " "))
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
          "document.querySelectorAll('#roster button, #chips > *').length, !!document.querySelector('canvas')].join(',')")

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
    from hub.window import ONBOARD_KEY, HubWindow, Model
    from PySide6.QtCore import QSettings
    QSettings("WorkManager", "NexusHub").setValue(ONBOARD_KEY, "1")     # 시작 안내 창이 화면을 가리지 않게
    m = Model()
    m.refresh(online=False)
    try:
        w = HubWindow(user, Fake(), m)
    except Exception:
        log("EXCEPTION window", traceback.format_exc().replace("\n", " / "))
        return 1
    from PySide6.QtCore import Qt
    w.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    w.resize(1400, 860)
    w.move(20, 20)
    w.show()
    w.raise_()
    w.activateWindow()
    log("office page:", type(w.office).__name__ if w.office is not None else None)
    res = {"code": 1}

    def shot(tag):
        try:
            g = w.frameGeometry()
            pm = w.screen().grabWindow(0, g.x(), g.y(), g.width(), g.height()).scaledToWidth(640)
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.save(buf, "JPG", 35)
            pm.save(out_png)
            b = base64.b64encode(bytes(ba)).decode()
            log(f"IMG {tag} {len(b)}")
            for i in range(0, len(b), 3900):
                log(f"IMGPART {tag} {i // 3900}: {b[i:i + 3900]}")
        except Exception as e:
            log("screenshot failed", e)

    def click():
        res["home"] = w.home.isVisible()            # 켜자마자 홈이 보여야 함 (2.9.31 에서 빈 화면이던 문제)
        log("home visible at start:", res["home"])
        log("click office_btn; checkable", w.office_btn.isCheckable())
        w.office_btn.click()
        QTimer.singleShot(1500, after_click)

    def after_click():
        cur = w.stack.currentWidget()
        log("page:", w.page, "current is office:", cur is w.office, "visible:",
            w.office.isVisible() if w.office is not None else None,
            "showing:", type(w.office.lay.currentWidget()).__name__ if w.office is not None else None)
        QTimer.singleShot(20000, check)

    waited = {"s": 20}

    def check():
        if w.office is None:
            finish()
            return
        if not w.office.ready and waited["s"] < 60:   # CI 는 그래픽카드가 없어 3D 화면이 25~30초 걸리기도 한다: 60초까지 기다림
            waited["s"] += 2
            QTimer.singleShot(2000, check)
            return
        log("waited", waited["s"], "s")
        js = ("[typeof THREE, typeof THREE.FBXLoader, document.querySelectorAll('#roster button, #chips > *').length, "
              "!!document.querySelector('canvas'), innerWidth, innerHeight].join(',')")

        def got(r):
            log("js:", r, "| ready:", w.office.ready, "| showing web:", w.office.lay.currentWidget() is w.office.box,
                "| msg:", w.office.msg.text().replace("\n", " "))
            parts = str(r).split(",")
            res["code"] = 0 if (res.get("home") and w.page == "office" and w.office.ready and len(parts) == 6
                                and parts[1] == "function") else 1
            finish()
        w.office.web.runJavaScript(js, got)
        QTimer.singleShot(8000, finish)

    def finish():
        if res.get("done"):
            return
        res["done"] = True
        shot("open")                               # 1) 사무소가 보여야 함
        w.go("home")
        QTimer.singleShot(2500, lambda: (shot("home"), w.office_btn.click(),   # 2) 홈이 보여야 함
                                         QTimer.singleShot(3000, lambda: (shot("back"), app.exit(res["code"])))))

    QTimer.singleShot(4000, click)
    QTimer.singleShot(90000, lambda: (log("timeout"), app.exit(1)))
    return app.exec()
