# Readystart Hub

Creative Cloud 데스크탑 같은 런처. Nexus 계정으로 로그인 → 앱 설치·업데이트·실행. Windows 데스크톱 (Python + PySide6, PyInstaller + Inno Setup).

- 진입점 `hub_main.py`, 코드 `hub/`, 버전과 변경 내역 `hub/version.py` (수정할 때마다 VERSION 을 올리고 CHANGELOG 맨 위에 추가)
- **Nexus** (업무 통합 관리 프로그램) 는 별도 저장소 `readystartwed-admin/Nexus` 로 옮겼다.
- **VectorFlow** (해석 앱) 는 별도 저장소 `readystartwed-admin/VectorFlow` 에서 관리한다. 이 저장소에는 Hub 앱 목록 등록(`app/products.py` 의 `VECTORFLOW`)과 카드 그림(`assets/vectorflow.png`, `assets/art_vectorflow.jpg`)만 있다. VectorFlow 는 이 저장소를 서브모듈로 불러 `app/` 공용 코드를 쓰므로, 공용 코드를 바꾸면 VectorFlow 도 확인할 것.
- **VectorMesh** (힘의 벡터 해석 앱) 는 별도 저장소 `readystartwed-admin/VectorMesh` 에서 관리한다. 이 저장소에는 Hub 앱 목록 등록(`app/products.py` 의 `VECTORMESH`, `hub/catalog.py` 소개)과 카드 그림(`assets/vectormesh.png`, `assets/art_vectormesh*.jpg`)만 있다. VectorMesh 도 이 저장소를 서브모듈로 쓴다.
- **AutoExplode** (어셈블리 자동 분해도 앱) 는 별도 저장소 `readystartwed-admin/AutoExplode` 에서 관리한다. 이 저장소에는 Hub 앱 목록 등록(`app/products.py` 의 `AUTOEXPLODE`, `hub/catalog.py` 소개)과 카드 그림(`assets/autoexplode.png`, `assets/art_autoexplode.jpg`)만 있다. AutoExplode 도 이 저장소를 서브모듈로 쓴다.
- `app/` 에 남은 파일은 Hub 가 쓰는 Nexus 와의 공용 코드다 (로그인·회원 `auth*.py`·`cloud*.py`·`session.py`, 앱 목록 `products.py`, 업데이트 `updates.py`, 디자인 `theme.py`·`ui/`, 로컬 계정용 `db.py`). Nexus 저장소에도 같은 파일이 있으니 바꾸면 양쪽을 맞출 것.
- **설계사무소**: 왼쪽 메뉴의 빨간 'READY START' → `office/hq/index.html`(READYSTART 사옥 3D) 을 별도 창으로 연다 (`hub/office.py`: 127.0.0.1:47815 작은 서버 + Edge 앱 모드). 사무소 화면을 바꾸면 `office/` 폴더 파일을 교체. 내장 GLB 는 `office/models/<id>.json` (base64)
- **대시보드**: 왼쪽 메뉴 '앱' 아래. `hub/dashboard.py` 맨 위 표(`LAYOUT`·`SCHEDULE`·`LIBRARY`·`TAGS`·`ACCENT`)로 구성 편집. 가운데 '세컨드 브레인'은 `hub/foldermap.py`(화면) · `hub/folderscan.py`(폴더 읽기 · 배치 · 길잡이 문서), 그 '열기' 단추가 여는 데이터베이스(필터 · 뷰 저장 · 진행 요약)는 `hub/braindb.py`, 그 갤러리 · 보드 · 구체 보기는 `hub/braincards.py`, 등록 폴더는 QSettings `dashboard/folder_roots`. 액션 양식 `hub/forms.py`(.xlsx 를 직접 만듦, openpyxl 불필요), E-Mail `hub/mailbox.py`(IMAP, 비밀번호는 Windows DPAPI), 루틴은 `~/.claude/scheduled-tasks/*/SKILL.md` 를 읽음. 한국어 / English: `hub/dashlang.py` 의 `T()` 와 `EN` 표 (QSettings `dashboard/lang`). 구글 캘린더: `hub/gcal.py` (iCal 비공개 주소, QSettings `gcal/urls` 암호화)
- 앱 목록: `app/products.py` (새 앱을 추가하면 Hub 에 카드가 생김)
- 디자인: Adobe Spectrum 2 규칙 (`app/theme.py`, `app/ui/spectrum.py`, `app/ui/icons.py`), 아트워크는 `tools/make_art.py` 로 생성
- 글꼴: `assets/fonts` 의 Source Sans 3 (SIL Open Font License, `OFL-SourceSans3.md`)
- `main` 에 push 하면 GitHub Actions 가 `ReadystartHub_Setup_v*.exe`(태그 `hub-v*`) 를 이 저장소와 배포 전용 저장소 `Readystart_Releases` 의 Release 에 올림 (Secret `RELEASES_TOKEN` 필요). 업데이트 확인은 두 저장소를 함께 읽는다.

## exe 만들기
이 폴더에서 `build.bat` 더블클릭 → `dist\ReadystartHub_Setup_v*.exe`
(Python 3.12, Inno Setup 이 없으면 winget 으로 자동 설치)
