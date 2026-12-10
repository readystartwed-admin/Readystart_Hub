"""새 버전 확인 · 다운로드 · 설치 · 실행 (Nexus 와 Readystart Hub 가 함께 사용).

- 최신 버전: GitHub Release 목록에서 앱의 태그(v… / hub-v…) 중 가장 높은 버전
- 설치 여부/버전: Windows 레지스트리의 Inno Setup 제거 정보(DisplayVersion, InstallLocation)
- 설치: Setup.exe 를 조용히(/VERYSILENT) 실행 → 화면은 Hub/Nexus 가 직접 보여 줌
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

IS_WIN = sys.platform.startswith("win")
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
            raise UpdateError("업데이트 서버 요청이 너무 많습니다. 잠시 후 다시 시도하세요.") from None
        raise UpdateError(f"업데이트 정보를 가져오지 못했습니다. (HTTP {e.code})") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise UpdateError("업데이트 서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요.") from None


_CACHE: dict[str, list] = {}


def releases(refresh=False) -> list:
    """배포 저장소 + 예전 저장소의 Release 를 합쳐서 돌려준다 (한쪽이 안 돼도 다른 쪽으로)."""
    if refresh or "rel" not in _CACHE:
        found, err = [], None
        for repo in [RELEASE_REPO] + FALLBACK_REPOS:
            try:
                found += _get(f"https://api.github.com/repos/{repo}/releases?per_page=40")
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
        asset = next((a for a in r.get("assets", []) if a["name"].startswith(product.asset)
                      and a["name"].lower().endswith(".exe")), None)
        if not asset:
            continue
        rel = Release(product, m.group(1), r["tag_name"], asset["browser_download_url"], asset.get("size", 0),
                      _clean_notes(r.get("body") or ""), (r.get("published_at") or "")[:10])
        if best is None or parse_ver(rel.version) > parse_ver(best.version):
            best = rel
    return best


def _clean_notes(body: str) -> str:
    lines = [l.strip() for l in body.splitlines()]
    return "\n".join(l for l in lines if l and not l.startswith("#"))


# 설치 정보 (Windows 레지스트리) ------------------------------------------------
def _uninstall_key(product: Product) -> str:
    return rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{product.appid}_is1"


def installed(product: Product) -> dict | None:
    """{'version':..., 'dir':..., 'uninstall':...} 또는 None."""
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
    """앱이 지금 실행 중인지 (Windows 작업 관리자 목록에서 확인)."""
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
    detail = ""
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            lines = [l.strip() for l in f if l.strip()]
        for l in reversed(lines):
            low = l.lower()
            if "failed" in low or "error" in low or "aborted" in low:
                detail = l.split(" ", 2)[-1][:160]
                break
    except (OSError, TypeError):
        pass
    return f"{msg} (코드 {code})" + (f"\n{detail}" if detail else "")


def uninstall_cmd(product: Product) -> list[str] | None:
    info = installed(product)
    if not info or not info["uninstall"]:
        return None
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
                raise UpdateError("다운로드가 중간에 끊겼습니다. 다시 시도하세요.")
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
            self.failed.emit(f"다운로드에 실패했습니다. 인터넷 연결을 확인하세요.\n({e})")


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


def mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB"
