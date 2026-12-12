"""설계사무소: READYSTART 3D 설계사무소 화면(office/readystart-3d-office.html)을 별도 창으로 연다.

- Hub 안에 작은 웹 서버(127.0.0.1 전용)를 띄워 office/ 폴더를 보여 준다.
  (file:// 로 열면 브라우저가 모델 파일(models/*.json) 읽기를 막는다)
- 포트를 고정(47815)해 두어 사무소에서 바꾼 내용(카드, 넣은 GLB 등 브라우저 저장소)이 다음에도 남는다.
- 창은 Windows 에 기본으로 있는 Microsoft Edge 의 앱 모드(주소창 없는 별도 창)로 연다.
  Edge 가 없으면 Chrome, 그것도 없으면 기본 브라우저로 연다.
  (Hub 에 웹 엔진을 넣으면 설치 파일과 실행 속도가 크게 늘어나서 이 방법을 쓴다)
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
