"""새 버전 확인 · 다운로드 · 설치 · 실행 (Nexus 와 Readystart Hub 가 함께 사용).

- 최신 버전: GitHub Release 목록에서 앱의 태그(v… / hub-v…) 중 가장 높은 버전
- 설치 여부/버전: Windows 레지스트리의 Inno Setup 제거 정보(DisplayVersion, InstallLocation)
- 설치: Setup.exe 를 조용히(/VERYSILENT) 실행 → 화면은 Hub/Nexus 가 직접 보여 줌

Mac (서명 없는 무료 배포):
- 설치 파일: 같은 Release 에 올라간 {앱}_Mac_v{버전}.dmg (Intel Mac 은 {앱}_Mac_Intel_v{버전}.dmg 가 있으면 그것)
  예) ReadystartHub_Mac_v2.2.0.dmg, Nexus_Mac_v0.14.0.dmg, VectorFlow_Mac_v1.0.0.dmg
- dmg 안에는 '{앱 이름}.app' 하나 (예: Nexus.app, VectorFlow.app, Readystart Hub.app)
- 설치 = dmg 를 열어 .app 을 /응용 프로그램(쓸 수 없으면 ~/Applications)에 복사, 버전 = Info.plist 의 CFBundleShortVersionString
- Hub 가 받은 파일에는 '인터넷에서 받음' 표시(quarantine)를 지워서 Gatekeeper 경고 없이 바로 열린다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from .fx import _ssl_context
from .products import FALLBACK_REPOS, RELEASE_REPO, Product
from hub.dashlang import T

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
UA = {"User-Agent": "ReadystartHub", "Accept": "application/vnd.github+json"}


class UpdateError(Exception):
    pass


@dataclass
class Release:
    product: Product
    version: str
    tag: str
    url: str
    size: int
    notes: str
    date: str


def parse_ver(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def is_newer(a: str, b: str | None) -> bool:
    return b is None or parse_ver(a) > parse_ver(b)


def _get(url: str, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise UpdateError(T("업데이트 서버 요청이 너무 많습니다. 잠시 후 다시 시도하세요.")) from None
        raise UpdateError(T("업데이트 정보를 가져오지 못했습니다. (HTTP {code})", code=e.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise UpdateError(T("업데이트 서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요.")) from None


_CACHE: dict[str, list] = {}


def _all_releases(repo: str, pages: int = 5) -> list:
    """저장소의 Release 를 여러 쪽에 걸쳐 모두 읽는다 (쪽당 100개, 최대 500개).

    GitHub 목록은 태그 이름 순서로 오기도 해서, 한 쪽(예전 per_page=40)만 읽으면
    'ae-v…' 처럼 뒤쪽에 오는 앱의 설치 파일을 못 찾고 '서버에 연결할 수 없음' 으로 보였다 (v2.7.2).
    """
    out: list = []
    for page in range(1, pages + 1):
        batch = _get(f"https://api.github.com/repos/{repo}/releases?per_page=100&page={page}")
        out += batch
        if len(batch) < 100:
            break
    return out


def releases(refresh=False) -> list:
    """배포 저장소 + 예전 저장소의 Release 를 합쳐서 돌려준다 (한쪽이 안 돼도 다른 쪽으로)."""
    if refresh or "rel" not in _CACHE:
        found, err = [], None
        for repo in [RELEASE_REPO] + FALLBACK_REPOS:
            try:
                found += _all_releases(repo)
            except UpdateError as ex:
                err = err or ex
        if not found and err:
            raise err
        _CACHE["rel"] = found
    return _CACHE["rel"]


def latest(product: Product, refresh=True) -> Release | None:
    """앱의 최신 Release (없으면 None)."""
    pat = re.compile("^" + re.escape(product.tag) + r"(\d+\.\d+\.\d+)$")
    best = None
    for r in releases(refresh):
        if r.get("draft") or r.get("prerelease"):
            continue
        m = pat.match(r.get("tag_name", ""))
        if not m:
            continue
        asset = _pick_asset(product, r.get("assets", []))
        if not asset:
            continue
        rel = Release(product, m.group(1), r["tag_name"], asset["browser_download_url"], asset.get("size", 0),
                      _clean_notes(r.get("body") or ""), (r.get("published_at") or "")[:10])
        if best is None or parse_ver(rel.version) > parse_ver(best.version):
            best = rel
    return best


def platforms(product: Product, refresh=False) -> list[str]:
    """이 앱이 배포된 운영체제 ['Windows', 'Mac'] (정식 Release 의 설치 파일로 판단, 지금 PC 와 무관).

    Windows = '{앱}_Setup_v….exe', Mac = '{앱}_Mac_v….dmg' 또는 '{앱}_Mac_Intel_v….dmg'
    """
    pat = re.compile("^" + re.escape(product.tag) + r"\d+\.\d+\.\d+$")
    mac_pre = (product.asset.replace("_Setup_v", "_Mac_v"), product.asset.replace("_Setup_v", "_Mac_Intel_v"))
    win = mac = False
    for r in releases(refresh):
        if r.get("draft") or r.get("prerelease") or not pat.match(r.get("tag_name", "")):
            continue
        for a in r.get("assets", []):
            n = a.get("name", "")
            win = win or (n.startswith(product.asset) and n.lower().endswith(".exe"))
            mac = mac or (n.startswith(mac_pre) and n.lower().endswith(".dmg"))
    return [x for x, on in (("Windows", win), ("Mac", mac)) if on]


def mac_assets(product: Product) -> list[str]:
    """Mac 설치 파일 이름 앞부분 (먼저 찾는 순서). Nexus_Setup_v → Nexus_Mac_v / Nexus_Mac_Intel_v"""
    base = product.asset.replace("_Setup_v", "_Mac_v")
    intel = product.asset.replace("_Setup_v", "_Mac_Intel_v")
    import platform
    return [intel, base] if platform.machine() == "x86_64" else [base]


def _pick_asset(product: Product, assets: list) -> dict | None:
    if IS_MAC:
        for pre in mac_assets(product):
            a = next((a for a in assets if a["name"].startswith(pre) and a["name"].lower().endswith(".dmg")), None)
            if a:
                return a
        return None
    return next((a for a in assets if a["name"].startswith(product.asset)
                 and a["name"].lower().endswith(".exe")), None)


def _clean_notes(body: str) -> str:
    lines = [l.strip() for l in body.splitlines()]
    return "\n".join(l for l in lines if l and not l.startswith("#"))


# 설치 정보 (Windows 레지스트리) ------------------------------------------------
def _uninstall_key(product: Product) -> str:
    return rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{product.appid}_is1"


def installed(product: Product) -> dict | None:
    """{'version':..., 'dir':..., 'uninstall':...} 또는 None."""
    if IS_MAC and not os.environ.get("NEXUS_FAKE_INSTALLED"):
        return _mac_installed(product)
    if not IS_WIN:
        return _fake_installed(product)
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, _uninstall_key(product)) as k:
                def val(n):
                    try:
                        return winreg.QueryValueEx(k, n)[0]
                    except OSError:
                        return ""
                d = val("InstallLocation").rstrip("\\/")
                exe = os.path.join(d, product.exe)
                if d and os.path.exists(exe):
                    return {"version": val("DisplayVersion"), "dir": d, "exe": exe,
                            "uninstall": val("QuietUninstallString") or val("UninstallString")}
        except OSError:
            continue
    return None


# Mac (/Applications 의 .app) --------------------------------------------------
def mac_app_name(product: Product) -> str:
    return f"{product.name}.app"


def mac_app_dirs() -> list[str]:
    return ["/Applications", os.path.expanduser("~/Applications")]


def mac_install_dir() -> str:
    """새로 설치할 위치: /Applications 에 쓸 수 있으면(관리자 계정은 보통 가능) 그곳, 아니면 ~/Applications."""
    if os.access("/Applications", os.W_OK):
        return "/Applications"
    d = os.path.expanduser("~/Applications")
    os.makedirs(d, exist_ok=True)
    return d


def _mac_installed(product: Product) -> dict | None:
    import plistlib
    for d in mac_app_dirs():
        app = os.path.join(d, mac_app_name(product))
        try:
            with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
                info = plistlib.load(f)
        except (OSError, ValueError, plistlib.InvalidFileException):
            continue
        ver = str(info.get("CFBundleShortVersionString") or info.get("CFBundleVersion") or "")
        return {"version": ver, "dir": d, "exe": app, "uninstall": app}
    return None


def mac_bundle() -> str | None:
    """지금 실행 중인 앱의 .app 경로 (PyInstaller 로 만든 Mac 앱일 때)."""
    exe = os.path.realpath(sys.executable)
    parts = exe.split(os.sep)
    for i in range(len(parts) - 1, 0, -1):
        if parts[i].endswith(".app"):
            return os.sep.join(parts[:i + 1])
    return None


def mac_install_script(dmg: str, product: Product, dest_dir: str, relaunch_after_pid: int | None = None,
                       app_name: str | None = None) -> str:
    """dmg 를 열어 .app 을 dest_dir 로 복사하는 bash 스크립트.

    - 실행 중이면 먼저 닫는다(relaunch_after_pid 이면 그 프로세스가 끝나기를 기다린 뒤 진행 → 끝나면 다시 연다)
    - 복사한 앱에서 quarantine 표시를 지워 Gatekeeper 경고 없이 열리게 한다
    """
    import shlex
    name = app_name or mac_app_name(product)
    q = shlex.quote
    lines = [
        "set -u",
        f"DMG={q(dmg)}; NAME={q(name)}; DEST={q(dest_dir)}",
        'MNT=$(mktemp -d /tmp/readystart_mnt.XXXXXX)',
        'cleanup() { hdiutil detach "$MNT" -quiet -force >/dev/null 2>&1; rmdir "$MNT" 2>/dev/null; '
        # 다시 열기 모드: 성공하든 실패하든 앱을 다시 연다 (실패하면 예전 버전이 그대로 열림)
        + ('[ -d "$DEST/$NAME" ] && open "$DEST/$NAME"; }' if relaunch_after_pid else '}'),
        "trap cleanup EXIT",
    ]
    if relaunch_after_pid:
        lines.append(f"while kill -0 {int(relaunch_after_pid)} 2>/dev/null; do sleep 0.3; done")
    else:   # 실행 중인 앱 닫기
        lines += ['pkill -f "/$NAME/Contents/MacOS/" 2>/dev/null', "sleep 1",
                  'pkill -9 -f "/$NAME/Contents/MacOS/" 2>/dev/null']
    lines += [
        'hdiutil attach "$DMG" -nobrowse -noautoopen -readonly -mountpoint "$MNT" -quiet '
        '|| { echo "error: 설치 파일(dmg)을 열 수 없습니다"; exit 3; }',
        'SRC="$MNT/$NAME"',
        '[ -d "$SRC" ] || SRC=$(find "$MNT" -maxdepth 1 -name "*.app" | head -n 1)',
        '[ -d "$SRC" ] || { echo "error: 설치 파일 안에 앱이 없습니다"; exit 4; }',
        'mkdir -p "$DEST" || exit 5',
        'TMP="$DEST/.$NAME.new"; rm -rf "$TMP"',
        'ditto "$SRC" "$TMP" || { rm -rf "$TMP"; echo "error: 앱을 복사하지 못했습니다 (쓰기 권한 확인)"; exit 5; }',
        'xattr -dr com.apple.quarantine "$TMP" 2>/dev/null',
        'rm -rf "$DEST/$NAME" && mv "$TMP" "$DEST/$NAME" || { echo "error: 예전 앱을 바꾸지 못했습니다"; exit 5; }',
    ]
    lines.append("exit 0")
    return "\n".join(lines) + "\n"


def install_cmd(product: Product, path: str, log: str) -> list[str]:
    """받은 설치 파일로 설치하는 명령 (Windows: Setup.exe 조용히 / Mac: dmg 에서 .app 복사)."""
    if IS_MAC:
        inst = installed(product)
        dest = inst["dir"] if inst and inst.get("dir") else mac_install_dir()
        script = os.path.join(download_dir(), f"install_{product.id}.sh")
        with open(script, "w", encoding="utf-8") as f:
            f.write(mac_install_script(path, product, dest))
        return ["/bin/bash", "-c", 'bash "$0" > "$1" 2>&1', script, log]
    return [path, *setup_args(log=log)]


def _fake_installed(product: Product):
    """개발용(Windows 아님): NEXUS_FAKE_INSTALLED=nexus:0.9.0 처럼 지정하면 설치된 것으로 표시."""
    for part in os.environ.get("NEXUS_FAKE_INSTALLED", "").split(","):
        if ":" in part:
            pid, ver = part.split(":", 1)
            if pid == product.id:
                return {"version": ver, "dir": "", "exe": "", "uninstall": ""}
    return None


def clean_env() -> dict:
    """다른 프로그램(설치 파일 · 앱)을 실행할 때 쓰는 환경 변수.

    PyInstaller 로 만든 exe 는 자기 임시 폴더(_MEI…) 위치를 환경 변수로 자식에게 물려준다.
    그대로 두면 새로 실행한 앱(특히 업데이트 뒤 다시 열린 같은 앱)이 이미 지워진 예전 임시 폴더를 찾다가
    'Failed to load Python DLL … python312.dll' 오류로 열리지 않는다 → 그 변수들을 지우고 새로 시작하라고 알린다.
    """
    env = {k: v for k, v in os.environ.items()
           if not (k.upper().startswith("_PYI_") or k.upper() in ("_MEIPASS2", "_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def launch(product: Product, args: list[str] | None = None) -> bool:
    info = installed(product)
    if not info or not info["exe"]:
        return False
    if IS_MAC:
        cmd = ["open", info["exe"]] + (["--args", *args] if args else [])
        return subprocess.run(cmd, capture_output=True, timeout=20).returncode == 0
    subprocess.Popen([info["exe"], *(args or [])], cwd=info["dir"], close_fds=True, env=clean_env(),
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    return True


def setup_args(relaunch=False, silent=True, log: str | None = None) -> list[str]:
    a = ["/VERYSILENT" if silent else "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    if relaunch:
        a.append("/RELAUNCH=1")
    if log:
        a.append(f"/LOG={log}")
    return a


def is_running(product: Product) -> bool:
    """앱이 지금 실행 중인지 (Windows 작업 관리자 목록 / Mac pgrep 으로 확인)."""
    if IS_MAC:
        try:
            return subprocess.run(["pgrep", "-f", f"/{mac_app_name(product)}/Contents/MacOS/"],
                                  capture_output=True, timeout=8).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    if not IS_WIN:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {product.exe}", "/NH"], capture_output=True,
                             text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return product.exe.lower() in out.lower()


def setup_error(code: int, log: str | None) -> str:
    """설치 프로그램 종료 코드 + 기록 파일에서 사람이 읽을 수 있는 이유를 만든다."""
    reasons = {
        1: "설치 프로그램을 시작하지 못했습니다.",
        2: "설치를 취소했습니다.",
        3: "설치 준비 중 오류가 났습니다.",
        4: "설치 중 오류가 났습니다.",
        5: "파일을 바꾸지 못해 설치가 중단되었습니다. 앱이 실행 중이면 닫고 다시 시도해 주세요.",
        6: "설치 프로그램이 강제로 종료되었습니다.",
        7: "설치 준비 단계에서 계속할 수 없었습니다.",
    }
    msg = reasons.get(code, "설치에 실패했습니다.")
    if IS_MAC:
        msg = {3: "설치 파일(dmg)을 열 수 없습니다.", 4: "설치 파일 안에 앱이 없습니다.",
               5: "앱을 응용 프로그램 폴더에 복사하지 못했습니다. 앱이 실행 중이면 닫고 다시 시도해 주세요."}.get(code, msg)
    detail = ""
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            lines = [l.strip() for l in f if l.strip()]
        for l in reversed(lines):
            low = l.lower()
            if IS_MAC:
                if low.startswith("error:"):
                    detail = "" if l[6:].strip() in msg else l[6:].strip()[:160]
                    break
                continue
            if "failed" in low or "error" in low or "aborted" in low:
                detail = l.split(" ", 2)[-1][:160]
                break
    except (OSError, TypeError):
        pass
    return T(msg) + T(" (코드 {code})", code=code) + (f"\n{detail}" if detail else "")


def uninstall_cmd(product: Product) -> list[str] | None:
    info = installed(product)
    if not info or not info["uninstall"]:
        return None
    if IS_MAC:   # .app 을 지운다 (사용자 데이터 폴더는 그대로)
        return ["/bin/rm", "-rf", info["exe"]]
    s = info["uninstall"]
    m = re.match(r'^"([^"]+)"\s*(.*)$', s)
    exe, rest = (m.group(1), m.group(2)) if m else (s, "")
    args = [a for a in rest.split() if a]
    for a in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"):
        if a not in [x.upper() for x in args]:
            args.append(a)
    return [exe, *args]


# 다운로드 -------------------------------------------------------------------
def download_dir() -> str:
    d = os.path.join(tempfile.gettempdir(), "NexusHub")
    os.makedirs(d, exist_ok=True)
    return d


class Downloader(QThread):
    progress = Signal(int, int)        # 받은 바이트, 전체 바이트
    done = Signal(str)                 # 저장한 파일 경로
    failed = Signal(str)

    def __init__(self, rel: Release, parent=None):
        super().__init__(parent)
        self.rel = rel
        self._stop = False

    def cancel(self):
        self._stop = True

    def run(self):
        name = self.rel.url.rsplit("/", 1)[-1]
        path = os.path.join(download_dir(), name)
        part = path + ".part"
        try:
            req = urllib.request.Request(self.rel.url, headers={"User-Agent": "ReadystartHub"})
            with urllib.request.urlopen(req, timeout=30, context=_ssl_context()) as r, open(part, "wb") as f:
                total = int(r.headers.get("Content-Length") or self.rel.size or 0)
                got = 0
                while True:
                    if self._stop:
                        raise InterruptedError
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    self.progress.emit(got, total)
            if total and got < total:
                raise UpdateError(T("다운로드가 중간에 끊겼습니다. 다시 시도하세요."))
            os.replace(part, path)
            self.done.emit(path)
        except InterruptedError:
            _rm(part)
            self.failed.emit("")
        except UpdateError as e:
            _rm(part)
            self.failed.emit(str(e))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _rm(part)
            self.failed.emit(T("다운로드에 실패했습니다. 인터넷 연결을 확인하세요.") + f"\n({e})")


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


def mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB"
