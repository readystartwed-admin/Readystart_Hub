# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정:  pyinstaller --noconfirm ReadystartHub.spec
a = Analysis(
    ['hub_main.py'],
    pathex=[],
    datas=[('assets/hub.ico', 'assets'), ('assets/hub.png', 'assets'), ('assets/logo.png', 'assets'),
           ('assets/app.png', 'assets'), ('assets/fonts', 'assets/fonts'), ('assets/art_hub.jpg', 'assets'), ('assets/art_nexus.jpg', 'assets'),
           ('assets/art_hub_login.jpg', 'assets'), ('assets/art_hub_hero.jpg', 'assets'), ('assets/art_hub_4.jpg', 'assets'),
           ('assets/art_nexus_login.jpg', 'assets'), ('assets/vectorflow.png', 'assets'), ('assets/art_vectorflow.jpg', 'assets'), ('assets/art_vectorflow_flow.jpg', 'assets'), ('assets/art_vectorflow_banner.jpg', 'assets'), ('assets/art_vf_use_1.jpg', 'assets'), ('assets/art_vf_use_2.jpg', 'assets'), ('assets/art_vf_use_3.jpg', 'assets'), ('assets/art_vf_use_4.jpg', 'assets'), ('assets/art_nexus_hero.jpg', 'assets'), ('assets/art_nexus_update.jpg', 'assets'),
           ('assets/banner_01.jpg', 'assets'), ('assets/banner_04.jpg', 'assets'), ('assets/banner_05.jpg', 'assets'),
           ('assets/banner_06.jpg', 'assets'),
           ('office', 'office')],   # 3D 설계사무소 (hub/office.py)
    hiddenimports=['truststore'],
    excludes=['tkinter', 'numpy', 'openpyxl', 'PIL', 'pypdfium2', 'PySide6.QtWebEngineCore',
              'PySide6.QtWebEngineWidgets', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.Qt3DCore',
              'PySide6.QtMultimedia', 'PySide6.QtPdf', 'PySide6.QtCharts', 'PySide6.QtDataVisualization'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='ReadystartHub',
    icon='assets/hub.ico',
    console=False,
    upx=False,
)
