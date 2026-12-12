#!/bin/bash
# Mac 용 Readystart Hub 빌드: PyInstaller → 'Readystart Hub.app' → dmg
#   bash tools/build_mac.sh <dmg 이름 앞부분>      예) ReadystartHub_Mac_v  /  ReadystartHub_Mac_Intel_v
# 결과: dist/<앞부분><버전>.dmg  (서명 없음, 무료 배포. 처음 열 때 Gatekeeper 안내는 installer/mac/처음_열기.txt)
set -euo pipefail
cd "$(dirname "$0")/.."
PREFIX="${1:-ReadystartHub_Mac_v}"
VER=$(python -c "from hub.version import VERSION; print(VERSION)")

[ -f assets/hub.icns ] || python tools/make_icns.py
python -m PyInstaller --noconfirm --clean ReadystartHub.spec

APP="dist/Readystart Hub.app"
[ -d "$APP" ] || { echo "::error title=mac::'$APP' 가 만들어지지 않았습니다"; exit 1; }
# 서명 없이 배포: PyInstaller 의 ad-hoc 서명을 앱 전체에 다시 한 번 (Apple 실리콘은 서명이 없으면 실행 안 됨)
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP" && echo "ad-hoc signature OK"

ROOT=dist/dmgroot
rm -rf "$ROOT"; mkdir -p "$ROOT"
ditto "$APP" "$ROOT/Readystart Hub.app"
ln -s /Applications "$ROOT/Applications"
cp "installer/mac/처음_열기.txt" "$ROOT/처음 열 때 읽어 주세요.txt"

DMG="dist/${PREFIX}${VER}.dmg"
rm -f "$DMG"
hdiutil create -volname "Readystart Hub" -srcfolder "$ROOT" -fs HFS+ -format UDZO -ov "$DMG"
ls -la "$DMG"
echo "dmg=$DMG" >> "${GITHUB_OUTPUT:-/dev/null}"
