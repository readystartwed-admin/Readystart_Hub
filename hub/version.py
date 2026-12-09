"""Nexus Hub 버전과 업데이트 내역. 수정할 때마다 VERSION 을 올리고 CHANGELOG 맨 위에 추가한다."""
VERSION = "1.1.0"

CHANGELOG = [
    ("1.1.0", "2026-12-09", [
        "이름을 Nexus Hub 에서 Readystart Hub 로 변경 (실행 파일 ReadystartHub.exe, 설치 파일 ReadystartHub_Setup)",
        "새 Readystart Hub 로고 아이콘",
        "설치 · 로딩 · 로그인 화면 그림을 새 READY START HUB 그림으로 변경",
        "이전 Nexus Hub 에서 업데이트하면 같은 자리에 덮어 설치되고, 예전 바로가기는 정리됩니다",
    ]),
    ("1.0.2", "2026-12-09", [
        "Nexus 앱 아이콘을 Adobe 앱 아이콘 구성으로 변경, 글꼴 Source Sans 3 사용",
        "Nexus 설명 문구 변경: 모든 업무 데이터를 하나의 공간에서 관리하세요.",
        "업데이트 확인 주소를 새 저장소 이름(Readystart_Hub)으로 변경",
    ]),
    ("1.0.1", "2026-12-09", [
        "로딩·로그인·설치 화면 그림을 캐릭터 일러스트로 변경",
    ]),
    ("1.0.0", "2026-12-09", [
        "Nexus Hub 첫 버전: Creative Cloud 데스크탑처럼 모든 Nexus 앱을 한곳에서 관리",
        "Nexus 계정(온라인 회원)으로 로그인",
        "앱 설치 · 업데이트 · 실행 · 제거, 설치 진행률 표시",
        "새 버전이 나오면 알림 배지와 '모두 업데이트'",
        "Hub 자체도 새 버전이 나오면 자동으로 알려 주고 업데이트",
    ]),
]
