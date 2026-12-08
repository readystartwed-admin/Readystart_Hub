# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정:  pyinstaller --noconfirm WorkManager.spec
a = Analysis(
    ['main.py'],
    pathex=[],
    datas=[('assets', 'assets')],
    hiddenimports=['truststore'],
    excludes=['tkinter', 'numpy', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.Qt3DCore', 'PySide6.QtMultimedia',
              'PySide6.QtPdf', 'PySide6.QtCharts', 'PySide6.QtDataVisualization'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='WorkManager',
    icon='assets/app.ico',
    console=False,
    upx=False,
)
