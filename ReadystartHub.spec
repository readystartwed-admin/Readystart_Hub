from PyInstaller.utils.hooks import collect_submodules
# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정:  pyinstaller --noconfirm ReadystartHub.spec
# Windows → dist/ReadystartHub.exe (한 파일),  Mac → dist/Readystart Hub.app (tools/build_mac.sh 가 dmg 로 묶음)
import os
import sys

# 설계사무소를 Hub 창 안에 보여 주는 Qt WebView 의 WebView2 플러그인 (Windows 전용, hub/office.py)
webview_bins = []
if sys.platform.startswith('win'):
    from PySide6.QtCore import QLibraryInfo
    _wv = os.path.join(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), 'webview', 'qtwebview_webview2.dll')
    if not os.path.isfile(_wv):
        raise SystemExit('qtwebview_webview2.dll 이 없습니다: PySide6-Addons 6.12 이상이 필요합니다')
    webview_bins = [(_wv, 'PySide6/plugins/webview')]

a = Analysis(
    ['hub_main.py'],
    pathex=[],
    binaries=webview_bins,
    datas=[('assets/hub.ico', 'assets'), ('assets/hub.png', 'assets'), ('assets/logo.png', 'assets'),
           ('assets/app.png', 'assets'), ('assets/fonts', 'assets/fonts'), ('assets/art_hub.jpg', 'assets'), ('assets/art_nexus.jpg', 'assets'),
           ('assets/art_hub_login.jpg', 'assets'), ('assets/art_hub_hero.jpg', 'assets'), ('assets/art_hub_4.jpg', 'assets'),
           ('assets/art_nexus_login.jpg', 'assets'), ('assets/vectorflow.png', 'assets'), ('assets/testdesk.png', 'assets'), ('assets/art_testdesk.jpg', 'assets'), ('assets/art_testdesk_anim.webp', 'assets'), ('assets/art_testdesk_anim.jpg', 'assets'), ('assets/vectormesh.png', 'assets'), ('assets/art_vectormesh.jpg', 'assets'), ('assets/art_vectormesh_flow.jpg', 'assets'), ('assets/art_vectormesh_anim.jpg', 'assets'), ('assets/art_nexus_anim.jpg', 'assets'), ('assets/autoexplode.png', 'assets'), ('assets/art_autoexplode.jpg', 'assets'), ('assets/art_autoexplode_anim.webp', 'assets'), ('assets/art_autoexplode_anim.jpg', 'assets'), ('assets/art_vectorflow.jpg', 'assets'), ('assets/art_vectorflow_flow.jpg', 'assets'), ('assets/art_vectorflow_banner.jpg', 'assets'), ('assets/anim_vectorflow.webp', 'assets'), ('assets/anim_vectorflow.jpg', 'assets'), ('assets/art_vf_use_1.jpg', 'assets'), ('assets/art_vf_use_2.jpg', 'assets'), ('assets/art_vf_use_3.jpg', 'assets'), ('assets/art_vf_use_4.jpg', 'assets'), ('assets/art_nexus_hero.jpg', 'assets'), ('assets/art_nexus_update.jpg', 'assets'),
           ('assets/banner_01.jpg', 'assets'), ('assets/banner_04.jpg', 'assets'), ('assets/banner_05.jpg', 'assets'),
           ('assets/banner_06.jpg', 'assets'),
           ('office', 'office')],   # 3D 설계사무소 (hub/office.py)
    hiddenimports=['truststore', 'pypdfium2', 'pypdfium2_raw', 'PySide6.QtSvg', 'xlrd'] +   # pypdfium2: 세컨드 브레인 PDF 미리보기
                   collect_submodules('ezdxf', filter=lambda n: (not n.startswith('ezdxf.addons') or n.startswith('ezdxf.addons.drawing'))
                                      and n.split('.')[-1] not in ('matplotlib', 'pymupdf', 'pyqt', 'qtviewer')) +            # DWG 고화질 미리보기 (hub/dwghd.py, ODA → DXF → ezdxf)
                   (['PySide6.QtWebView'] if sys.platform.startswith('win') else []),
    excludes=([] if sys.platform.startswith('win') else ['PySide6.QtWebView']) + ['tkinter', 'openpyxl', 'PySide6.QtWebEngineCore',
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
