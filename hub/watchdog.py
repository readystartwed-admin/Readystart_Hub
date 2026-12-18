"""화면 멈춤 기록: Hub 화면(메인 스레드)이 몇 초 넘게 답하지 않으면 그때 무엇을 하고 있었는지 hub_log.txt 에 남긴다.
'응답 없음' 이 떴을 때 원인을 찾기 위한 것. 화면 스레드가 0.5초마다 '살아 있음' 을 찍고, 작은 감시 스레드가 그것을 본다."""
from __future__ import annotations

import sys
import threading
import time
import traceback

from PySide6.QtCore import QTimer

LIMIT = 4.0                  # 이 초 넘게 멈추면 기록
_beat = [time.monotonic()]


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
                log(f"FREEZE main thread stuck {stuck:.1f}s:", stack.replace("\n", " / "))
                for o in others[:6]:
                    log("FREEZE other thread:", o)
            elif stuck <= LIMIT and logged:
                logged = False
                log("FREEZE over")
    threading.Thread(target=watch, name="rs-watchdog", daemon=True).start()
