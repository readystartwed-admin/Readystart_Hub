# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정:  pyinstaller --noconfirm VectorFlow.spec
# VTK · Gmsh 가 커서 한 파일(onefile) 대신 폴더(onedir)로 만든다 → 실행할 때마다 압축을 풀지 않아 빨리 뜬다.
# 결과: dist/VectorFlow/VectorFlow.exe (+ 라이브러리 폴더). 설치 프로그램은 이 폴더 전체를 설치한다.
from PyInstaller.utils.hooks import collect_submodules

hidden = ['truststore', 'pyvistaqt', 'qtpy', 'scipy.sparse.linalg', 'scipy.sparse.csgraph', 'pyamg']
hidden += collect_submodules('vtkmodules', filter=lambda n: any(k in n for k in (
    'vtkRenderingOpenGL2', 'vtkRenderingFreeType', 'vtkInteractionStyle', 'vtkRenderingAnnotation',
    'vtkFiltersFlowPaths', 'vtkFiltersModeling', 'vtkFiltersSources', 'vtkFiltersCore', 'vtkFiltersGeneral',
    'vtkFiltersGeometry', 'vtkFiltersExtraction', 'vtkRenderingCore', 'vtkCommon', 'vtkInteractionWidgets',
    'vtkRenderingUI', 'vtkIOImage', 'vtkRenderingContextOpenGL2', 'vtkRenderingVolumeOpenGL2', 'qt')))

a = Analysis(
    ['vectorflow_main.py'],
    pathex=[],
    datas=[('assets/vectorflow.png', 'assets'), ('assets/vectorflow.ico', 'assets'),
           ('assets/art_vectorflow.jpg', 'assets'), ('assets/hub.png', 'assets'), ('assets/app.png', 'assets'),
           ('assets/logo.png', 'assets'), ('assets/fonts', 'assets/fonts'),
           ('vectorflow/data', 'vectorflow/data')],
    hiddenimports=hidden,
    excludes=['tkinter', 'matplotlib', 'IPython', 'jupyter', 'trame', 'pandas', 'PySide6.QtWebEngineCore',
              'PySide6.QtWebEngineWidgets', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.Qt3DCore',
              'PySide6.QtMultimedia', 'PySide6.QtPdf', 'PySide6.QtCharts', 'PySide6.QtDataVisualization',
              'PyQt5', 'PyQt6', 'PySide2', 'openpyxl', 'pypdfium2'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='VectorFlow',
    icon='assets/vectorflow.ico',
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='VectorFlow')
