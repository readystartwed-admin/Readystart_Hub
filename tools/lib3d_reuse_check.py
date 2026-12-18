"""임시 CI 확인 (머지 전에 지움): 라이브러리 창을 열고 STEP 3D → 닫기 → 같은 창 다시 열기 → STEP 3D 가 보이는지.
python tools/lib3d_reuse_check.py 폴더 결과.log [noreshow]"""
import base64, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hub.office import init_before_app
init_before_app()
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSettings, Qt, QTimer
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication(sys.argv)
folder, logf = sys.argv[1], sys.argv[2]
from app import theme
from hub import libpanel
if "noreshow" in sys.argv:
    libpanel.Web3D._reshow = lambda self: None
theme.apply(app, True)

def log(*a):
    with open(logf, "a", encoding="utf-8") as f:
        f.write(" ".join(str(x) for x in a) + "\n")
st = QSettings(os.path.join(os.path.dirname(logf), "s.ini"), QSettings.IniFormat)
st.clear()
st.setValue("library/folders", json.dumps([folder], ensure_ascii=False))
from hub import dashboard as D
class Page:
    settings = st
    standalone = False
    def refresh_section(self, _n): pass
w = QWidget()
dlg = D.LibraryDialog(w, 1, Page())
dlg.resize(1300, 800); dlg.move(10, 10)

def shot(tag):
    g = dlg.frameGeometry()
    pm = dlg.screen().grabWindow(0, g.x(), g.y(), g.width(), g.height()).scaledToWidth(800)
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); pm.save(buf, "JPG", 40)
    b = base64.b64encode(bytes(ba)).decode()
    for i in range(0, len(b), 3900):
        log(f"IMGPART {tag} {i // 3900}: {b[i:i + 3900]}")

def pick(name):
    dlg.open_gallery("__all__")
    for r in range(dlg.grid.count()):
        it = dlg.grid.item(r).data(Qt.UserRole)
        if getattr(it, "name", "") == name:
            dlg.grid.setCurrentRow(r); log("picked", name, "web", dlg.panel.web is not None); return
    log("not found", name, dlg.grid.count())

def check(tag, then):
    def got(s):
        web = dlg.panel.web.web if dlg.panel.web else None
        log(tag, "state", s, "stack", dlg.panel.stack.currentIndex(), "webvisible", None if web is None else web.isVisible())
        shot(tag); QTimer.singleShot(300, then)
    if dlg.panel.web is None:
        log(tag, "no web view"); shot(tag); QTimer.singleShot(300, then); return
    dlg.panel.web.ask(got)

def step1(): pick("as1-oc-214.stp"); QTimer.singleShot(20000, lambda: check("first", close))
def close(): dlg.done(0); log("closed"); QTimer.singleShot(2000, again)
def again():
    dlg.reopen(1); dlg.show(); log("reopened")
    QTimer.singleShot(1500, lambda: (pick("io1-cm-214.stp"), QTimer.singleShot(25000, lambda: check("second", lambda: app.exit(0)))))
dlg.show()
QTimer.singleShot(2500, step1)
QTimer.singleShot(120000, lambda: (log("timeout"), app.exit(1)))
app.exec()
