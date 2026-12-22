"""Readystart Hub 언어 (한국어 / English) — 대시보드뿐 아니라 Hub 전체 화면에 쓴다.

- 화면 글자는 한국어로 쓰고 T("한국어") 로 감싼다. 영어로 볼 때는 아래 EN 표에서 바꿔 보여 준다.
- 표에 없는 글자는 한국어 그대로 나온다. 새 글자를 넣으면 EN 에도 한 줄 추가할 것.
- 고른 언어는 QSettings "dashboard/lang" ("ko" / "en") 에 저장한다.
"""
from PySide6.QtCore import QSettings

KEY = "dashboard/lang"
_lang = None


def lang() -> str:
    global _lang
    if _lang is None:
        _lang = "en" if QSettings("WorkManager", "NexusHub").value(KEY, "ko") == "en" else "ko"
    return _lang


def set_lang(v: str):
    global _lang
    _lang = "en" if v == "en" else "ko"
    QSettings("WorkManager", "NexusHub").setValue(KEY, _lang)


def en() -> bool:
    return lang() == "en"


def T(s: str, **kw) -> str:
    """s 를 지금 언어로. kw 가 있으면 {이름} 자리를 채운다."""
    if en():
        s = EN.get(s, s)
    return s.format(**kw) if kw else s


EN: dict[str, str] = {
    "이메일": "E-Mail",
    # 공통
    "열기": "Open", "폴더에서 보기": "Show in folder", "경로 복사": "Copy path", "상태 정리": "Set status",
    "상태 지우기": "Clear status", "새로 고침": "Refresh", "더 보기": "More", "취소": "Cancel", "연결": "Connect",
    "설정": "Settings", "숨기기": "Hide", "보기": "Show", "닫기": "Close", "모두": "All", "없음": "None",
    "{n}개": "{n}", "{n}분 전": "{n} min ago", "{n}시간 전": "{n} h ago", "{n}일 전": "{n} d ago",
    "이름": "Name", "종류": "Type", "파일 형식": "File type", "상태": "Status", "분류": "Category", "수정": "Modified", "크기": "Size",
    "수정한 날짜": "Date modified", "{x} 파일": "{x} file", "지우기": "Delete",
    # 머리줄
    "대시보드": "Dashboard", "좋은 아침입니다": "Good morning", "좋은 오후입니다": "Good afternoon",
    "오늘도 수고하셨습니다": "Good evening",
    # 할 일
    "할 일": "To-do", "할 일을 입력해 주세요": "Enter a task", "{n}개 남음": "{n} left",
    "끝낸 일 지우기": "Clear completed",
    "{n}일 지남": "{n}d overdue", "오늘": "Today", "내일": "Tomorrow",
    "기한 없음 (오늘 할 일)": "No deadline (today)", "마감 {n}": "{n} due",
    "마감 기한 정하기 (정하지 않으면 오늘 할 일)": "Set a deadline (none = today's task)",
    "마감 기한을 고르고 할 일을 적어 주세요. 기한을 고르지 않으면 오늘 할 일이 되고, 고르면 아래 '마감 기한' 에 D-day 와 함께 보입니다.":
        "Pick a deadline, then type the task. With no deadline it goes under today; with one it is listed "
        "under 'Deadlines' with a D-day count.",
    "마감 기한": "Deadlines", "오늘 할 일이 없습니다.": "Nothing for today.", "기한이 있는 일이 없습니다.": "No tasks with a deadline.",
    "마감 {d}": "Due {d}",
    "종일": "All day", "구글 캘린더": "Google Calendar", "구글 캘린더 일정": "Google Calendar event",
    "오른쪽 버튼: 구글 캘린더에서 보기": "Right-click: open in Google Calendar", "구글 캘린더에서 보기": "Open in Google Calendar",
    "구글 캘린더 열기": "Open Google Calendar", "캘린더 주소 바꾸기": "Change calendar address",
    "구글 캘린더 연결": "Connect Google Calendar",
    "구글 계정으로 로그인하고 허용만 하면 캘린더 목록이 나옵니다. 대시보드에 보일 캘린더를 체크하세요. 대시보드 달력에서 날짜를 눌러 일정을 넣을 수도 있습니다. 로그인 정보는 이 PC 의 Windows 계정으로 암호화해 이 PC 에만 저장합니다.":
        "Sign in with Google and allow access to see your calendars, then tick the ones to show on the dashboard. "
        "You can also add events by clicking a date on the dashboard calendar. The sign-in is encrypted with your Windows account and stored only on this PC.",
    "Google 로그인": "Sign in with Google", "다시 로그인": "Sign in again", "로그아웃": "Sign out",
    "iCal 주소로 연결 (로그인 없이)": "Connect with an iCal address (no sign-in)",
    "브라우저에서 구글 계정을 고르고 '허용' 을 눌러 주세요…": "Choose your Google account in the browser and click 'Allow'…",
    "연결된 계정: {e}": "Connected: {e}", "구글 계정에 연결됨": "Connected to Google",
    "로그인이 만료되었습니다. 다시 로그인해 주세요.": "Your sign-in has expired. Please sign in again.",
    "캘린더가 없습니다.": "No calendars.", "구글 로그인에 실패했습니다: {e}": "Google sign-in failed: {e}",
    "캘린더 목록을 불러오는 중…": "Loading calendars…", "캘린더 목록을 불러오지 못했습니다: {e}": "Could not load calendars: {e}",
    "대시보드에 보일 캘린더를 하나 이상 체크해 주세요.": "Tick at least one calendar to show on the dashboard.",
    "Google 로그인을 하거나 캘린더 주소를 넣어 주세요.": "Sign in with Google or paste a calendar address.",
    "구글 로그인이 만료되었습니다. '구글 캘린더 연결' 에서 다시 로그인해 주세요.":
        "Your Google sign-in has expired. Sign in again from 'Connect Google Calendar'.",
    "연결할 캘린더 바꾸기": "Change calendars",
    "구글 캘린더의 'iCal 형식의 비공개 주소' 를 넣으면 일정이 대시보드 캘린더와 할 일(오늘 · 마감 기한)에 나옵니다. 로그인 없이 읽기만 하며, 주소는 이 PC 의 Windows 계정으로 암호화해 이 PC 에만 저장합니다.":
        "Paste your Google Calendar's 'Secret address in iCal format' and its events appear in the dashboard calendar "
        "and to-do list (Today · Deadlines). No sign-in, read-only; the address is encrypted with your Windows account "
        "and stored only on this PC.",
    "1. 구글 캘린더 설정을 엽니다 (아래 단추)<br>2. 왼쪽 '내 캘린더의 설정' 에서 캘린더를 고릅니다<br>3. '캘린더 통합' 의 <b>iCal 형식의 비공개 주소</b> 를 복사합니다<br>4. 아래 칸에 붙여 넣습니다 (캘린더가 여럿이면 한 줄에 하나씩)":
        "1. Open Google Calendar settings (button below)<br>2. Pick a calendar under 'Settings for my calendars'<br>"
        "3. Under 'Integrate calendar', copy the <b>Secret address in iCal format</b><br>"
        "4. Paste it below (one per line for several calendars)",
    "구글 캘린더 설정 열기": "Open Google Calendar settings", "캘린더 주소를 넣어 주세요.": "Paste a calendar address.",
    "주소는 https:// 로 시작해야 합니다: {u}": "The address must start with https://: {u}",
    "캘린더 주소를 읽지 못했습니다: {e}": "Could not read the calendar address: {e}",
    "캘린더(iCal) 주소가 아닙니다. 'iCal 형식의 비공개 주소' 를 복사해 넣으세요.":
        "That is not a calendar (iCal) address. Copy the 'Secret address in iCal format'.",
    "구글 캘린더를 받지 못했습니다: {e}": "Could not fetch Google Calendar: {e}", "오른쪽 버튼: 마감 기한 바꾸기": "Right-click: change the deadline", "마감": "Due", "외 {n}개": "+{n} more",
    "오늘 할 일을 적어 두세요. 끝내면 체크합니다.": "Write down today's tasks and tick them off when done.",
    # 캘린더
    "{m}월 {d}일 ({w})": "{w}, {m}/{d}", "{m}월 {d}일": "{m}/{d}", "일요일": "Sunday", "월요일": "Monday",
    "화요일": "Tuesday", "수요일": "Wednesday", "목요일": "Thursday", "금요일": "Friday", "토요일": "Saturday",
    "구글 캘린더에서 열기": "Open in Google Calendar", "할 일 마감": "To-do deadline",
    "이 날은 일정이 없습니다.": "Nothing on this day.",
    "일정 추가": "Add event", "일정 삭제": "Delete event", "'{t}' 일정을 지울까요?": "Delete the event '{t}'?",
    "제목 추가": "Add title", "시작": "Start", "종료": "End", "장소 추가": "Add location",
    "설명": "Description", "설명 추가": "Add description", "저장": "Save", "저장하는 중…": "Saving…",
    "Hub 내 일정 (이 PC 에만)": "Hub events (this PC only)", "Hub 내 일정": "Hub events",
    "구글 다시 연결": "Reconnect Google", "제목을 넣어 주세요.": "Please enter a title.",
    "종료가 시작보다 뒤여야 합니다.": "The end must be after the start.", "일정 추가 권한 없음": "can't add events yet",
    "구글 캘린더에 일정을 넣으려면 구글에 한 번 더 로그인해 '일정 보기 · 수정' 권한을 허용해 주세요. 그 전에는 Hub 내 일정으로 이 PC 에만 저장됩니다.":
        "To add events to Google Calendar, sign in to Google once more and allow 'view and edit events'. Until then, events are saved as Hub events on this PC only.",
    "구글 캘린더를 연결하면 구글 캘린더에도 바로 넣을 수 있습니다. 지금은 Hub 내 일정으로 이 PC 에만 저장됩니다.":
        "Connect Google Calendar to add events there directly. For now, events are saved as Hub events on this PC only.",
    "구글 캘린더에 쓸 권한이 없습니다. '구글 다시 연결' 로 다시 로그인해 주세요.":
        "No permission to write to Google Calendar. Use 'Reconnect Google' to sign in again.",
    "일정을 넣지 못했습니다: {e}": "Couldn't add the event: {e}", "일정을 지우지 못했습니다: {e}": "Couldn't delete the event: {e}", "보일 캘린더": "Calendars to show",
    "분류 목록 보기 / 숨기기": "Show / hide category list",
    "캘린더": "Calendar", "{y}년 {m}월": "{m}/{y}", "이전 달": "Previous month", "다음 달": "Next month",
    "{d}일": "Day {d}", "이번 달 일정이 없습니다.": "No events this month.",
    "주간 일정": "Weekly", "일정 {n}건": "{n} event(s)", "하루 일정 수 (많을수록 진함)": "Events per day (darker = more)",
    "누르면 그 분류로 이동 · 다시 누르면 전체 보기 · 오른쪽 버튼은 표시 / 숨기기":
        "Click to go to the category · click again for the whole globe · right-click to hide / show",
    "일": "Sun", "월": "Mon", "화": "Tue", "수": "Wed", "목": "Thu", "금": "Fri", "토": "Sat",
    # 최근 파일
    "최근 파일": "Recent files",
    "최근에 연 엑셀 · PDF · 도면 파일이 여기에 표시됩니다.": "Excel, PDF and drawing files you opened recently appear here.",
    # 라이브러리
    "라이브러리": "Library", "라이브러리 전체 보기 · 정리": "Open the full library", "도면 · 문서": "Drawings · Documents",
    "전체 보기 · 정리": "View all · organise", "라이브러리 — 도면 · 문서 정리": "Library — drawings & documents",
    "이름 · 경로 검색": "Search name or path", "{name} 파일 보기": "Show {name} files",
    "2D 도면": "2D drawings", "3D 모델": "3D models", "문서": "Documents",
    "사용 중": "In use", "검토 중": "In review", "승인": "Approved", "보관": "Archived",
    "모든 상태": "Any status", "상태 없음": "No status",
    "직접 추가": "Added by me", "라이브러리에서 빼기 (파일은 그대로)": "Remove from library (file stays)",
    "{name} 갤러리 열기 (추가 · 빼기 · 상태 정리)": "Open the {name} gallery (add · remove · status)",
    "격자로 보기": "Grid view", "목록으로 보기": "List view", "최근 수정 순": "Recently modified", "이름 순": "Name",
    "큰 파일 순": "Largest first", "＋ 추가": "＋ Add",
    "두 번 누르면 열기 · 오른쪽 버튼으로 폴더에서 보기 · 경로 복사 · 상태 정리 · 라이브러리에서 빼기  ·  Ctrl+S 고른 항목 내려받기 · Delete 키로 고른 항목 빼기 (파일은 지우지 않음)":
        "Double-click to open · right-click to show in folder, copy path, set status or remove  ·  "
        "Ctrl+S saves the selected files · Delete removes the selected items from the library (files are not deleted)",
    # 라이브러리 내려받기 (hub/libsave.py)
    "내려받기": "Download", "내려받기 ({n})": "Download ({n})",
    "고른 파일을 원하는 폴더에 복사하거나 ZIP 하나로 묶어 저장 (Ctrl+S)":
        "Copy the selected files to a folder, or save them as one ZIP (Ctrl+S)",
    "폴더에 저장…": "Save to folder…", "다른 폴더에 저장…": "Save to another folder…",
    "ZIP 으로 묶어 저장…": "Save as ZIP…", "다른 폴더에 저장 ({n}개)…": "Save {n} to a folder…",
    "ZIP 으로 묶어 저장 ({n}개)…": "Save {n} as ZIP…", "ZIP 으로 묶어 저장 ({n}개)": "Save {n} files as ZIP",
    "내려받을 폴더 고르기 ({n}개)": "Choose a folder for {n} files", "{n}개 파일을 복사하는 중…": "Copying {n} files…",
    "{n}개 파일을 ZIP 으로 묶는 중…": "Zipping {n} files…", "저장하는 중: {name}": "Saving: {name}",
    "{n}개 파일을 저장했습니다.": "Saved {n} files.", "라이브러리_{n}개": "Library_{n}_files",
    "저장하지 못한 파일 {n}개 (열려 있거나 없어진 파일):": "{n} files could not be saved (open elsewhere or missing):",
    "ZIP 파일을 만들지 못했습니다.": "Could not create the ZIP file.",
    "항목이 없습니다. '＋ 추가' 로 파일이나 폴더를 넣거나, 세컨드 브레인에 업무 폴더를 추가하세요.":
        "Nothing here yet. Use '＋ Add' to add files or folders, or add work folders to Second Brain.",
    "조건에 맞는 항목이 없습니다.": "Nothing matches.", "상태 정리 ({n}개)": "Set status ({n})",
    "라이브러리에서 빼기 ({n}개, 파일은 그대로)": "Remove {n} from library (files stay)",
    "파일 추가": "Add files", "폴더 추가": "Add folder",
    "폴더 관리 ({n})": "Manage folders ({n})", "빼기: {p}": "Remove: {p}",
    "직접 추가한 파일 {n}개 모두 빼기": "Remove all {n} added files", "뺀 항목 {n}개 다시 넣기": "Restore {n} removed items",
    "라이브러리에 파일 추가": "Add files to library", "라이브러리에 폴더 추가": "Add a folder to library",
    "두 번 누르면 열기 · 오른쪽 버튼으로 폴더에서 보기 · 경로 복사 · 상태 정리(사용 중 · 검토 중 · 승인 · 보관)":
        "Double-click to open · right-click to show in folder, copy path or set status (in use · in review · approved · archived)",
    "세컨드 브레인이 업무 폴더를 살펴보는 중입니다…": "Second Brain is scanning your work folders…",
    "업무 폴더에 {kind} 파일이 없습니다. 세컨드 브레인의 ⋯ 메뉴에서 도면 · 문서 폴더를 추가하세요.":
        "No {kind} in your work folders. Add drawing or document folders from the Second Brain ⋯ menu.",
    "오른쪽 버튼: 폴더에서 보기 · 상태 정리": "Right-click: show in folder · set status",
    # 세컨드 브레인
    "세컨드 브레인": "Second Brain", "업무 폴더를 살펴보는 중…": "Scanning work folders…",
    "축소 (구체 위에서 휠 아래)": "Zoom out (wheel down over the globe)", "구체 전체 보기": "Show the whole globe",
    "확대 (구체 위에서 휠 위 · 두 번 누르기)": "Zoom in (wheel up over the globe, or double-click)",
    "분류 줄 접기": "Hide the category row", "분류 줄 펴기": "Show the category row",
    "분류 {c} · 폴더 {d} · 파일 {f}": "{c} categories · {d} folders · {f} files", " (+{n} 생략)": " (+{n} skipped)", " (한도를 넘은 폴더 · 파일은 생략)": " (folders · files over the limit skipped)",
    "업무 폴더를 살펴보는 중…  파일 {n}개": "Scanning work folders…  {n} files",
    "분류 설정 — 보여 줄 폴더 · 드라이브와 분류를 고릅니다": "Category settings — choose folders, drives and categories to show",
    "분류 목록 숨기기 / 보기": "Hide / show the category list",
    "누르면 잠시 숨기기 / 보이기 · 두 번 누르면 그 분류로 이동\n늘 빼려면 '설정'(분류 설정)에서 끄세요":
        "Click to hide / show for now · double-click to jump to it\nTo leave it out for good, turn it off in Settings",
    "기본 앱으로 열기": "Open with the default app", "파일 탐색기에서 보기": "Show in File Explorer",
    "경로를 클립보드에 복사": "Copy the path to the clipboard", "복사함": "Copied", "길잡이": "Guide",
    "수정  {ago}     ·     파일 {f}개 · 폴더 {d}개 · {size}": "Modified  {ago}     ·     {f} files · {d} folders · {size}",
    "수정  {ago}     ·     {size}": "Modified  {ago}     ·     {size}",
    "분류 {n}": "Categories {n}", "들어 있는 항목 {n}": "Contents {n}", "같은 폴더": "Same folder",
    "지도에 없는 항목 {n}": "{n} not on the map",
    "라이브러리에 보일 폴더를 아직 고르지 않았습니다. 막대를 누른 뒤 '＋ 추가' 의 '폴더 추가' 로 넣으세요.": "No library folders yet. Click the tile, then use '＋ Add' › 'Add folder'.",
    "세컨드 브레인 업무 폴더도 같이 보기": "Also show second-brain work folders",
    "보이기": "Show", "Primary 메일만 보기": "Primary only", "받은편지함 전체 보기": "Whole inbox",
    "메일 내용을 숨겼습니다. '보이기' 를 누르면 다시 보입니다.": "Mail is hidden. Press 'Show' to see it again.",
    "이 PC 에서 도는 Claude 예약(Code › 예약됨 › '이 컴퓨터에서만')이 여기에 나옵니다.": "Claude tasks that run on this PC (Code › Scheduled › 'Only on this computer') appear here.",
    "'내 라이브러리 › 예약됨' 의 클라우드 예약은 Claude 서버에만 있어 여기에는 나오지 않습니다. 아래 단추로 Claude 를 열어 확인하세요.": "Cloud tasks under 'My library › Scheduled' live only on Claude's servers, so they don't show here. Open Claude with the button below to see them.",
    "클라우드 예약은 PC 가 꺼져 있어도 Claude 서버에서 실행됩니다. 이 PC 의 파일을 쓰는 작업만 '이 컴퓨터에서만' 으로 만들면 여기에 나옵니다.": "Cloud tasks run on Claude's servers even when this PC is off. Only tasks created with 'Only on this computer' appear here.",
    "위 '＋ 추가' 로 폴더를 넣으면 그 안의 도면 · 3D 모델 · 문서가 여기에 보입니다.": "Add a folder with '＋ Add' above and its drawings, 3D models and documents gather here.",
    "메일 목록 다시 보기": "Show the mail list again", "메일 목록 숨기기 (옆 사람이 볼 때 등)": "Hide the mail list (e.g. when someone is nearby)",
    "메일 내용을 숨겼습니다. 눈 단추를 누르면 다시 보입니다.": "Mail is hidden. Press the eye button to show it.",
    "모양": "Appearance", "언어": "Language", "계정": "Account", "라이트": "Light", "다크": "Dark",
    "시작 안내 다시 보기": "Replay the intro tour", "환경 설정과 대시보드에 함께 적용됩니다.": "Applies to Settings and the Dashboard.",
    "버전 v{v}": "Version v{v}", "새 버전 v{v} 사용 가능": "New version v{v} available", "최신 버전": "Up to date",
    "Hub 업데이트": "Update Hub", "업데이트 확인": "Check for updates", "다운로드 폴더 열기": "Open downloads folder",
    "릴리스 페이지": "Release page", "관리자": "Admin", "회원": "Member",
    "Readystart 앱 공통 계정입니다.": "One account for all Readystart apps.", "로그아웃": "Sign out",
    "환경 설정": "Settings",
    "경로를 고쳐 쓰거나 붙여 넣고 Enter 로 이동 · Esc 로 되돌리기": "Edit or paste a path and press Enter to go there · Esc to undo",
    "이 경로를 찾을 수 없습니다: {p}": "This path doesn't exist: {p}",
    "Claude 데스크톱 앱을 찾지 못했습니다.": "Couldn't find the Claude desktop app.",
    "Claude 를 엽니다 — 왼쪽 메뉴의 '예약됨(Scheduled)' 에서 관리하세요.": "Opening Claude — manage tasks under 'Scheduled' in the left menu.",
    "이 PC 에서 Claude 데스크톱 앱을 찾지 못했습니다. 설치 페이지를 엽니다.": "Couldn't find the Claude desktop app on this PC. Opening the download page.",
    "지도에 없는 항목 (너무 깊거나 파일이 많음) · 두 번 누르면 엽니다": "Not on the map (too deep or too many files) · double-click to open",
    "이전으로 (Backspace · Alt+← · 마우스 뒤로 단추)": "Back (Backspace · Alt+← · mouse back button)",
    "슬라이드": " slides", "시트": " sheets", "쪽": " pages", "전체 {n}{u}": "{n}{u} in total",
    "슬라이드 {n}": "Slide {n}", "빈 시트입니다.": "The sheet is empty.", "시트 {n}개": "{n} sheets",
    "이 형식({t})은 미리보기가 없습니다.<br>두 번 누르거나 <b>열기</b>로 여세요.":
        "No preview for this type ({t}).<br>Double-click or use <b>Open</b>.",
    "그림": "Picture", "보여 줄 글이나 그림이 없습니다.": "Nothing to show (no text or pictures).",
    "이전 쪽 (Ctrl+PgUp)": "Previous page (Ctrl+PgUp)", "다음 쪽 (Ctrl+PgDn)": "Next page (Ctrl+PgDn)",
    "축소 (Ctrl+휠 아래 · Ctrl+−)": "Zoom out (Ctrl+wheel down · Ctrl+−)",
    "확대 (Ctrl+휠 위 · Ctrl++)": "Zoom in (Ctrl+wheel up · Ctrl++)",
    "눌러서 맞춤 (100%)": "Click to fit (100%)", "맞춤": "Fit", "판 너비에 맞춤 (Ctrl+0)": "Fit to panel width (Ctrl+0)",
    "업무 폴더 추가": "Add work folder", "업무 폴더 추가…": "Add work folder…",
    "파일 · 폴더 · 본문 검색": "Search files, folders and text",
    "지도": "Map", "계층": "Tree", "목록": "List", "{t} 보기": "{t} view", "크게 보기": "Full screen", "새 창에서 보기": "Open in new window", "대시보드": "Dashboard",
    "자동 회전 켜기 / 끄기  ·  지구본을 왼쪽 버튼으로 잡아 끌면 직접 돌립니다 (Shift + 끌기: 옮기기)":
        "Auto-rotate on / off  ·  drag the globe with the left button to rotate it (Shift + drag: move)",
    "속도": "Speed", "회전 속도 0.1 ~ 2.0배 (1.0 = 기본)  ·  두 번 누르면 1.0 으로":
        "Rotation speed 0.1–2.0x (1.0 = default)  ·  double-click to reset to 1.0",
    "효과 설정": "Effects", "효과 설정 (회전 · 박동 속도)…": "Effects (rotation · pulse speed)…",
    "자동 회전": "Auto-rotate", "효과 적용": "Apply effect",
    "박동 속도 0.2 ~ 2.0배 (1.0 = 2초에 한 번)  ·  두 번 누르면 1.0 으로":
        "Pulse speed 0.2–2.0x (1.0 = once every 2 s)  ·  double-click to reset to 1.0",
    "기본값으로": "Defaults",
    "모두 접기": "Collapse all", "계층을 모두 접기": "Collapse the whole tree",
    "‹ 도구": "‹ Tools", "도구 막대 숨기기": "Hide the toolbar", "도구 막대 표시 (회전 · 속도)": "Show the toolbar (rotation · speed)",
    "회전 멈춤": "Stop rotation", "회전": "Rotate", "아래 도구 막대 표시": "Show bottom toolbar", "회전 · 속도 막대 표시": "Show rotation · speed bar",
    "분류 설정 (폴더 · 드라이브 · 분류 고르기)…": "Category settings (folders · drives · categories)…",
    "다시 살펴보기 (새로 고침)": "Rescan (refresh)", "길잡이 문서 만들기 (.md)…": "Export guide document (.md)…",
    "등록 폴더: ": "Folders: ",
    "등록한 업무 폴더가 없거나 비어 있습니다.\n자주 쓰는 업무 폴더를 추가해 주세요.":
        "No work folders yet, or they are empty.\nAdd the folders you use most.",
    "맞는 파일 · 폴더가 없습니다": "No matching files or folders",
    "업무폴더_길잡이.md": "Work_folder_guide.md", "길잡이 문서 저장": "Save guide document",
    "마크다운 (*.md)": "Markdown (*.md)", "저장하지 못했습니다: {e}": "Could not save: {e}",
    "업무 폴더 길잡이": "Work folder guide", "분류 설정": "Category settings",
    "보여 줄 폴더나 드라이브를 넣으면 그 바로 아래 폴더가 하나씩 '분류'(색 무리)가 됩니다. 필요 없는 분류는 체크를 끄면 지도 · 계층 · 목록 · 라이브러리 · 검색에서 모두 빠집니다.":
        "Add folders or drives to show: each folder directly inside becomes a category (a colour cluster). "
        "Untick categories you don't need and they disappear from the map, tree, list, library and search.",
    "폴더 추가…": "Add folder…", "드라이브 추가": "Add drive", "모두 켜기": "Turn all on", "모두 끄기": "Turn all off",
    "저장하고 다시 살펴보기": "Save and rescan", "보여 줄 폴더 추가": "Add a folder to show", "빼기": "Remove",
    "이 위치를 세컨드 브레인에서 뺍니다": "Remove this location from Second Brain",
    "위치 {r}곳 · 켠 분류 {on}개 · 끈 분류 {off}개": "{r} locations · {on} categories on · {off} off",
    "  ·  드라이브 전체는 파일이 많으면 일부만 보입니다 (최대 5,000개)": "  ·  whole drives show only part of their files (up to 5,000)",
    "(읽을 수 있는 폴더가 없습니다)": "(no readable folders)",
    "'폴더 추가'나 '드라이브 추가'로 보여 줄 위치를 넣으세요.": "Use 'Add folder' or 'Add drive' to choose what to show.",
    "내 업무 폴더": "My work folders", "{base} 낱개 파일": "{base} loose files",
    # 길잡이 문서
    "# 업무 폴더 길잡이": "# Work folder guide",
    "Readystart Hub 대시보드가 {t}에 만든 문서입니다. 자료를 찾을 때 이 문서를 먼저 보고, 해당 분류 폴더로 이동하세요.":
        "Created by the Readystart Hub dashboard on {t}. When looking for something, check this guide first, then go to the category folder.",
    "## 등록한 업무 폴더": "## Registered work folders", "## 분류 한눈에 보기": "## Categories at a glance",
    "| 분류 | 파일 수 | 최근 수정 | 위치 |": "| Category | Files | Last modified | Location |",
    "## 분류별 폴더 구조": "## Folder structure by category", "위치: `{p}` · 파일 {n}개": "Location: `{p}` · {n} files",
    "> 파일이 많아 {n}개는 이 문서와 맵에서 생략했습니다.": "> {n} files were left out of this guide and the map because there are so many.",
    "이 분류의 안내 문서: `{name}`": "Guide document for this category: `{name}`", "최근 파일:": "Recent files:",
    "- **{name}/** — 파일 {n}개, 최근 {when}": "- **{name}/** — {n} files, last {when}",
    # 파일 종류
    "분류 폴더": "Category folder", "폴더": "Folder", "파일": "File", " 파일": " file", "엑셀": "Excel",
    "영상": "Video", "도면": "Drawing", "코드": "Code", "워드": "Word", "텍스트": "Text", "웹 문서": "Web page",
    "MD 파일": "Markdown", "압축": "Archive", "한글": "Hangul (HWP)", "이미지": "Image",
    # 메일
    "메일 계정 연결": "Connect mail account",
    "Primary · 전체 탭 보기": "Show Primary · All tabs", "전체": "All",
    "Gmail 의 기본(Primary) 탭 메일만": "Only mail in Gmail's Primary tab", "받은편지함 전체": "The whole inbox",
    "본문을 불러오는 중…": "Loading the message…", "(본문 없음)": "(no text)",
    "본문을 불러오지 못했습니다: {e}": "Could not load the message: {e}", "메일 서비스": "Mail service", "메일 주소": "Email address",
    "앱 비밀번호": "App password", "IMAP 서버": "IMAP server", "웹메일 주소": "Webmail URL",
    "연결을 확인하는 중…": "Checking the connection…", "웹메일 열기": "Open webmail", "메일 쓰기": "Compose",
    "다른 계정으로 바꾸기": "Switch account", "연결 해제": "Disconnect", "웹메일에서 열기": "Open in webmail",
    "읽음으로 표시": "Mark as read", "안 읽음 {n}": "{n} unread", "메일을 받는 중…": "Fetching mail…",
    "받은편지함이 비어 있습니다.": "Your inbox is empty.",
    "(누르면 웹메일 열기 · 오른쪽 버튼: 읽음 표시)": "(click to open webmail · right-click: mark as read)",
    "메일 계정을 연결하면 안 읽은 메일과 최근 메일을 여기서 봅니다. Gmail · 네이버 · 다음 등 IMAP 메일을 쓸 수 있습니다.":
        "Connect a mail account to see unread and recent mail here. Works with Gmail, Naver, Daum and other IMAP mail.",
    "메일 비밀번호 대신 메일 서비스에서 만든 '앱 비밀번호'를 넣으세요. 비밀번호는 이 PC 의 Windows 계정으로 암호화해서 이 PC 에만 저장합니다. 받은편지함은 읽기만 합니다.":
        "Enter an app password created in your mail service, not your mail password. It is encrypted with your "
        "Windows account and stored only on this PC. The inbox is read-only.",
    "<a href='{url}'>{name} 앱 비밀번호 만드는 방법</a> · 메일 설정에서 IMAP 사용을 켜 주세요.":
        "<a href='{url}'>How to create a {name} app password</a> · turn on IMAP in your mail settings.",
    "회사 메일의 IMAP 서버 주소(포트 993, SSL)를 넣으세요.": "Enter your company mail's IMAP server (port 993, SSL).",
    "메일 주소와 앱 비밀번호를 넣어 주세요.": "Enter your email address and app password.",
    "네이버": "Naver", "다음 · 카카오": "Daum · Kakao", "직접 입력": "Other (enter manually)",
    "DPAPI 실패": "DPAPI failed", "(제목 없음)": "(no subject)",
    "로그인하지 못했습니다. 주소와 앱 비밀번호, IMAP 사용 설정을 확인하세요. ({e})":
        "Could not sign in. Check the address, app password and that IMAP is on. ({e})",
    "서버({host})에 연결하지 못했습니다: {e}": "Could not connect to the server ({host}): {e}",
    "로그인 실패 — 앱 비밀번호를 확인하세요 ({e})": "Sign-in failed — check the app password ({e})",
    "메일을 받지 못했습니다: {e}": "Could not fetch mail: {e}",
    # 액션 (양식)
    "액션": "Actions", "양식 {n}개": "{n} forms",
    "내 양식 폴더 열기 (회사 양식 파일을 넣으면 여기에 나옵니다)": "Open my forms folder (company form files you put there appear here)",
    "내 양식 · ": "My form · ", "{name} 양식으로 새 문서 만들기": "New document from the {name} form",
    "{name} 새 문서 저장": "Save new {name}", "문서를 만들지 못했습니다: {e}": "Could not create the document: {e}",
    # 루틴
    "루틴": "Routines", "Claude 예약": "Claude scheduled", "Claude 예약 {n}개": "{n} Claude tasks",
    "예약 작업 폴더 열기": "Open the scheduled tasks folder", "Claude 에서 예약 관리": "Manage in Claude",
    "Claude 데스크톱 앱을 열어 예약 작업의 일정 · 실행 기록을 보고 새로 만듭니다":
        "Open the Claude desktop app to see schedules and run history and create new tasks",
    "아직 이 PC 에 Claude 예약 작업이 없습니다.": "No Claude scheduled tasks on this PC yet.",
    "Claude 데스크톱에서 '이 컴퓨터에서만' 실행하도록 예약한 작업이 여기에 표시됩니다. Claude 의 예약됨(Scheduled)에서 새 작업을 만들 수 있습니다.":
        "Tasks scheduled in the Claude desktop app to run on this computer appear here. Create new ones under Scheduled in Claude.",
    "누르면 작업 지시문(SKILL.md)을 엽니다.": "Click to open the task instructions (SKILL.md).",
    # 양식 내용
    "결재": "Approval", "담당": "Prepared", "검토": "Reviewed", "합계": "Total",
    "회의록": "Meeting Minutes", "회의 일시 · 참석자 · 안건 · 결정 사항 · 후속 조치": "Date · attendees · agenda · decisions · action items",
    "회의명": "Meeting", "일시": "Date / time", "장소": "Location", "주관 부서": "Organiser", "작성자": "Written by",
    "작성일": "Date", "참석자": "Attendees", "성명": "Name", "소속 · 직책": "Team · title", "안건": "Agenda",
    "논의 내용": "Discussion", "결정 사항": "Decisions", "후속 조치": "Action items", "기한": "Due", "조치 내용": "Action", "담당자": "Owner",
    "업무 보고서": "Work Report", "주간 · 월간 업무 실적과 다음 계획": "Weekly or monthly results and next plans",
    "보고 구분": "Report type", "보고 기간": "Period", "부서": "Department", "주요 실적": "Key results",
    "업무": "Task", "진행률": "Progress", "결과 · 산출물": "Result · output", "비고": "Notes",
    "진행 중 업무": "Work in progress", "완료 예정": "Expected finish", "문제점 · 건의 사항": "Issues · suggestions",
    "다음 계획": "Next plans", "목표 일정": "Target date",
    "작업 지시서": "Work Order", "작업 내용 · 도면 번호 · 납기 · 확인": "Job details · drawing no. · due date · sign-off",
    "지시 번호": "Order no.", "지시일": "Issued", "작업명": "Job", "납기": "Due date", "지시자": "Issued by",
    "작업자": "Worker", "관련 도면": "Drawings", "프로젝트": "Project", "작업 내역": "Items",
    "품명 · 도면 번호": "Part · drawing no.", "규격 · 재질": "Spec · material", "수량": "Qty", "단위": "Unit",
    "작업 내용 · 방법": "Job details · method", "주의 사항": "Cautions", "작업 결과 확인": "Completion check",
    "완료일": "Completed", "작업자 확인": "Worker sign-off", "검사 결과": "Inspection", "검사자": "Inspector",
    "견적 요청서": "Request for Quotation", "품목 · 사양 · 수량 · 희망 납기": "Items · specs · quantities · requested delivery",
    "요청 번호": "RFQ no.", "요청일": "Date", "받는 업체": "Supplier", "업체 담당자": "Supplier contact",
    "요청자": "Requested by", "연락처": "Phone / email", "희망 납기": "Requested delivery", "회신 기한": "Reply by",
    "요청 품목": "Items", "품명": "Item", "사양 · 규격": "Spec", "요청 사항 (납품 · 결제 조건 등)": "Requirements (delivery, payment terms, etc.)",
    "첨부 도면 · 자료": "Attached drawings · files",
    "출장 보고서": "Business Trip Report", "출장 목적 · 일정 · 결과 · 경비": "Purpose · schedule · results · expenses",
    "출장자": "Traveller", "소속": "Team", "출장지": "Destination", "기간": "Dates", "목적": "Purpose",
    "동행자": "Travelling with", "출장 업무 보고서": "Business Trip Work Report",
    "일자별 업무 내용 · 장소를 기록하는 출장 업무 보고": "Day-by-day work and location log for a business trip",
    "출장 제목": "Trip title", "일자별 업무": "Daily work", "업무 내용": "Work done",
    "종합 의견 · 후속 조치": "Summary · follow-up", "일정 · 방문처": "Schedule · visits", "일자": "Date", "방문처": "Visited",
    "면담자": "Met with", "주요 내용": "Summary", "출장 결과": "Results", "경비 내역": "Expenses",
    "항목": "Category", "내용": "Details", "금액(원)": "Amount",
    "품의서": "Approval Request", "구매 · 지출 · 업무 승인 요청": "Request approval for a purchase, expense or task",
    "문서 번호": "Doc no.", "기안일": "Drafted", "기안자": "Drafted by", "제목": "Subject", "시행일": "Effective",
    "보존 기간": "Retention", "품의 내용": "Request", "사유 · 기대 효과": "Reason · expected benefit",
    "소요 예산": "Budget", "첨부": "Attachments", "품명 · 내역": "Item · description", "단가": "Unit price", "금액": "Amount",
    # 세컨드 브레인 데이터베이스 (hub/braindb.py)
    "메일": "Mail", "출처": "Source", "날짜": "Date", "태그": "Tags", "요약": "Summary", "파일 종류": "File type", "확장자": "Extension", "모든 글": "Any text", "표시 {a} / {n}": "{a} / {n} shown", "모두 표시": "Show all", "모두 숨기기": "Hide all",
    "누르면 표시 / 숨기기": "Click to show / hide", "분류 표시 / 숨기기": "Show / hide categories", "묶음": "Group by", "처음 모습": "Reset view",
    "{n}개 · 끌어서 돌리기 · 휠로 확대": "{n} items · drag to rotate · wheel to zoom", "갤러리": "Gallery", "보드": "Board", "구체": "Globe",
    "묶음 {n}개 더 있음 — 필터로 줄여 보세요": "{n} more groups — narrow them with a filter",
    "묶지 않음": "No grouping", "달": "Month", "최근 7일": "Last 7 days", "최근 30일": "Last 30 days", "올해": "This year",
    "앞으로": "Upcoming", "직접 고르기": "Custom range", "날짜 최근순": "Newest first", "날짜 오래된순": "Oldest first",
    "제목 가나다순": "Title A–Z", "출처순": "By source", "프로젝트순": "By project",
    "{d} {t} 파일까지 작업했습니다.": "Latest file worked on: {t} on {d}.",
    "최근 7일 동안 파일 {n}개가 바뀌었습니다.": "{n} files changed in the last 7 days.",
    "최근 7일 동안 바뀐 파일은 없습니다.": "No files changed in the last 7 days.", "지난 일정은 {d} {t} 입니다.": "Last event: {d} {t}.",
    "다음 일정은 {x} 입니다.": "Next: {x}.", "그 뒤로 {n}건 더 있습니다.": "{n} more after that.",
    "할 일은 {n}개 중 {d}개를 끝냈습니다.": "{d} of {n} to-dos are done.", "마감이 지난 일이 {n}개 있습니다: {t}": "{n} overdue: {t}",
    "관련 메일 {n}통, 가장 최근은 {d} {w} 의 {t} 입니다.": "{n} related mails; the latest is {t} from {w} on {d}.",
    "보관된 파일: {x}": "Files kept: {x}", "이 뷰에 맞는 자료가 아직 없습니다.": "Nothing matches this view yet.", "끝냄": "Done",
    "오늘 할 일": "Today's to-do", "프로젝트 없음": "No project", "태그 없음": "No tags", "여기서 찾기": "Find here", "보기 편집": "Edit view",
    "전체보기": "All items", "정리할 것": "To sort out",
    "아직 프로젝트가 정해지지 않은 일정 · 메일 · 할 일": "Events, mails and to-dos without a project yet", "필터": "Filter",
    "항목 {n}개 · {t} 기준": "{n} items · as of {t}",
    "파일 수정일 · 일정 · 할 일 · 메일의 날짜와 개수로 계산한 요약입니다.": "Calculated from the dates and counts of files, events, to-dos and mails.",
    "새로고침": "Refresh", "이름 바꾸기": "Rename", "뷰 지우기": "Delete view", "데이터": "Data", "레이아웃": "Layout", "속성 표시": "Columns",
    "정렬": "Sort", "묶기": "Group", "필터 추가": "Add filter", "+ 추가 후 Enter": "+ Add, then Enter", "태그 넣기…": "Add tag…",
    "태그 넣기": "Add tag", "{n}개 항목에 넣을 태그": "Tag for {n} items", "대시보드로 돌아가기 (Esc)": "Back to the dashboard (Esc)",
    "저장한 뷰": "Saved views", "프로젝트 · 진행 중": "Projects · active", "프로젝트 · 30일 넘게 조용함": "Projects · quiet for 30+ days",
    "바뀐 모양 저장": "Save changes", "진행 요약": "Progress summary", "최근 12주 활동": "Activity, last 12 weeks", "비어 있음": "Empty",
    "날짜 정하기": "Set a date", "뷰 이름": "View name", "새 뷰로 저장": "Save as new view", "부터": "from", "까지": "to",
    "이 필터 빼기": "Remove this filter", "눌러서 이 필터 빼기": "Click to remove this filter", "프로젝트 정하기": "Set project",
    "이 뷰에 지금 필터 · 정렬을 덮어씁니다": "Overwrite this view with the current filters and sort",
    "할 일 {d} / {n} 끝냄": "To-dos {d} / {n} done", "연결된 할 일 없음": "No linked to-dos", "다음 할 일": "Next to-do", "목표": "Goal",
    "시작일": "Start", "종료일": "End", "'{n}' 뷰가 이미 있습니다. 덮어쓸까요?": "A view named '{n}' already exists. Overwrite it?",
    "'{n}' 뷰를 지울까요? 안의 자료는 그대로 있습니다.": "Delete the view '{n}'? The items in it are kept.", "표": "Table",
    "되돌리기": "Revert", "처음 모양으로": "Reset",
    "지금 필터 · 정렬을 이름을 붙여 저장하고, 진행 요약을 봅니다": "Name and save the current filters and sort, then see its progress summary",
    "들어 있는 글": "Contains text", "수정일": "Modified",
    "{n}주 전: {c}건": "{n} weeks ago: {c}", "이번 주: {c}건": "This week: {c}", " 외 {n}": " +{n}", "이 값 중 하나": "Is any of",
    "값 찾기": "Find a value", "보낸 사람": "From", "눌러서 이 태그 빼기": "Click to remove this tag",
    "라이브러리에서 붙인 상태": "Status set in the library", "기간 {p}% 지남": "{p}% of the period passed",
    "파일 · 일정 · 메일 · 할 일을 데이터베이스로 보기": "See files, events, mails and to-dos as a database",
}

from .lang_hub import EN_HUB  # noqa: E402  (Hub 전체 화면: 홈 · 앱 · 메뉴 · 로그인 …)

for _k, _v in EN_HUB.items():
    EN.setdefault(_k, _v)
