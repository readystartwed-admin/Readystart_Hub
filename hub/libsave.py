"""라이브러리: 고른 파일 내려받기 — 원하는 폴더에 복사하거나 ZIP 하나로 묶어 저장한다.

- 원본 파일은 건드리지 않고 복사만 한다.
- 같은 이름이 이미 있으면 '이름 (2).pdf' 처럼 새 이름으로 저장한다 (덮어쓰지 않음).
- 큰 파일(수십 MB STEP 등)도 4MB 씩 나눠 복사하며 진행 막대를 보여 주고, 중간에 취소할 수 있다.
- 마지막으로 저장한 폴더는 QSettings "library/save_dir" 에 기억한다.
"""
from __future__ import annotations

import os
import shutil
import zipfile

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QProgressDialog

from .dashlang import T
from .foldermap import reveal

KEY_DIR = "library/save_dir"
CHUNK = 4 * 1024 * 1024
# 이미 압축된 형식은 다시 압축하지 않는다 (시간만 걸림)
_PACKED = {".zip", ".7z", ".rar", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".docx", ".xlsx", ".pptx",
           ".3mf", ".gz"}


class Cancelled(Exception):
    pass


def unique_path(folder: str, name: str, taken: set[str] | None = None) -> str:
    """folder/name 이 이미 있으면 'name (2).ext', 'name (3).ext' … 처럼 비어 있는 이름."""
    base, ext = os.path.splitext(name)
    if ext[1:].isdigit() and "." in base:                     # Creo 'x.prt.3' -> 'x (2).prt.3'
        base, e2 = os.path.splitext(base)
        ext = e2 + ext
    taken = taken if taken is not None else set()
    cand, i = name, 2
    while os.path.exists(os.path.join(folder, cand)) or cand.lower() in taken:
        cand = f"{base} ({i}){ext}"
        i += 1
    taken.add(cand.lower())
    return os.path.join(folder, cand)


def unique_names(paths: list[str]) -> list[str]:
    """ZIP 안에 들어갈 이름: 파일 이름이 겹치면 뒤에 (2), (3)…."""
    taken: set[str] = set()
    out = []
    for p in paths:
        name = os.path.basename(p)
        base, ext = os.path.splitext(name)
        cand, i = name, 2
        while cand.lower() in taken:
            cand = f"{base} ({i}){ext}"
            i += 1
        taken.add(cand.lower())
        out.append(cand)
    return out


def _sizes(paths):
    tot = 0
    for p in paths:
        try:
            tot += os.path.getsize(p)
        except OSError:
            pass
    return max(tot, 1)


class _Progress:
    """바이트 단위 진행 막대 (0~1000). 취소를 누르면 Cancelled."""

    def __init__(self, parent, title, total):
        self.total, self.done = total, 0
        self.dlg = QProgressDialog(title, T("취소"), 0, 1000, parent)
        self.dlg.setWindowTitle(T("내려받기"))
        self.dlg.setWindowModality(Qt.WindowModal)
        self.dlg.setMinimumDuration(300)
        self.dlg.setAutoClose(False)
        self.dlg.setAutoReset(False)
        self.dlg.setValue(0)

    def label(self, s):
        self.dlg.setLabelText(s)
        QApplication.processEvents()

    def add(self, n):
        self.done += n
        self.dlg.setValue(min(1000, int(self.done * 1000 / self.total)))
        QApplication.processEvents()
        if self.dlg.wasCanceled():
            raise Cancelled

    def close(self):
        self.dlg.close()


def copy_files(paths: list[str], folder: str, step=None) -> tuple[list[str], list[str]]:
    """paths 를 folder 에 복사. (저장된 경로들, 실패한 원본들). step(n바이트, 이름) 은 진행 알림."""
    os.makedirs(folder, exist_ok=True)
    done, failed, taken = [], [], set()
    for src in paths:
        dst = unique_path(folder, os.path.basename(src), taken)
        try:
            if step:
                step(0, os.path.basename(src))
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                while True:
                    b = fi.read(CHUNK)
                    if not b:
                        break
                    fo.write(b)
                    if step:
                        step(len(b), None)
            shutil.copystat(src, dst)
            done.append(dst)
        except Cancelled:
            try:
                os.remove(dst)                    # 반쯤 복사된 파일은 남기지 않는다
            except OSError:
                pass
            raise
        except OSError:
            failed.append(src)
            try:
                if os.path.exists(dst) and os.path.getsize(dst) == 0:
                    os.remove(dst)
            except OSError:
                pass
    return done, failed


def zip_files(paths: list[str], zpath: str, step=None) -> tuple[int, list[str]]:
    """paths 를 ZIP 하나로. (넣은 개수, 실패한 원본들)."""
    n, failed = 0, []
    tmp = zpath + ".part"
    try:
        with zipfile.ZipFile(tmp, "w", allowZip64=True) as z:
            for src, arc in zip(paths, unique_names(paths)):
                comp = zipfile.ZIP_STORED if os.path.splitext(src)[1].lower() in _PACKED else zipfile.ZIP_DEFLATED
                try:
                    if step:
                        step(0, os.path.basename(src))
                    zi = zipfile.ZipInfo.from_file(src, arc)
                    zi.compress_type = comp
                    with open(src, "rb") as fi, z.open(zi, "w", force_zip64=True) as fo:
                        while True:
                            b = fi.read(CHUNK)
                            if not b:
                                break
                            fo.write(b)
                            if step:
                                step(len(b), None)
                    n += 1
                except OSError:
                    failed.append(src)
        os.replace(tmp, zpath)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return n, failed


def _start_dir(settings, paths):
    d = settings.value(KEY_DIR, "") or ""
    if d and os.path.isdir(d):
        return d
    dl = os.path.join(os.path.expanduser("~"), "Downloads")
    return dl if os.path.isdir(dl) else os.path.dirname(paths[0])


def _report(parent, ok_n, failed, where, reveal_path):
    msg = T("{n}개 파일을 저장했습니다.", n=ok_n) + "\n" + where
    if failed:
        msg += "\n\n" + T("저장하지 못한 파일 {n}개 (열려 있거나 없어진 파일):", n=len(failed)) + "\n" + \
            "\n".join(os.path.basename(p) for p in failed[:8]) + ("\n…" if len(failed) > 8 else "")
    box = QMessageBox(QMessageBox.Warning if failed else QMessageBox.Information, T("내려받기"), msg, parent=parent)
    show = box.addButton(T("폴더에서 보기"), QMessageBox.AcceptRole)
    box.addButton(T("닫기"), QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is show and reveal_path:
        reveal(reveal_path)


def _step_fn(pr):
    def step(n, name):
        if name is not None:
            pr.label(T("저장하는 중: {name}", name=name))
        if n:
            pr.add(n)
    return step


def save_to_folder(parent, settings, paths: list[str]) -> bool:
    """고른 파일들을 사용자가 고른 폴더로 복사."""
    paths = [p for p in paths if p]
    if not paths:
        return False
    folder = QFileDialog.getExistingDirectory(parent, T("내려받을 폴더 고르기 ({n}개)", n=len(paths)),
                                              _start_dir(settings, paths))
    if not folder:
        return False
    folder = os.path.normpath(folder)
    settings.setValue(KEY_DIR, folder)
    pr = _Progress(parent, T("{n}개 파일을 복사하는 중…", n=len(paths)), _sizes(paths))
    try:
        done, failed = copy_files(paths, folder, _step_fn(pr))
    except Cancelled:
        pr.close()
        return False
    pr.close()
    _report(parent, len(done), failed, folder, done[0] if len(done) == 1 else folder)
    return True


def save_zip(parent, settings, paths: list[str]) -> bool:
    """고른 파일들을 ZIP 하나로 묶어 저장."""
    paths = [p for p in paths if p]
    if not paths:
        return False
    name = (os.path.splitext(os.path.basename(paths[0]))[0] if len(paths) == 1 else T("라이브러리_{n}개", n=len(paths)))
    start = os.path.join(_start_dir(settings, paths), name + ".zip")
    zpath, _ = QFileDialog.getSaveFileName(parent, T("ZIP 으로 묶어 저장 ({n}개)", n=len(paths)), start, "ZIP (*.zip)")
    if not zpath:
        return False
    if not zpath.lower().endswith(".zip"):
        zpath += ".zip"
    zpath = os.path.normpath(zpath)
    settings.setValue(KEY_DIR, os.path.dirname(zpath))
    pr = _Progress(parent, T("{n}개 파일을 ZIP 으로 묶는 중…", n=len(paths)), _sizes(paths))
    try:
        n, failed = zip_files(paths, zpath, _step_fn(pr))
    except Cancelled:
        pr.close()
        return False
    except OSError as e:
        pr.close()
        QMessageBox.warning(parent, T("내려받기"), T("ZIP 파일을 만들지 못했습니다.") + f"\n{e}")
        return False
    pr.close()
    _report(parent, n, failed, zpath, zpath)
    return True
