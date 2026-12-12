# Mac 버전 (서명 없는 무료 배포)

Apple 개발자 계정(유료) 없이 배포한다. 앱은 PyInstaller 의 ad-hoc 서명만 되어 있고 공증(notarize)은 하지 않는다.

## Readystart Hub

- CI(`.github/workflows/build-setup.yml` 의 `build-mac`)가 `tools/build_mac.sh` 로 `Readystart Hub.app` 을 만들고 dmg 로 묶는다.
- 같은 `hub-v{버전}` Release 에 Windows Setup.exe 와 함께 올라간다 (이 저장소 + Readystart_Releases).
  - `ReadystartHub_Mac_v{버전}.dmg` — Apple 실리콘(M1~)
  - `ReadystartHub_Mac_Intel_v{버전}.dmg` — Intel Mac (이 빌드는 실패해도 배포를 막지 않음)
- 브라우저로 받은 dmg 는 처음 열 때 Gatekeeper 경고가 뜬다 → dmg 안의 `처음 열 때 읽어 주세요.txt` (= `처음_열기.txt`) 참고.
- main 이 아닌 브랜치에서 수동 실행하면 초안 Release `hub-test-mac-{버전}` 에 dmg 와 실행 화면(`mac_smoke.png`)이 올라간다.

## 연동 앱(Nexus, VectorFlow …)을 Hub 에서 설치 · 실행하려면

Hub 는 `app/products.py` 의 각 앱 정보로 Mac 설치 파일을 찾는다. 각 앱 저장소에서 아래 규칙만 지키면 Hub 코드는 고칠 필요가 없다.

| 항목 | 규칙 | 예 (Nexus) |
|---|---|---|
| Release 태그 | Windows 와 같은 태그 | `v0.14.0` |
| Apple 실리콘 dmg | `asset` 의 `_Setup_v` → `_Mac_v` | `Nexus_Mac_v0.14.0.dmg` |
| Intel dmg (선택) | `_Setup_v` → `_Mac_Intel_v` | `Nexus_Mac_Intel_v0.14.0.dmg` |
| dmg 안의 앱 | `{Product.name}.app` (dmg 맨 위) | `Nexus.app` |
| 버전 | Info.plist `CFBundleShortVersionString` = 태그 버전 | `0.14.0` |

- Hub 는 dmg 를 받아 `.app` 을 `/Applications`(쓸 수 없으면 `~/Applications`)로 복사하고 quarantine 표시를 지운다 → Hub 로 설치한 앱은 경고 없이 열린다.
- 실행은 `open "/Applications/Nexus.app"`, 제거는 `.app` 삭제, 실행 중인지는 `pgrep -f "/Nexus.app/Contents/MacOS/"`.
- Mac dmg 가 아직 없는 앱은 Hub 에 "Mac 버전 준비 중" 으로 보인다.
- Apple 실리콘 앱은 서명이 아예 없으면 실행되지 않으므로 `codesign --force --deep --sign - App.app` (ad-hoc) 은 꼭 한다. PyInstaller 는 자동으로 해 준다.
- 로그인 공유: Mac 에서는 세션 파일이 `~/.config/Readystart/session.dat` 이다 (Windows 는 %APPDATA%). 같은 `app/session.py` 를 쓰면 Hub 에서 한 로그인이 이어진다.
