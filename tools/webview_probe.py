"""CI 전용 실험: Qt WebView(WebView2)를 위젯 화면에 붙이는 방법별로 실제로 보이는지 화면을 찍는다."""
import base64
import os
import sys

os.environ.setdefault("QT_WEBVIEW_PLUGIN", "webview2")
from PySide6.QtWebView import QtWebView, QWebView  # noqa: E402
QtWebView.initialize()
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QStackedWidget, QWidget  # noqa: E402

VARIANT = sys.argv[1]
app = QApplication(sys.argv)
w = QMainWindow()
w.setWindowFlag(Qt.WindowStaysOnTopHint, True)
st = QStackedWidget()
p0 = QLabel(f"PAGE0 {VARIANT}")
p0.setStyleSheet("background:#c00;color:white;font-size:40px")
st.addWidget(p0)
html = f"<body style='background:#0c0;margin:0'><h1 style='font-size:60px'>WEB {VARIANT}</h1></body>"


class Holder(QWidget):
    """V2: 자리만 잡는 위젯 + 그 창 핸들을 부모로 하는 QWebView (크기는 직접 맞춤)."""
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.web = None

    def make(self):
        self.web = QWebView(self.windowHandle())
        self.web.loadHtml(html)
        self.web.setGeometry(0, 0, self.width(), self.height())
        self.web.show()

    def resizeEvent(self, e):
        if self.web:
            self.web.setGeometry(0, 0, self.width(), self.height())


web = None
if VARIANT in ("v1", "v1show", "v3"):
    web = QWebView()
    if VARIANT == "v3":
        web.setFlags(Qt.WindowType.Widget)
    web.loadHtml(html)
    box = QWidget.createWindowContainer(web)
    st.addWidget(box)
elif VARIANT == "v2":
    box = Holder()
    st.addWidget(box)
w.setCentralWidget(st)
w.resize(900, 600)
w.move(30, 30)
w.show()


def switch():
    st.setCurrentIndex(1)
    if VARIANT == "v2":
        box.make()
    if VARIANT == "v1show":
        web.show()


def shot():
    g = w.frameGeometry()
    pm = w.screen().grabWindow(0, g.x(), g.y(), g.width(), g.height()).scaledToWidth(500)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    pm.save(buf, "JPG", 40)
    b = base64.b64encode(bytes(ba)).decode()
    kinds = ["notice", "warning", "error"]
    n = (len(b) + 3899) // 3900
    for i in range(n):
        print(f"::{kinds[i % 3]} title=probe {VARIANT} {i}/{n}::{b[i * 3900:(i + 1) * 3900]}", flush=True)
    app.quit()


QTimer.singleShot(2000, switch)
QTimer.singleShot(12000, shot)
app.exec()
