# Readystart_Hub · Nexus · Readystart Hub

- **Nexus** (`main.py`, `app/`): 업무 통합 관리 프로그램 (BOM 등). 버전: `app/version.py`
- **Readystart Hub** (`hub_main.py`, `hub/`): Creative Cloud 데스크탑 같은 런처. Nexus 계정으로 로그인 → 앱 설치·업데이트·실행. 버전: `hub/version.py`
- **VectorFlow** (`vectorflow_main.py`, `vectorflow/`): 초보자용 구조 · 진동 · 열 · 유동 해석 앱. 버전: `vectorflow/version.py`
  - 해석 엔진 `vectorflow/fem/` (numpy · scipy · pyamg, 2차 사면체), 모델 · 메시 `vectorflow/geometry.py` (gmsh: STEP · IGES · STL)
  - 화면 `vectorflow/ui/` (PySide6 + PyVista/VTK), 재질 물성표 `vectorflow/data/materials.json`, 손계산 `vectorflow/checks.py`
  - 추가 패키지 `requirements-vectorflow.txt`, 빌드 `VectorFlow.spec`(폴더 빌드) → `installer/VectorFlow.iss`, 태그 `vf-v*`
  - 개발 실행: `run_vectorflow_dev.bat --dev` (로그인 없이), 검증 테스트: `python -m pytest tests`
  - 그림 · 아이콘: `python tools/make_vectorflow_art.py`
- 앱 목록: `app/products.py` (새 앱을 추가하면 Hub 에 카드가 생김)
- 디자인: Adobe Spectrum 2 규칙 (`app/theme.py`, `app/ui/spectrum.py`, `app/ui/icons.py`), 아트워크는 `tools/make_art.py` 로 생성
- Nexus 메인 화면은 포토샵 구성(메뉴 막대 · 도구 막대 · 옵션 막대 · 문서 탭 · 오른쪽 패널 · 작업 표시줄)
- 글꼴: `assets/fonts` 의 Source Sans 3 (SIL Open Font License, `OFL-SourceSans3.md`)
- `main` 에 push 하면 GitHub Actions 가 `Nexus_Setup_v*.exe`(태그 `v*`) 와 `ReadystartHub_Setup_v*.exe`(태그 `hub-v*`) 를 Release 에 올림.
  설치 파일은 배포 전용 저장소 `Readystart_Releases` 의 Release 에도 올라감 (Secret `RELEASES_TOKEN` 필요). 업데이트 확인은 두 저장소를 함께 읽는다.


현재 버전과 변경 내역은 app/version.py (프로그램의 도움말 > 업데이트 정보) 참고.

Windows 데스크톱 프로그램 (Python + PySide6, PyInstaller 로 exe 생성).

## exe 만들기
1. 이 폴더에서 `build.bat` 더블클릭
   - Python 이 없으면 winget 으로 Python 3.12 를 자동 설치합니다.
   - 자동 설치가 안 되면 https://www.python.org/downloads/windows/ 에서 Python 3.12 설치
     (설치 화면에서 **Add python.exe to PATH** 체크) 후 다시 실행
2. 완료되면 `dist\WorkManager.exe` 가 생깁니다. 이 파일 하나만 원하는 곳에 복사해 쓰면 됩니다.

## 데이터 저장 위치
- 기본: `%LOCALAPPDATA%\WorkManager\workmanager.db` (SQLite 파일 하나)
- exe 옆에 `data` 폴더를 만들어 두면 그 안에 저장 (USB 등 포터블 사용)
- 메뉴 `파일 > 데이터 백업` 으로 백업

## BOM 탭 기능
- 엑셀 가져오기: `PART NAME` 헤더가 있는 BOM 양식 (STEP 열로 조립 단계 인식, 그림 자동 첨부)
- 트리 구조 편집: 행 추가/하위 추가/삭제/복사, 위·아래 이동, 상위·하위 레벨 변경
- 셀 편집: 더블클릭·F2·바로 입력, Enter 확정 / Shift+Enter 줄바꿈
- QTY 수식(`=18*16`) 지원, Total Weight = Weight × QTY, Set = Unit × QTY, 원화 환산(환율 설정)
- Weight 가 비어 있으면 Volume(㎣) × Density(g/㎤) ÷ 1000 으로 자동 계산 (`*` 표시)
- 이미지/도면: 행 선택 후 Ctrl+I, 캡처 후 Ctrl+V 붙여넣기
- 검색, 기구물/회로물 필터, 열 숨기기(머리글 오른쪽 클릭)
- 엑셀 내보내기 (원본과 같은 양식, 그림 포함, 합계 수식)
- BOM 복제 (리비전 관리용)

## 구조
```
main.py                 실행 진입점
app/main_window.py      탭 구성 (새 탭은 여기 추가)
app/db.py               SQLite 스키마/마이그레이션 (모든 탭 공용)
app/bom/store.py        BOM 데이터·계산
app/bom/excel_io.py     엑셀 가져오기/내보내기
app/bom/widget.py       BOM 화면
app/tabs/placeholder.py 아직 만들지 않은 탭
```
DB 에는 다음 탭용 테이블(업체 vendors, 재질 materials, 월별 단가 material_prices)이 미리 만들어져 있습니다.
