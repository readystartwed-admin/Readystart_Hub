"""회원 관리 + 'Nexus 최종본 공유' 칸 (Hub 전용, 공용 app/ui/members.py 는 고치지 않고 하위 클래스로 칸을 더한다).

누구에게 내 작업을 보여 줄지는 Hub 에서만 정한다 (Nexus 0.28.6 부터 Nexus 회원 관리 화면은 없음).
- 체크 = 서버 work_shares 표에 (나 → 그 회원, 앱 'nexus') 한 줄 (supabase/work_shares.sql 의 set_work_share).
- 실제 내용(Nexus 에서 '최종본으로 지정' 한 BOM · DFMEA · 치수 성적서 · E-CIMS)은 내 PC 의 Nexus 가 자동으로 올린다
  (켠 뒤 잠시 후 · 5분마다 · 최종본 지정 · 해제 때 · 닫을 때). 받은 회원은 Nexus 에 로그인하면 읽기 전용 창으로 본다.
- 공유 저장 공간(Supabase 무료 1GB)을 얼마나 쓰는지 보여 주고, 80% 를 넘으면 주황색으로 알린다.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTableWidgetItem

from app import theme
from app.products import APPS
from app.ui.members import APP_COL0, MembersTab
from hub.dashlang import T

SHARE_APP = "nexus"
BUCKET = "work-shares"
STORAGE_LIMIT = 1024 * 1024 * 1024      # Supabase 무료 요금제 저장 공간 (프로젝트 전체)
WARN_RATIO = 0.8


class ShareError(Exception):
    pass


def _human(n) -> str:
    n = int(n or 0)
    return f"{n / 1048576:.1f}MB" if n >= 1048576 else f"{max(1, round(n / 1024))}KB"


def _local(ts) -> str:
    try:
        from app.auth_online import _local as loc
        return loc(ts) or "-"
    except Exception:                                   # noqa: BLE001
        return str(ts or "-")[:16].replace("T", " ")


class _Answers:
    """미리 받아 둔 답(또는 오류)을 그대로 돌려주는 대역."""

    def __init__(self, src, names, errors):
        for n in names:
            fn = getattr(src, n, None)
            if fn is None:
                continue
            try:
                v = fn()
            except errors as e:
                v = e
            setattr(self, n, lambda v=v: self._give(v))

    @staticmethod
    def _give(v):
        if isinstance(v, Exception):
            raise v
        return v


class _Snap:
    """회원 관리 화면에 필요한 서버 답을 한 번에 받아 둔 것."""

    def __init__(self, accounts, share):
        from app.auth import AuthError
        self.accounts = _Answers(accounts, ("list", "grants", "app_requests"), AuthError)
        self.share = _Answers(share, ("targets", "last_upload", "usage"), ShareError)


class ShareApi:
    """work_shares · work_snapshots · Storage 를 부르는 얇은 층 (온라인 계정일 때만)."""

    def __init__(self, accounts):
        self.accounts = accounts

    @property
    def sb(self):
        sb = getattr(self.accounts, "sb", None)
        if not (getattr(self.accounts, "online", False) and sb is not None and sb.access_token
                and getattr(self.accounts, "offline_user", None) is None):
            raise ShareError(T("작업 공유는 인터넷에 연결된 온라인 계정에서만 쓸 수 있습니다."))
        return sb

    def _call(self, fn, *a, **k):
        from app.cloud import CloudError
        try:
            return fn(*a, **k)
        except CloudError as e:
            msg = str(e)
            if e.status == 404 or "work_share" in msg or "work_snapshots" in msg:
                raise ShareError(T("서버에 작업 공유 기능이 아직 설정되지 않았습니다.")) from None
            raise ShareError(msg) from None

    def targets(self) -> set:
        sb = self.sb
        rows = self._call(sb.select, "work_shares", f"select=member_id&owner_id=eq.{sb.user_id}&app=eq.{SHARE_APP}")
        return {str(r["member_id"]) for r in rows or []}

    def set_target(self, member_id, on: bool):
        self._call(self.sb.rpc, "set_work_share", p_member=str(member_id), p_app=SHARE_APP, p_on=on)

    def last_upload(self) -> dict | None:
        sb = self.sb
        rows = self._call(sb.select, "work_snapshots",
                          f"select=size,updated_at&owner_id=eq.{sb.user_id}&app=eq.{SHARE_APP}")
        return rows[0] if rows else None

    def usage(self) -> int:
        """Storage 의 내 공유 폴더 파일 합계 (바이트)."""
        sb = self.sb
        from app.cloud import CloudError
        try:
            sb._ensure_fresh()
        except CloudError as e:
            raise ShareError(str(e)) from None
        total, off = 0, 0
        while True:
            body = json.dumps({"prefix": sb.user_id, "limit": 1000, "offset": off}).encode()
            req = urllib.request.Request(f"{sb.url}/storage/v1/object/list/{BUCKET}", data=body, method="POST",
                                         headers={"apikey": sb.key, "Authorization": f"Bearer {sb.access_token}",
                                                  "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20, context=sb.ctx) as r:
                    got = json.loads(r.read() or b"[]")
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                raise ShareError(T("서버에 연결할 수 없습니다.")) from None
            for x in got:
                if isinstance(x, dict):
                    total += int(((x.get("metadata") or {}).get("size")) or 0)
            if len(got) < 1000:
                return total
            off += 1000


class ShareMembersTab(MembersTab):
    """회원 관리 + 'Nexus 최종본 공유' 칸 (체크한 회원만 내 Nexus 최종본 문서를 읽기 전용으로 볼 수 있음)."""

    fetched = Signal(object)

    def __init__(self, accounts, me):
        self._share_ready = False
        self._snap = self._want = None     # 마지막으로 받은 답 · 다 받은 뒤 고를 회원
        self._busy = self._again = False
        self.share = ShareApi(accounts)
        self._targets: set | None = None
        super().__init__(accounts, me)
        self.share_col = self.table.columnCount()
        self.table.setColumnCount(self.share_col + 1)
        head = QTableWidgetItem(T("Nexus 최종본 공유"))
        head.setToolTip(T("체크한 회원은 내가 Nexus 에서 '최종본으로 지정' 한 BOM · DFMEA · 치수 성적서 · E-CIMS 를 "
                          "읽기 전용으로 볼 수 있습니다. 작업 중인 문서는 보이지 않습니다."))
        self.table.setHorizontalHeaderItem(self.share_col, head)
        # 앱 권한 칸 바로 뒤에 보이게 (가입일 · 마지막 로그인 · 메모는 그대로 뒤쪽)
        self.table.horizontalHeader().moveSection(self.share_col, APP_COL0 + len(APPS))
        self.share_info = QLabel()
        self.share_info.setWordWrap(True)
        self.share_info.setTextFormat(Qt.RichText)
        lay = self.layout()
        lay.insertWidget(lay.indexOf(self.summary) + 1, self.share_info)
        self._share_ready = True
        self.fetched.connect(self._on_fetched)
        self.refresh()

    # ------------------------------------------------------------------
    def apply_theme(self):
        self._recolor = True               # 색만 바뀐 것: 서버에 다시 묻지 않고 받아 둔 내용으로 채운다
        try:
            super().apply_theme()
        finally:
            self._recolor = False
        if getattr(self, "_share_ready", False):
            self.share_info.setStyleSheet(f"color:{theme.t('mut')};")

    def refresh(self, select_id=None):
        """서버에서 회원 · 권한 · 공유 정보를 받아 채운다. 온라인 계정이면 뒤에서 받아 화면(Hub 전체)이 멈추지 않게 한다."""
        if not getattr(self, "_share_ready", False):
            return                          # 칸을 다 만든 뒤 한 번에 채운다
        if getattr(self, "_recolor", False) and self._snap is not None:
            self._fill(self._snap, select_id)
            return
        if not getattr(self.accounts, "online", False):
            self._fill(_Snap(self.accounts, self.share), select_id)      # 이 PC 의 데이터 파일: 바로 읽힘
            return
        self._want = select_id or self._want
        if self._busy:
            self._again = True              # 받는 중에 또 바뀌었으면 다 받은 뒤 한 번 더
            return
        self._busy, self._again = True, False
        if self._snap is None:
            self.summary.setText(T("회원 목록을 불러오는 중…"))
        accounts, share = self.accounts, self.share

        def work():
            snap = _Snap(accounts, share)
            try:
                self.fetched.emit(snap)
            except RuntimeError:            # 그 사이 창이 닫힘
                pass
        threading.Thread(target=work, daemon=True).start()

    def _on_fetched(self, snap):
        self._busy = False
        if self._again:
            self.refresh()
            return
        want, self._want = self._want, None
        self._fill(snap, want)

    def _fill(self, snap, select_id=None):
        self._snap = snap
        real = self.accounts, self.share
        self.accounts, self.share = snap.accounts, snap.share      # 채우는 동안만 받아 둔 답을 돌려주는 것으로 바꿔 끼운다
        try:
            super().refresh(select_id)
            self._fill_share()
        finally:
            self.accounts, self.share = real

    def _fill_share(self):
        note = ""
        try:
            self._targets = self.share.targets()
        except ShareError as ex:
            self._targets, note = None, T("작업 공유를 쓸 수 없습니다: {e}", e=ex)
        t = self._targets
        self.table.setColumnHidden(self.share_col, t is None)
        self._filling = True
        for r in range(self.table.rowCount()):
            first = self.table.item(r, 0)
            u = self._users.get(first.data(Qt.UserRole)) if first else None
            if u:
                self.table.setItem(r, self.share_col, self._share_item(u, t or set()))
        self._filling = False
        self._share_text(note)

    def _share_text(self, note=""):
        if note:
            self.share_info.setText(note)
            return
        n = len(self._targets or ())
        try:
            last = self.share.last_upload()
        except ShareError:
            last = None
        try:
            used = self.share.usage()
        except ShareError:
            used = None
        up = (T("마지막으로 올린 내용: {t} ({z})", t=_local(last.get("updated_at")), z=_human(last.get("size")))
              if last else T("아직 올린 내용 없음"))
        if used is None:
            space = ""
        else:
            pct = used * 100 // STORAGE_LIMIT
            warn = used >= STORAGE_LIMIT * WARN_RATIO
            color = "#e8590c" if warn else theme.t("mut")
            space = (f"  ·  <span style='color:{color};{'font-weight:600;' if warn else ''}'>"
                     + T("공유 저장 공간 {u} / 1GB ({p}%)", u=_human(used), p=pct)
                     + ("  " + T("한도에 가깝습니다. Nexus 에서 필요 없는 최종본을 해제하거나 큰 첨부 파일을 줄여 주세요.")
                        if warn else "") + "</span>")
        head = (T("Nexus 최종본을 {n}명에게 공유하고 있습니다.", n=n) if n
                else T("아직 Nexus 최종본을 공유한 회원이 없습니다."))
        self.share_info.setText(
            f"{head}  ·  {up}{space}<br>"
            + T("'Nexus 최종본 공유' 칸을 체크한 회원은 내가 Nexus 에서 '최종본으로 지정' 한 BOM · DFMEA · 치수 성적서 · "
                "E-CIMS 만 읽기 전용으로 봅니다 (작업 중인 문서 · 업체 · 규격 · 단가는 보이지 않음). 내용은 내 PC 의 "
                "Nexus 가 켜져 있을 때 자동으로 올라갑니다."))

    def _share_item(self, u, targets: set):
        it = QTableWidgetItem()
        it.setData(Qt.UserRole, u.id)
        if str(u.id) == str(self.me.id):
            it.setText(T("나"))
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setForeground(QColor(theme.t("sub")))
            return it
        on = str(u.id) in targets
        if u.status != "active" and not on:
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setForeground(QColor(theme.t("sub")))
            it.setText("-")
            it.setToolTip(T("사용 중인 회원에게만 공유할 수 있습니다."))
            return it
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        it.setText(T("공유") if on else "")
        it.setToolTip(T("체크하면 이 회원이 내 Nexus 최종본 문서를 읽기 전용으로 볼 수 있습니다. 해제하면 바로 볼 수 없게 됩니다."))
        return it

    def _on_item_changed(self, it):
        if self._filling or not getattr(self, "_share_ready", False) or it.column() != self.share_col:
            return super()._on_item_changed(it)
        uid = it.data(Qt.UserRole)
        on = it.checkState() == Qt.Checked
        u = self._users.get(uid)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.share.set_target(uid, on)
        except ShareError as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, T("작업 공유"), str(ex))
            self.refresh(uid)
            return
        QApplication.restoreOverrideCursor()
        self.refresh(uid)
        if on:
            QMessageBox.information(
                self, T("작업 공유"),
                T("'{u}' 님이 이제 내 Nexus 최종본 문서를 볼 수 있습니다.\n\n"
                  "내 PC 에서 Nexus 가 켜져 있으면 잠시 후 최종본이 올라가고, 그 회원은 Nexus 에 로그인하면 "
                  "읽기 전용 창으로 봅니다.", u=(u.display if u else "")))
