# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정:  pyinstaller --noconfirm ReadystartHub.spec
# Windows → dist/ReadystartHub.exe (한 파일),  Mac → dist/Readystart Hub.app (tools/build_mac.sh 가 dmg 로 묶음)
import sys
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
if sys.platform == 'darwin':
    # Mac: 'Readystart Hub.app' (onedir + BUNDLE). 서명 없이 배포 → PyInstaller 가 ad-hoc 서명만 해 둔다.
    import re
    VERSION = re.search(r'VERSION = "([^"]+)"', open('hub/version.py', encoding='utf-8').read()).group(1)
    exe = EXE(
        pyz, a.scripts, [],
        exclude_binaries=True,
        name='ReadystartHub',
        console=False,
        upx=False,
        target_arch=None,
    )
    coll = COLLECT(exe, a.binaries, a.datas, name='ReadystartHub', upx=False)
    app = BUNDLE(
        coll,
        name='Readystart Hub.app',
        icon='assets/hub.icns',
        bundle_identifier='com.readystart.hub',
        version=VERSION,
        info_plist={
            'CFBundleDisplayName': 'Readystart Hub',
            'CFBundleShortVersionString': VERSION,
            'CFBundleVersion': VERSION,
            'LSMinimumSystemVersion': '12.0',
            'NSHighResolutionCapable': True,
            'NSRequiresAquaSystemAppearance': False,
        },
    )
else:
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, [],
        name='ReadystartHub',
        icon='assets/hub.ico',
        console=False,
        upx=False,
    )
