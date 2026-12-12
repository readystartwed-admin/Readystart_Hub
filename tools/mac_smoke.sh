#!/bin/bash
# CI 전용: 만든 Mac 앱을 실제로 실행해 20초 뒤에도 살아 있는지 확인하고 화면을 찍는다 (dist/mac_smoke.png).
cd "$(dirname "$0")/.."
BIN="dist/Readystart Hub.app/Contents/MacOS/ReadystartHub"
LOG=dist/mac_smoke.log
"$BIN" > "$LOG" 2>&1 &
PID=$!
sleep 25
screencapture -x dist/mac_smoke.png 2>/dev/null || true
if kill -0 $PID 2>/dev/null; then
  echo "::notice title=mac smoke::Readystart Hub.app 실행 확인 (25초 동안 정상)"
  kill $PID; sleep 2; kill -9 $PID 2>/dev/null || true
  exit 0
else
  wait $PID; CODE=$?
  MSG=$(tail -n 15 "$LOG" | tr '\n' '|' | cut -c1-900)
  echo "::error title=mac smoke::앱이 바로 종료됨 (코드 $CODE): $MSG"
  exit 1
fi
