"""디자인링크: 기구설계 실사 랩(웹 앱)을 Hub 창 안에서 보여 준다.

- '레디스타트' 화면(hub/office.py)과 같은 방식: Windows 의 WebView2(Edge 웹 엔진)를 Hub 화면 안에 넣는다.
  로그인(claude.ai) 정보는 레디스타트 화면과 같은 WebView2 저장소에 남아서 한 번 로그인하면 다음부터 바로 열린다.
- Mac, 또는 WebView2 를 쓸 수 없으면 None → 예전처럼 기본 브라우저로 연다 (open_external).
- 처음 열 때 한 번만 불러오고, 다른 메뉴에 갔다 와도 그대로 둔다 (작업 중인 내용이 남게).
"""
from __future__ import annotations

import json
import webbrowser
from urllib.parse import urlsplit

from .dashlang import T
from .office import embed_ok, log, log_exc, log_path

URL = "https://claude.ai/artifact/MBq1gASbCCZkKqtEGN8xkb"     # 기구설계 실사 랩

# claude.ai 아티팩트 화면: <body> 바로 아래 <header>(제목 · '채팅하기')와 그 아래 <main>(실사 랩이 든 iframe).
# header 를 숨기고 main 을 맨 위부터 화면 끝까지 늘린다.
APP_LOOK_JS = """(function () {
  if (window.__rsAppLook || location.pathname.indexOf('/artifact/') !== 0) return;
  window.__rsAppLook = true;
  function fix() {
    var h = document.querySelector('body > header'), m = document.querySelector('body > main');
    if (!h || !m) return;
    h.style.setProperty('display', 'none', 'important');
    m.style.setProperty('top', '0', 'important');
    m.style.setProperty('height', '100vh', 'important');
    m.style.setProperty('z-index', '50', 'important');
  }
  fix();
  new MutationObserver(fix).observe(document.body, {childList: true});
  // 새 창 링크: Hub 안의 웹 화면(Qt WebView)은 새 창 요청(target=_blank, window.open)을 모두 막는다.
  // 실사 랩이 window.top.postMessage({rsOpenExternal: 'https://…'}, '*') 를 보내면 여기 모아 두고,
  // Hub 가 주기적으로 가져가 기본 브라우저로 연다 (_poll_open).
  window.__rsOpen = [];
  window.addEventListener('message', function (e) {
    try {
      var d = e.data, u = d && d.rsOpenExternal;
      if (typeof u !== 'string' || !/^https:\\/\\//.test(u)) return;
      if (!/\\.claudeusercontent\\.com$/.test(new URL(e.origin).hostname)) return;
      window.__rsOpen.push(u);
    } catch (err) {}
  });
})();"""

# 위에서 모아 둔 주소를 꺼내 온다 (꺼내면 비움)
TAKE_OPEN_JS = "(function(){var q=window.__rsOpen||[];window.__rsOpen=[];return JSON.stringify(q);})()"


def open_external(*_) -> str:
    """기본 브라우저로 연다. 실패하면 오류 문구."""
    log("designlink: open in browser")
    if not webbrowser.open(URL):
        return T("브라우저를 열 수 없습니다. 주소: ") + URL
    return ""


def make_page(parent=None):
    """Hub 화면 스택에 넣을 디자인링크 화면. 넣을 수 없으면 None (그때는 open_external)."""
    if not embed_ok():
        return None
    from PySide6.QtCore import Qt, QTimer, QUrl
    from PySide6.QtWebView import QWebView, QWebViewLoadingInfo, QWebViewSettings
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedLayout, QVBoxLayout, QWidget

    class _Holder(QWidget):
        """웹 화면 자리 (네이티브 창). 크기가 바뀌면 웹 화면도 맞춘다 (office.py 와 같음)."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAttribute(Qt.WA_NativeWindow, True)
            self.web = None
            v = QVBoxLayout(self)
            self.wait = QLabel(T("디자인링크를 불러오는 중…"), self)
            self.wait.setAlignment(Qt.AlignCenter)
            v.addWidget(self.wait)

        def fit(self):
            if self.web is not None:
                self.web.setGeometry(0, 0, self.width(), self.height())

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self.fit()

    class DesignLinkPage(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("page")
            self.loaded = False
            self.ready = False
            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)
            # 위쪽 얇은 줄: 로그인 화면일 때만 보인다 (claude.ai 의 Google 로그인은 앱 안의 웹 화면을 막는 경우가 있어
            # 빠져나갈 길을 둔다). 실사 랩이 열리면 숨겨서 다른 메뉴처럼 앱 화면만 보이게 한다.
            self.bar = QWidget(self)
            bar = QHBoxLayout(self.bar)
            bar.setContentsMargins(12, 4, 12, 4)
            bar.addWidget(QLabel(T("claude.ai 로그인이 필요합니다. 여기서 로그인이 안 되면 '브라우저로 열기' 를 누르세요."),
                                 self.bar))
            bar.addStretch(1)
            for name, slot in ((T("다시 불러오기"), self.reload), (T("브라우저로 열기"), open_external)):
                b = QPushButton(name, self.bar)
                b.clicked.connect(slot)
                bar.addWidget(b)
            self.bar.hide()
            root.addWidget(self.bar)
            self.lay = QStackedLayout()
            root.addLayout(self.lay, 1)
            self.box = _Holder(self)
            self.lay.addWidget(self.box)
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
            ext = QPushButton(T("브라우저로 열기"), self.err)
            ext.clicked.connect(open_external)
            v.addWidget(ext)
            v.addStretch(2)
            self.lay.addWidget(self.err)
            self.lay.setCurrentWidget(self.box)
            self.web = None
            self._timer = QTimer(self, singleShot=True, interval=30000, timeout=self._timeout)
            # 실사 랩의 새 창 링크(Gmail 등)를 기본 브라우저로 여는 확인 (화면이 보일 때만, APP_LOOK_JS 참고)
            self._open_timer = QTimer(self, interval=600, timeout=self._poll_open)

        def showEvent(self, e):
            super().showEvent(e)
            self._open_timer.start()

        def hideEvent(self, e):
            super().hideEvent(e)
            self._open_timer.stop()

        def _poll_open(self):
            if self.web is None or not self.ready:
                return
            try:
                self.web.runJavaScript(TAKE_OPEN_JS, self._got_open)
            except Exception:
                log_exc("designlink: poll open")
                self._open_timer.stop()

        def _got_open(self, r):
            try:
                urls = json.loads(r) if isinstance(r, str) and r else []
            except ValueError:
                return
            for u in urls[:5]:
                if isinstance(u, str) and urlsplit(u).scheme == "https":
                    log("designlink: open link in browser", urlsplit(u).netloc)
                    webbrowser.open(u)

        def _make_web(self):
            if self.web is not None:
                return
            self.box.winId()
            self.web = QWebView(self.box.windowHandle())
            st = self.web.settings()
            st.setAttribute(QWebViewSettings.WebAttribute.LocalStorageEnabled, True)
            st.setAttribute(QWebViewSettings.WebAttribute.JavaScriptEnabled, True)
            self.web.loadingChanged.connect(self._loading)
            self.box.web = self.web
            self.box.fit()
            self.web.show()
            log("designlink: web view created", self.box.size().toTuple())

        def ensure_loaded(self) -> str:
            """처음 보일 때 한 번 불러온다."""
            if self.loaded:
                return ""
            self.loaded = True
            self.ready = False
            self.lay.setCurrentWidget(self.box)
            try:
                self._make_web()
                self.web.setUrl(QUrl(URL))
            except Exception as e:
                log_exc("designlink: web view failed")
                self._show_err(T("Hub 창 안에 디자인링크를 띄우지 못했습니다.") + f"\n({e})")
                return ""
            log("designlink: load", URL)
            self._timer.start()
            return ""

        def reload(self):
            self.loaded = False
            self.ensure_loaded()

        def _show_web(self):
            if not self.ready:
                self.ready = True
                self._timer.stop()
                self.lay.setCurrentWidget(self.box)
                log("designlink: shown")

        def _loading(self, info):
            st = info.status()
            try:
                u = info.url().toString()
            except Exception:
                u = ""
            log("designlink: loading", st, u.split("?")[0], info.errorString() or "")
            if st == QWebViewLoadingInfo.LoadStatus.Succeeded:
                self._show_web()
                app = "claude.ai/artifact/" in u
                self.bar.setVisible(not app)            # 로그인 화면 등 실사 랩이 아닐 때만 위쪽 줄
                if app:
                    self._app_look()
            elif st == QWebViewLoadingInfo.LoadStatus.Failed and not self.ready:
                self._show_err(T("디자인링크를 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 다시 불러오세요.")
                               + "\n\n" + (info.errorString() or ""))

        def _app_look(self):
            """claude.ai 가 실사 랩 위에 붙이는 흰 줄('Design Link' · '채팅하기')을 숨기고 실사 랩을 화면 가득 채운다.
            claude.ai 화면이 늦게 그려지거나 다시 그려져도 계속 숨게 한다. 못 찾으면 아무것도 하지 않는다."""
            if self.web is None:
                return
            try:
                self.web.runJavaScript(APP_LOOK_JS, lambda r: None)
            except Exception:
                log_exc("designlink: app look")

        def _timeout(self):
            done = {"v": False}

            def got(r):
                done["v"] = True
                if str(r) in ("complete", "interactive"):
                    self._show_web()
                else:
                    self._no_answer()
            try:
                self.web.runJavaScript("document.readyState", got)
            except Exception:
                log_exc("designlink: runJavaScript")
            QTimer.singleShot(4000, lambda: None if done["v"] or self.ready else self._no_answer())

        def _no_answer(self):
            if self.ready:
                return
            self._show_err(T("Hub 창 안의 웹 화면(Microsoft Edge WebView2)이 응답하지 않습니다.\n"
                             "'브라우저로 열기' 를 눌러 주세요. 문제 기록: ") + log_path())

        def _show_err(self, text_: str):
            self._timer.stop()
            log("designlink: error", text_.replace("\n", " "))
            self.msg.setText(text_)
            self.lay.setCurrentWidget(self.err)

    return DesignLinkPage(parent)
