import sys

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from app.main_window import MainWindow
from app.version import APP_TITLE


def resource(rel):
    import os
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def main():
    if sys.platform.startswith("win"):
        try:  # 작업 표시줄에 프로그램 아이콘이 보이도록
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ReadyStart.WorkManager")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setStyle("Fusion")
    from PySide6.QtCore import QSettings
    from app import theme
    theme.apply(app, QSettings("WorkManager", "WorkManager").value("main/dark", False) in (True, "true", "1", 1))
    if sys.platform.startswith("win"):
        app.setFont(QFont("맑은 고딕", 9))
    app.setWindowIcon(QIcon(resource("assets/app.ico")))
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
