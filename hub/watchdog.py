"""화면 멈춤 기록: Hub 화면(메인 스레드)이 몇 초 넘게 답하지 않으면 그때 무엇을 하고 있었는지 hub_log.txt 에 남긴다.
'응답 없음' 이 떴을 때 원인을 찾기 위한 것. 화면 스레드가 0.5초마다 '살아 있음' 을 찍고, 작은 감시 스레드가 그것을 본다."""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
import traceback

from PySide6.QtCore import QTimer

LIMIT = 4.0                  # 이 초 넘게 멈추면 기록
_beat = [time.monotonic()]


class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32)] + [
        (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                       "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                       "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]


class _MSX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32)] + [
        (n, ctypes.c_uint64) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                       "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]


def proc_mem_mb() -> int:
    """이 프로그램이 쓰는 메모리(MB). Windows = Private Bytes, 그 밖 = 상주 메모리. 모르면 -1."""
    try:
        if sys.platform.startswith("win"):
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            get = ctypes.WinDLL("psapi").GetProcessMemoryInfo
            get.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_uint32]     # 없으면 64비트 핸들이 잘려 늘 실패했다
            c = _PMC()
            c.cb = ctypes.sizeof(_PMC)
            return int(c.PrivateUsage // 2 ** 20) if get(k32.GetCurrentProcess(), ctypes.byref(c), c.cb) else -1
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 2 ** 20
    except Exception:
        return -1


def sys_mem() -> str:
    """PC 전체 메모리: 남은 메모리와 커밋 사용량 (Windows 만)."""
    try:
        m = _MSX()
        m.dwLength = ctypes.sizeof(_MSX)
        f = ctypes.WinDLL("kernel32").GlobalMemoryStatusEx
        f.argtypes = [ctypes.POINTER(_MSX)]
        if not f(ctypes.byref(m)):
            return "?"
        mb = 2 ** 20
        return (f"avail_mb={m.ullAvailPhys // mb} commit_mb={(m.ullTotalPageFile - m.ullAvailPageFile) // mb}"
                f"/{m.ullTotalPageFile // mb}")
    except Exception:
        return "?"


def start(app):
    main_id = threading.get_ident()
    t = QTimer(app)
    t.setInterval(500)
    t.timeout.connect(lambda: _beat.__setitem__(0, time.monotonic()))
    t.start()
    app._rs_watchdog_timer = t

    def watch():
        from .office import log
        logged = False
        while True:
            time.sleep(1.0)
            stuck = time.monotonic() - _beat[0]
            if stuck > LIMIT and not logged:
                logged = True
                frames = sys._current_frames()
                main = frames.get(main_id)
                stack = "".join(traceback.format_stack(main, limit=25)) if main else "?"
                others = []
                for tid, fr in frames.items():
                    if tid not in (main_id, threading.get_ident()):
                        others.append("".join(traceback.format_stack(fr, limit=6)).replace("\n", " / "))
                log(f"FREEZE main thread stuck {stuck:.1f}s: mem_mb={proc_mem_mb()} {sys_mem()}", stack.replace("\n", " / "))
                for o in others[:6]:
                    log("FREEZE other thread:", o)
            elif stuck <= LIMIT and logged:
                logged = False
                log("FREEZE over")
    threading.Thread(target=watch, name="rs-watchdog", daemon=True).start()
